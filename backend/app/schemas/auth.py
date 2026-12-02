import re
import uuid

from pydantic import BaseModel, Field, field_validator

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_REGEX.match(normalized):
            raise ValueError("Correo electrónico inválido.")
        return normalized


class AuthorizedBranchSummary(BaseModel):
    branch_id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    timezone: str
    locale: str
    role: str


class AuthUserResponse(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    csrf_token: str
    session_token: str | None = None
    is_superadmin: bool = False
    organization_id: uuid.UUID | None = None
    organization_name: str | None = None
    organization_subtitle: str | None = None
    organization_brand_color: str = "#4F46E5"
    branches: list[AuthorizedBranchSummary]
