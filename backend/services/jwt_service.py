import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Request, Response, status
from jose import JWTError, jwt
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.config import Settings, settings
from backend.database import get_db
from backend.models.user import User

ACCESS_COOKIE = "nova_access"
REFRESH_COOKIE = "nova_refresh"
REFRESH_REDIS_PREFIX = "auth:refresh:"
TokenType = Literal["access", "refresh"]


class JWTConfigurationError(RuntimeError):
    pass


def _secret(config: Settings) -> str:
    if config.jwt_secret_key is None:
        raise JWTConfigurationError("JWT_SECRET_KEY must be configured.")
    value = config.jwt_secret_key.get_secret_value()
    if len(value) < 32:
        raise JWTConfigurationError(
            "JWT_SECRET_KEY must contain at least 32 characters."
        )
    return value


def create_token(
    subject: UUID,
    token_type: TokenType,
    token_id: str,
    lifetime: timedelta,
    config: Settings = settings,
) -> str:
    now = datetime.now(timezone.utc)
    claims: dict[str, Any] = {
        "sub": str(subject),
        "type": token_type,
        "jti": token_id,
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
    }
    return jwt.encode(claims, _secret(config), algorithm=config.jwt_algorithm)


def decode_token(token: str, config: Settings = settings) -> dict[str, Any]:
    return jwt.decode(token, _secret(config), algorithms=[config.jwt_algorithm])


async def issue_token_pair(
    user_id: UUID,
    redis: Redis,
    config: Settings = settings,
) -> tuple[str, str]:
    access_token = create_token(
        user_id,
        "access",
        str(uuid4()),
        timedelta(minutes=config.access_token_minutes),
        config,
    )
    refresh_id = str(uuid4())
    refresh_token = create_token(
        user_id,
        "refresh",
        refresh_id,
        timedelta(days=config.refresh_token_days),
        config,
    )
    await redis.set(
        f"{REFRESH_REDIS_PREFIX}{refresh_id}",
        hashlib.sha256(refresh_token.encode("utf-8")).hexdigest(),
        ex=config.refresh_token_days * 24 * 60 * 60,
    )
    return access_token, refresh_token


async def consume_refresh_token(token: str, claims: dict[str, Any], redis: Redis) -> bool:
    token_id = claims.get("jti")
    if not isinstance(token_id, str):
        return False
    stored_hash = await redis.getdel(f"{REFRESH_REDIS_PREFIX}{token_id}")
    if not isinstance(stored_hash, str):
        return False
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return hmac.compare_digest(stored_hash, token_hash)


async def revoke_refresh_token(claims: dict[str, Any], redis: Redis) -> None:
    token_id = claims.get("jti")
    if isinstance(token_id, str):
        await redis.delete(f"{REFRESH_REDIS_PREFIX}{token_id}")


def set_auth_cookies(
    response: Response,
    access_token: str,
    refresh_token: str,
    config: Settings = settings,
) -> None:
    secure = not config.is_development
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=config.access_token_minutes * 60,
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=config.refresh_token_days * 24 * 60 * 60,
        path="/",
    )


async def _authenticate_request(
    request: Request,
    session: AsyncSession,
    *,
    allow_missing: bool,
) -> User | None:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        if allow_missing:
            return None
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        claims = decode_token(token)
        if claims.get("type") != "access":
            raise JWTError("Incorrect token type")
        user_id = UUID(claims["sub"])
    except JWTConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured. Set JWT_SECRET_KEY on the server.",
        ) from exc
    except (JWTError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    result = await session.execute(
        select(User)
        .options(selectinload(User.profile))
        .where(User.id == user_id, User.is_active.is_(True))
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User is unavailable.",
        )
    return user


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> User:
    user = await _authenticate_request(request, session, allow_missing=False)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user


async def get_optional_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> User | None:
    return await _authenticate_request(request, session, allow_missing=True)


def get_request_redis(request: Request) -> Redis:
    redis: Redis | None = getattr(request.app.state, "redis", None)
    if redis is None:
        raise HTTPException(status_code=503, detail="Authentication storage is unavailable.")
    return redis
