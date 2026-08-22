"""Detection and redaction of personal and sensitive identifiers.

Two jobs, and they are different:

* keep identifiers out of logs and traces, where retention and access are wider than
  the record they came from;
* notice when a user pastes something — a national ID, a bank account — that should
  not be sent to a model at all, and say so rather than processing it silently.

The patterns are conservative and regional to where the institute works. This is a
detector, not a classifier: it is meant to catch the obvious and be auditable, and
the operations runbook documents how to extend it. In Azure mode it runs alongside
Azure AI Language PII detection rather than instead of it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.guardrails.protocol import Action, Verdict


@dataclass(frozen=True, slots=True)
class Pattern:
    name: str
    regex: re.Pattern[str]
    placeholder: str


PATTERNS: tuple[Pattern, ...] = (
    Pattern("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    Pattern(
        "phone",
        re.compile(r"(?<!\d)(?:\+\d{1,3}[\s-]?)?(?:\d[\s-]?){9,14}\d(?!\d)"),
        "[phone]",
    ),
    Pattern("credit_card", re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"), "[card]"),
    Pattern("iban", re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"), "[iban]"),
    Pattern(
        "national_id",
        re.compile(r"(?i)\b(?:id|id no\.?|national id)[:\s]*\d{7,9}\b"),
        "[national-id]",
    ),
    Pattern("passport", re.compile(r"\b[A-Z]{1,2}\d{6,9}\b"), "[passport]"),
    Pattern("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[credential]"),
    Pattern("bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{20,}"), "[credential]"),
)

# Patterns that mean "this should never have been typed here", as opposed to
# "this is personal data we should not log".
CREDENTIAL_PATTERNS = {"aws_key", "bearer", "credit_card", "iban"}


def scan(text: str) -> dict[str, int]:
    return {p.name: len(p.regex.findall(text)) for p in PATTERNS if p.regex.search(text)}


def redact(text: str) -> str:
    for pattern in PATTERNS:
        text = pattern.regex.sub(pattern.placeholder, text)
    return text


class PiiGuardrail:
    """Blocks credential-shaped input; redacts personal data before it is logged."""

    name = "pii"

    async def check(self, text: str) -> Verdict:
        found = scan(text)
        if not found:
            return Verdict(action=Action.ALLOW, guardrail=self.name)
        credentials = sorted(set(found) & CREDENTIAL_PATTERNS)
        if credentials:
            return Verdict(
                action=Action.BLOCK,
                guardrail=self.name,
                reason=(
                    "That message looks like it contains a credential or payment detail. "
                    "I have not processed it. Please remove it and ask again — and if it "
                    "is a live credential, rotate it."
                ),
                detail={"categories": credentials},
            )
        return Verdict(
            action=Action.REDACT,
            guardrail=self.name,
            reason="personal identifiers redacted before logging",
            text=redact(text),
            detail={"categories": sorted(found)},
        )
