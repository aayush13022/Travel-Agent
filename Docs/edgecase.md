# TravelAgent — Edge Cases

> Derived from [architecture.md](architecture.md) §3.4, §5.3, §6 and [implementation-plan.md](implementation-plan.md) (Phases 3–9, 14).

This document is the single reference for how TravelAgent handles incomplete, conflicting, or failing inputs. Every scenario below must eventually have a dedicated assertion in `tests/test_edge_cases.py` (Phase 14).

---

## 1. Catalog (architecture §6)


| # | Scenario | Handling strategy | Primary owner |
| - | -------- | ----------------- | ------------- |
| 1 | **No dates given** | Season-agnostic recommendations; avoid weather-dependent commitments. | Orchestrator → agents via `Constraints` |
| 2 | **Crowd avoidance + famous site** | Early/late timing, weekday preference, and alternative sites with similar appeal. | Destination Research |
| 3 | **Budget ambiguity** | Assume **per-person** unless stated otherwise; clearly label the assumption in output. | Orchestrator + Budget |
| 4 | **Pace ambiguity** | Default to **moderate** pace with buffers; use optional add-ons instead of over-packing days. | Orchestrator + Logistics |
| 5 | **Over budget** | Never silently exceed. Surface overage; trade-offs ranked by least experience-impact; ≥2 alternatives per flagged category. | Budget (+ Review) |
| 6 | **Single city requested** | Skip inter-city logistics; focus on intra-city sequencing and stay-area optimization. | Logistics |
| 7 | **Conflicting preferences** | Flag the conflict; apply priority order (see §2). | Orchestrator (synthesis) |
| 8 | **RAG returns no results** | Fall back to Groq parametric knowledge; set `rag_context.chunks_retrieved = 0`. | RAG Retriever + all RAG agents |
| 9 | **Groq rate limit** | Retry with exponential backoff (`GROQ_MAX_RETRIES`, default 3); persist error to run state if all fail. | LLM layer |
| 10 | **Storage write failure** | Log error; continue in-memory; mark run `degraded_persistence`. | Storage / RunStore |

Related runtime loops (not in the §6 table, but treated as edge cases in the plan):


| # | Scenario | Handling strategy | Primary owner |
| - | -------- | ----------------- | ------------- |
| 11 | **Review `NEEDS_REVISION`** | Apply corrections and re-synthesize; max **2** revision cycles (`MAX_REVISIONS=2`). | Orchestrator + Review |
| 12 | **Revision cap exhausted** | Return best-effort itinerary with `partially_validated` + remaining review issues. | Orchestrator |

---

## 2. Conflict-resolution priority

When agent outputs or user preferences conflict, the Orchestrator applies this order during synthesis ([architecture.md](architecture.md) §3.1 / implementation Phase 9):

1. **Hard constraints** — budget ceiling, day count, required cities (non-negotiable).
2. **User avoidances** — e.g. “hate crowds” override convenience.
3. **Feasibility** — logistics realism overrides experience quantity.
4. **Experience quality** — maximized only within remaining room.

---

## 3. Overbudget protocol (architecture §3.4)

When estimated total exceeds the stated budget:

1. **Do not silently exceed** — always surface the overage (`BudgetSummary.status`, flags).
2. Present a **trade-offs** section ranking downgrades by experience impact (least impactful first).
3. Offer **at least 2 concrete alternatives** per flagged category.

---

## 4. Revision loop (architecture §5.3)

```
Review PASS  → finalize (status=approved)
Review FAIL  → Cycle 1: apply corrections → re-synthesize → re-review
Still FAIL   → Cycle 2: apply corrections → re-synthesize → re-review
Still FAIL   → return best-effort + partially_validated + remaining issues
```

- Cap: `MAX_REVISIONS = 2` (config).
- All revision state is persisted in the Run State Store (`revision_count`, review outputs, status).

---

## 5. Per-scenario detail

### 5.1 No dates given

| | |
| --- | --- |
| **Trigger** | Request omits season / month / dates. |
| **Behavior** | Parser leaves `season=null` (or equivalent); agents use season-agnostic advice; avoid hard weather commits. |
| **Wired in** | Phase 9 (Orchestrator) — pass-through via constraints. |
| **Assert** | Output has no season-locked activities as required; season field empty/null. |

### 5.2 Crowd avoidance + famous site

| | |
| --- | --- |
| **Trigger** | User avoids crowds **and** wants iconic sites (e.g. Fushimi Inari). |
| **Behavior** | Recommend early/late windows, weekday bias, and quieter alternatives with similar appeal; attach `crowd_tactic` / alternatives on activities. |
| **Wired in** | Phase 7 (Destination Research) + knowledge seed (Phase 6). |
| **Assert** | Famous site retained with concrete timing tactic and/or alternatives list. |

### 5.3 Budget ambiguity

| | |
| --- | --- |
| **Trigger** | Budget given without “total vs per person” clarity. |
| **Behavior** | Assume **per-person**; label that assumption in budget output / itinerary notes. |
| **Wired in** | Phase 9 (parse) + Phase 7 (Budget). |
| **Assert** | Assumption is visible in persisted budget / final text. |

### 5.4 Pace ambiguity

| | |
| --- | --- |
| **Trigger** | No pace stated (relaxed / moderate / packed). |
| **Behavior** | Default `traveler_profile.pace` to **moderate**; Logistics keeps buffers; optional add-ons instead of full days. |
| **Wired in** | Phase 9 + Phase 7 (Logistics). |
| **Assert** | Pace defaults to moderate; day plans include buffer / optional slots. |

### 5.5 Over budget

| | |
| --- | --- |
| **Trigger** | Category sums or total estimate > `budget_total`. |
| **Behavior** | Follow §3 Overbudget Protocol; never silently trim overage away. |
| **Wired in** | Phase 7 (Budget); validated by Review checklist. |
| **Assert** | Overage surfaced; ≥2 alternatives per flagged category; trade-offs ordered by least impact. |

### 5.6 Single city requested

| | |
| --- | --- |
| **Trigger** | Only one city in `Constraints.cities`. |
| **Behavior** | Skip inter-city legs / Shinkansen-style splits; optimize stay area and day order only. |
| **Wired in** | Phase 7 (Logistics); noted in Phase 9. |
| **Assert** | `intercity` / transport legs empty or skipped; intra-city sequencing present. |

### 5.7 Conflicting preferences

| | |
| --- | --- |
| **Trigger** | Preferences conflict (e.g. must-see iconic sights vs hate crowds; luxury stays vs tight budget). |
| **Behavior** | Flag conflict; apply §2 priority order in synthesis. |
| **Wired in** | Phase 9 (Synthesizer). |
| **Assert** | Conflict flagged; hard constraints / avoidances win over nicer-but-infeasible options. |

### 5.8 RAG returns no results

| | |
| --- | --- |
| **Trigger** | Empty collection, unknown city, or zero similarity hits. |
| **Behavior** | Retriever returns empty chunks + `chunks_retrieved=0`; agents continue with parametric Groq knowledge and attach empty `rag_context.sources`. |
| **Wired in** | Phase 5 (Retriever); Phase 7 (agents). |
| **Assert** | Run does not crash; `chunks_retrieved=0` present on agent output. |

### 5.9 Groq rate limit

| | |
| --- | --- |
| **Trigger** | HTTP 429 / transient timeout from Groq. |
| **Behavior** | Exponential backoff up to `GROQ_MAX_RETRIES` (default 3). On exhaustion, persist error; run can reach `failed`. |
| **Wired in** | Phase 4 (`retry.py` / `GroqClient`). |
| **Assert** | Retry observed on simulated 429; after max retries, error landed in run state. |

### 5.10 Storage write failure

| | |
| --- | --- |
| **Trigger** | SQLite / disk write error mid-run. |
| **Behavior** | Log; keep working from in-memory run; set `degraded_persistence` so callers know durability was compromised. |
| **Wired in** | Phase 3 (`RunStore`). |
| **Assert** | Run continues; flag set; no silent data loss of in-memory state. |

### 5.11–5.12 Review revisions & cap

| | |
| --- | --- |
| **Trigger** | Review returns `NEEDS_REVISION` (e.g. missing required city). |
| **Behavior** | Orchestrator applies `corrections[]`, re-synthesizes, re-reviews. After 2 cycles without `PASS`, emit `partially_validated` + remaining issues. |
| **Wired in** | Phase 8 (Review) + Phase 9 (Orchestrator). |
| **Assert** | Forced failure → one successful revision path **or** cap with `partially_validated`; `revision_count` never exceeds 2. |

---

## 6. Implementation ownership map


| Phase | Edge cases owned / wired |
| ----- | ------------------------ |
| **3** Storage | Storage write failure → `degraded_persistence` |
| **4** LLM | Groq rate limit → retry + persist error |
| **5** RAG | Empty retrieve → `chunks_retrieved=0` |
| **7** Agents | Over budget protocol; single city; RAG-empty flag on outputs; crowd tactics |
| **8** Review | Constraint violations → `NEEDS_REVISION` + `corrections[]` |
| **9** Orchestrator | No dates; budget/pace ambiguity; conflicts; revision loop / `partially_validated` |
| **12** Web UI | Surface `partially_validated` and degraded/failed messaging |
| **14** Testing | Dedicated tests for every row in §1 |

---

## 7. Phase 14 test checklist

From [implementation-plan.md](implementation-plan.md) Phase 14 — each item must become a passing test in `tests/test_edge_cases.py`:

- [ ] No dates
- [ ] Crowd-avoidance + famous site
- [ ] Budget ambiguity (per-person)
- [ ] Pace ambiguity
- [ ] Over budget (trade-offs, never silent)
- [ ] Single city (skip inter-city)
- [ ] Conflicting preferences (priority order)
- [ ] RAG empty (fallback flag)
- [ ] Groq rate limit (retry then persist error)
- [ ] Storage write failure (`degraded_persistence`)

Plus review-path coverage (Phases 8–9):

- [ ] Forced `NEEDS_REVISION` → correction cycle
- [ ] Revision cap → `partially_validated`

---

## 8. Out of scope (related failures)

These are intentionally **not** handled as product edge cases for the MVP ([architecture.md](architecture.md) §7):

- Real-time pricing / availability stale
- Booking / payment failures
- Live venue closures
- Multi-currency FX precision beyond curated bands

---

*Update this file when a new edge case is added to architecture §6 or when Phase 14 tests land.*
