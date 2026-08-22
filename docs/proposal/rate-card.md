# Rate card

Required by §13: a differentiated team rate card showing senior and junior rates. Work
is billed hourly against it (§6).

**Every figure here is a placeholder.** Set your own. The posted range is USD 60–120
per hour; the bid range on the posting showed a high of $120, an average of $40.60 and
a low of $15.

## Rates

| Role | Who | Rate (USD/hour) | Typical work |
|---|---|---|---|
| Technical lead | [NAME] | [RATE] | Architecture, identity and security, code review, ILRI-facing technical decisions |
| Senior engineer | [NAME] | [RATE] | Feature delivery, retrieval and agent work, deployment |
| Engineer | [NAME] | [RATE] | Implementation against agreed design, tests, documentation, evaluation datasets |
| Capacity development | [as delivered by lead or senior] | [RATE, or note if at no charge] | Pairing, review of ILRI pull requests, walkthroughs |

Notes to keep or cut:

- Capacity development hours are shown separately on every invoice, whether or not they
  are charged, so ILRI can see the ratio of transfer to delivery.
- Travel, licences and third-party costs: none proposed. Every component is either open
  source or already in ILRI's Azure subscription. If that changes it will be identified
  in advance, as §10 requires.

## On pricing this brief

§11.6 says a low rate is not by itself a strong score and an implausibly low bid on
this stack is treated as a delivery risk. Two implications worth respecting:

- Do not bid at the low end to win. On this stack it reads as not understanding the
  work, and it is scored as risk rather than value.
- Do show the arithmetic. A ceiling of USD 50,000 to 31 December 2026 at [RATE] is
  roughly [N] hours, which at [DAYS] per week is [N] weeks of engagement. Doing that
  division for the panel is the point of the [delivery plan](delivery-plan.md).

## Declared dependencies (ToR §10)

| Component | Licence | Cost |
|---|---|---|
| Python, FastAPI, SQLAlchemy, Pydantic, structlog, OpenTelemetry | Open source (MIT/BSD/Apache-2.0) | None |
| Next.js, React, Tailwind CSS, three.js | Open source (MIT) | None |
| MSAL, Azure SDKs | MIT, Microsoft | None |
| Azure OpenAI, AI Search, Container Apps, Key Vault, Monitor, PostgreSQL | Microsoft | ILRI's own subscription; consumption |

No proprietary component of ours, no runtime licence, no platform we control. If ILRI
ends the engagement, everything continues to run.
