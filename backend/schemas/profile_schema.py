from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from backend.models.user import ResponseMode, UserBackground


class UserProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    avatar_url: HttpUrl | None = None
    profession: str | None = Field(default=None, min_length=1, max_length=80)
    goal: str | None = Field(default=None, max_length=4000)
    background_type: UserBackground | None = None
    preferred_response_mode: ResponseMode | None = None

    @model_validator(mode="after")
    def reject_blank_values(self) -> "UserProfileUpdate":
        for field_name in ("full_name", "profession"):
            value = getattr(self, field_name)
            if field_name in self.model_fields_set and value is None:
                raise ValueError(f"{field_name} cannot be null")
            if value is not None and not value.strip():
                raise ValueError(f"{field_name} cannot be blank")
        for field_name in ("goal", "background_type", "preferred_response_mode"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class UserProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    full_name: str
    avatar_url: str | None
    profession: str
    goal: str
    background_type: UserBackground
    preferred_response_mode: ResponseMode
    is_profile_complete: bool
    created_at: datetime
    updated_at: datetime
