# TravelAgent — System Architecture

> Derived from [context.md](file:///Users/aayush/Documents/TravelAgent/Docs/context.md) and [Problem.md](file:///Users/aayush/Documents/TravelAgent/Docs/Problem.md)

---

## 1. System Overview

The **AI Travel Planner** is a multi-agent system that transforms a short, natural-language travel request into a comprehensive day-by-day itinerary. The architecture prioritizes **agent specialization**, **parallel execution**, **grounded knowledge via RAG**, and **quality validation** over monolithic generation.

### 1.1 Design Philosophy

| Principle | Description |
|---|---|
| **Separation of Concerns** | Each agent owns a single domain (research, logistics, budget, review). No agent has overlapping responsibilities. |
| **Parallelism by Default** | Independent agents (Research, Logistics, Budget) run concurrently to minimize latency. |
| **Quality Gate** | A dedicated Review Agent validates every plan before delivery — the system never outputs an unchecked itinerary. |
| **Grounded Knowledge** | Agents retrieve from a curated travel knowledge base (RAG) before reasoning — reducing hallucinated venues and prices. |
| **Shared LLM Backbone** | All agents use a single **Groq** LLM layer for fast, consistent inference with centralized prompt and retry handling. |
| **Persistent Run State** | Every planning run is stored so runs can be resumed, debugged, audited, and compared. |
| **Pragmatic Scope** | The system demonstrates multi-agent collaboration; it does not aim for production-grade booking or real-time pricing. |

### 1.2 High-Level Architecture Diagram

```mermaid
graph TD
    U["User Request (Natural Language)"] --> API["API / CLI Gateway"]
    API --> O["Orchestrator Agent"]

    subgraph Agents["Agent Layer"]
        O
        DR["Destination Research Agent"]
        LA["Logistics Agent"]
        BA["Budget Agent"]
        RA["Review Agent"]
    end

    subgraph LLM["LLM Layer (Groq)"]
        GC["Groq Client"]
        PM["Prompt Manager"]
        GC --- PM
    end

    subgraph RAG["Knowledge / RAG Layer"]
        RET["Retriever"]
        EMB["Embedding Service"]
        VS[("Vector Store")]
        KB[("Curated Knowledge Base")]
        RET --> EMB
        RET --> VS
        KB --> VS
    end

    subgraph Storage["Storage Layer"]
        RS[("Run State Store")]
        AS[("Artifact Store")]
        TH[("Trip History")]
    end

    O -->|"Task Briefs"| DR
    O -->|"Task Briefs"| LA
    O -->|"Task Briefs"| BA
    DR -->|"Recommendations"| O
    LA -->|"Feasibility Plan"| O
    BA -->|"Budget Breakdown"| O
    O -->|"Draft Itinerary"| RA
    RA -->|"Pass / Needs Revision"| O
    O -->|"Final Itinerary"| OUT["User Output"]

    DR & LA & BA & RA & O --> GC
    DR & LA & BA --> RET
    O & DR & LA & BA & RA --> RS
    KB --> AS

    style O fill:#6366f1,stroke:#4f46e5,color:#fff
    style DR fill:#0ea5e9,stroke:#0284c7,color:#fff
    style LA fill:#14b8a6,stroke:#0d9488,color:#fff
    style BA fill:#f59e0b,stroke:#d97706,color:#fff
    style RA fill:#ef4444,stroke:#dc2626,color:#fff
    style GC fill:#8b5cf6,stroke:#7c3aed,color:#fff
    style RET fill:#ec4899,stroke:#db2777,color:#fff
    style RS fill:#64748b,stroke:#475569,color:#fff
    style U fill:#334155,stroke:#1e293b,color:#fff
    style OUT fill:#22c55e,stroke:#16a34a,color:#fff
```

### 1.3 Layer Summary

| Layer | Technology (MVP) | Purpose |
|---|---|---|
| **Agent Layer** | Python agent modules | Domain-specific reasoning and task execution |
| **LLM Layer** | Groq API | Fast inference for all agents via a shared client |
| **Knowledge / RAG Layer** | ChromaDB + embeddings | Ground agents in curated travel data |
| **Storage Layer** | SQLite + JSON artifacts | Persist runs, agent outputs, and knowledge documents |

---

## 2. Infrastructure Layers

### 2.1 LLM Layer (Groq)

All agents share a centralized **Groq LLM Layer** rather than calling an LLM provider directly. This keeps prompts, models, retries, and observability consistent across the system.

#### Purpose

- Provide a **single inference interface** for every agent
- Route requests to **Groq** for low-latency generation
- Manage **system prompts**, **temperature**, **max tokens**, and **retry logic**
- Log token usage and latency per agent call

#### Architecture

```mermaid
graph LR
    subgraph Agents
        A1["Orchestrator"]
        A2["Research"]
        A3["Logistics"]
        A4["Budget"]
        A5["Review"]
    end

    subgraph GroqLLMLayer["LLM Layer"]
        CLIENT["GroqClient"]
        ROUTER["Model Router"]
        PROMPTS["Prompt Templates"]
        RETRY["Retry / Timeout Handler"]
        LOGGER["Call Logger"]
    end

    GROQ["Groq API"]

    A1 & A2 & A3 & A4 & A5 --> CLIENT
    CLIENT --> ROUTER
    CLIENT --> PROMPTS
    CLIENT --> RETRY
    CLIENT --> LOGGER
    ROUTER --> GROQ
```

#### Recommended Groq Models

| Agent | Suggested Model | Rationale |
|---|---|---|
| **Orchestrator** | `llama-3.3-70b-versatile` | Strong reasoning for parsing, synthesis, conflict resolution |
| **Destination Research** | `llama-3.3-70b-versatile` | Rich recommendations from RAG-augmented context |
| **Logistics** | `llama-3.1-8b-instant` | Fast structured sequencing; lower latency |
| **Budget** | `llama-3.1-8b-instant` | Numeric breakdowns and category math |
| **Review** | `llama-3.3-70b-versatile` | Careful constraint checking |

> Models are configurable via environment variables. The Model Router selects the right model per agent task.

#### GroqClient Interface

```python
class GroqClient:
    def complete(
        self,
        agent: str,              # "orchestrator" | "research" | ...
        system_prompt: str,
        user_prompt: str,
        context: list[dict] | None = None,   # optional RAG chunks
        response_format: str = "json",       # structured agent outputs
    ) -> LLMResponse: ...
```

#### Configuration

| Variable | Description | Example |
|---|---|---|
| `GROQ_API_KEY` | Groq API authentication | `gsk_...` |
| `GROQ_MODEL_ORCHESTRATOR` | Model for Orchestrator + Review | `llama-3.3-70b-versatile` |
| `GROQ_MODEL_FAST` | Model for Logistics + Budget | `llama-3.1-8b-instant` |
| `GROQ_MAX_RETRIES` | Retry count on transient failures | `3` |
| `GROQ_TIMEOUT_SECONDS` | Per-call timeout | `30` |

#### Responsibilities

| Component | Responsibility |
|---|---|
| **GroqClient** | Wraps the Groq SDK; exposes `complete()` to all agents |
| **Model Router** | Picks model per agent type (reasoning vs fast) |
| **Prompt Templates** | Versioned system prompts per agent |
| **Retry Handler** | Retries on rate limits / timeouts with exponential backoff |
| **Call Logger** | Records agent name, model, tokens, latency to Storage Layer |

---

### 2.2 Knowledge / RAG Layer

The **Knowledge / RAG Layer** grounds agent outputs in a curated travel knowledge base. Instead of relying solely on the LLM's parametric memory, agents retrieve relevant documents at runtime and inject them into Groq prompts.

#### Purpose

- Reduce hallucinated venues, prices, and transit details
- Provide consistent, citeable recommendations from curated data
- Enable domain updates without retraining — just re-index documents

#### Architecture

```mermaid
graph TD
    subgraph Ingestion["Ingestion Pipeline (offline)"]
        DOCS["Source Documents"] --> CHUNK["Chunker"]
        CHUNK --> EMBED["Embedding Service"]
        EMBED --> INDEX["Vector Indexer"]
        INDEX --> VS[("ChromaDB Vector Store")]
    end

    subgraph Retrieval["Retrieval Pipeline (runtime)"]
        QUERY["Agent Query"] --> QEMBED["Query Embedding"]
        QEMBED --> SEARCH["Similarity Search (top-k)"]
        VS --> SEARCH
        SEARCH --> RERANK["Optional Re-ranker"]
        RERANK --> CONTEXT["Retrieved Chunks"]
        CONTEXT --> PROMPT["Augmented Groq Prompt"]
    end

    style VS fill:#ec4899,stroke:#db2777,color:#fff
```

#### Knowledge Base Contents

| Collection | Document Types | Used By |
|---|---|---|
| `destinations` | City guides, neighborhood profiles, temple/food/nightlife lists | Destination Research |
| `hidden_gems` | Lesser-known spots, crowd-avoidance tips | Destination Research |
| `logistics` | Transit routes, city splits, stay-area commute notes | Logistics |
| `budget` | Hotel price ranges by area, food/activity cost bands, FX rates | Budget |
| `reviews_snippets` | Curated restaurant/venue summaries | Destination Research, Review |

#### Ingestion Flow

1. **Load** — Read markdown/JSON/PDF travel documents from `data/knowledge/`
2. **Chunk** — Split into ~500-token overlapping chunks with metadata (city, category, source)
3. **Embed** — Generate embeddings via Embedding Service
4. **Index** — Store vectors + metadata in ChromaDB
5. **Version** — Tag each index build with a `knowledge_version` stored in Artifact Store

#### Retrieval Flow (per agent call)

1. Agent builds a **retrieval query** from constraints (e.g., `"quiet temples Kyoto food neighborhoods"`)
2. Query is embedded and searched against the relevant collection(s)
3. Top-k chunks (default: `k=5`) are retrieved with metadata
4. Chunks are injected into the Groq prompt as `context`
5. Agent output includes `sources[]` referencing chunk IDs for traceability

#### Retrieval Query Examples

| Agent | Example Query |
|---|---|
| Destination Research | `"Tokyo food neighborhoods temples avoid crowds"` |
| Logistics | `"Tokyo Kyoto Shinkansen travel time city split 5 days"` |
| Budget | `"Tokyo hotel price range mid-range USD Kyoto accommodation"` |

#### Technology Choices (MVP)

| Component | Choice | Rationale |
|---|---|---|
| **Vector Store** | ChromaDB (local, embedded) | Zero-infra, Python-native, good for demo |
| **Embeddings** | `sentence-transformers/all-MiniLM-L6-v2` | Free, local, fast for MVP |
| **Chunk Size** | 500 tokens, 50-token overlap | Balance context vs precision |
| **Top-k** | 5 chunks per query | Enough context without blowing token budget |

#### RAG Output Metadata

Every agent output that used RAG should include:

```json
{
  "rag_context": {
    "collections_queried": ["destinations", "hidden_gems"],
    "chunks_retrieved": 5,
    "knowledge_version": "2026-07-08-v1",
    "sources": [
      { "chunk_id": "dest_tokyo_food_003", "title": "Tokyo Food Neighborhoods", "score": 0.87 }
    ]
  }
}
```

---

### 2.3 Storage Layer

The **Storage Layer** persists all run-time state, knowledge artifacts, and optional trip history. This replaces the previous stateless design and enables debugging, resumption, and auditability.

#### Purpose

- Persist the full lifecycle of each planning run
- Store agent outputs for inspection and replay
- Hold knowledge base source documents and index metadata
- Support optional trip history for returning users

#### Architecture

```mermaid
graph TD
    subgraph App["Application"]
        ORCH["Orchestrator"]
        AGENTS["Specialist Agents"]
        RAG["RAG Ingestion"]
    end

    subgraph StorageLayer["Storage Layer"]
        RS[("Run State Store\nSQLite")]
        AS[("Artifact Store\nJSON / Files")]
        VS[("Vector Store\nChromaDB")]
        TH[("Trip History\nSQLite")]
    end

    ORCH --> RS
    AGENTS --> RS
    RAG --> AS
    RAG --> VS
    ORCH --> TH

    style RS fill:#64748b,stroke:#475569,color:#fff
    style AS fill:#64748b,stroke:#475569,color:#fff
    style VS fill:#ec4899,stroke:#db2777,color:#fff
    style TH fill:#64748b,stroke:#475569,color:#fff
```

#### Storage Components

| Store | Technology | What It Holds |
|---|---|---|
| **Run State Store** | SQLite (`data/runs.db`) | Per-run state: constraints, agent outputs, draft, review, status |
| **Artifact Store** | File system (`data/knowledge/`, `data/artifacts/`) | Source documents, ingested chunks, index build manifests |
| **Vector Store** | ChromaDB (`data/chroma/`) | Embedded knowledge chunks for RAG retrieval |
| **Trip History** | SQLite (`data/trips.db`) | Approved itineraries keyed by `user_id` or session (optional) |

#### Run State Schema

```
PlanningRun {
    run_id               : uuid
    created_at           : datetime
    updated_at           : datetime
    status               : "parsing" | "delegating" | "synthesizing" | "reviewing" | "approved" | "needs_revision" | "failed"
    raw_request          : string
    constraints          : json
    agent_outputs {
        destination      : json | null
        logistics        : json | null
        budget           : json | null
        review           : json | null
    }
    rag_metadata         : json          // collections queried, knowledge_version
    llm_call_log         : json[]        // per-call tokens, model, latency
    draft_itinerary      : json | null
    final_itinerary      : json | null
    revision_count       : int            // max 2
    error                : string | null
}
```

#### Persistence Points

| Event | What Gets Stored |
|---|---|
| Request received | `raw_request`, `run_id`, `status= parsing` |
| Constraints parsed | `constraints`, `status= delegating` |
| Agent completes | `agent_outputs.<agent>`, RAG sources, LLM call log entry |
| Draft synthesized | `draft_itinerary`, `status= reviewing` |
| Review completes | `agent_outputs.review`, `status= approved \| needs_revision` |
| Run finalized | `final_itinerary`, `status= approved`, optional Trip History entry |

#### Trip History (Optional)

For demos with returning users:

```
TripRecord {
    trip_id        : uuid
    user_id        : string | null
    run_id         : uuid
    created_at     : datetime
    destination    : string
    cities         : string[]
    itinerary      : json
    budget_summary : json
}
```

---

## 3. Agent Architecture

> All agents call the **Groq LLM Layer** (§2.1) for inference. Research, Logistics, and Budget agents also query the **RAG Layer** (§2.2) before generating. All agents read/write run state via the **Storage Layer** (§2.3).

### 3.1 Orchestrator Agent (Coordinator)

The Orchestrator is the **single entry point** and the **only agent the user interacts with**. It owns the full lifecycle of a request.

#### Responsibilities

1. **Parse & Normalize** — Extract structured constraints from free-text input (via Groq).
2. **Delegate** — Fan out task briefs to specialist agents in parallel.
3. **Synthesize** — Merge agent outputs, resolve conflicts, and produce a unified draft itinerary.
4. **Coordinate Review** — Submit the draft to the Review Agent and handle revision cycles.
5. **Finalize** — Deliver the approved itinerary to the user.
6. **Persist** — Write run state at every phase transition.

#### Internal State Machine

```mermaid
stateDiagram-v2
    [*] --> Parsing: User request received
    Parsing --> Delegating: Constraints extracted
    Delegating --> Awaiting: Task briefs dispatched (parallel)
    Awaiting --> Synthesizing: All agent responses received
    Synthesizing --> Reviewing: Draft itinerary assembled
    Reviewing --> Synthesizing: Review FAIL (revision needed)
    Reviewing --> Finalizing: Review PASS
    Finalizing --> [*]: Itinerary delivered
```

#### Conflict Resolution Strategy

When agent outputs conflict, the Orchestrator applies this priority order:

1. **Hard constraints** (budget ceiling, day count, required cities) — non-negotiable.
2. **User avoidances** (e.g., "hate crowds") — override convenience.
3. **Feasibility** (logistics realism) — override experience quantity.
4. **Experience quality** — maximized within remaining room.

---

### 3.2 Destination Research Agent (Content Specialist)

#### Purpose
Identify the best-fitting experiences, neighborhoods, and hidden gems tailored to the traveler's preferences — **grounded in RAG-retrieved destination knowledge**.

#### LLM + RAG Usage

| Step | Layer | Action |
|---|---|---|
| 1 | RAG | Query `destinations` + `hidden_gems` collections |
| 2 | Groq | Generate recommendations from retrieved context |
| 3 | Storage | Persist output + `sources[]` to run state |

#### Input Contract

| Field | Type | Required | Description |
|---|---|---|---|
| `cities` | `string[]` | ✅ | Target cities |
| `total_days` | `int` | ✅ | Trip duration |
| `preferences.must_have` | `string[]` | ✅ | Non-negotiable interests (e.g., "food", "temples") |
| `preferences.nice_to_have` | `string[]` | ❌ | Bonus interests |
| `avoidances` | `string[]` | ❌ | Things to avoid (e.g., "crowds") |
| `season` | `string` | ❌ | Travel season/month |
| `traveler_profile` | `object` | ❌ | Solo/couple/family, pace, dietary needs |

#### Output Contract

| Field | Type | Description |
|---|---|---|
| `neighborhoods` | `CityNeighborhood[]` | Per-city neighborhood shortlists with pros/cons |
| `temples_shrines` | `Recommendation[]` | Including quieter alternatives |
| `food_areas` | `Recommendation[]` | Food streets, signature dishes, area-based picks |
| `nightlife` | `Recommendation[]` | Party places / restobars with vibe notes |
| `adventure` | `Recommendation[]` | City + nearby day-trip activities |
| `hidden_gems` | `Recommendation[]` | Less touristy experiences with "why it's a gem" |
| `priority_labels` | `Map<id, "must-do" \| "nice-to-have">` | Prioritization of all recommendations |
| `rag_context` | `RAGMetadata` | Retrieved sources and knowledge version |

#### Crowd-Avoidance Heuristics

- Recommend **early-morning** time slots for popular sites.
- Prefer **weekday** alternatives when flexibility exists.
- Surface **lesser-known** alternatives with similar appeal.
- Flag **off-peak hours** for each recommendation when available.

---

### 3.3 Logistics Agent (Feasibility & Flow)

#### Purpose
Transform a set of candidate experiences into a **realistic, efficient, day-ordered** itinerary — using RAG-retrieved transit and routing knowledge.

#### LLM + RAG Usage

| Step | Layer | Action |
|---|---|---|
| 1 | RAG | Query `logistics` collection (routes, city splits, stay areas) |
| 2 | Groq | Build day sequence and transport plan from context |
| 3 | Storage | Persist feasibility plan to run state |

#### Input Contract

| Field | Type | Required | Description |
|---|---|---|---|
| `cities` | `string[]` | ✅ | Ordered list of target cities |
| `total_days` | `int` | ✅ | Available days |
| `candidate_places` | `Recommendation[]` | ✅ | Raw recommendations from Research Agent |
| `avoidances` | `string[]` | ❌ | Affects time-of-day choices |

#### Output Contract

| Field | Type | Description |
|---|---|---|
| `city_split` | `CitySplit[]` | Nights per city with rationale (e.g., 3N Tokyo / 2N Kyoto) |
| `stay_areas` | `StayArea[]` | Recommended accommodation neighborhoods + commute implications |
| `intercity_transport` | `TransportLeg[]` | Mode, duration, estimated cost per leg |
| `day_sequence` | `DayOrder[]` | Ordered days minimizing backtracking |
| `buffer_notes` | `string[]` | Rest / transfer buffer recommendations |
| `rag_context` | `RAGMetadata` | Retrieved sources and knowledge version |

#### Key Heuristics

| Heuristic | Rationale |
|---|---|
| Group activities by geographic area | Minimize intra-day transit |
| Limit fixed-time activities to ≤ 2 per day | Prevent schedule fragility |
| Add rest/transfer buffers on travel days | Account for real-world delays |
| Place inter-city moves mid-morning or early afternoon | Avoid rush hours and wasted mornings |

---

### 3.4 Budget Agent (Cost Guardrails)

#### Purpose
Ensure the plan stays within budget, make trade-offs visible, and surface cheaper alternatives — **grounded in RAG-retrieved price range data**.

#### LLM + RAG Usage

| Step | Layer | Action |
|---|---|---|
| 1 | RAG | Query `budget` collection (hotel ranges, food/activity costs, FX) |
| 2 | Groq | Compute breakdown and flag overages |
| 3 | Storage | Persist budget summary to run state |

#### Input Contract

| Field | Type | Required | Description |
|---|---|---|---|
| `budget_total` | `number` | ✅ | Total budget amount |
| `currency` | `string` | ✅ | Budget currency (e.g., "USD") |
| `total_days` | `int` | ✅ | Trip duration |
| `party_size` | `int` | ❌ | Defaults to 1 if not specified |
| `city_split` | `CitySplit[]` | ✅ | From Logistics Agent |
| `accommodation_tier` | `string` | ❌ | "budget" / "mid-range" / "premium" |
| `transport_choices` | `TransportLeg[]` | ✅ | From Logistics Agent |
| `activities` | `Recommendation[]` | ✅ | From Research Agent (with paid/free labels) |

#### Output Contract

| Field | Type | Description |
|---|---|---|
| `breakdown` | `BudgetCategory[]` | Category-level breakdown: Stay, Transport, Food, Activities, Contingency |
| `total_estimated` | `number` | Sum of all categories |
| `flags` | `CostFlag[]` | High-risk cost drivers with mitigation suggestions |
| `alternatives` | `Alternative[]` | Cheaper neighborhood / activity / transport swaps |
| `assumptions` | `string[]` | Documented assumptions (estimate labels, currency conversion, buffer %) |
| `rag_context` | `RAGMetadata` | Retrieved sources and knowledge version |

#### Budget Categories

```mermaid
pie title Budget Allocation (Typical)
    "Accommodation" : 35
    "Transport" : 20
    "Food" : 25
    "Activities" : 10
    "Contingency" : 10
```

#### Overbudget Protocol

When the estimated total exceeds the stated budget:

1. **Do not silently exceed** — always surface the overage.
2. Present a **trade-offs section** ranking downgrades by experience-impact (least impactful first).
3. Offer **at least 2 concrete alternatives** per flagged category.

---

### 3.5 Review Agent (Quality Gate)

#### Purpose
Act as the final validation checkpoint. No itinerary reaches the user without passing this agent's checklist. Uses Groq only (no RAG) — it validates against structured inputs already in Storage.

#### LLM Usage

| Step | Layer | Action |
|---|---|---|
| 1 | Storage | Load draft itinerary, budget, logistics from run state |
| 2 | Groq | Run validation checklist against all inputs |
| 3 | Storage | Persist review result and verdict |

#### Input Contract

| Field | Type | Required | Description |
|---|---|---|---|
| `original_request` | `string` | ✅ | Raw user input |
| `parsed_constraints` | `Constraints` | ✅ | Structured constraints from Orchestrator |
| `draft_itinerary` | `Itinerary` | ✅ | Assembled draft from Orchestrator |
| `budget_summary` | `BudgetSummary` | ✅ | From Budget Agent |
| `logistics_summary` | `LogisticsSummary` | ✅ | From Logistics Agent |

#### Output Contract

| Field | Type | Description |
|---|---|---|
| `verdict` | `"PASS" \| "NEEDS_REVISION"` | Overall result |
| `checklist` | `CheckItem[]` | Individual pass/fail items with reasons |
| `corrections` | `Correction[]` | Specific fixes needed (if `NEEDS_REVISION`) |
| `approved_itinerary` | `Itinerary \| null` | Final itinerary (only if `PASS`) |

#### Validation Checklist

| # | Check | Rule |
|---|---|---|
| 1 | Day count | Itinerary spans exactly the requested number of days |
| 2 | City coverage | All required cities are included |
| 3 | Budget compliance | Total ≤ budget (or explicitly marked "over budget" with justification) |
| 4 | Preference alignment | Must-have interests are prominently represented |
| 5 | Avoidance compliance | Crowd-avoidance tactics are present (early starts, off-peak, alternates) |
| 6 | Travel-time realism | No day has excessive cross-city commuting |
| 7 | Completeness | Each day has morning / afternoon / evening suggestions |
| 8 | Source grounding | Recommendations traceable to RAG sources where applicable |

---

## 4. Data Contracts & Schemas

### 4.1 Parsed Constraints (Orchestrator → Agents)

```
Constraints {
    destination_country  : string
    cities               : string[]
    total_days           : int
    budget_total         : number
    currency             : string           // default: "USD"
    preferences {
        must_have        : string[]
        nice_to_have     : string[]
    }
    avoidances           : string[]
    traveler_profile {                      // optional
        group_type       : "solo" | "couple" | "family" | "group"
        pace             : "relaxed" | "moderate" | "fast"
        dietary          : string[]
    }
}
```

### 4.2 Recommendation (Research Agent Output Unit)

```
Recommendation {
    id                   : string           // unique identifier
    name                 : string
    city                 : string
    category             : "temple" | "food" | "nightlife" | "adventure" | "hidden_gem" | "neighborhood"
    description          : string
    vibe_notes           : string           // subjective feel / atmosphere
    crowd_level          : "low" | "moderate" | "high"
    best_time            : string           // e.g., "early morning", "weekday evenings"
    estimated_cost       : number | null
    priority             : "must-do" | "nice-to-have"
    alternatives         : string[]         // IDs of similar, less-crowded options
    source_chunk_id      : string | null     // RAG source reference
}
```

### 4.3 Itinerary Day (Final Output Unit)

```
ItineraryDay {
    day_number           : int
    city                 : string
    morning              : Activity[1..2]
    afternoon            : Activity[1..2]
    evening              : Activity[1..2]   // food + nightlife optional
    meals                : MealSuggestion[1..2]  // area-based
    hidden_gem           : Activity | null   // optional
    notes {
        crowd_tactic     : string           // e.g., "Start before 7 AM at Fushimi Inari"
        transit_note     : string | null
        alternatives     : string[]         // rain plan / low-energy plan
    }
}
```

### 4.4 Budget Breakdown

```
BudgetSummary {
    breakdown {
        accommodation    : { estimated: number, range: [number, number] }
        transport        : { estimated: number, range: [number, number] }
        food             : { estimated: number, range: [number, number] }
        activities       : { estimated: number, range: [number, number] }
        contingency      : { estimated: number, percentage: number }
    }
    total_estimated      : number
    budget_total         : number
    status               : "within_budget" | "over_budget"
    overage              : number | null
    assumptions          : string[]
}
```

### 4.5 RAG Metadata

```
RAGMetadata {
    collections_queried  : string[]
    chunks_retrieved     : int
    knowledge_version    : string
    sources              : RAGSource[]
}

RAGSource {
    chunk_id             : string
    title                : string
    collection           : string
    score                : number
}
```

---

## 5. Orchestration Flow

### 5.1 Sequence Diagram

```mermaid
sequenceDiagram
    actor User
    participant API as API Gateway
    participant Orch as Orchestrator
    participant Store as Storage Layer
    participant RAG as RAG Layer
    participant Groq as Groq LLM
    participant Res as Research Agent
    participant Log as Logistics Agent
    participant Bud as Budget Agent
    participant Rev as Review Agent

    User->>API: Natural language request
    API->>Orch: start_run(request)
    Orch->>Store: create PlanningRun
    Orch->>Groq: parse constraints
    Groq-->>Orch: structured constraints
    Orch->>Store: save constraints

    par Parallel Execution
        Orch->>Res: Task brief
        Res->>RAG: retrieve(destinations, hidden_gems)
        RAG-->>Res: context chunks
        Res->>Groq: generate recommendations
        Groq-->>Res: DestinationOutput
        Res->>Store: save agent output
        Res-->>Orch: Recommendations
    and
        Orch->>Log: Task brief
        Log->>RAG: retrieve(logistics)
        RAG-->>Log: context chunks
        Log->>Groq: generate feasibility plan
        Groq-->>Log: LogisticsOutput
        Log->>Store: save agent output
        Log-->>Orch: Feasibility plan
    and
        Orch->>Bud: Task brief
        Bud->>RAG: retrieve(budget)
        RAG-->>Bud: context chunks
        Bud->>Groq: generate budget breakdown
        Groq-->>Bud: BudgetOutput
        Bud->>Store: save agent output
        Bud-->>Orch: Budget breakdown
    end

    Orch->>Groq: synthesize draft itinerary
    Groq-->>Orch: draft
    Orch->>Store: save draft_itinerary

    Orch->>Rev: Draft + summaries
    Rev->>Store: load full run state
    Rev->>Groq: validate checklist
    Groq-->>Rev: ReviewResult

    alt Review PASS
        Rev->>Store: save verdict=approved
        Orch->>Store: save final_itinerary
        Orch-->>API: approved itinerary
    else Review NEEDS_REVISION
        Rev->>Store: save corrections
        Orch->>Groq: apply corrections
        Orch->>Rev: re-validate
        Rev-->>Orch: ReviewResult
        Orch-->>API: approved or needs_revision
    end

    API-->>User: JSON response
```

### 5.2 Parallel Execution Model

The three specialist agents (**Research**, **Logistics**, **Budget**) execute in parallel because their outputs are **complementary, not sequential**:

| Agent | Needs from Orchestrator | RAG Collections | Groq Model |
|---|---|---|---|
| Research | Parsed constraints | `destinations`, `hidden_gems` | `llama-3.3-70b-versatile` |
| Logistics | Parsed constraints | `logistics` | `llama-3.1-8b-instant` |
| Budget | Parsed constraints | `budget` | `llama-3.1-8b-instant` |

> **Note:** While the Logistics and Budget agents can benefit from each other's outputs, the initial parallel run uses only the Orchestrator's parsed constraints. The Orchestrator handles cross-agent dependency resolution during the **Synthesis** phase.

### 5.3 Revision Loop

The Review Agent may reject a draft. The system supports **at most 2 revision cycles** to prevent infinite loops:

1. **Cycle 1:** Orchestrator applies corrections from the Review Agent and resubmits.
2. **Cycle 2:** If still failing, the Orchestrator returns the best-effort itinerary with a `"partially_validated"` flag and attaches the remaining review issues as notes.

All revision state is persisted in the Run State Store.

---

## 6. Edge Case Handling

| Scenario | Handling Strategy |
|---|---|
| **No dates given** | Default to season-agnostic recommendations; avoid weather-dependent commitments. |
| **Crowd avoidance + famous site** | Offer early/late timing, weekday preference, and alternative sites with similar appeal. |
| **Budget ambiguity** | Assume per-person unless stated otherwise; clearly label the assumption in output. |
| **Pace ambiguity** | Default to moderate pace with buffers; include "optional add-ons" rather than over-packing days. |
| **Over budget** | Return a "trade-offs" section ranking downgrades by experience impact (least impactful first). Never silently exceed. |
| **Single city requested** | Skip inter-city logistics; Logistics Agent focuses solely on intra-city sequencing and stay-area optimization. |
| **Conflicting preferences** | Orchestrator flags the conflict and applies the priority order: hard constraints > avoidances > feasibility > experience quality. |
| **RAG returns no results** | Fall back to Groq parametric knowledge; flag `rag_context.chunks_retrieved = 0` in output. |
| **Groq rate limit** | Retry with exponential backoff (max 3); persist error to run state if all retries fail. |
| **Storage write failure** | Log error; continue run in-memory but mark run as `degraded_persistence`. |

---

## 7. System Boundaries & Non-Goals

### In Scope

- Multi-agent orchestration demonstrating collaboration patterns
- Structured constraint extraction from natural language via Groq
- RAG-grounded recommendations from curated travel knowledge
- Parallel agent execution with synthesis
- Quality validation via a review gate
- Budget-aware itinerary generation with trade-off visibility
- Persistent run state for debugging and auditability

### Out of Scope

| Item | Reason |
|---|---|
| Real-time pricing / availability | Requires live API integrations not in demo scope |
| Booking flows & payments | Product concern, not architecture concern |
| Venue-level accuracy guarantees | RAG improves grounding but does not guarantee live accuracy |
| Turn-by-turn mapping / routing | Requires mapping service integration |
| Multi-tenant auth / user accounts | Optional `user_id` in trip history only; no auth layer in MVP |
| Production-scale vector DB | ChromaDB local is sufficient for demo; migrate to Pinecone/Qdrant later |

---

## 8. Suggested Project Structure

```
TravelAgent/
├── Docs/
│   ├── Problem.md
│   ├── context.md
│   └── architecture.md
├── src/
│   ├── api/
│   │   ├── routes.py
│   │   └── schemas.py
│   ├── orchestrator/
│   │   ├── orchestrator.py
│   │   ├── parser.py
│   │   └── synthesizer.py
│   ├── agents/
│   │   ├── base.py
│   │   ├── destination.py
│   │   ├── logistics.py
│   │   ├── budget.py
│   │   └── review.py
│   ├── llm/
│   │   ├── groq_client.py        # Groq LLM Layer
│   │   ├── model_router.py
│   │   └── prompts/
│   ├── rag/
│   │   ├── retriever.py          # Knowledge / RAG Layer
│   │   ├── embedder.py
│   │   ├── chunker.py
│   │   └── ingest.py
│   ├── storage/
│   │   ├── run_store.py          # Storage Layer
│   │   ├── trip_history.py
│   │   └── artifact_store.py
│   ├── models/
│   │   ├── constraints.py
│   │   ├── itinerary.py
│   │   └── rag_metadata.py
│   └── formatter/
│       └── itinerary_formatter.py
├── data/
│   ├── knowledge/                  # Source documents for RAG
│   │   ├── destinations/
│   │   ├── logistics/
│   │   └── budget/
│   ├── chroma/                   # Vector store (auto-created)
│   ├── runs.db                   # Run state (auto-created)
│   └── trips.db                  # Trip history (auto-created)
├── scripts/
│   └── ingest_knowledge.py       # Offline RAG indexing
├── tests/
├── main.py
├── requirements.txt
└── .env                          # GROQ_API_KEY, model overrides
```

---

## 9. Extensibility Points

The architecture is designed with clear extension points for future growth:

### 9.1 New Agent Types

Additional agents can be added to the parallel execution phase without modifying the Orchestrator's core logic:

| Potential Agent | Purpose | RAG Collection |
|---|---|---|
| **Weather Agent** | Season-aware recommendations and rain-plan alternatives | `weather` |
| **Cultural Agent** | Local etiquette, language tips, cultural events | `culture` |
| **Booking Agent** | Real-time availability checks and reservation support | — (live API) |
| **Safety Agent** | Travel advisories, health requirements, emergency info | `safety` |

### 9.2 Infrastructure Upgrades

| Component | MVP | Production Upgrade |
|---|---|---|
| **LLM** | Groq (`llama-3.3-70b-versatile`) | Multi-provider fallback (Groq + OpenAI) |
| **Vector Store** | ChromaDB (local) | Pinecone / Qdrant (managed) |
| **Embeddings** | `all-MiniLM-L6-v2` (local) | `text-embedding-3-small` (OpenAI) or Cohere |
| **Run State** | SQLite | PostgreSQL |
| **Artifact Store** | Local filesystem | S3 / GCS |

### 9.3 Output Format Adapters

The final itinerary schema can be rendered into multiple formats via output adapters:

- **Markdown** — Human-readable, copy-pasteable
- **JSON** — Machine-consumable for downstream apps
- **PDF** — Printable travel document
- **Calendar (.ics)** — Importable into calendar apps

---

## 10. Success Criteria

The architecture satisfies its goals when:

- [ ] The plan is coherent and structured day-by-day
- [ ] All requested cities appear within the specified day count
- [ ] Stay areas and inter-city logistics are provided
- [ ] User preferences (food, temples, etc.) are prominently represented
- [ ] Crowd-avoidance tactics are concrete and actionable
- [ ] Budget breakdown is present with flags and alternatives
- [ ] The Review Agent's checklist passes — or clearly explains required revisions
- [ ] Agent boundaries are clean: no single agent holds overlapping responsibilities
- [ ] Parallel execution reduces total latency compared to sequential processing
- [ ] Recommendations are grounded in RAG sources with traceable `chunk_id` references
- [ ] All agent calls route through the Groq LLM Layer with logged token usage
- [ ] Every run is persisted in Storage with full agent output history

---

*This document is the authoritative architectural reference for the TravelAgent system. For problem framing, see [Problem.md](file:///Users/aayush/Documents/TravelAgent/Docs/Problem.md). For implementation-level context, see [context.md](file:///Users/aayush/Documents/TravelAgent/Docs/context.md).*
