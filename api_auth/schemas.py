from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from .models import LkpUserRole
from datetime import datetime

# OUTPUT/Responses

class LkpUserRoleOut(BaseModel):
    id: int = Field(alias="role_id")
    role: str

    class Config:
        from_attributes = True
        validate_by_name = True


class RegistrationReviewOut(BaseModel):
    id: int = Field(alias="user_id")
    name: str
    email: str
    role: str
    reason_for_registering: Optional[str] = None


class ProfileOut(BaseModel):
    id: int = Field(alias="user_id")
    name: str
    email: str
    role: str
    access_key: str | None
    recent_login: str | None
    previous_login: str | None

    class Config:
        from_attributes = True
        validate_by_name = True


# INPUT/Requests

class RegisterIn(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None
    role_id: Optional[int] = None
    phone: Optional[str] = None
    reason_for_registering: Optional[str] = None


class LoginIn(BaseModel):
    email: Optional[str] = None
    password: Optional[str] = None


class RegistrationReviewIn(BaseModel):
    user_id: Optional[int] = None
    review_remarks: Optional[str] = None
    approve: Optional[bool] = None
