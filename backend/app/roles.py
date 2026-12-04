"""Demo roles (Phase 5). No real logins yet: the page sends who is using it in two headers.

    X-SiteSync-Role   supervisor or planner
    X-SiteSync-User   the demo user's name

Real logins can replace this later without changing the endpoints.
"""

from fastapi import APIRouter, Header, HTTPException

DEMO_USERS = [
    {"role": "supervisor", "name": "Ravi Kumar", "title": "Site supervisor"},
    {"role": "planner", "name": "Anita Sharma", "title": "Planner"},
]

router = APIRouter(prefix="/api", tags=["roles"])


@router.get("/users")
def demo_users() -> list[dict]:
    return DEMO_USERS


def require_planner(
    x_sitesync_role: str = Header(default=""), x_sitesync_user: str = Header(default="")
) -> str:
    """FastAPI dependency: only the planner may decide. Returns the planner's name."""
    if x_sitesync_role != "planner":
        raise HTTPException(403, "Only the planner can approve, reject, send back or apply an update.")
    return x_sitesync_user.strip() or "Planner"
