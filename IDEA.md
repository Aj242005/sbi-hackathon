# Project SANJOG — Agentic Banking Platform
### Technical Specification & Implementation Plan
**For:** SBI Hackathon @ GFF 2026 (hackculture.io)
**Purpose:** Handoff document for an AI coding agent to build the MVP
**Author context:** Team submission, 3-pillar agentic architecture

---

## 1. Refined Problem Statement

Public and private banks lose potential revenue and customer trust across three disconnected touchpoints:

1. **Acquisition** — Banks push generic, untargeted product offers instead of using the transaction intent that customers *already reveal* every time they pay someone (merchant category, recipient type, recurring patterns). This results in low conversion on cross-sell/up-sell campaigns.
2. **Accessibility / Adoption** — A large segment of customers — senior citizens, first-time digital users, and persons with disabilities — cannot comfortably navigate banking apps, leading to branch dependency, support-cost overhead, and financial exclusion.
3. **Engagement & Retention** — Feedback, sentiment, and churn signals are collected in silos (surveys, call center, app analytics) and rarely acted on in real time, so dissatisfied or inactive customers are re-engaged too late or with irrelevant offers.

**Refined problem statement:**
*"Build a multi-agent AI system that turns a customer's own transactional and behavioral signals into real-time, explainable actions — personalized product recommendations, a voice-first accessible banking interface, and closed-loop engagement/retention workflows — where the agents autonomously communicate, hand off context, and trigger each other, instead of operating as independent bots."*

This directly maps to the hackathon's stated pillars: **Customer Acquisition**, **Digital Adoption (Voice Banking)**, and **Customer Engagement/Insight & Retention** — implemented as a single collaborative agent mesh rather than three separate tools.

---

## 2. Solution Overview — 3 Pillars, 4 Agents, 1 Mesh

| Pillar | Agent(s) | Core Value |
|---|---|---|
| Pillar 1: Customer Acquisition | **Agent 1 — Acquisition Agent** | Mines transaction metadata (merchant/recipient category, spend patterns, demographics) to score leads and auto-generate targeted product offers |
| Pillar 2: Digital Adoption | **Agent 2 — Voice Banking & Adoption Agent** | Voice/chat interface that performs real banking actions (balance check, FD creation, fund transfer) conversationally — built for senior citizens & differently-abled users |
| Pillar 3: Engagement & Retention | **Agent 3 — Insight & Sales Agent** + **Agent 4 — Retention Agent** | Sentiment analysis on surveys/calls → upsell detection → churn prediction → proactive retention offers |
| Cross-cutting | **Security/Guardrail Agent** | Sits in front of every agent call; validates intent, flags anomalous/phishy queries, enforces RBAC before any tool executes |

### 2.1 Agent-to-Agent Collaboration (the "agentic" differentiator)

This is the part judges will specifically look for — **do not build 3 silos**. Implement a shared **event bus + shared context store** so agents hand off state:

```
Acquisition Agent --(customer_preferences, onboarding_complete)--> Voice Agent
Voice Agent --(usage_patterns, feature_adoption, friction_points)--> Insight & Sales Agent
Insight & Sales Agent --(satisfaction_score, engagement_score, upsell_signal)--> Retention Agent
Retention Agent --(churn_risk_detected)--> Acquisition/Sales Agent  [trigger: generate win-back offer]
Retention Agent --(churn_risk_detected)--> Voice Agent            [trigger: proactive outreach call/message]
```

**Implementation pattern:** each agent publishes structured "events" (JSON) to a shared **Customer Context Store** (see §5.3) and a lightweight **pub/sub bus**. A **Supervisor/Orchestrator Agent** (LangGraph graph) owns the routing logic and decides which downstream agent(s) to invoke based on event type — this is what proves "planning, delegation, and autonomous decision-making" to judges.

---

## 3. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        FRONTEND (React)                          │
│  RBAC: Admin → Pillar 1 + Pillar 3 dashboards                    │
│        Customer → Pillar 2 (voice/chat banking) only             │
│  Transport: SSE for streaming agent responses                    │
└───────────────────────────┬───────────────────────────────────────┘
                             │ HTTPS / SSE
┌───────────────────────────▼───────────────────────────────────────┐
│                     API GATEWAY (FastAPI)                        │
│   Auth (JWT) → RBAC middleware → Security/Guardrail Agent        │
└───────────────────────────┬───────────────────────────────────────┘
                             │
┌───────────────────────────▼───────────────────────────────────────┐
│                  ORCHESTRATOR (LangGraph Supervisor)              │
│        routes requests + agent-to-agent event handoffs           │
├──────────┬──────────┬──────────────┬────────────────────────────┤
│ Agent 1  │ Agent 2  │  Agent 3     │  Agent 4                    │
│Acquisition│Voice/    │ Insight &    │  Retention                 │
│          │Adoption  │ Sales        │                             │
└────┬─────┴────┬─────┴──────┬───────┴───────┬────────────────────┘
     │           │            │               │
┌────▼───────────▼────────────▼───────────────▼────────────────────┐
│                         SHARED SERVICES                          │
│  Customer Context Store (Redis) │ Event Bus (Redis Pub/Sub)      │
│  MySQL (transactional/core data) │ ChromaDB (vector/RAG memory)  │
│  Gemini 2.5 Flash (LLM API)                                       │
└─────────────────────────────────────────────────────────────────┘
```

---

## 4. Tech Stack

| Layer | Choice | Notes |
|---|---|---|
| LLM | **Gemini 2.5 Flash** (via Gemini API) | Primary reasoning engine for all 4 agents + security agent. Low latency fits SSE streaming. |
| Agent framework | **LangGraph** | Supervisor pattern for orchestration + explicit state graph for agent handoffs |
| Backend API | **FastAPI** (Python) | Async, native SSE support via `StreamingResponse` |
| Relational DB | **MySQL 8** (Docker container) | Customers, transactions, offers, tickets, campaigns — fast, well-understood, easy to seed with synthetic data for demo |
| Vector DB | **ChromaDB** | RAG memory: product catalog embeddings, past conversation embeddings, FAQ/policy documents for the Voice Agent |
| Cache / Context store / Event bus | **Redis** (Docker container) | Shared short-term memory between agents (agent-to-agent handoff payloads) + pub/sub channel for events |
| Frontend | **React + TypeScript** (Vite) | Matches provided Lovable design reference |
| Streaming transport | **Server-Sent Events (SSE)** | Backend streams agent reasoning/response tokens sequentially so UI doesn't block on long agent runs |
| Auth/RBAC | **JWT + role claims** | `admin` role → Pillar 1 & 3 dashboards; `customer` role → Pillar 2 voice/chat interface only |
| Voice I/O | **Web Speech API** (browser STT/TTS) or **Gemini native audio** if time permits | Start with browser STT/TTS for hackathon speed; swap to Gemini audio if stretch goal |
| Containerization | **Docker Compose** | One command spins up MySQL + Redis + ChromaDB + FastAPI backend |
| Deployment | Frontend on Vercel (matches Lovable preview flow) / Backend on Render or Railway | Fast hackathon deploy path |

---

## 5. Detailed Component Design

### 5.1 Security / Guardrail Agent (cross-cutting)

Runs **before** any primary agent executes a tool call or returns a response.

**Responsibilities:**
- Validate that the RBAC role of the caller matches the requested action (e.g., a `customer` role cannot query another customer's data or hit Pillar 1/3 admin endpoints).
- Run a lightweight prompt-injection / phishing-intent classifier over incoming user text (pattern rules + a Gemini Flash call with a strict system prompt: *"classify this banking query as SAFE / SUSPICIOUS / BLOCK, and give a one-line reason"*).
- Flag anomalies: requests for OTP/PIN sharing, unusual transaction amounts vs. history, requests to change registered mobile/email in the same session as a large transfer.
- On `SUSPICIOUS` → require additional confirmation step (e.g., re-auth) before the primary agent proceeds. On `BLOCK` → refuse and log to an audit table.

**Placement:** implemented as a LangGraph node that wraps every agent invocation (decorator/middleware pattern), not a separate optional call — this makes it a true guardrail, not an afterthought.

### 5.2 Agent 1 — Customer Acquisition Agent

**Input:** customer profile, credit score, transaction/spending history (with **merchant category + recipient type** extracted from transaction descriptions), location, income.

**Core new idea (your differentiator):** an **NLP transaction-classifier sub-step** that takes raw transaction narration/description text (e.g., "UPI/DR/xxxx/AMAZON PAY/...", "NEFT to Rohan Sharma - rent") and classifies:
- Recipient category (merchant / peer-to-peer / rent / utility / education / insurance / investment / EMI, etc.)
- Recipient type (business vs individual)
- Spend theme (lifestyle, essentials, savings-oriented, investment-oriented)

Use Gemini Flash with a few-shot classification prompt, cached via ChromaDB embeddings of past-classified narrations for fast similarity lookup (avoid re-calling the LLM for near-duplicate narrations).

**Output:** best product recommendation, personalized offer text, conversion probability score (0–1).

**Hackathon-feasible scope:** run this on a seeded/synthetic MySQL transaction table (a few hundred rows across ~20 synthetic customers) rather than a live core-banking feed.

### 5.3 Agent 2 — Voice Banking & Adoption Agent

**Goal:** conversational interface that performs real actions, optimized for senior citizens / first-time / differently-abled users.

**Flow example (FD creation):**
1. User (voice or text): "How do I create an FD?"
2. Agent explains in simple language (short sentences, no jargon) → asks for amount & tenure conversationally.
3. Agent shows a confirmation step (never auto-executes a financial action without explicit confirm).
4. On confirm → calls a `create_fd` tool (mocked banking API for hackathon) → streams a step-by-step status back via SSE ("Verifying account... Creating FD... Done — your FD number is FD10234").

**Accessibility features to highlight to judges:**
- Adjustable speech rate / large-text mode toggle in UI
- Plain-language mode (Agent rewrites banking jargon into simple terms — detect via a `simplify=true` system prompt flag)
- Multi-turn confirmation before any money movement (compliance + safety for vulnerable users)

**Handoff out:** after a session, publishes `usage_patterns` (which features used, where user got stuck/repeated questions, session duration) to the shared Context Store for Agent 3.

### 5.4 Agent 3 — Customer Insight & Sales Agent

**Responsibilities:** surveys, sentiment analysis, upsell detection, AI-powered follow-up calls (simulate as scheduled agent-initiated chat sessions for demo).

**Example flow (as specified):**
- Customer gives low rating (1–2 stars) on a post-interaction survey.
- Agent: runs sentiment/reason extraction on free-text feedback → auto-creates a support ticket (MySQL `tickets` table) → schedules a follow-up (stored task with due time) → **sets a suppression flag** so the Acquisition Agent does NOT send promotional offers to this customer until ticket status = resolved.

**Output published to Retention Agent:** `satisfaction_score`, `engagement_score`, `upsell_signal` (boolean + product hint).

### 5.5 Agent 4 — Customer Retention Agent

**Responsibilities:** churn prediction, inactivity detection, loyalty offer recommendation, RM escalation.

**Example flow (as specified):**
- Customer inactive 45+ days (`last_login` in MySQL) → Retention Agent computes churn-risk score (simple rule-based + LLM reasoning over engagement history for hackathon speed; a real ML model — logistic regression/XGBoost on tenure, txn frequency drop, support tickets — is a good stretch goal).
- On churn risk detected → **fires two events**:
  - to Agent 1 (Sales/Acquisition): "generate personalized cashback/win-back offer for customer X"
  - to Agent 2 (Voice Agent): "flag customer X for proactive outreach next session"
- Tracks whether customer re-engages within N days after the offer (`re_engagement_tracked` field) — this closed loop is a strong demo moment.

**Escalation:** if churn risk stays high after 2 automated attempts → creates an RM (relationship manager) escalation ticket, visible on the Pillar 3 admin dashboard.

---

## 6. Data Model (MySQL — minimum viable schema)

```sql
customers(
  id, name, dob, location, income_band, credit_score,
  role ENUM('customer','admin'), last_login, created_at
)

transactions(
  id, customer_id, amount, direction ENUM('debit','credit'),
  raw_narration, recipient_category, recipient_type, spend_theme,
  txn_date
)

offers(
  id, customer_id, product_name, offer_text,
  conversion_probability, source_agent, status, created_at
)

surveys(
  id, customer_id, rating, feedback_text, sentiment,
  reason_extracted, created_at
)

tickets(
  id, customer_id, source_survey_id, status ENUM('open','in_progress','resolved'),
  suppress_promotions BOOLEAN, created_at, resolved_at
)

engagement_events(
  id, customer_id, agent_source, event_type, payload_json, created_at
)  -- audit trail of all agent-to-agent handoffs, great for the demo/judges

churn_scores(
  id, customer_id, score, risk_level, triggered_action, created_at
)

audit_log(
  id, actor_role, action, flagged_by_security_agent BOOLEAN,
  reason, created_at
)
```

**Redis keys (shared context / event bus):**
- `ctx:customer:{id}` → JSON blob of latest cross-agent context (preferences, usage_patterns, satisfaction_score, churn_risk)
- Pub/Sub channel `agent-events` → all agents subscribe; orchestrator routes based on `event_type`

**ChromaDB collections:**
- `product_catalog` — bank product descriptions for RAG in Agent 1 & 2
- `txn_narrations` — cached classified narrations for fast similarity lookup
- `faq_policy` — banking FAQ/policy docs for Voice Agent grounding

---

## 6.1 Synthetic / Fake Data Generation

Since no real customer or transaction data is available, the backend must include a **data generation script** that seeds MySQL with realistic-looking synthetic data on setup. This is a required build task, not optional — every agent depends on having data to reason over during **local testing** and the **live demo/showcase** to judges. It also gives the dev team a repeatable way to reset state between test runs without touching a real database.

**Approach:**
- Python script (`scripts/seed_fake_data.py`) using **Faker** (`pip install faker`) for names, locations, emails, phone numbers, dates, and a custom generator for banking-specific fields.
- Run automatically via Docker Compose on first startup (or a `make seed` / `python seed_fake_data.py` command), and be **idempotent** (safe to re-run without duplicating rows — truncate-and-reseed or check-before-insert).

**What to generate, per table:**

| Table | Volume (suggested) | Generation notes |
|---|---|---|
| `customers` | 20–30 | Faker for name/dob/location/email; randomize `income_band`, `credit_score` (300–900), `role` (mostly `customer`, a few `admin`), `last_login` (spread across last 0–90 days so churn logic has real cases to catch) |
| `transactions` | 300–500 | Randomized `amount`, `direction`; **generate realistic `raw_narration` strings** by templating against a bank of merchant/recipient names (e.g., "UPI/DR/{ref}/{MERCHANT}/{purpose}", "NEFT to {name} - rent", "POS/{merchant}/{city}") so Agent 1's narration classifier has real text to work on; also directly populate `recipient_category`/`recipient_type`/`spend_theme` for a subset as "ground truth" to sanity-check the classifier against |
| `surveys` | 40–60 | Mix of ratings 1–5 with template feedback text per rating band (negative templates for 1–2 stars, positive/neutral for 4–5) so sentiment analysis has varied signal |
| `tickets` | derived | Auto-created by seeding logic for any survey with rating ≤ 2, some marked `resolved` and some `open` to show both states in the demo |
| `offers` | 10–15 | A few pre-existing offers per customer so the Pillar 1 dashboard isn't empty on first load |
| `engagement_events` | 20–30 | Seed a handful of "historical" agent-to-agent events so the audit trail visualization has content before the live demo generates more |
| `churn_scores` | derived | Compute at seed time for customers with `last_login` > 45 days old, so at least 3–5 customers show up as churn-risk immediately |

**Design goals for the fake data:**
- **Deliberately engineer a few "storyline" customers** the demo will walk through: e.g., one high-value lead with no offers yet (Pillar 1 story), one customer who just gave a 1-star rating (Pillar 3 ticket-suppression story), one customer inactive 45+ days (Pillar 4 churn story). Random data alone often fails to produce a clean demo narrative — the seed script should guarantee these cases exist.
- Keep it clearly synthetic (no real PII, obviously fake but realistic-looking names/numbers) and note this in the README for judges.
- Make quantities configurable via constants/env vars at the top of the script, so the team can regenerate a bigger or smaller dataset quickly if needed during the hackathon.

---

## 7. API Design (FastAPI, SSE-first)

```
POST   /auth/login                          → JWT (role: admin | customer)

# Pillar 1 (admin)
GET    /admin/leads                         → scored leads list
POST   /admin/campaigns/generate             → trigger Agent 1 for a segment

# Pillar 2 (customer) — SSE streamed
POST   /voice/session                        → start session
POST   /voice/message      (SSE response)    → agent streams reasoning + final action
POST   /voice/confirm-action                  → executes confirmed banking action (mocked)

# Pillar 3 (admin)
GET    /admin/insights/sentiment-summary
GET    /admin/insights/churn-risk
POST   /admin/insights/survey                → ingest survey response

# Internal (agent-to-agent, not exposed publicly)
POST   /internal/events/publish
GET    /internal/context/{customer_id}
```

**SSE pattern (backend):**
```python
@app.post("/voice/message")
async def voice_message(req: VoiceRequest):
    async def event_stream():
        async for chunk in orchestrator.stream(req):
            yield f"data: {json.dumps(chunk)}\n\n"
    return StreamingResponse(event_stream(), media_type="text/event-stream")
```
This lets the frontend render partial agent reasoning/tool-call status live instead of a spinner — matches the "sequential response, low perceived latency" requirement.

---

## 8. RBAC (Frontend + Backend)

| Role | Access |
|---|---|
| `admin` | Pillar 1 dashboard (leads, campaigns, conversion metrics) + Pillar 3 dashboard (sentiment, churn, tickets, RM escalations) |
| `customer` | Pillar 2 interface only (voice/chat banking assistant) |

- Enforce at **both** layers: React route guards (redirect based on JWT role claim) AND FastAPI dependency (`Depends(require_role("admin"))`) — never trust frontend-only checks.
- Security Agent re-validates role on every internal tool call, independent of the route-level check (defense in depth).

---

## 9. Frontend

- Reference design: Lovable preview provided by the team (structure/screens to replicate: admin dashboards for Pillar 1 & 3, chat/voice widget for Pillar 2).
- Stack: React + TypeScript + Vite, Tailwind for styling to match the reference quickly.
- Key screens:
  1. Login (role-based redirect)
  2. Admin — Acquisition dashboard (leads table, offer generator, conversion funnel chart)
  3. Admin — Insight & Retention dashboard (sentiment trend, churn-risk list, ticket queue, RM escalations)
  4. Customer — Voice/Chat banking widget (mic button, transcript, action-confirmation modal, accessibility toggles)
- Use `EventSource` (browser native) or `fetch` + `ReadableStream` to consume the SSE endpoints.

---

## 10. Implementation Plan (Hackathon Timeline)

**Phase 0 — Setup (Day 1, first few hours)**
- `docker-compose.yml`: MySQL + Redis + ChromaDB + backend service
- FastAPI skeleton, JWT auth
- Build `scripts/seed_fake_data.py` (Faker-based) per §6.1 and run it to populate MySQL with synthetic customers, transactions, surveys, tickets, offers, and a few pre-built "storyline" customers for the demo
- Gemini API key wired, basic LangGraph supervisor scaffold with 4 empty agent nodes + security node

**Phase 1 — Core agents (Day 1 remainder)**
- Agent 1: narration classifier + offer scoring (rule-based fallback if LLM latency is an issue)
- Agent 2: voice/chat loop with mocked banking tool (`get_balance`, `create_fd`, `transfer_funds` — all mocked against MySQL)
- Security Agent: RBAC check + basic phishing/suspicious-intent classifier

**Phase 2 — Insight, Retention, and the agent mesh (Day 2 morning)**
- Agent 3: survey ingestion, sentiment analysis, ticket auto-creation, promotion-suppression flag
- Agent 4: churn scoring job (cron-style or on-demand), event triggers to Agent 1 & 2
- Wire the Redis pub/sub event bus + `engagement_events` audit table (this is your demo centerpiece)

**Phase 3 — Frontend integration (Day 2 afternoon)**
- Build React screens against the Lovable reference, wire SSE for the voice/chat widget
- Admin dashboards pulling from `/admin/*` endpoints

**Phase 4 — Polish & Demo Prep (Day 2 evening)**
- Seed a compelling demo scenario end-to-end: new customer → acquisition offer → onboarding → voice FD creation → low survey rating → ticket + suppressed promo → 45-day inactivity simulation → churn offer → re-engagement
- Prepare a short architecture slide showing the agent-to-agent event flow (judges will ask about this specifically)
- Record a fallback demo video in case of live-demo issues

---

## 11. What to Emphasize to Judges

1. **The event bus / audit trail is the proof of "agentic," not just "AI-powered."** Show the `engagement_events` table live — every cross-agent handoff is logged and explainable.
2. **Security Agent as a first-class citizen**, not a bolt-on — every action is validated before execution, which matters a lot for a banking use case.
3. **Real transaction-narration classification** as the acquisition differentiator — this is more original than generic demographic-based scoring.
4. **Accessibility-first design** for Pillar 2 (senior citizens/disabled users) — a strong social-impact angle for an SBI-sponsored hackathon.
5. **Closed-loop retention** — the system doesn't just predict churn, it acts, and tracks whether the action worked.

---

## 12. Open Items / Assumptions to Confirm Before Coding Starts

- Core banking actions (FD creation, transfers, balance) will be **mocked** against MySQL, not a real core-banking API — confirm this is acceptable for the hackathon.
- Voice STT/TTS: browser Web Speech API for MVP speed vs. Gemini native audio — pick based on remaining time budget.
- Churn model: rule-based/LLM-reasoned score for MVP; note XGBoost/logistic-regression as a stated stretch goal in the pitch to show technical depth.
- Data: synthetic/seeded dataset (recommend ~20–30 customers, ~300–500 transactions, ~50 survey responses) — confirm no real customer data is used.