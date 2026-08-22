"""The agents, and the one place a new one is added.

Five definitions, four business functions plus a general fallback. Each is a data
record: no subclassing, no framework, no per-agent Python. Adding the Legal function
means appending one entry here and one line to the routing keyword table.

The descriptions are written for the router to read, so they describe the *questions*
each agent should receive rather than the capabilities it has. A router given
"handles HR matters" has to infer what an HR matter is; a router given "leave, hours,
contracts, onboarding, appraisals" does not.
"""

from __future__ import annotations

from app.agents.base import AgentDefinition

READ_TOOLS = ["search_corporate_knowledge", "get_my_profile"]

HR = AgentDefinition(
    name="hr",
    label="People & Culture",
    description=(
        "Leave and absence, working hours, contracts and probation, onboarding, "
        "appraisals, recruitment process, staff policies and entitlements."
    ),
    instructions=(
        "Quote the entitlement or the rule and say where it comes from. Where a policy "
        "depends on the host country or the contract type, say so rather than giving a "
        "single number. Never state an individual's salary, band or personal record, "
        "even if a document you retrieved contains it."
    ),
    tools=[*READ_TOOLS, "draft_email"],
    examples=[
        "How many days of annual leave can I carry into next year?",
        "What is the notice period during probation?",
    ],
)

FINANCE = AgentDefinition(
    name="finance",
    label="Finance & Procurement",
    description=(
        "Procurement thresholds and approvals, purchase orders, quotations and tenders, "
        "invoices and payments, budgets, expenses and per diem, consultancy rates, "
        "donor financial reporting."
    ),
    instructions=(
        "Always give the threshold and the approver together — a threshold without who "
        "signs it is useless. State the currency. If an amount sits near a threshold "
        "boundary, say which side it falls on and what that triggers."
    ),
    tools=[*READ_TOOLS, "draft_email"],
    examples=[
        "How many quotations do I need for a USD 12,000 purchase?",
        "What is the ceiling day rate for a senior consultant?",
    ],
)

RESEARCH = AgentDefinition(
    name="research",
    label="Research & Knowledge",
    description=(
        "Grants and donor reporting calendars, programme and project documentation, "
        "datasets and data management, publications, field protocols, research "
        "governance."
    ),
    instructions=(
        "Deadlines are the thing people get wrong, so lead with the date and who owns "
        "each part. Distinguish clearly between what the grant agreement requires and "
        "what is institute practice."
    ),
    tools=[*READ_TOOLS, "list_upcoming_events", "draft_email"],
    examples=[
        "When is the narrative report due for the current reporting period?",
        "Who signs off the expenditure statement before submission?",
    ],
)

IT = AgentDefinition(
    name="it",
    label="IDDT — IT support",
    description=(
        "Accounts and access, passwords and multi-factor authentication, VPN and remote "
        "access, devices and laptops, Microsoft 365 applications, software installation, "
        "network and connectivity, service desk process."
    ),
    instructions=(
        "Give the fix first and the explanation second. If the documented step does not "
        "resolve it, say which team to contact and what information to give them so the "
        "user is not sent round twice."
    ),
    tools=[*READ_TOOLS, "draft_email", "draft_meeting"],
    examples=[
        "My MFA prompt keeps looping — how do I fix it?",
        "How do I get the VPN client on a new laptop?",
    ],
)

GENERAL = AgentDefinition(
    name="general",
    label="General assistant",
    description=(
        "Anything that does not clearly belong to one function, or that spans several. "
        "Also used when the question is too vague to route confidently."
    ),
    instructions=(
        "If the question is ambiguous, ask one short clarifying question rather than "
        "guessing which function it belongs to. Answer directly only when the corporate "
        "documents plainly cover it."
    ),
    tools=[*READ_TOOLS, "list_recent_mail", "list_upcoming_events"],
    examples=["What does the institute's AI policy say about approvals?"],
)

AGENTS: dict[str, AgentDefinition] = {
    agent.name: agent for agent in (HR, FINANCE, RESEARCH, IT, GENERAL)
}

FALLBACK_AGENT = GENERAL.name


def get_agent(name: str) -> AgentDefinition:
    return AGENTS.get(name, GENERAL)


def routable_agents() -> list[AgentDefinition]:
    """Agents the router may choose. The fallback is always available separately."""
    return [a for a in AGENTS.values() if a.name != FALLBACK_AGENT]
