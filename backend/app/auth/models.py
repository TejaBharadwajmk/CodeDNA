from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    workspace_name: str | None = Field(default=None, min_length=1, max_length=120)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class UserProfile(BaseModel):
    id: str
    email: str
    full_name: str
    email_verified: bool
    created_at: str


class WorkspaceSummary(BaseModel):
    id: str
    name: str
    slug: str
    role: str
    owner_user_id: str
    created_at: str


class AuthSessionResponse(BaseModel):
    user: UserProfile
    active_workspace_id: str | None = None
    workspaces: list[WorkspaceSummary]
    csrf_token: str
