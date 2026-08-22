"""Local-only helpers.

Mints a development token for a fixture user so the frontend and curl can exercise
the authenticated path without a tenant. The router is only mounted when
``APP_ENV=local``; in Azure these paths do not exist at all, rather than existing and
refusing — an endpoint that is absent cannot be misconfigured into being present.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import ServicesDep
from app.api.schemas import DevTokenRequest
from app.auth.devtokens import mint_dev_token
from app.integrations.graph.fixtures import GROUP_NAMES, USERS

router = APIRouter(prefix="/dev", tags=["local development"])


@router.get("/users")
async def fixture_users() -> list[dict[str, object]]:
    return [
        {
            "id": fixture.user.id,
            "display_name": fixture.user.display_name,
            "mail": fixture.user.mail,
            "job_title": fixture.user.job_title,
            "department": fixture.user.department,
            "groups": [GROUP_NAMES.get(g, g) for g in sorted(fixture.group_ids)],
        }
        for fixture in USERS.values()
    ]


@router.post("/token")
async def dev_token(payload: DevTokenRequest, services: ServicesDep) -> dict[str, str]:
    fixture = USERS.get(payload.user_id)
    if fixture is None:
        return {"error": f"unknown fixture user {payload.user_id}"}
    token = mint_dev_token(
        services.settings,
        oid=fixture.user.id,
        upn=fixture.user.mail,
        name=fixture.user.display_name,
    )
    return {"access_token": token, "token_type": "Bearer", "user": fixture.user.display_name}
