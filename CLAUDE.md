# Riklr AI FDE case study: Sales analyst

Candidate ID: iitg_dc_2502022. Deadline: Monday 19 October 2026, 1 pm IST (I'm aiming for 11 am).

## The case
A global agri-inputs company sells seeds and crop protection products through distributors in 4 regions.
Each region has regional managers (RMs) and territory managers (TMs). Every quarter TMs build sales plans in
spreadsheets; RMs review them in monthly calls. Plans need current orders, returns and payments per distributor.
Anything the standard dashboards don't show is requested from the data team and takes days.
A sales-data chatbot was tried last year. Leadership now wants an AI analyst anyone in sales can ask:
in team chat, in review meetings, or by voice from the field app.

The pack lives in `pack/`: 7 stakeholder interviews, internal notes, metric definitions, and 2 seasons of
sales, returns and weather data in a warehouse that is ready to query.

Riklr assesses three things:
- Problem: how deeply the problem is understood and how clearly the biggest issue is isolated
- Solution: how well the options are compared and how clearly the chosen one shows its impact in numbers
- Taste: deep product thinking and a high-impact UI with no clutter

## How we work
- I make the judgment calls. When a decision matters (what the core problem is, which option to build,
  what to cut), lay out the options with evidence and STOP for my answer. Don't decide for me.
- Every claim about the client cites its source: interview file plus a quote, or a SQL query against the
  warehouse. Never invent numbers, people, quotes or data.
- Write research to `notes/research.md`, assumptions to `notes/assumptions.md`, and update
  `notes/PROGRESS.md` at the end of every phase so a fresh session can pick up from it.
- Don't load whole large files into context. Use schemas, counts and samples.
- Never read or print `.env`.
- My pack is unique to me and contains tracing markers. The repo stays private.

## Stack
- Backend: Python 3.11+, FastAPI, pytest. Read-only connection to the warehouse in `pack/`.
- LLM for the analyst: Google Gemini through the `google-genai` SDK. Model name comes from the
  `GEMINI_MODEL` env var, the key from `GEMINI_API_KEY` in `.env` (gitignored, with a `.env.example`).
- Frontend: React + Vite + TypeScript. One focused screen. No clutter.
- Dev machine: macOS.

## Engineering rules
- Every number in an answer comes from SQL executed against the warehouse, never from the LLM's own text.
- SQL is read-only, validated before it runs, limited to allowlisted tables, with a row limit.
- Who can see which region or territory is enforced in code, never only in a prompt.
- Every answer carries: the number, the metric definition used, period and filters, data freshness,
  and the SQL (expandable in the UI).
- If a question needs a metric that isn't defined, or is ambiguous, ask a clarifying question or decline
  and log it as a data-team request. Never guess.
- Small commits with clear messages. Tests for the metric logic and the guardrails.

## Target repo layout
README.md, CLAUDE.md, backend/, frontend/, evals/, notes/, deck/, chat-history/, pack/, .env.example

## Pack layout (actual)
- `pack/BRIEF.md`: the client brief. Free to agree or disagree with the CDO's idea. Interviews reflect belief and may not match the data.
- `pack/context/org/company-profile.md`, `pack/context/transcripts/` (7 interviews), `pack/context/documents/` (concept note, Riklr call notes, KPI and finance definitions, old bot notes, roles and permissions, data dictionary).
- `pack/data/warehouse.duckdb` (same tables as the CSVs). Open it read-only with the `duckdb` Python package. Extract date 30 Sep 2026. Tables are uncleaned.
- Fiscal year runs Oct to Sep. Four regions (NA, BR, EU, IN), local currencies, reporting currency USD.
