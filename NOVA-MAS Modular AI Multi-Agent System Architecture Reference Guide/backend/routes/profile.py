from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.user import User, UserProfile
from backend.schemas.profile_schema import UserProfileRead, UserProfileUpdate
from backend.services.jwt_service import get_current_user

router = APIRouter(prefix="/profile", tags=["profile"])


def _profile_complete(profile: UserProfile) -> bool:
    return bool(
        profile.full_name.strip()
        and profile.profession.strip()
        and profile.goal.strip()
    )


@router.get("", response_model=UserProfileRead)
async def get_profile(
    user: User = Depends(get_current_user),
) -> UserProfileRead:
    if user.profile is None:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return UserProfileRead.model_validate(user.profile)


@router.put("", response_model=UserProfileRead)
async def update_profile(
    payload: UserProfileUpdate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> UserProfileRead:
    profile = user.profile
    if profile is None:
        profile = UserProfile(user_id=user.id)
        session.add(profile)

    for field_name, value in payload.model_dump(exclude_unset=True).items():
        if field_name == "avatar_url":
            value = str(value) if value is not None else None
        setattr(profile, field_name, value)

    profile.is_profile_complete = _profile_complete(profile)
    await session.commit()
    await session.refresh(profile)
    return UserProfileRead.model_validate(profile)
