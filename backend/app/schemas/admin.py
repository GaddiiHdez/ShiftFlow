import re
import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.auth import EMAIL_REGEX

HEX_COLOR_REGEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class OrganizationResponse(BaseModel):
    id: uuid.UUID
    name: str
    subtitle: str | None = None
    brand_color: str = "#4F46E5"


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    subtitle: str | None = Field(default=None, max_length=160)
    brand_color: str | None = Field(default=None, max_length=16)

    @field_validator("brand_color")
    @classmethod
    def validate_brand_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not HEX_COLOR_REGEX.match(cleaned):
            raise ValueError("El color debe tener formato hexadecimal #RRGGBB.")
        return cleaned.upper()


class BranchRoleAssignment(BaseModel):
    branch_id: uuid.UUID
    role: Literal["admin", "manager", "reader"]


class AdminUserMembershipResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID | None
    branch_name: str | None
    role: str


class AdminUserResponse(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    active: bool
    is_superadmin: bool
    memberships: list[AdminUserMembershipResponse]


class AdminUserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    display_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=256)
    is_superadmin: bool = False
    branch_roles: list[BranchRoleAssignment] = Field(default_factory=list)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_REGEX.match(normalized):
            raise ValueError("Correo electrónico inválido.")
        return normalized


class AdminUserUpdate(BaseModel):
    email: str | None = Field(default=None, min_length=3, max_length=255)
    display_name: str | None = Field(default=None, min_length=2, max_length=160)
    password: str | None = Field(default=None, min_length=8, max_length=256)
    active: bool | None = None
    is_superadmin: bool | None = None
    branch_roles: list[BranchRoleAssignment] | None = None

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if not EMAIL_REGEX.match(normalized):
            raise ValueError("Correo electrónico inválido.")
        return normalized
