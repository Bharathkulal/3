"""
app/schemas/auth.py
-------------------
Pydantic request/response models for authentication endpoints.
"""
from pydantic import BaseModel, EmailStr, Field, model_validator
from typing import Optional


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100, examples=["Bharath Kulal"])
    email: EmailStr = Field(..., examples=["bharath@example.com"])
    username: Optional[str] = Field(None, min_length=3, max_length=60, examples=["bca25008"])
    password: str = Field(..., min_length=8, examples=["StrongPass123!"])


class LoginRequest(BaseModel):
    email: Optional[str] = Field(None, examples=["bharath@example.com", "bca25008"])
    username: Optional[str] = Field(None, examples=["bca25008"])
    password: str = Field(..., examples=["StrongPass123!"])

    @model_validator(mode="after")
    def _require_identifier(self):
        ident = (self.username or self.email or "").strip()
        if not ident:
            raise ValueError("Please provide an email address or username.")
        return self


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class UserResponse(BaseModel):
    id: str
    full_name: str
    email: str
    username: Optional[str] = None
    role: str
    is_platform_admin: bool = False
    college_id: Optional[str] = None
    college_name: Optional[str] = None
    is_active: bool
    created_at: str

    model_config = {"from_attributes": True}
