import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from google.auth.exceptions import GoogleAuthError, TransportError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from jose import JWTError
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.config import settings
from backend.database import get_db
from backend.models.user import User, UserProfile
from backend.schemas.auth_schema import (
    AuthConfig,
    AuthSessionResponse,
    EmailOTPRequest,
    EmailOTPVerify,
    GoogleCredential,
    MessageResponse,
    PhoneOTPRequest,
    PhoneOTPVerify,
    UserRead,
)
from backend.services.jwt_service import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    JWTConfigurationError,
    consume_refresh_token,
    decode_token,
    get_current_user,
    get_optional_current_user,
    get_request_redis,
    issue_token_pair,
    revoke_refresh_token,
    set_auth_cookies,
)
from backend.services.notification_service import NotificationService
from backend.services.otp_service import (
    OTPAttemptsExceeded,
    OTPConfigurationError,
    OTPError,
    OTPExpired,
    OTPRateLimited,
    OTPService,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["authentication"])


def _client_ip(request: Request) -> str:
    if request.client:
        return request.client.host
    return "unknown"


@router.get("/config", response_model=AuthConfig)
async def auth_config() -> AuthConfig:
    return AuthConfig(google_client_id=settings.google_client_id)


async def _send_otp(
    channel: str,
    destination: str,
    request: Request,
    redis: Redis,
) -> MessageResponse:
    otp_service = OTPService(redis)
    try:
        code = await otp_service.create_otp(channel, destination, _client_ip(request))
    except OTPConfigurationError as exc:
        logger.error("OTP signing secret is missing or too short")
        raise HTTPException(
            status_code=503,
            detail="Email verification is not configured. Set OTP_HASH_SECRET to at least 32 characters.",
        ) from exc
    except OTPRateLimited as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": "600"},
        ) from exc

    notifications = NotificationService()
    try:
        if channel == "email":
            await notifications.send_email_otp(destination, code)
        else:
            await notifications.send_sms_otp(destination, code)
    except Exception as exc:
        logger.exception("Failed to deliver %s OTP", channel)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to deliver the verification code. Please try again later.",
        ) from exc

    return MessageResponse(message="If the destination can receive messages, a code has been sent.")


def _user_query():
    return select(User).options(selectinload(User.profile))


async def _find_otp_user(
    session: AsyncSession,
    *,
    email: str | None = None,
    phone_number: str | None = None,
) -> User | None:
    if email is not None:
        result = await session.execute(_user_query().where(User.email == email))
    else:
        result = await session.execute(
            _user_query().where(User.phone_number == phone_number)
        )
    return result.scalar_one_or_none()


async def _get_or_create_verified_user(
    session: AsyncSession,
    *,
    email: str | None = None,
    phone_number: str | None = None,
) -> User:
    user = await _find_otp_user(session, email=email, phone_number=phone_number)
    if user is not None:
        if not user.is_active:
            raise HTTPException(status_code=403, detail="This account is disabled.")
        if email is not None:
            user.is_email_verified = True
        if phone_number is not None:
            user.is_phone_verified = True
        user.last_login_at = datetime.now(timezone.utc)
        await session.commit()
        return user

    user = User(
        email=email,
        phone_number=phone_number,
        is_email_verified=email is not None,
        is_phone_verified=phone_number is not None,
        last_login_at=datetime.now(timezone.utc),
        profile=UserProfile(),
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        user = await _find_otp_user(session, email=email, phone_number=phone_number)
        if user is None:
            raise HTTPException(
                status_code=409,
                detail="An account with this identity already exists.",
            )
        if not user.is_active:
            raise HTTPException(status_code=403, detail="This account is disabled.")
        if email is not None:
            user.is_email_verified = True
        if phone_number is not None:
            user.is_phone_verified = True
        user.last_login_at = datetime.now(timezone.utc)
        await session.commit()
        return user

    return user


async def _login(
    user: User,
    response: Response,
    redis: Redis,
) -> AuthSessionResponse:
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account is disabled.")
    try:
        access_token, refresh_token = await issue_token_pair(user.id, redis)
    except JWTConfigurationError as exc:
        logger.error("JWT signing secret is missing or too short")
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured. Set JWT_SECRET_KEY to at least 32 characters.",
        ) from exc
    set_auth_cookies(response, access_token, refresh_token)
    profile_complete = bool(user.profile and user.profile.is_profile_complete)
    return AuthSessionResponse(
        user=UserRead.model_validate(user),
        requires_onboarding=not profile_complete,
    )


async def _verify_otp(
    redis: Redis,
    channel: str,
    destination: str,
    code: str,
) -> None:
    try:
        await OTPService(redis).verify_otp(channel, destination, code)
    except OTPConfigurationError as exc:
        logger.error("OTP signing secret is missing or too short")
        raise HTTPException(
            status_code=503,
            detail="Email verification is not configured. Set OTP_HASH_SECRET to at least 32 characters.",
        ) from exc
    except OTPAttemptsExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except (OTPExpired, OTPError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/otp/email/request", response_model=MessageResponse)
async def request_email_otp(
    payload: EmailOTPRequest,
    request: Request,
    redis: Redis = Depends(get_request_redis),
) -> MessageResponse:
    email = str(payload.email).strip().lower()
    return await _send_otp("email", email, request, redis)


@router.post("/otp/email/verify", response_model=AuthSessionResponse)
async def verify_email_otp(
    payload: EmailOTPVerify,
    response: Response,
    redis: Redis = Depends(get_request_redis),
    session: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    email = str(payload.email).strip().lower()
    await _verify_otp(redis, "email", email, payload.otp)
    user = await _get_or_create_verified_user(session, email=email)
    return await _login(user, response, redis)


@router.post("/otp/phone/request", response_model=MessageResponse)
async def request_phone_otp(
    payload: PhoneOTPRequest,
    request: Request,
    redis: Redis = Depends(get_request_redis),
) -> MessageResponse:
    return await _send_otp("phone", payload.phone_number, request, redis)


@router.post("/otp/phone/verify", response_model=AuthSessionResponse)
async def verify_phone_otp(
    payload: PhoneOTPVerify,
    response: Response,
    redis: Redis = Depends(get_request_redis),
    session: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    await _verify_otp(redis, "phone", payload.phone_number, payload.otp)
    user = await _get_or_create_verified_user(
        session,
        phone_number=payload.phone_number,
    )
    return await _login(user, response, redis)


async def _google_claims(credential: str) -> dict:
    if not settings.google_client_id:
        raise HTTPException(
            status_code=503,
            detail="Google sign-in is not configured.",
        )
    try:
        claims = await asyncio.to_thread(
            id_token.verify_oauth2_token,
            credential,
            GoogleRequest(),
            settings.google_client_id,
        )
    except TransportError as exc:
        logger.exception("Could not retrieve Google token verification keys")
        raise HTTPException(
            status_code=503,
            detail="Google sign-in is temporarily unavailable.",
        ) from exc
    except (ValueError, GoogleAuthError) as exc:
        raise HTTPException(status_code=401, detail="Invalid Google credential.") from exc
    if not claims.get("email") or claims.get("email_verified") is not True:
        raise HTTPException(status_code=401, detail="Google account email is not verified.")
    if not claims.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid Google account identity.")
    return claims


@router.post("/google", response_model=AuthSessionResponse)
async def google_sign_in(
    payload: GoogleCredential,
    response: Response,
    redis: Redis = Depends(get_request_redis),
    session: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    claims = await _google_claims(payload.credential)
    google_id = str(claims["sub"])
    email = str(claims["email"]).strip().lower()

    result = await session.execute(
        _user_query().where((User.google_id == google_id) | (User.email == email))
    )
    matching_users = result.scalars().all()
    if len(matching_users) > 1:
        raise HTTPException(
            status_code=409,
            detail="This Google account conflicts with existing account identities.",
        )
    user = matching_users[0] if matching_users else None
    if user is not None:
        if not user.is_active:
            raise HTTPException(status_code=403, detail="This account is disabled.")
        if user.google_id is not None and user.google_id != google_id:
            raise HTTPException(
                status_code=409,
                detail="This email is already linked to another Google account.",
            )
        user.google_id = google_id
        user.email = email
        user.is_email_verified = True
        user.last_login_at = datetime.now(timezone.utc)
    else:
        user = User(
            google_id=google_id,
            email=email,
            is_email_verified=True,
            last_login_at=datetime.now(timezone.utc),
            profile=UserProfile(
                full_name=str(claims.get("name", ""))[:120],
                avatar_url=claims.get("picture"),
            ),
        )
        session.add(user)

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        logger.info("Google sign-in identity conflict for verified email")
        raise HTTPException(
            status_code=409,
            detail="This Google account could not be linked to the existing account.",
        ) from exc
    if user.profile is None:
        result = await session.execute(
            _user_query().where(User.id == user.id)
        )
        user = result.scalar_one()
    return await _login(user, response, redis)


@router.post("/refresh", response_model=AuthSessionResponse)
async def refresh_session(
    request: Request,
    response: Response,
    redis: Redis = Depends(get_request_redis),
    session: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Refresh token is required.")
    try:
        claims = decode_token(token)
        if claims.get("type") != "refresh":
            raise ValueError("Incorrect token type")
        user_id = UUID(claims["sub"])
    except JWTConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured. Set JWT_SECRET_KEY on the server.",
        ) from exc
    except (JWTError, KeyError, ValueError, TypeError) as exc:
        logger.debug("Rejected invalid refresh token", exc_info=exc)
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token.") from exc

    if not await consume_refresh_token(token, claims, redis):
        raise HTTPException(status_code=401, detail="Refresh token has been revoked or used.")
    result = await session.execute(
        _user_query().where(User.id == user_id, User.is_active.is_(True))
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="User is unavailable.")
    return await _login(user, response, redis)


@router.get("/session", response_model=AuthSessionResponse | None)
async def auth_session(
    request: Request,
    response: Response,
    user: User | None = Depends(get_optional_current_user),
    redis: Redis = Depends(get_request_redis),
    session: AsyncSession = Depends(get_db),
) -> AuthSessionResponse | None:
    if user is None:
        if request.cookies.get(REFRESH_COOKIE):
            return await refresh_session(request, response, redis, session)
        return None
    profile_complete = bool(user.profile and user.profile.is_profile_complete)
    return AuthSessionResponse(
        user=UserRead.model_validate(user),
        requires_onboarding=not profile_complete,
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    redis: Redis = Depends(get_request_redis),
) -> MessageResponse:
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        try:
            claims = decode_token(token)
            if claims.get("type") == "refresh":
                await revoke_refresh_token(claims, redis)
        except (JWTError, KeyError, ValueError, TypeError, JWTConfigurationError) as exc:
            logger.debug("Ignoring invalid refresh token during logout", exc_info=exc)
    response.delete_cookie(
        ACCESS_COOKIE,
        path="/",
        secure=not settings.is_development,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        REFRESH_COOKIE,
        path="/",
        secure=not settings.is_development,
        httponly=True,
        samesite="lax",
    )
    return MessageResponse(message="Logged out.")


@router.get("/me", response_model=UserRead)
async def current_user_route(user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(user)
