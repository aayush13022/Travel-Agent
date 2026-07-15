# Google Stitch — TravelAgent UI Design Prompt

Copy everything below the line into Google Stitch.

---

**Product:** TravelAgent — an AI Travel Planner. Users type a short natural-language trip request; specialized agents (research, logistics, budget, review) collaborate and return one validated day-by-day itinerary. Demo product, not booking or payments.

**Brand name:** TravelAgent (hero-level — brand first, not just nav text)

**Primary example request (use as UI copy):**
“Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. Love food and temples, hate crowds.”

---

### Visual direction
- Calm, destination-forward travel tool — editorial but modern; feel of planning a Japan trip at dusk (stone, indigo ink, soft paper, distant city lights / temple roof atmosphere)
- Expressive typography (display + body pairing). Do **not** use Inter, Roboto, Arial, or system defaults
- Atmospheric background: soft gradient / subtle texture / full-bleed destination photography — not flat white or flat purple
- **Avoid:** purple-to-indigo AI gradients, cream + terracotta + serif “travel blog” cliché, newspaper/broadsheet layouts, dark-mode neon/glow, pill clusters, emoji, heavy card grids, floating badges on hero imagery
- Mobile and desktop. Desktop: airy reading layout. Mobile: stacked, thumb-friendly CTA

---

### Screens to generate (4)

**1) Landing / compose (first viewport)**
One composition only — not a dashboard.
Include only:
- Brand: **TravelAgent**
- One short headline about turning a trip wish into a day-by-day plan
- One supporting sentence (multi-agent planning, grounded recommendations, budget-aware)
- One CTA: “Plan my trip”
- Dominant full-bleed travel image (Japan atmosphere: Tokyo/Kyoto mood) — edge-to-edge, **not** an inset card or collage
No stats, no feature grids, no agent cards, no overlays/stickers on the hero.

Below the fold (separate section): a large free-text request area prefilled with the Japan example; optional light fields for Cities / Days / Budget that clearly just help the prompt. Single primary submit: **Generate itinerary**.

**2) Planning in progress**
Show a live run status as the plan is built — calm progress, not a busy ops console.
Status steps (in order): Parsing request → Delegating to specialists → Synthesizing draft → Reviewing quality → Approved  
Hint that research / logistics / budget work in parallel (subtle, not three chrome “agent windows”). Keep visual weight on the journey status, not metrics.

**3) Itinerary result (main screen)**
Readable travel document, not a dense dashboard. Structure:

- Header: trip title (e.g. “5 days · Tokyo + Kyoto”), budget, preferences/avoidances (food, temples, hate crowds)
- Soft “Reviewed” / quality-approved indicator
- **Stay areas** — neighborhoods per city with one-line why
- **Inter-city logistics** — e.g. Tokyo → Kyoto Shinkansen, ~2–3h, with buffer note
- **Day-by-day plan** (Days 1–5): for each day show Morning / Afternoon / Evening; optional meals + hidden gem; crowd-avoidance note (early start / quieter alternate)
- **Budget panel**: category breakdown (stay, transport, food, activities, contingency), watch-outs, cheaper alternatives when needed
- **Sources**: small, quiet citations / “grounded in knowledge” marks — not a loud badge row
- Secondary actions: Export Markdown / Copy / New plan

If partially validated: gentle “Needs attention” strip listing remaining review issues — never look like a hard error wall if a usable plan exists.

**4) Empty / error states**
- Failed plan: clear human message + try again
- Degraded save: plan still shown with a quiet “saved locally / sync issue” note

---

### UX principles
- User only talks to the Orchestrator via one prompt — hide agent plumbing by default
- Hierarchy: itinerary days first; budget and logistics support
- One job per section; avoid card walls; use cards only where interaction needs a container
- Sample content must feel specific (Asakusa, Higashiyama, food streets, quieter temples) — not “Attraction 1 / Attraction 2”
- No login, booking, maps-as-primary-UI, payment, or chat-bubble AI aesthetic

---

### Deliverables
High-fidelity UI for all four screens (desktop + mobile). Consistent type, color tokens, and spacing. Prioritize beautiful first impression on the landing hero and clear scannability on the itinerary day timeline.

---

### Optional short mode
TravelAgent — atmospheric Japan-trip planner UI: hero compose screen, calm multi-agent progress, day-by-day Tokyo/Kyoto itinerary with stay areas, Shinkansen logistics, and budget trade-offs; no booking, no purple AI aesthetic.
