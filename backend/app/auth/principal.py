"""The authenticated caller.

Everything downstream — retrieval filters, audit records, cost attribution, the
approval queue — is keyed off this object rather than off a raw token, so a single
place decides what "who is asking" means.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class CallerPrincipal:
    """A user, resolved from a validated Entra ID access token."""

    oid: str
    """Entra ID object id — stable, and the only user identifier we persist."""

    upn: str
    display_name: str
    tenant_id: str
    scopes: frozenset[str] = frozenset()
    roles: frozenset[str] = frozenset()
    group_ids: frozenset[str] = frozenset()
    """Transitive Entra group membership. Populated lazily; drives retrieval ACLs."""

    raw_token: str = field(default="", repr=False, compare=False)
    """Kept only for the on-behalf-of exchange. Never logged, never persisted."""

    def with_groups(self, group_ids: frozenset[str]) -> CallerPrincipal:
        return CallerPrincipal(
            oid=self.oid,
            upn=self.upn,
            display_name=self.display_name,
            tenant_id=self.tenant_id,
            scopes=self.scopes,
            roles=self.roles,
            group_ids=group_ids,
            raw_token=self.raw_token,
        )

    def has_role(self, role: str) -> bool:
        return role in self.roles

    def audit_identity(self) -> dict[str, str]:
        """The identity fields safe to write to the audit log."""
        return {"oid": self.oid, "upn": self.upn, "tenant_id": self.tenant_id}


class PrincipalError(Exception):
    """Raised when a token is present but cannot be turned into a principal."""
