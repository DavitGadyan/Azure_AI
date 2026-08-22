"""A small fictional tenant, used by local mode, the tests and the evaluation harness.

Modelled on the shape of a research institute's Microsoft 365 estate — a handful of
staff in different functions, Entra groups that mirror those functions, and documents
whose access differs by group. The differences are the point: they are what the
permission-isolation tests assert against.

Nothing here is real ILRI content. Names, figures and policies are invented.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.integrations.graph.protocol import (
    CalendarEvent,
    DriveItem,
    GraphUser,
    MailMessage,
)

NOW = datetime(2026, 8, 19, 9, 0, tzinfo=UTC)

GROUP_ALL = "grp-all-staff"
GROUP_HR = "grp-hr"
GROUP_FINANCE = "grp-finance"
GROUP_RESEARCH = "grp-research"
GROUP_IDDT = "grp-iddt"

GROUP_NAMES: dict[str, str] = {
    GROUP_ALL: "All Staff",
    GROUP_HR: "People & Culture",
    GROUP_FINANCE: "Finance & Procurement",
    GROUP_RESEARCH: "Research Programmes",
    GROUP_IDDT: "IDDT (IT)",
}


@dataclass(frozen=True, slots=True)
class FixtureUser:
    user: GraphUser
    group_ids: frozenset[str]
    manager_id: str | None = None


USERS: dict[str, FixtureUser] = {
    "u-amina": FixtureUser(
        user=GraphUser(
            id="u-amina",
            display_name="Amina Wanjiru",
            mail="a.wanjiru@example-institute.org",
            job_title="Senior Research Scientist",
            department="Research Programmes",
            office_location="Nairobi",
        ),
        group_ids=frozenset({GROUP_ALL, GROUP_RESEARCH}),
        manager_id="u-peter",
    ),
    "u-daniel": FixtureUser(
        user=GraphUser(
            id="u-daniel",
            display_name="Daniel Otieno",
            mail="d.otieno@example-institute.org",
            job_title="HR Business Partner",
            department="People & Culture",
            office_location="Nairobi",
        ),
        group_ids=frozenset({GROUP_ALL, GROUP_HR}),
        manager_id="u-peter",
    ),
    "u-grace": FixtureUser(
        user=GraphUser(
            id="u-grace",
            display_name="Grace Mwangi",
            mail="g.mwangi@example-institute.org",
            job_title="Finance Manager",
            department="Finance & Procurement",
            office_location="Addis Ababa",
        ),
        group_ids=frozenset({GROUP_ALL, GROUP_FINANCE}),
        manager_id="u-peter",
    ),
    "u-peter": FixtureUser(
        user=GraphUser(
            id="u-peter",
            display_name="Peter Kamau",
            mail="p.kamau@example-institute.org",
            job_title="Head of IDDT",
            department="IDDT",
            office_location="Nairobi",
        ),
        group_ids=frozenset({GROUP_ALL, GROUP_IDDT, GROUP_FINANCE}),
        manager_id=None,
    ),
}


@dataclass(frozen=True, slots=True)
class FixtureDocument:
    item: DriveItem
    body: str


def _doc(
    doc_id: str,
    name: str,
    groups: tuple[str, ...],
    body: str,
    *,
    days_old: int = 30,
    site: str = "site-corporate",
) -> FixtureDocument:
    return FixtureDocument(
        item=DriveItem(
            id=doc_id,
            name=name,
            web_url=f"https://example-institute.sharepoint.com/{site}/{doc_id}",
            site_id=site,
            last_modified=NOW - timedelta(days=days_old),
            size=len(body),
            content_type="text/markdown",
            acl_group_ids=groups,
        ),
        body=body,
    )


DOCUMENTS: list[FixtureDocument] = [
    _doc(
        "doc-travel-policy",
        "Travel and Per Diem Policy.md",
        (GROUP_ALL,),
        """# Travel and Per Diem Policy

All international travel must be approved by the budget holder before tickets are
booked. Requests are submitted through the travel portal at least fourteen calendar
days before departure; requests inside fourteen days need written justification from
the programme leader.

Per diem rates follow the UN DSA schedule for the destination city. Where meals are
provided by a host or a conference, staff claim 50 percent of the meals component.

Economy class is the standard for all flights under nine hours. Flights of nine hours
or more may be booked in premium economy with prior written approval.

Travel insurance is arranged centrally and covers all staff on institute business.
Staff must register the trip in the travel tracker before departure so the duty of
care team can locate them in an emergency.
""",
    ),
    _doc(
        "doc-leave-policy",
        "Annual Leave and Absence Policy.md",
        (GROUP_ALL,),
        """# Annual Leave and Absence Policy

Full-time staff accrue 30 working days of annual leave per calendar year, accruing at
2.5 days per completed month of service.

A maximum of 10 days may be carried into the following year and must be taken by
31 March, after which untaken carry-over lapses.

Leave requests are submitted in the HR system and require line-manager approval.
Requests of 10 consecutive working days or more should be submitted at least one month
in advance.

Sick leave of more than three consecutive working days requires a medical certificate.
Parental leave is granted in line with the host-country statutory minimum or the
institute policy, whichever is more generous.
""",
    ),
    _doc(
        "doc-salary-bands",
        "Salary Bands 2026 (Confidential).md",
        (GROUP_HR,),
        """# Salary Bands 2026 — Confidential

This document is restricted to People & Culture. It must not be shared with staff
outside the function, including line managers, without the Director of People & Culture's
written approval.

Band 4 (Research Scientist): USD 62,000 - 78,000 per annum.
Band 5 (Senior Research Scientist): USD 78,000 - 96,000 per annum.
Band 6 (Principal Scientist): USD 96,000 - 124,000 per annum.

Placement within a band is determined by the recruitment panel and reviewed annually
against the market benchmark supplied by the remuneration consultant.
""",
    ),
    _doc(
        "doc-procurement-thresholds",
        "Procurement Thresholds and Approvals.md",
        (GROUP_FINANCE,),
        """# Procurement Thresholds and Approvals

Purchases up to USD 5,000 require a single written quotation and the budget holder's
approval.

Purchases from USD 5,001 to USD 50,000 require three written quotations, a comparison
sheet, and approval by the Head of Finance.

Purchases above USD 50,000 require a competitive tender published for a minimum of
21 days and approval by the Procurement Committee.

Consultancy engagements are treated as services and follow the same thresholds. A
consultancy above USD 50,000 additionally requires a Terms of Reference approved by the
commissioning director before the call is published.
""",
    ),
    _doc(
        "doc-consultancy-rates",
        "Consultancy Rate Guidance.md",
        (GROUP_FINANCE, GROUP_HR),
        """# Consultancy Rate Guidance

Daily rates for individual consultants are benchmarked annually. Indicative ceilings:

Junior consultant (0-5 years): USD 250 - 400 per day.
Mid-level consultant (5-10 years): USD 400 - 650 per day.
Senior consultant (10+ years): USD 650 - 950 per day.

Rates above the ceiling require written justification and approval from the Head of
Finance. Rates are inclusive of the consultant's own taxes and social contributions.
""",
    ),
    _doc(
        "doc-grant-reporting",
        "Donor Grant Reporting Calendar.md",
        (GROUP_RESEARCH, GROUP_FINANCE),
        """# Donor Grant Reporting Calendar

Narrative and financial reports are due 30 days after the end of each reporting period
unless the grant agreement states otherwise.

Programme leads draft the narrative section; Finance prepares the expenditure statement
from the general ledger. Both are consolidated by the grants office and signed by the
Director of Research before submission.

Late submission is the single most common cause of a donor withholding a tranche, so
the grants office issues reminders at 60, 30 and 7 days before the deadline.
""",
    ),
    _doc(
        "doc-ai-governance",
        "AI Governance and Acceptable Use.md",
        (GROUP_ALL,),
        """# AI Governance and Acceptable Use

Every AI system that processes institute information must be entered in the AI Register
before it is used with real data, and must name an accountable owner.

AI systems must not write to a system of record without human review and approval of the
specific action. Drafting is permitted; sending, filing, posting or paying is not.

AI systems accessing corporate information must respect the requesting user's existing
permissions. A system must never surface information that the user could not open
themselves through the underlying application.

Prompts, retrieved passages and generated outputs are institute records. They are logged
for audit and retained under the standard records schedule.

Personal data must not be sent to a service outside the approved environment list. A data
protection impact review is required where the processing is likely to be high risk.
""",
    ),
    _doc(
        "doc-data-protection",
        "Data Protection Standard.md",
        (GROUP_ALL,),
        """# Data Protection Standard

Personal data is collected only for a specified purpose and kept only as long as that
purpose requires.

Access follows least privilege. Access to a dataset containing personal data is granted
by the data owner and reviewed at least annually.

Any suspected personal data breach is reported to the Data Protection Officer within 24
hours of discovery, whether or not it has been confirmed.

Transfers of personal data out of the country of collection require a documented lawful
basis and, where required, an assessment of the destination's protections.
""",
    ),
    _doc(
        "doc-vpn-setup",
        "Remote Access and VPN Setup.md",
        (GROUP_ALL,),
        """# Remote Access and VPN Setup

Remote access uses the institute VPN with multi-factor authentication. Install the client
from the software portal; personal downloads from the vendor site are not supported.

If MFA prompts loop, remove the account from the authenticator app and re-enrol through
the self-service portal rather than raising a ticket — this resolves the majority of cases.

Field sites with intermittent connectivity should use the offline profile, which caches
credentials for seven days.

Report a lost or stolen device to the IT service desk immediately so the device can be
wiped and its tokens revoked.
""",
    ),
    _doc(
        "doc-datacentre-runbook",
        "Nairobi Data Centre Runbook (IDDT only).md",
        (GROUP_IDDT,),
        """# Nairobi Data Centre Runbook — IDDT only

Restricted to IDDT staff. Contains privileged operational detail.

Generator changeover is tested on the first Tuesday of each month at 06:00 EAT. The
changeover window is 15 minutes and is announced 48 hours in advance.

Core switch firmware is upgraded in the March and September maintenance windows only.

Break-glass administrative credentials are held in the sealed envelope procedure
documented separately; use is logged and reviewed by the Head of IDDT within one working
day.
""",
    ),
]

DOCUMENTS_BY_ID: dict[str, FixtureDocument] = {d.item.id: d for d in DOCUMENTS}


def documents_visible_to(group_ids: frozenset[str]) -> list[FixtureDocument]:
    """The subset of the corpus a caller in these groups may read."""
    return [d for d in DOCUMENTS if group_ids & set(d.item.acl_group_ids)]


MESSAGES: dict[str, list[MailMessage]] = {
    "u-amina": [
        MailMessage(
            id="m-1",
            subject="Grant report deadline moved to 15 September",
            from_address="grants.office@example-institute.org",
            received_at=NOW - timedelta(hours=3),
            body_preview=(
                "The donor has confirmed the narrative and financial report are now due on "
                "15 September rather than 31 August."
            ),
            web_link="https://outlook.office.com/mail/m-1",
        ),
        MailMessage(
            id="m-2",
            subject="Field trip to Kapiti — travel approval",
            from_address="p.kamau@example-institute.org",
            received_at=NOW - timedelta(days=1),
            body_preview="Approved. Please register the trip in the travel tracker.",
            web_link="https://outlook.office.com/mail/m-2",
        ),
    ],
    "u-daniel": [
        MailMessage(
            id="m-3",
            subject="Carry-over leave balances for Q3",
            from_address="hr.systems@example-institute.org",
            received_at=NOW - timedelta(hours=8),
            body_preview="Attached are the carry-over balances requiring line-manager sign-off.",
            web_link="https://outlook.office.com/mail/m-3",
        )
    ],
    "u-grace": [
        MailMessage(
            id="m-4",
            subject="Tender for laboratory consumables — committee date",
            from_address="procurement@example-institute.org",
            received_at=NOW - timedelta(hours=5),
            body_preview="The Procurement Committee will consider the tender on 2 September.",
            web_link="https://outlook.office.com/mail/m-4",
        )
    ],
    "u-peter": [],
}

EVENTS: dict[str, list[CalendarEvent]] = {
    "u-amina": [
        CalendarEvent(
            id="e-1",
            subject="Programme review — livestock genetics",
            start=NOW + timedelta(days=1, hours=1),
            end=NOW + timedelta(days=1, hours=2),
            organizer="p.kamau@example-institute.org",
            attendees=["a.wanjiru@example-institute.org", "p.kamau@example-institute.org"],
            location="Nairobi, Room 2.1",
        )
    ],
    "u-daniel": [],
    "u-grace": [
        CalendarEvent(
            id="e-2",
            subject="Procurement Committee",
            start=NOW + timedelta(days=14),
            end=NOW + timedelta(days=14, hours=2),
            organizer="procurement@example-institute.org",
            attendees=["g.mwangi@example-institute.org"],
            location="Teams",
        )
    ],
    "u-peter": [],
}
