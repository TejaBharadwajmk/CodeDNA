from pydantic import BaseModel


class IntegrationPublic(BaseModel):
    """Safe public/admin metadata for a connected workspace integration (no tokens)."""

    id: str
    workspace_id: str
    provider: str
    external_account_email: str
    scopes: list[str]
    token_expires_at: str | None = None
    status: str
    created_by_user_id: str | None = None
    created_at: str
    updated_at: str
