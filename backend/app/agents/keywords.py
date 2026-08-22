"""Vocabulary that maps a question to a business function.

Used twice, deliberately:

* by the router's deterministic pre-pass, which handles the unambiguous majority
  without paying for a model call;
* by the local development model, so that offline runs route the way the deployed
  system does and the evaluation harness measures something meaningful.

Keeping one table means the two can never quietly disagree.
"""

from __future__ import annotations

AGENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "hr": (
        "leave",
        "annual leave",
        "holiday",
        "sick",
        "absence",
        "carry-over",
        "parental",
        "maternity",
        "onboarding",
        "probation",
        "appraisal",
        "contract",
        "recruitment",
        "salary",
        "payroll",
        "staff",
        "hr",
        "people and culture",
        "timesheet",
    ),
    "finance": (
        "procurement",
        "purchase",
        "quotation",
        "tender",
        "invoice",
        "payment",
        "budget",
        "expense",
        "per diem",
        "travel",
        "flight",
        "booking",
        "threshold",
        "consultant rate",
        "consultant",
        "day rate",
        "consultancy",
        "finance",
        "vat",
        "audit",
        "grant report",
        "expenditure",
        "supplier",
        "vendor",
    ),
    "research": (
        "grant",
        "donor",
        "publication",
        "dataset",
        "protocol",
        "programme",
        "project",
        "reporting calendar",
        "narrative report",
        "research",
        "field",
        "experiment",
        "livestock",
        "genetics",
        "trial",
        "literature",
    ),
    "it": (
        "vpn",
        "password",
        "mfa",
        "multi-factor",
        "laptop",
        "device",
        "access",
        "account",
        "software",
        "install",
        "sharepoint",
        "teams",
        "outlook",
        "network",
        "wifi",
        "printer",
        "ticket",
        "service desk",
        "it support",
        "email not",
    ),
}

WRITE_INTENT_TERMS: tuple[str, ...] = (
    "send",
    "email my",
    "email the",
    "reply to",
    "forward",
    "schedule",
    "book a meeting",
    "set up a meeting",
    "invite",
    "create an event",
    "file",
    "submit",
)


def score_agents(text: str) -> dict[str, float]:
    """Normalised keyword score per agent. No model call, no network."""
    lowered = text.lower()
    raw = {
        agent: float(sum(1 for term in terms if term in lowered))
        for agent, terms in AGENT_KEYWORDS.items()
    }
    total = sum(raw.values())
    if total == 0:
        return dict.fromkeys(AGENT_KEYWORDS, 0.0)
    return {agent: value / total for agent, value in raw.items()}


def has_write_intent(text: str) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in WRITE_INTENT_TERMS)
