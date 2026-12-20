from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.auth.dependencies import (
    REFRESH_COOKIE_NAME,
    get_current_user,
    set_auth_cookies,
    verify_csrf_if_cookie_auth,
)
from app.auth.service import (
    create_access_token,
    list_user_workspaces,
    set_session_active_workspace,
)
from app.workspaces.models import (
    MemberAddRequest,
    MemberRoleUpdate,
    WorkspaceCreate,
    WorkspaceDeleteRequest,
    WorkspaceUpdate,
)
from app.workspaces.service import (
    add_workspace_member,
    create_workspace,
    delete_workspace,
    get_membership_role,
    list_workspace_members,
    remove_workspace_member,
    update_workspace_member_role,
    update_workspace_name,
)

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


@router.get("")
async def get_my_workspaces(user: dict = Depends(get_current_user)):
    workspaces = list_user_workspaces(user["id"])
    return {"count": len(workspaces), "workspaces": workspaces}


@router.post("", status_code=201)
async def create_new_workspace(
    request: Request,
    response: Response,
    payload: WorkspaceCreate,
    user: dict = Depends(get_current_user),
):
    verify_csrf_if_cookie_auth(request)
    try:
        ws = create_workspace(user["id"], payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Automatically switch active session to the newly created workspace
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        set_session_active_workspace(raw_refresh, ws["id"])
        access_token = create_access_token(user["id"], user["email"], ws["id"])
        set_auth_cookies(
            response,
            access_token=access_token,
            refresh_token=raw_refresh,
            csrf_token=request.cookies.get("codedna_csrf"),
        )
    return ws


@router.post("/{workspace_id}/switch")
async def switch_active_workspace(
    workspace_id: str,
    request: Request,
    response: Response,
    user: dict = Depends(get_current_user),
):
    verify_csrf_if_cookie_auth(request)
    role = get_membership_role(user["id"], workspace_id)
    if role is None:
        raise HTTPException(status_code=403, detail="You do not have access to this workspace")

    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        set_session_active_workspace(raw_refresh, workspace_id)
    access_token = create_access_token(user["id"], user["email"], workspace_id)
    if raw_refresh:
        set_auth_cookies(
            response,
            access_token=access_token,
            refresh_token=raw_refresh,
            csrf_token=request.cookies.get("codedna_csrf"),
        )
    return {"active_workspace_id": workspace_id, "role": role}


@router.patch("/{workspace_id}")
async def rename_workspace(
    workspace_id: str,
    request: Request,
    payload: WorkspaceUpdate,
    user: dict = Depends(get_current_user),
):
    verify_csrf_if_cookie_auth(request)
    role = get_membership_role(user["id"], workspace_id)
    if role != "OWNER":
        raise HTTPException(status_code=403, detail="Only workspace OWNER can update workspace settings")
    try:
        updated = update_workspace_name(workspace_id, payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if updated is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return updated


@router.delete("/{workspace_id}")
async def remove_workspace(
    workspace_id: str,
    request: Request,
    payload: WorkspaceDeleteRequest,
    user: dict = Depends(get_current_user),
):
    verify_csrf_if_cookie_auth(request)
    role = get_membership_role(user["id"], workspace_id)
    if role != "OWNER":
        raise HTTPException(status_code=403, detail="Only workspace OWNER can delete a workspace")
    try:
        deleted = delete_workspace(workspace_id, payload.confirm_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return {"deleted": True, "workspace_id": workspace_id}


@router.get("/{workspace_id}/members")
async def get_members(
    workspace_id: str,
    user: dict = Depends(get_current_user),
):
    role = get_membership_role(user["id"], workspace_id)
    if role is None:
        raise HTTPException(status_code=403, detail="You do not have access to this workspace")
    members = list_workspace_members(workspace_id)
    return {"count": len(members), "members": members}


@router.post("/{workspace_id}/members", status_code=201)
async def add_member(
    workspace_id: str,
    request: Request,
    payload: MemberAddRequest,
    user: dict = Depends(get_current_user),
):
    verify_csrf_if_cookie_auth(request)
    role = get_membership_role(user["id"], workspace_id)
    if role != "OWNER":
        raise HTTPException(status_code=403, detail="Only workspace OWNER can manage members")
    try:
        return add_workspace_member(workspace_id, payload.email, payload.role)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/{workspace_id}/members/{target_user_id}")
async def change_member_role(
    workspace_id: str,
    target_user_id: str,
    request: Request,
    payload: MemberRoleUpdate,
    user: dict = Depends(get_current_user),
):
    verify_csrf_if_cookie_auth(request)
    role = get_membership_role(user["id"], workspace_id)
    if role != "OWNER":
        raise HTTPException(status_code=403, detail="Only workspace OWNER can update member roles")
    try:
        return update_workspace_member_role(workspace_id, target_user_id, payload.role)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{workspace_id}/members/{target_user_id}")
async def delete_member(
    workspace_id: str,
    target_user_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
):
    verify_csrf_if_cookie_auth(request)
    role = get_membership_role(user["id"], workspace_id)
    if role != "OWNER":
        raise HTTPException(status_code=403, detail="Only workspace OWNER can remove members")
    try:
        remove_workspace_member(workspace_id, target_user_id)
        return {"removed": True, "user_id": target_user_id}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
