# Screening questions (ToR §12)

Draft answers. **Square brackets are facts only you can supply.** Do not fill any of
them with something plausible — ILRI states that verified delivery decides, and
finalists face a live technical interview with the IT team.

---

## 1. Describe one production system you have built that connects an enterprise API (Microsoft Graph or comparable) to an LLM: what it did, what was specifically your work, and a reference that can verify it — repository, live system, or client.

> **This answer must be yours.** The structure below is what ILRI is checking for.
> If you do not have a production system that connects an enterprise API to an LLM, say
> so plainly here and use question 3 properly — that is a far better outcome than an
> answer the interview unpicks.

**The system.** [What it was, who used it, for how long, and at what volume. Name the
enterprise API — Microsoft Graph, Salesforce, SAP, ServiceNow, a core banking API — and
say what the LLM actually did in it.]

**The authorisation model.** [How identity flowed. If it was OAuth2 with delegated
access, say so and say why. If it was a service account with broad scope, say that too
and say what compensating controls you built — an honest description of a
less-than-ideal model reads far better than a vague one.]

**Specifically my work.** [What you designed and wrote, distinguished from what the
team did. Name the components. If you led rather than wrote, say that.]

**Scale and outcome.** [Users, requests, latency, cost, whatever you actually measured.
If you did not measure it, say what you observed instead — never invent a number.]

**Reference.** [Choose the strongest available: a client contact who has agreed to be
approached; a live system with access arranged; a repository. Confirm the contact
first.]

**Alongside it, for this brief specifically.** I built a reference implementation of the
architecture ILRI describes, which you can run in one command with no Azure
subscription and read end to end: [REPOSITORY URL]. It implements Entra ID token
validation and the Microsoft Graph on-behalf-of flow, permission-aware retrieval with
three independent enforcement layers, multi-agent routing, guardrails, a human approval
gate on every write, an evaluation harness wired into CI, and Bicep infrastructure. It
is a reference implementation, not a system serving real users — I would rather label
it accurately than have it mistaken for the answer to this question.

---

## 2. Name the technical lead and backup who would do this work, give their current weekly availability, and tell us whether you have delivered together before.

> Required by §4: a proposal that names no backup does not proceed. What ILRI is
> protecting against is a single point of failure, not a particular corporate form.

**Technical lead — [FULL NAME].** [One line on the specific relevant depth: production
Python, Azure, enterprise identity.] Available [N] hours per week, [days], from
[EARLIEST START DATE]. [Time zone.]

**Backup lead — [FULL NAME].** [Same.] Available [N] hours per week from [DATE].

**Have we delivered together before?** [Yes — name the engagement, the duration, and
what each of you did. Or no — say so, and say what you have put in place instead:
shared standards, a joint review practice, an overlap arrangement. A candid "no, and
here is how we mitigate it" is answerable; a vague yes is not.]

**Continuity in practice.** [How is the bus factor actually managed? Concretely: both
leads have access to every environment; every change goes through review by the other;
no undocumented step exists between commit and production; the handover pack is
maintained as work proceeds rather than at the end. If any of these is not true today,
say which.]

**Bench.** [Anyone else you would call on, for what, and on what notice. If there is no
bench, say so — "an individual engineer with a named, credible colleague" explicitly
meets the requirement.]

---

## 3. What is the weakest part of your fit for this brief? We would rather discuss a real gap than discover it later.

> The question that most applicants waste. A disguised strength ("I care too much about
> quality") reads as evasion. Name one real gap, show you understand its consequence,
> and say what you would do about it.

Pick the one that is actually true for you. Candidates, with the honest framing already
written:

**If your Microsoft Graph and Entra ID experience is comparable rather than direct.**
"My enterprise identity work has been [OAuth2/OIDC with X], not Microsoft Graph and
Entra ID specifically. The concepts transfer — delegated versus application
permissions, token exchange, directory-based group resolution — and I have implemented
the on-behalf-of flow and transitive group resolution in the reference implementation
accompanying this application. What I have not yet hit is the operational surface: the
consent failures, the throttling behaviour under a real corpus, the group-claim
truncation that only shows up for senior staff. I would want the first call-off to be
small and identity-focused for exactly that reason."

**If you have not run a system of this shape at institutional scale.** "The
architecture I am proposing I have built; the scale ILRI operates at — multiple
countries, a large SharePoint estate, a real ingestion pipeline — I have not run. The
specific thing I would be watching is ingestion and ACL freshness across a large,
messy document estate, which is where this class of system usually breaks. I would
propose measuring it early rather than discovering it in month four."

**If you are one person with a collaborator rather than an agency.** "There are two of
us. If both were unavailable simultaneously, ILRI would wait. What I can offer against
that is that the system is built to be operated without me: dual-mode so it runs with
no credentials, a runbook, an agent recipe, and an evaluation gate that holds quality
whether or not I am in the room. The capacity development plan is not a deliverable I
am attaching for form's sake — it is the mitigation."

**If your AI engineering is stronger than your Azure operations, or the reverse.** [Say
which, and what you would want from IDDT to cover it.]

**About the reference implementation, stated plainly.** [If you cite it:] It is a
reference implementation. It runs, it is tested, and the permission model is measured
— but it has served no real users, its Teams surface is not built, and its multilingual
intake is deliberately disabled because I have no evaluation data in French or Swahili.
I have labelled all three on the architecture page rather than leaving them to be
found.

---

## 4. How have you used AI to prepare and apply for this role? Be specific — we are genuinely interested, not looking for a particular answer.

> They mean it. Specific and honest, including where it did not help.

[Adapt to what you actually did. The following is true of the accompanying repository
and is offered as a model of the specificity they are asking for.]

**What I used it for.** I built the reference implementation accompanying this
application with Claude Code — an agentic coding tool — working from the Terms of
Reference. That included the FastAPI service, the Entra ID and Microsoft Graph
integration, the retrieval layer, the agent runtime, the Next.js console, the Bicep
templates and the documentation. [N] hours, over [PERIOD].

**Where it was genuinely useful.** Volume with consistency: writing the fixture tenant,
the golden datasets, the ADRs and the runbook to the same standard as the code, which
is the work that usually gets cut. And speed on the parts I already knew how to do —
the token validation, the SSE plumbing, the repository layer.

**Where it was not, and what that revealed.** Three defects reached a running system
before anything caught them, and each is instructive:

- retrieval returned the least-unrelated document for questions the corpus had no
  answer to, because there was no relevance floor. A test caught it;
- the guardrail flagged ILRI's own AI governance policy as a prompt-injection attempt,
  because the policy legitimately discusses bypassing approvals. Found by running the
  evaluation suite, not by reading the code;
- the server-sent event parser split on `\n` while the server emitted `\r\n`, so every
  event was silently dropped and the UI showed an empty answer with no error anywhere.
  Only visible in a real browser.

None of those was a model failure exactly — they were the failures you get when
plausible code is not exercised. Which is the whole argument for the evaluation harness
being in the repository rather than in a slide.

**What I did not use it for.** [Your delivery history, your references, your rates, and
your answer to question 3. Those are yours, and an AI-written version of them is
exactly what the interview would find.]

**What this says about how I would work with ILRI.** I use these tools heavily and
verify everything they produce — the evaluation gate, the test suite and the type
checker in this repository exist because I do not trust generated code, including my
own, without a mechanism that fails when it is wrong.
