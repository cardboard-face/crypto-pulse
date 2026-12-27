"""Pydantic v2 schemas for user authentication."""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class UserRegisterRequest(BaseModel):
    """User registration payload."""

    username: str = Field(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$")
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    """User login payload (accepts email or username)."""

    identifier: str = Field(..., min_length=3, max_length=100)
    password: str = Field(..., min_length=1, max_length=128)


class UserPublic(BaseModel):
    """Public user representation (never includes hashed_password)."""

    id: str
    username: str
    email: EmailStr
    created_at: datetime


class AuthTokenResponse(BaseModel):
    """JWT token response."""

    access_token: str
    token_type: str = "bearer"
    user: UserPublic
