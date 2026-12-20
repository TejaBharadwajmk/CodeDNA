from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.auth.dependencies import (
    REFRESH_COOKIE_NAME,
    clear_auth_cookies,
    get_current_user,
    set_auth_cookies,
    verify_csrf_if_cookie_auth,
)
from app.auth.models import (
    AuthSessionResponse,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserProfile,
    WorkspaceSummary,
)
from app.auth.service import (
    authenticate_user,
    create_access_token,
    create_password_reset_token,
    create_refresh_session,
    list_user_workspaces,
    register_user,
    reset_password_with_token,
    revoke_refresh_session,
    rotate_refresh_session,
)
from app.security.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthSessionResponse, status_code=201)
async def register(request: Request, response: Response, payload: RegisterRequest):
    enforce_rate_limit(request, bucket="auth_register", default_limit=20)
    try:
        user = register_user(
            email=payload.email,
            full_name=payload.full_name,
            password=payload.password,
            workspace_name=payload.workspace_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    workspaces = list_user_workspaces(user["id"])
    active_ws = user["default_workspace_id"]
    access_token = create_access_token(user["id"], user["email"], active_ws)
    refresh_token, _ = create_refresh_session(user_id=user["id"], active_workspace_id=active_ws)
    csrf_token = set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token,
    )

    return AuthSessionResponse(
        user=UserProfile(
            id=user["id"],
            email=user["email"],
            full_name=user["full_name"],
            email_verified=user["email_verified"],
            created_at=user["created_at"],
        ),
        active_workspace_id=active_ws,
        workspaces=[WorkspaceSummary(**w) for w in workspaces],
        csrf_token=csrf_token,
    )


@router.post("/login", response_model=AuthSessionResponse)
async def login(request: Request, response: Response, payload: LoginRequest):
    enforce_rate_limit(request, bucket="auth_login", default_limit=30)
    user = authenticate_user(payload.email, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    workspaces = list_user_workspaces(user["id"])
    active_ws = workspaces[0]["id"] if workspaces else None
    access_token = create_access_token(user["id"], user["email"], active_ws)
    refresh_token, _ = create_refresh_session(user_id=user["id"], active_workspace_id=active_ws)
    csrf_token = set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token,
    )

    return AuthSessionResponse(
        user=UserProfile(**user),
        active_workspace_id=active_ws,
        workspaces=[WorkspaceSummary(**w) for w in workspaces],
        csrf_token=csrf_token,
    )


@router.post("/refresh", response_model=AuthSessionResponse)
async def refresh_session(request: Request, response: Response):
    enforce_rate_limit(request, bucket="auth_refresh", default_limit=60)
    verify_csrf_if_cookie_auth(request)
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(status_code=401, detail="Missing refresh session")

    try:
        user, new_refresh, active_ws = rotate_refresh_session(raw_refresh)
    except PermissionError as exc:
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail=str(exc))

    workspaces = list_user_workspaces(user["id"])
    if active_ws and not any(w["id"] == active_ws for w in workspaces):
        active_ws = workspaces[0]["id"] if workspaces else None

    access_token = create_access_token(user["id"], user["email"], active_ws)
    csrf_token = set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=new_refresh,
    )

    return AuthSessionResponse(
        user=UserProfile(**user),
        active_workspace_id=active_ws,
        workspaces=[WorkspaceSummary(**w) for w in workspaces],
        csrf_token=csrf_token,
    )


@router.post("/logout")
async def logout(request: Request, response: Response):
    verify_csrf_if_cookie_auth(request)
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    revoke_refresh_session(raw_refresh)
    clear_auth_cookies(response)
    return {"status": "logged_out"}


@router.get("/me", response_model=AuthSessionResponse)
async def me(request: Request, user: dict = Depends(get_current_user)):
    workspaces = list_user_workspaces(user["id"])
    active_ws = user.get("token_workspace_id")
    if active_ws and not any(w["id"] == active_ws for w in workspaces):
        active_ws = workspaces[0]["id"] if workspaces else None
    elif not active_ws and workspaces:
        active_ws = workspaces[0]["id"]

    csrf_token = request.cookies.get("codedna_csrf", "")
    return AuthSessionResponse(
        user=UserProfile(
            id=user["id"],
            email=user["email"],
            full_name=user["full_name"],
            email_verified=user["email_verified"],
            created_at=user["created_at"],
        ),
        active_workspace_id=active_ws,
        workspaces=[WorkspaceSummary(**w) for w in workspaces],
        csrf_token=csrf_token,
    )


@router.post("/forgot-password")
async def forgot_password(request: Request, payload: ForgotPasswordRequest):
    enforce_rate_limit(request, bucket="auth_forgot", default_limit=15)
    # Token is generated internally for email delivery; never returned in API response
    create_password_reset_token(payload.email)
    return {
        "message": "If an account with that email exists, a password reset link has been sent."
    }


@router.post("/reset-password")
async def reset_password(request: Request, payload: ResetPasswordRequest):
    enforce_rate_limit(request, bucket="auth_reset", default_limit=15)
    ok = reset_password_with_token(payload.token, payload.new_password)
    if not ok:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token")
    return {"message": "Password has been reset successfully"}
