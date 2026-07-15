# TravelAgent — Detailed Context

This document expands `Docs/Problem.md` into a more detailed, implementation-friendly context for a simple **Travel Planning Multi-Agent System** (“AI Travel Planner”).

It’s intentionally pragmatic: the goal is to demonstrate **how multiple specialized AI agents collaborate**, not to build a production-grade travel product.

Related docs: [architecture.md](architecture.md) (system design), [implementation-plan.md](implementation-plan.md) (build phases), [edgecase.md](edgecase.md) (failure modes).

---
## Problem Summary

Trip planning becomes hard because a single request implicitly contains many tasks:

- Interpreting preferences and constraints (budget, dates, pace, dislikes)
- Researching activities, neighborhoods, food, nightlife, and hidden gems
- Sequencing days realistically (time, transit, geography)
- Keeping costs within budget
- Validating the final itinerary against the original request

Example request:

> Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. Love food and temples, hate crowds.

---

## Desired Output (What “Good” Looks Like)

The system should output a **day-by-day itinerary** that includes:

- **Daily plan**: Morning / afternoon / evening suggestions
- **Areas to stay**: Neighborhood recommendations per city (with brief reasoning)
- **Inter-city logistics**: How to get between cities + estimated duration
- **Food**: Notable food areas + a mix of “must try” and “easy wins”
- **Party places / restobars**: Options aligned to the user’s vibe (not generic lists)
- **Adventure activities**: Feasible, location-aware, and time-aware
- **Hidden gems**: Less touristy experiences (with “why it’s a gem”)
- **Budget**: Category breakdown + “watch-outs” + cheaper alternatives when needed
- **Constraints respected**: Duration, cities, budget, preferences, and avoidances

---

## Multi-Agent Design (Roles & Boundaries)

### 1) Orchestrator Agent (Coordinator)

**Primary job**: convert the user request into a coordinated plan, ask the right sub-questions, run specialized agents in parallel, and produce a single coherent itinerary.

**Inputs**:

- User request (natural language)

**Outputs**:

- Parsed constraints (structured)
- Task briefs to agents
- Final itinerary draft (assembled)
- Review checklist + fixes if needed

**Responsibilities**:

- Extract and normalize constraints:
  - Destination(s), cities, duration, start/end (if present)
  - Budget and currency assumptions
  - Preferences (must-have) vs nice-to-have
  - Avoidances (crowds) and pacing (fast/relaxed, if implied)
- Delegate:
  - Research, logistics, budget are run **in parallel**
- Synthesize:
  - Merge overlapping suggestions
  - Resolve conflicts (e.g., “cheap” vs “central” vs “avoid crowds”)
- Prepare for validation:
  - Provide the Review Agent with everything it needs to check the plan

**Non-goals**:

- Perfect real-time prices/availability (unless you have APIs wired)
- Exhaustive lists of attractions

### 2) Destination Research Agent (Content Specialist)

**Primary job**: identify the best-fitting experiences and areas based on preferences, with alternatives that reduce crowd exposure.

**Inputs** (examples):

- Cities, duration, preferences/avoidances
- Optional: season/month, traveler type, dietary constraints

**Outputs**:

- Neighborhood shortlists per city (pros/cons)
- Themed recommendations:
  - Temples/shrines (including quieter options)
  - Food streets/areas + a few signature dishes
  - Party/restobar areas (with vibe notes)
  - Adventure activities (city + nearby day trips)
  - Hidden gems (less touristy, time-window suggestions)
- “Must-do” vs “nice-to-have” labeling

**Constraints it should consider**:

- “Hate crowds” → recommend early slots, weekdays, lesser-known sites, and off-peak times
- Avoid suggesting too many geographically distant items in one day (leave that for logistics refinement)

### 3) Logistics Agent (Feasibility & Flow)

**Primary job**: make the itinerary realistic and efficient.

**Inputs**:

- City list + day count
- Candidate places/experiences (from research)
- Preference to avoid crowds (affects time-of-day choices)

**Outputs**:

- Recommended city split (e.g., 3 nights Tokyo / 2 nights Kyoto) with rationale
- “Stay areas” + rough commute implications
- Inter-city transport recommendation (e.g., Shinkansen) + time estimates
- Day ordering that minimizes backtracking
- Buffer time recommendations

**Key heuristics**:

- Group activities by area
- Avoid cramming too many fixed-time activities per day
- Add rest/transfer buffers, especially on travel days

### 4) Budget Agent (Cost Guardrails)

**Primary job**: keep the plan within the stated budget and make trade-offs explicit.

**Inputs**:

- Total budget, trip duration, party size (assume 1 if not specified)
- City split and accommodation tier assumptions
- Transport choices (local + inter-city)
- Activity type (paid vs free)

**Outputs**:

- Budget breakdown:
  - Stay
  - Transport
  - Food
  - Activities
  - Contingency
- Flags:
  - High-risk cost drivers (e.g., central Tokyo hotels)
  - Where to downgrade without harming experience too much
- Alternatives:
  - Cheaper neighborhood suggestions
  - Swap paid activities for free/low-cost equivalents

**Assumptions to document**:

- If prices are not sourced live: use ranges and label them as estimates
- Currency conversion method (if any) and “buffer” %

### 5) Review Agent (Quality Gate)

**Primary job**: validate the final itinerary against constraints and realism.

**Inputs**:

- Original request
- Structured constraints
- Final itinerary
- Budget summary
- Logistics summary

**Outputs**:

- Pass/fail checklist with reasons
- Corrections needed (specific)
- Final “approved” itinerary (or a “needs revision” report)

**Checklist**:

- Fits into the day count?
- Includes all required cities?
- Within budget (or clearly marked as “over budget”)?
- Aligns with preferences: food + temples (+ nightlife/restobars + hidden gems if requested)?
- Crowd avoidance: does it include tactics (early starts, weekday picks, lesser-known alternatives)?
- Travel-time realism: not too much cross-city commuting per day?

---

## Orchestration Workflow (Parallelization)

Core pipeline:

**Orchestrator → (Destination Research + Logistics + Budget in parallel) → Review → Orchestrator finalizes**

Why parallel:

- Research finds candidates
- Logistics checks feasibility and ordering
- Budget checks affordability

The Orchestrator resolves conflicts and produces the single plan that the Review Agent validates.

**LLM pacing note:** Parallel fan-out is fine when specialists use mixed models (research on 70b, logistics/budget on 8b). Do **not** fire multiple concurrent `llama-3.3-70b-versatile` calls — 12k TPM is the binding constraint (see Groq quotas below).

---

## Shared LLM Backbone (Groq)

All agents call a single **Groq** LLM layer (prompts, model routing, retries, token logging). This keeps inference consistent and makes quota pressure visible.

### Model routing (MVP)


| Role | Model | Why |
| ---- | ----- | --- |
| Orchestrator, Destination Research, Review | `llama-3.3-70b-versatile` | Stronger reasoning for parse, synthesis, recommendations, validation |
| Logistics, Budget | `llama-3.1-8b-instant` | Fast structured / numeric work; preserves 70b daily token budget |

### Groq quotas (researched — `llama-3.3-70b-versatile`)


| Limit | Value | Practical meaning |
| ----- | ----- | ----------------- |
| Requests / minute (RPM) | 30 | A full plan is ~6–8 LLM calls; RPM is usually fine if paced |
| Requests / day (RPD) | 1,000 | Comfortable for demo/dev |
| Tokens / minute (TPM) | 12,000 | **Primary bottleneck** — keep prompts, RAG context, and `max_tokens` lean |
| Tokens / day (TPD) | 100,000 | Roughly ~8–15 full planning runs/day depending on prompt size |

Design consequences (also in [implementation-plan.md](implementation-plan.md) Phase 4):

- Prefer the fast model for logistics/budget so 70b TPM/TPD stay available for parse, research, synthesize, and review.
- Pace client-side before relying on 429 retries; honor `Retry-After` when rate-limited.
- Minute-window exhaustion → retry with backoff; **day quota exhaustion → fail fast** (retries won’t help until reset).
- Log prompt/completion tokens per call so a run’s spend against TPM/TPD is observable.

---

## Grounding & Persistence (MVP intent)

- **RAG**: Research, Logistics, and Budget retrieve from a curated knowledge base before calling Groq; empty retrieval falls back to parametric knowledge and is flagged (`chunks_retrieved = 0`).
- **Run state**: Every planning run persists phase outputs and an LLM call log (model, tokens, latency) so failures and quota use can be audited.

Details live in [architecture.md](architecture.md); build order in [implementation-plan.md](implementation-plan.md).

---

## Recommended Internal Data Shape (Simple & Practical)

You don’t need a heavy schema, but you do want predictable structure.

### Structured constraints (Orchestrator output)

- destination_country
- cities[]
- total_days
- budget_total
- currency
- preferences.must_have[]
- preferences.nice_to_have[]
- avoidances[]
- traveler_profile (optional: couple/solo/family, pace, etc.)

### Itinerary day template (Final output)

For each day:

- city
- morning: 1–2 items
- afternoon: 1–2 items
- evening: 1–2 items (food + nightlife optional)
- meals: 1–2 suggestions (area-based)
- hidden_gem: 0–1 (optional)
- notes:
  - crowd-avoidance tactic
  - transit note (if relevant)
  - optional alternatives (rain plan / low-energy plan)

---

## Example: End-to-End Run (Illustrative)

**User request**:

> Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. Love food and temples, hate crowds.

### Orchestrator extracts constraints (example)

- Cities: Tokyo, Kyoto
- Days: 5
- Budget: $3,000
- Must-have: food, temples
- Also want: restaurants, party places/restobars, hidden gems
- Avoid: crowds

### Destination Research returns (example)

- Tokyo stay areas: Asakusa (temple vibe), Ebisu (food + calmer nightlife), Ueno (parks/museums), Shimokitazawa (local vibe)
- Kyoto stay areas: Gion (classic but busy), Higashiyama (temples), near Demachiyanagi (calmer access)
- Temples: quieter options + early morning strategies
- Food areas: izakaya streets, market areas, neighborhood-based picks
- Party/restobars: areas with good nightlife but not the most chaotic
- Hidden gems: lesser-known shrines/streets, local cafes, small museums

### Logistics returns (example)

- Suggested split: 3 nights Tokyo / 2 nights Kyoto (or 2/3 depending on flight assumptions)
- Tokyo → Kyoto: Shinkansen, ~2–3 hours station-to-station plus buffers
- Day sequencing: group east Tokyo items together; keep Kyoto temple day compact

### Budget returns (example)

- Budget split with ranges and a contingency buffer
- Flags: central Tokyo hotels can spike; recommend adjacent neighborhoods
- Cheaper alternatives for transport or activities if the plan drifts high

### Review validates (example)

- Cities included: yes
- 5 days: yes
- Budget: within estimate (or notes overage)
- Crowd avoidance: has early starts / quieter alternates
- Travel-time: reasonable

---

## Edge Cases to Handle (Explicitly)

Canonical handling lives in [edgecase.md](edgecase.md). Summary:

- **No dates given**: default to “season-agnostic” recommendations; avoid weather-dependent commitments
- **Crowd avoidance conflict**: famous sites may be crowded; offer early/late timing, weekday preference, and alternates with similar vibe
- **Budget ambiguity**: assume per-person unless user states otherwise; clearly label assumption
- **Pace ambiguity**: default to moderate pace + buffers; include “optional add-ons” rather than packing days
- **Overbudget**: return a “trade-offs” section rather than silently exceeding budget
- **Single city**: skip inter-city logistics; optimize stay areas and intra-city sequencing
- **Conflicting preferences**: flag conflict; hard constraints → avoidances → feasibility → experience quality
- **RAG empty**: continue with Groq parametric knowledge; flag zero chunks retrieved
- **Groq rate limit**: retry with backoff / `Retry-After` (max retries); persist error if exhausted; fail fast on daily quota
- **Storage write failure**: continue in-memory; mark `degraded_persistence`
- **Review needs revision**: re-synthesize up to 2 cycles; then return best-effort with remaining issues

---

## Success Criteria (Simple Evaluation)

Minimum viable success:

- The plan is coherent and day-by-day
- It includes both Tokyo and Kyoto within 5 days
- It provides stay areas + inter-city logistics
- It includes food + temples prominently
- It attempts to avoid crowds with concrete tactics
- It includes budget breakdown and flags
- Review checklist passes or clearly explains required revisions

---

## What’s Intentionally Out of Scope (For This Problem)

- Real-time availability/pricing (unless integrated)
- Booking flows and payments
- Guaranteeing accuracy of every venue detail without citations/APIs
- Personalized mapping-level routing (turn-by-turn)

