from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from backend.schemas.profile_schema import UserProfileRead


class EmailOTPRequest(BaseModel):
    email: EmailStr


class PhoneOTPRequest(BaseModel):
    phone_number: str = Field(pattern=r"^\+[1-9]\d{7,14}$")


class EmailOTPVerify(EmailOTPRequest):
    otp: str = Field(pattern=r"^\d{6}$")


class PhoneOTPVerify(PhoneOTPRequest):
    otp: str = Field(pattern=r"^\d{6}$")


class GoogleCredential(BaseModel):
    credential: str = Field(min_length=20, max_length=8192)


class AuthConfig(BaseModel):
    google_client_id: str | None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr | None
    phone_number: str | None
    is_email_verified: bool
    is_phone_verified: bool
    is_active: bool
    profile: UserProfileRead | None = None


class AuthSessionResponse(BaseModel):
    user: UserRead
    requires_onboarding: bool


class MessageResponse(BaseModel):
    message: str
