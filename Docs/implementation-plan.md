# TravelAgent — Implementation Plan

> Derived from [architecture.md](file:///Users/aayush/Documents/TravelAgent/Docs/architecture.md), [context.md](file:///Users/aayush/Documents/TravelAgent/Docs/context.md), and [Problem.md](file:///Users/aayush/Documents/TravelAgent/Docs/Problem.md)

This is the step-by-step build plan for the AI Travel Planner. It turns the architecture into an ordered set of phases, each with concrete deliverables, files to create, acceptance criteria, and a manual verification step. Phases are ordered so that every phase produces something runnable and testable before the next begins.

---



## 0. Guiding Principles for the Build


| Principle                  | Implication for implementation                                                                                       |
| -------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| **Bottom-up infra first**  | Build LLM, RAG, and Storage layers before agents so agents have real dependencies to call.                           |
| **Contracts before logic** | Define Pydantic models (§4 of architecture) first; every agent codes against typed contracts.                        |
| **Each phase is runnable** | No phase leaves the system in a broken state; each ends with a smoke test.                                           |
| **Mock-friendly**          | The Groq client and RAG retriever expose interfaces that can be stubbed so agents are testable without network/keys. |
| **Persist everything**     | Every phase transition writes run state; nothing is lost between steps.                                              |




### Tech Stack (MVP)


| Concern             | Choice                                   |
| ------------------- | ---------------------------------------- |
| Language            | Python 3.11+                             |
| LLM                 | Groq API (`groq` SDK)                    |
| Vector store        | ChromaDB (local, embedded)               |
| Embeddings          | `sentence-transformers/all-MiniLM-L6-v2` |
| Run state / history | SQLite (stdlib `sqlite3`)                |
| Data validation     | Pydantic v2                              |
| API                 | FastAPI + Uvicorn                        |
| CLI                 | `argparse` / `typer`                     |
| Concurrency         | `asyncio` (parallel agent fan-out)       |
| Testing             | `pytest`, `pytest-asyncio`               |
| Config              | `python-dotenv`                          |


---



## Phase Roadmap (at a glance)


| Phase | Name                           | Depends on | Outcome                                              |
| ----- | ------------------------------ | ---------- | ---------------------------------------------------- |
| 1     | Project Scaffolding & Config   | —          | Repo skeleton, deps, env loading                     |
| 2     | Data Contracts (Models)        | 1          | Typed Pydantic schemas for all contracts             |
| 3     | Storage Layer                  | 1, 2       | SQLite run store + artifact store + trip history     |
| 4     | LLM Layer (Groq)               | 1, 2       | GroqClient, model router, prompts, retry + RPM/TPM pacing |
| 5     | RAG Layer                      | 1, 2, 3    | Chunker, embedder, ingest pipeline, retriever        |
| 6     | Knowledge Base Seeding         | 5          | Curated docs + ingestion script populates ChromaDB   |
| 7     | Agent Base & Specialist Agents | 2, 4, 5    | Research, Logistics, Budget agents                   |
| 8     | Review Agent                   | 2, 4, 7    | Quality-gate validation                              |
| 9     | Orchestrator                   | 3, 4, 7, 8 | Parse → parallel delegate → synthesize → review loop |
| 10    | Output Formatter               | 2, 9       | Markdown/JSON rendering of final itinerary           |
| 11    | API + CLI Gateway              | 9, 10      | FastAPI routes + CLI entrypoint                      |
| 12    | Web UI                         | 10, 11     | Browser front-end: submit request, view itinerary    |
| 13    | Deployment                     | 11, 12     | Dockerized, config-driven, hostable build            |
| 14    | Testing & Edge Cases           | all        | Unit + integration tests, edge-case handling         |
| 15    | Docs & Demo Polish             | all        | README, sample run, success-criteria checklist       |


---



## Phase 1 — Project Scaffolding & Configuration

**Goal:** Establish the repo structure from architecture §8 and a working configuration/dependency setup.

### Deliverables

- Directory tree exactly as in architecture §8 (`src/`, `data/`, `scripts/`, `tests/`).
- `requirements.txt` pinned to working versions.
- `.env` loading via a central `config.py`.
- `.gitignore` (excludes `.env`, `data/chroma/`, `*.db`, `__pycache__/`, `.pytest_cache/`).



### Files to create

```
src/config.py
requirements.txt
.gitignore
main.py                      # placeholder entrypoint
src/__init__.py (+ package __init__.py in each subpackage)
```



### `src/config.py` responsibilities

- Load `.env` via `python-dotenv`.
- Expose typed settings: `GROQ_API_KEY`, `GROQ_MODEL_ORCHESTRATOR`, `GROQ_MODEL_FAST`, `GROQ_MAX_RETRIES`, `GROQ_TIMEOUT_SECONDS`.
- Expose paths: `DATA_DIR`, `CHROMA_DIR`, `RUNS_DB`, `TRIPS_DB`, `KNOWLEDGE_DIR`, `ARTIFACTS_DIR`.
- Constants: `TOP_K=5`, `CHUNK_SIZE=500`, `CHUNK_OVERLAP=50`, `MAX_REVISIONS=2`.
- Fail fast with a clear message if `GROQ_API_KEY` is missing (only when LLM actually needed).



### `requirements.txt` (initial)

```
groq
chromadb
sentence-transformers
pydantic>=2
fastapi
uvicorn[standard]
python-dotenv
typer
pytest
pytest-asyncio
httpx
```



### Acceptance criteria

- [ ] `pip install -r requirements.txt` succeeds in a fresh venv.
- [ ] `python -c "from src.config import settings; print(settings)"` prints resolved config without error.
- [ ] All `data/` subfolders auto-create on first access.

---



## Phase 2 — Data Contracts (Pydantic Models)

**Goal:** Encode every schema from architecture §4 as Pydantic models. Agents and storage depend on these.

### Files to create

```
src/models/constraints.py     # Constraints, Preferences, TravelerProfile
src/models/recommendation.py  # Recommendation, priority/category enums
src/models/itinerary.py       # Activity, MealSuggestion, ItineraryDay, Itinerary
src/models/budget.py          # BudgetCategory, BudgetSummary, CostFlag, Alternative
src/models/logistics.py       # CitySplit, StayArea, TransportLeg, DayOrder, LogisticsOutput
src/models/destination.py     # CityNeighborhood, DestinationOutput
src/models/review.py          # CheckItem, Correction, ReviewResult
src/models/rag_metadata.py    # RAGMetadata, RAGSource
src/models/run.py             # PlanningRun, RunStatus enum, LLMCallLogEntry, TripRecord
```



### Key models (mirror architecture §4)

- `Constraints` — §4.1 (with defaults: `currency="USD"`, optional `traveler_profile`).
- `Recommendation` — §4.2 (enum categories, `priority`, `source_chunk_id`).
- `ItineraryDay` / `Itinerary` — §4.3 (morning/afternoon/evening lists, notes).
- `BudgetSummary` — §4.4 (breakdown with ranges, `status` enum, `overage`).
- `RAGMetadata` / `RAGSource` — §4.5.
- `PlanningRun` — mirrors Run State Schema (§2.3) including `status`, `agent_outputs`, `llm_call_log`, `revision_count`, `error`.
- `RunStatus` enum: `parsing | delegating | synthesizing | reviewing | approved | needs_revision | failed`.



### Acceptance criteria

- [ ] All models importable; enums cover exactly the architecture-listed values.
- [ ] Round-trip test: model → `.model_dump_json()` → `.model_validate_json()` is lossless.
- [ ] Example fixtures (the Japan trip) validate against `Constraints`.

---



## Phase 3 — Storage Layer

**Goal:** Persist the full run lifecycle (architecture §2.3). This is a dependency for Orchestrator and agents.

### Files to create

```
src/storage/run_store.py       # RunStore: create/get/update PlanningRun in SQLite
src/storage/artifact_store.py  # ArtifactStore: source docs, chunks, index manifests, knowledge_version
src/storage/trip_history.py    # TripHistory: optional approved-itinerary persistence
src/storage/db.py              # connection helper + schema bootstrap
```



### `RunStore` API

```python
class RunStore:
    def create(self, raw_request: str) -> PlanningRun          # status=parsing
    def get(self, run_id: str) -> PlanningRun
    def update_status(self, run_id: str, status: RunStatus) -> None
    def save_constraints(self, run_id: str, c: Constraints) -> None
    def save_agent_output(self, run_id: str, agent: str, output: dict) -> None
    def append_llm_log(self, run_id: str, entry: LLMCallLogEntry) -> None
    def save_draft(self, run_id: str, draft: Itinerary) -> None
    def save_review(self, run_id: str, review: ReviewResult) -> None
    def finalize(self, run_id: str, final: Itinerary) -> None
    def mark_failed(self, run_id: str, error: str) -> None
```



### Design notes

- Store `PlanningRun` as a single JSON blob column keyed by `run_id`, plus indexed columns (`status`, `created_at`, `updated_at`) for querying. Keeps schema simple while matching the nested run schema.
- `updated_at` refreshed on every write.
- Handle **storage write failure** edge case (architecture §6): catch write errors, log, allow the run to continue in-memory, set a `degraded_persistence` flag.



### Persistence points (architecture §2.3 table) — implement each write hook.



### Acceptance criteria

- [ ] `runs.db` and `trips.db` auto-create with correct schema.
- [ ] Create → update through all statuses → get returns consistent object.
- [ ] Concurrent writes from parallel agents (Phase 9) don't corrupt state (use short-lived connections / WAL mode).

---



## Phase 4 — LLM Layer (Groq)

**Goal:** Single shared inference interface for all agents (architecture §2.1), designed around Groq’s free-tier quotas for the primary model.

### Files to create

```
src/llm/groq_client.py    # GroqClient.complete(...)
src/llm/model_router.py   # agent -> model mapping
src/llm/retry.py          # exponential backoff + Retry-After respect
src/llm/rate_limit.py     # client-side RPM/TPM pacing (optional but recommended)
src/llm/logger.py         # per-call token/latency logging -> RunStore
src/llm/response.py       # LLMResponse dataclass
src/llm/prompts/          # versioned system prompts per agent
    __init__.py
    orchestrator.py       # parse + synthesize prompts
    destination.py
    logistics.py
    budget.py
    review.py
```



### Groq quotas (research — `llama-3.3-70b-versatile`)

These are the binding limits for Phase 4 / MVP (Groq free tier for the primary model):


| Limit | Value | Implication for TravelAgent |
| ----- | ----- | --------------------------- |
| **Requests per minute (RPM)** | 30 | A full plan is ~6–8 LLM calls (parse + 3 specialists + synthesize + review + optional revision). RPM alone usually allows several plans/min, but **do not fire unbounded parallel bursts** without pacing. |
| **Requests per day (RPD)** | 1,000 | Comfortable for demo/dev (~100+ full plans/day). Still track usage so a stuck retry loop cannot burn the daily budget. |
| **Tokens per minute (TPM)** | 12,000 | **Primary bottleneck.** Prompt + completion must stay lean; RAG context + JSON schemas add up fast. Cap `max_tokens` and trim injected chunks. |
| **Tokens per day (TPD)** | 100,000 | Roughly **~8–15 full planning runs/day** depending on prompt size. Prefer the fast model for logistics/budget to preserve TPD for 70b reasoning. |

> **Note:** Quotas above are researched for **`llama-3.3-70b-versatile`**. The fast model (`llama-3.1-8b-instant`) is used for logistics/budget and typically has a higher ceiling; treat 70b quotas as the design budget for orchestration, research, and review. If Groq returns different limits for the account, trust the API headers over this table.



### Design constraints derived from quotas

1. **TPM-first budgeting** — Assume ~1.5–2.5k tokens per 70b call (system + user + RAG top-k + completion). At 12k TPM, that is roughly **4–8 sequential 70b calls/minute**. Keep RAG `top-k` small (default 5 or lower if prompts blow budget) and set conservative `max_tokens` per agent (e.g. 1k–2k for structured JSON).
2. **Prefer fast model where quality allows** — Route logistics + budget to `GROQ_MODEL_FAST` so 70b RPM/TPM/TPD are reserved for parse, research, synthesize, and review.
3. **Pace, don’t only retry** — Client-side spacing (or a simple token-bucket keyed by model) should aim to stay under 30 RPM / 12k TPM *before* hitting 429. Retries remain the safety net, not the primary throttle.
4. **Respect `Retry-After` on 429** — On rate-limit responses, sleep for the header value when present; otherwise exponential backoff. Cap at `GROQ_MAX_RETRIES` (default 3), then persist a clear error on the run (`failed` / rate-limit exhausted).
5. **Parallel fan-out caution** — Phase 9 may run research/logistics/budget concurrently. That is fine if mixed models, but **do not start three 70b calls at once**. If research is the only 70b specialist in the fan-out, parallel 8b calls are acceptable; if any path upgrades logistics/budget to 70b, serialize those calls.
6. **Daily headroom for demos** — At 100k TPD, one failed/retry-heavy plan can cost almost as much as a successful one. Log cumulative prompt+completion tokens per run and surface them in the LLM call log so demos can stay within budget.
7. **Fail closed on missing key** — Same as Phase 1: no silent fallback to another provider in MVP.



### `GroqClient.complete` (architecture §2.1 interface)

```python
def complete(
    agent: str,
    system_prompt: str,
    user_prompt: str,
    context: list[dict] | None = None,   # RAG chunks
    response_format: str = "json",
) -> LLMResponse
```

- Injects `context` chunks into the prompt when provided (truncate / drop lowest-score chunks if estimated prompt tokens would blow a per-call budget).
- Routes model via `ModelRouter` (orchestrator/research/review → 70b; logistics/budget → 8b-instant).
- Applies client-side rate pacing against researched RPM/TPM ceilings (configurable; defaults sized to the 70b table above).
- Wraps call in retry handler: retry on rate-limit (429) / timeout; honor `Retry-After`; exponential backoff; max `GROQ_MAX_RETRIES`.
- Requests JSON output and validates/parses it; on parse failure, one repair retry (**counts against RPM/TPM** — keep repair prompts short).
- Sets explicit `max_tokens` per agent role so completion cannot alone consume a large fraction of the 12k TPM window.
- Logs `{agent, model, prompt_tokens, completion_tokens, latency_ms, retried}` to the run's `llm_call_log`.



### Model Router mapping


| Agent                          | Env var                   | Default                   | Why |
| ------------------------------ | ------------------------- | ------------------------- | --- |
| orchestrator, research, review | `GROQ_MODEL_ORCHESTRATOR` | `llama-3.3-70b-versatile` | Reasoning quality; operate inside 30 RPM / 12k TPM / 100k TPD |
| logistics, budget              | `GROQ_MODEL_FAST`         | `llama-3.1-8b-instant`    | Structured / numeric tasks; protects 70b daily token budget |




### Prompt strategy

- Each prompt module exposes a `SYSTEM_PROMPT` (versioned string) and a `build_user_prompt(...)` helper.
- System prompts instruct the model to return **strict JSON** matching the agent's output contract (Phase 2 model schema embedded in the prompt).
- Keep schemas and few-shots **minimal** — every extra instruction token competes with the 12k TPM / 100k TPD caps.
- Prefer concise RAG snippets over dumping full docs; cite source ids rather than repeating long passages.



### Edge cases (architecture §6)

- **Groq rate limit (429 / TPM)** → wait `Retry-After` or exponential backoff (max `GROQ_MAX_RETRIES`); persist error if all fail. Distinguish “minute window exhausted” (retry soon) vs “day quota exhausted” (fail fast with a clear message — retries will not help until reset).
- **Token budget pressure** → if a single call’s estimated input is oversized, shrink RAG context first, then shorten the user prompt; never silently drop hard constraints.
- Provide a `MockGroqClient` (in `tests/`) returning canned JSON for offline testing (no network, no quota burn).



### Acceptance criteria

- [ ] `GroqClient.complete(agent="orchestrator", ...)` returns parsed JSON + usage stats (live, with key).
- [ ] Retry triggers on simulated 429; honors `Retry-After` when present; raises after max retries with a persisted run error.
- [ ] Client documents / enforces design budgets aligned with **30 RPM, 1k RPD, 12k TPM, 100k TPD** for `llama-3.3-70b-versatile`.
- [ ] Router returns correct model per agent (70b vs fast).
- [ ] Per-call logs include token counts so a full plan’s spend against TPM/TPD is observable.
- [ ] LLM call log entries land in the run state.

---



## Phase 5 — RAG Layer

**Goal:** Ground agents in curated knowledge (architecture §2.2). Ingestion (offline) + retrieval (runtime).

### Files to create

```
src/rag/chunker.py     # ~500-token chunks, 50 overlap, attach metadata
src/rag/embedder.py    # sentence-transformers wrapper (all-MiniLM-L6-v2)
src/rag/ingest.py      # load -> chunk -> embed -> index into ChromaDB collections
src/rag/retriever.py   # Retriever.retrieve(collections, query, k) -> chunks + RAGMetadata
scripts/ingest_knowledge.py   # CLI wrapper around ingest.py
```



### Collections (architecture §2.2 table)

`destinations`, `hidden_gems`, `logistics`, `budget`, `reviews_snippets`.

### Ingestion flow (architecture §2.2)

1. Load markdown/JSON from `data/knowledge/<collection>/`.
2. Chunk (~500 tokens, 50 overlap) with metadata `{city, category, source, collection}`.
3. Embed via Embedding Service.
4. Index vectors + metadata into ChromaDB (one collection per KB collection).
5. Write a `knowledge_version` (e.g., `2026-07-13-v1`) + build manifest to Artifact Store.



### Retriever API

```python
class Retriever:
    def retrieve(
        self, collections: list[str], query: str, k: int = 5,
    ) -> tuple[list[Chunk], RAGMetadata]
```

- Embeds query, similarity-searches the named collections, returns top-k with scores.
- Builds `RAGMetadata` (`collections_queried`, `chunks_retrieved`, `knowledge_version`, `sources[]`).
- **RAG returns no results** edge case: return empty chunks + `chunks_retrieved=0` so agents fall back to parametric knowledge and flag it.



### Acceptance criteria

- [ ] Chunker produces overlapping chunks with correct metadata.
- [ ] Embedder returns fixed-dim vectors; model downloads/caches once.
- [ ] `retrieve()` returns top-k chunks with scores and populated `RAGMetadata`.
- [ ] Empty-collection query returns `chunks_retrieved=0` gracefully.

---



## Phase 6 — Knowledge Base Seeding

**Goal:** Provide enough curated content for a compelling demo (Japan: Tokyo + Kyoto), extensible to other destinations.

### Deliverables

```
data/knowledge/destinations/tokyo.md
data/knowledge/destinations/kyoto.md
data/knowledge/hidden_gems/tokyo.md, kyoto.md
data/knowledge/logistics/japan_intercity.md, tokyo_transit.md, kyoto_transit.md
data/knowledge/budget/japan_costs.md          # hotel ranges, food/activity bands, FX
data/knowledge/reviews_snippets/*.md
```



### Content guidance

- Neighborhood profiles with pros/cons, crowd levels, best times (feeds Research crowd-avoidance heuristics).
- Hidden gems with "why it's a gem" + off-peak windows.
- Logistics: Shinkansen times, city-split rationales, stay-area commute notes.
- Budget: hotel price ranges by area/tier, food/activity cost bands, approximate FX.



### Acceptance criteria

- [ ] `python scripts/ingest_knowledge.py` indexes all collections without error.
- [ ] `knowledge_version` recorded in Artifact Store.
- [ ] Sanity query (`"quiet temples Kyoto"`) returns relevant chunks with scores > threshold.

---



## Phase 7 — Agent Base & Specialist Agents

**Goal:** Implement the three parallel specialists (architecture §3.2–3.4) on a shared base.

### Files to create

```
src/agents/base.py         # BaseAgent: wires GroqClient + Retriever + RunStore
src/agents/destination.py  # DestinationResearchAgent
src/agents/logistics.py    # LogisticsAgent
src/agents/budget.py        # BudgetAgent
```



### `BaseAgent` shape

```python
class BaseAgent:
    name: str
    rag_collections: list[str]
    def __init__(self, llm: GroqClient, retriever: Retriever, store: RunStore): ...
    async def run(self, run_id: str, brief: dict) -> BaseModel:
        # 1. RAG retrieve (if collections defined)
        # 2. Groq complete with context
        # 3. validate output against agent's Pydantic model
        # 4. persist agent output + rag sources + llm log
```



### Per-agent specifics


| Agent                | RAG collections               | Input contract | Output model        | Notable logic                                              |
| -------------------- | ----------------------------- | -------------- | ------------------- | ---------------------------------------------------------- |
| Destination Research | `destinations`, `hidden_gems` | §3.2           | `DestinationOutput` | crowd-avoidance heuristics; `priority_labels`              |
| Logistics            | `logistics`                   | §3.3           | `LogisticsOutput`   | city split, day sequence, buffers, ≤2 fixed activities/day |
| Budget               | `budget`                      | §3.4           | `BudgetSummary`     | category breakdown, overbudget protocol, alternatives      |


- **Budget overbudget protocol** (architecture §3.4/§6): never silently exceed; produce trade-offs ranked by least experience-impact; ≥2 alternatives per flagged category.
- Each agent attaches `rag_context` to output; sets `chunks_retrieved=0` fallback flag when RAG empty.



### Acceptance criteria

- [ ] Each agent runs end-to-end against `MockGroqClient` and a seeded ChromaDB.
- [ ] Outputs validate against their Pydantic models.
- [ ] `rag_context.sources[]` reference real chunk IDs.
- [ ] Agent output + LLM log persisted to run state.

---



## Phase 8 — Review Agent (Quality Gate)

**Goal:** Validation checkpoint (architecture §3.5). Groq-only, no RAG.

### Files to create

```
src/agents/review.py       # ReviewAgent
```



### Logic

- Loads draft itinerary, budget, logistics, constraints from run state.
- Runs the **8-point validation checklist** (architecture §3.5): day count, city coverage, budget compliance, preference alignment, avoidance compliance, travel-time realism, completeness, source grounding.
- Returns `ReviewResult` with `verdict` (`PASS` | `NEEDS_REVISION`), `checklist[]`, `corrections[]`, and `approved_itinerary` (only on PASS).
- Persists verdict to run state.



### Acceptance criteria

- [ ] Valid draft → `PASS` with all checklist items passing.
- [ ] Draft violating a constraint (e.g., missing a required city) → `NEEDS_REVISION` with specific `corrections[]`.
- [ ] Review result persisted.

---



## Phase 9 — Orchestrator

**Goal:** Own the full lifecycle: parse → parallel delegate → synthesize → review loop → finalize (architecture §3.1, §5).

### Files to create

```
src/orchestrator/parser.py        # NL request -> Constraints (via Groq)
src/orchestrator/synthesizer.py   # merge agent outputs -> draft Itinerary (via Groq)
src/orchestrator/orchestrator.py  # state machine + coordination
```



### State machine (architecture §3.1)

`Parsing → Delegating → Awaiting → Synthesizing → Reviewing → (Synthesizing on FAIL | Finalizing on PASS) → Done`

### Orchestrator flow

1. **Parse & Normalize** — `parser.py` extracts `Constraints` from raw text; persist; `status=delegating`.
2. **Delegate (parallel)** — fan out Research, Logistics, Budget via `asyncio.gather`; each persists its own output; `status` transitions through `delegating → awaiting`.
  - Feed Research output (`candidate_places`, `activities`) and Logistics output (`city_split`, `transport_choices`) into Budget where available; per architecture §5.2 the initial parallel run uses only parsed constraints, and cross-agent dependencies are resolved in synthesis.
3. **Synthesize** — `synthesizer.py` merges outputs into a draft `Itinerary`, applying the **conflict-resolution priority** (hard constraints > avoidances > feasibility > experience quality); `status=reviewing`.
4. **Review loop** — submit to Review Agent. On `NEEDS_REVISION`, apply corrections and re-synthesize. **Max 2 revision cycles** (architecture §5.3); after cycle 2 return best-effort with `partially_validated` flag + remaining issues.
5. **Finalize** — persist `final_itinerary`, `status=approved`; optional Trip History entry.



### Edge cases wired here (architecture §6)

- No dates → season-agnostic (pass through to agents via constraints).
- Single city → skip inter-city logistics.
- Conflicting preferences → apply priority order, flag conflict.
- Budget ambiguity → per-person assumption labeled.



### Acceptance criteria

- [ ] End-to-end run on the Japan example produces a persisted `PlanningRun` reaching `approved`.
- [ ] Parallel agents demonstrably run concurrently (log timestamps overlap).
- [ ] Forced review failure triggers exactly one revision, then re-passes (or hits the 2-cycle cap with `partially_validated`).
- [ ] Conflict-resolution priority observable in synthesis output.

---



## Phase 10 — Output Formatter

**Goal:** Render the final `Itinerary` for humans and machines (architecture §9.3).

### Files to create

```
src/formatter/itinerary_formatter.py   # to_markdown(itinerary), to_json(itinerary)
```



### Deliverables

- **Markdown** — day-by-day (morning/afternoon/evening), stay areas, inter-city logistics, food, hidden gems, budget breakdown with flags/alternatives, crowd-avoidance notes.
- **JSON** — the raw validated `Itinerary` + budget/logistics summaries.
- (Stretch, per §9.3) PDF and `.ics` adapters left as extension stubs.



### Acceptance criteria

- [ ] Markdown output is readable and includes every required section from context.md "Desired Output".
- [ ] JSON output validates against the `Itinerary` model.

---



## Phase 11 — API + CLI Gateway

**Goal:** User-facing entry points (architecture §1.2, §5.1).

### Files to create

```
src/api/routes.py     # POST /plan, GET /runs/{run_id}
src/api/schemas.py    # request/response DTOs
main.py               # CLI: `python main.py "Plan a 5-day trip..."`
```



### Endpoints


| Method | Path             | Purpose                                                                |
| ------ | ---------------- | ---------------------------------------------------------------------- |
| `POST` | `/plan`          | Body `{request: str}` → starts run, returns `run_id` + final itinerary |
| `GET`  | `/runs/{run_id}` | Fetch persisted run state / status                                     |
| `GET`  | `/health`        | Liveness                                                               |




### CLI

- `python main.py "Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. Love food and temples, hate crowds."`
- Prints the Markdown itinerary; `--json` flag for JSON; `--run-id` to fetch an existing run.



### Acceptance criteria

- [ ] `uvicorn src.api.routes:app` serves `/plan` and returns an itinerary for the Japan request.
- [ ] CLI prints a coherent day-by-day plan.
- [ ] `GET /runs/{run_id}` returns the persisted state.

---



## Phase 12 — Web UI

**Goal:** A simple, modern browser front-end so a user can submit a natural-language request and view the generated itinerary without the CLI or raw API. Consumes the Phase 11 API.

### Approach

- **Stack:** React + Vite + TypeScript, styled with Tailwind CSS (lightweight SPA served separately from the API). A minimal server-rendered Jinja2 template served by FastAPI is an acceptable lower-effort alternative if a full SPA is out of scope.
- Talks to the existing `POST /plan` and `GET /runs/{run_id}` endpoints — no new business logic in the UI.
- Enable CORS on the FastAPI app for the UI origin (add to Phase 11 `routes.py`).



### Files to create

```
web/
    index.html
    package.json
    vite.config.ts
    tailwind.config.js
    src/
        main.tsx
        App.tsx
        api/client.ts          # typed fetch wrappers for /plan, /runs/{id}
        components/
            RequestForm.tsx    # free-text prompt + optional structured hints
            RunStatus.tsx      # live status: parsing → ... → approved
            ItineraryView.tsx  # day-by-day cards (morning/afternoon/evening)
            BudgetPanel.tsx    # breakdown, flags, alternatives
            LogisticsPanel.tsx # city split, stay areas, transport legs
            SourcesBadge.tsx   # RAG chunk_id traceability display
```



### UI features

- **Request screen:** single prompt box pre-filled with the Japan example; optional fields (budget, cities, days) that just augment the prompt.
- **Progress view:** poll `GET /runs/{run_id}` and show the Orchestrator status transitions (parsing → delegating → synthesizing → reviewing → approved).
- **Itinerary view:** day-by-day cards, stay areas, inter-city logistics, budget breakdown with flags/alternatives, crowd-avoidance notes, and RAG source badges.
- **Revision indicator:** surface `partially_validated` flag + remaining review issues when present.
- **Error states:** friendly messaging for failed / degraded runs.



### Acceptance criteria

- [ ] `npm run dev` serves the UI; submitting the Japan request renders a full itinerary from the live API.
- [ ] Status view reflects real run-state transitions from `GET /runs/{run_id}`.
- [ ] Budget flags, alternatives, and RAG sources are visible in the UI.
- [ ] Works against the deployed API (Phase 13) with configurable base URL.

---



## Phase 13 — Deployment

**Goal:** Package the API (and UI) into a reproducible, hostable build with config-driven secrets and persisted data.

### Deliverables

```
Dockerfile                 # API image (Python + deps + app)
web/Dockerfile             # UI image (build static assets, serve via nginx)  [if SPA]
docker-compose.yml         # api + web + shared data volume
.dockerignore
deploy/
    README.md              # host-specific steps (Render/Railway/Fly.io/VPS)
    env.production.example  # required env vars for prod
```



### Design notes

- **Config-driven:** all secrets/models via env (`GROQ_API_KEY`, model overrides, timeouts) — never baked into the image.
- **Persistent volumes:** mount `data/` (SQLite DBs, `data/chroma/`, artifacts) so runs and the vector index survive restarts.
- **Knowledge ingestion:** run `scripts/ingest_knowledge.py` as a one-off container/entrypoint step (or build-time) so ChromaDB is populated before serving.
- **Embeddings model:** pre-download `all-MiniLM-L6-v2` during image build to avoid cold-start downloads.
- **Process:** `uvicorn` behind the container; UI served as static assets (nginx) or via the FastAPI static mount for the simple-template variant.
- **Health & readiness:** wire `GET /health` (Phase 11) into container healthcheck.
- **Prod hardening:** restrict CORS to the deployed UI origin; set sane worker count; structured logging for the LLM call log.



### Suggested hosting (MVP)

- Single-VM or PaaS (Render / Railway / Fly.io) running `docker-compose`, or two services (api + web) with a shared volume. Documented in `deploy/README.md`.



### Acceptance criteria

- [ ] `docker compose up` starts API + UI locally; the Japan request works end-to-end in the browser.
- [ ] Data (runs.db, trips.db, chroma) persists across `docker compose down/up`.
- [ ] No secrets in the image; all config via env.
- [ ] Documented deploy path to at least one host with `/health` passing.

---



## Phase 14 — Testing & Edge Cases

**Goal:** Confidence + explicit edge-case coverage (architecture §6).

### Test layout

```
tests/
    conftest.py               # fixtures: MockGroqClient, temp DBs, seeded Chroma
    test_models.py            # contract round-trips
    test_run_store.py         # persistence lifecycle
    test_groq_client.py       # routing, retry, logging (mocked)
    test_retriever.py         # top-k, empty-result fallback
    test_agents.py            # each specialist against mocks
    test_review.py            # PASS / NEEDS_REVISION paths
    test_orchestrator.py      # full pipeline (mocked LLM), revision loop, parallelism
    test_edge_cases.py        # §6 scenarios
    test_api.py               # httpx client against FastAPI app
```



### Edge cases to assert (architecture §6)

No dates · crowd-avoidance + famous site · budget ambiguity (per-person) · pace ambiguity · over budget (trade-offs, never silent) · single city (skip inter-city) · conflicting preferences (priority order) · RAG empty (fallback flag) · Groq rate limit (retry then persist error) · storage write failure (`degraded_persistence`).

### Acceptance criteria

- [ ] `pytest` green; no network required (Groq + embeddings mocked/cached).
- [ ] Each §6 edge case has a dedicated passing test.
- [ ] One integration test runs the full Orchestrator pipeline with mocks.

---



## Phase 15 — Docs & Demo Polish

**Goal:** Make the project easy to run and evaluate against architecture §10 success criteria.

### Deliverables

- `README.md`: setup, `.env`, ingest command, run command (CLI + API + UI), deployment link, architecture overview link.
- A committed sample run output (Japan example) as a demo artifact.
- Success-criteria checklist (architecture §10) verified and ticked.



### Acceptance criteria (maps to architecture §10)

- [ ] Plan is coherent and day-by-day.
- [ ] All requested cities appear within the day count.
- [ ] Stay areas + inter-city logistics present.
- [ ] Preferences (food, temples) prominent.
- [ ] Crowd-avoidance tactics concrete.
- [ ] Budget breakdown with flags + alternatives.
- [ ] Review checklist passes or explains revisions.
- [ ] Clean agent boundaries; no overlap.
- [ ] Parallel execution reduces latency vs sequential.
- [ ] Recommendations grounded in RAG with `chunk_id` traceability.
- [ ] All agent calls routed through Groq layer with logged token usage.
- [ ] Every run persisted with full agent output history.

---



## Dependency Graph

```mermaid
graph TD
    P1[1. Scaffolding] --> P2[2. Models]
    P1 --> P3[3. Storage]
    P2 --> P3
    P2 --> P4[4. LLM Layer]
    P1 --> P4
    P2 --> P5[5. RAG Layer]
    P3 --> P5
    P5 --> P6[6. KB Seeding]
    P4 --> P7[7. Specialist Agents]
    P5 --> P7
    P2 --> P7
    P7 --> P8[8. Review Agent]
    P4 --> P8
    P3 --> P9[9. Orchestrator]
    P7 --> P9
    P8 --> P9
    P9 --> P10[10. Formatter]
    P9 --> P11[11. API + CLI]
    P10 --> P11
    P11 --> P12[12. Web UI]
    P10 --> P12
    P11 --> P13[13. Deployment]
    P12 --> P13
    P13 --> P14[14. Testing]
    P14 --> P15[15. Docs & Demo]
```



---



## Suggested Milestones


| Milestone                   | Phases | Definition of Done                                                           |
| --------------------------- | ------ | ---------------------------------------------------------------------------- |
| **M1 — Infra ready**        | 1–4    | Config, models, storage, and a live Groq call all work.                      |
| **M2 — Knowledge ready**    | 5–6    | RAG retrieval returns grounded chunks for the Japan KB.                      |
| **M3 — Agents ready**       | 7–8    | All four domain agents produce valid, persisted outputs.                     |
| **M4 — End-to-end**         | 9–11   | One command turns the Japan request into a reviewed itinerary via CLI + API. |
| **M5 — Usable & deployed**  | 12–13  | Web UI renders itineraries; app runs from a Dockerized, hostable build.      |
| **M6 — Hardened & shipped** | 14–15  | Tests green, edge cases covered, README + demo done.                         |


---

*This plan is the authoritative build sequence for the TravelAgent system. It should be updated as phases complete. For the system design it implements, see [architecture.md](file:///Users/aayush/Documents/TravelAgent/Docs/architecture.md).*