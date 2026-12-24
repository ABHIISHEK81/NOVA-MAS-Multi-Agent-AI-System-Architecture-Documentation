from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import async_session_maker
from backend.models.user import UserProfile


async def get_user_profile(
    user_id: UUID,
    session: AsyncSession | None = None,
) -> dict[str, str | bool] | None:
    async def fetch(db: AsyncSession) -> dict[str, str | bool] | None:
        result = await db.execute(
            select(UserProfile).where(UserProfile.user_id == user_id)
        )
        profile = result.scalar_one_or_none()
        if profile is None:
            return None
        return {
            "full_name": profile.full_name,
            "profession": profile.profession,
            "goal": profile.goal,
            "background_type": profile.background_type.value,
            "preferred_response_mode": profile.preferred_response_mode.value,
            "is_profile_complete": profile.is_profile_complete,
        }

    if session is not None:
        return await fetch(session)
    async with async_session_maker() as db:
        return await fetch(db)
