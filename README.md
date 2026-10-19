# Sales analyst

> Initial planning was done with Claude (claude.ai); all building, analysis and decisions were done in Claude Code.

**Demo video (under 4 min):** https://drive.google.com/file/d/1Glb8CJCJ81lzT6qdQItzy48QcPoj8aBH/view?usp=sharing

**Deck:** [deck/sales-analyst.pdf](deck/sales-analyst.pdf)

A governed sales analyst for an agri-inputs company: anyone in sales asks a question in plain language and gets a number together with its metric definition, period, filters, data freshness and the SQL that produced it. When a metric is not defined it says "I don't know" and logs a request for the data team, and it refuses what the asker's role may not see.

Built for the Riklr AI FDE case study (candidate iitg_dc_2502022). The problem, the options considered and what was chosen are in [`notes/problem.md`](notes/problem.md) and [`notes/options.md`](notes/options.md).

## What you can do with it

- **Ask a question.** A question box with four example questions. The answer card shows a headline number, the definition, period, filters, a freshness chip, caveats, a table, a month chart where the result has a month split, and the SQL ("Show SQL").
- **Two owners, two definitions.** A bare "sales" or "return rate" shows both owners' definitions side by side with the reason they differ, instead of picking one.
- **Switch who is asking.** The role switcher in the header picks one of the 100 users in the warehouse; what an answer may show depends on that user's role and scope.
- **Get a clear "no".** A question can come back as a clarifying question with buttons, a refusal that says what the role can ask instead, "I don't know" with a button to tell the data team it matters, or an error with a retry.
- **Open a distributor.** `/distributors/:id` shows pending credit notes and amounts owed; a section the role may not see is named with the reason instead of being drawn.

Screens are in [`docs/screens/`](docs/screens/).

| Two definitions | Sell-through by month |
|---|---|
| ![Two definitions](docs/screens/answered-two-definitions.png) | ![Year-on-year chart](docs/screens/answered-chart-yoy.png) |

## How it works

- **The language model only maps the question.** Gemini turns a question into a metric id, a period, splits and filters from fixed lists (`backend/app/mapper/`). It never writes SQL and never supplies a number.
- **Code writes and checks the SQL.** Metrics are defined in YAML (`backend/app/semantic/`). The compiler builds the SQL, a validator (`backend/app/guard/`) allows one read-only `SELECT` over allow-listed tables with a row limit, and DuckDB runs it read-only.
- **Access is enforced in code.** The permission matrix and each user's scope become predicates inside the SQL (`backend/app/access/`), not instructions in a prompt.
- **Freshness comes from the load log**, so a stale or unverified source is shown with a warning on the answer.
- **Sentences are templates over the result rows**, so the words and the table cannot disagree.

## Run it (fresh macOS clone)

You need Python 3.11 or newer, Node 20.19 or newer (or 22.12+), and a Gemini API key. These steps were run with Python 3.13 and Node 24.

**1. Clone**

```
git clone https://github.com/KumarAditya29/sales-analyst.git
cd sales-analyst
```

**2. Add the pack.** `pack/` is not in the repository (it is git-ignored: it is the case pack issued to this candidate). Copy the pack folder to the repo root so that these two files exist, because the backend reads them:

```
pack/data/warehouse.duckdb
pack/data/permission_matrix.csv
```

The warehouse is opened read-only. Its extract date is 30 Sep 2026.

**3. Python environment**

```
python3 -m venv .venv
source .venv/bin/activate
pip install -e "backend[dev]"
```

**4. `.env`**

```
cp .env.example .env
```

Open `.env` and set `GEMINI_API_KEY` to your key and `GEMINI_MODEL` to a Gemini model name (the example file has `gemini-3.8-flash`, the model used while building). `.env` is git-ignored.

**5. Start the backend** (terminal 1, venv active)

```
cd backend
uvicorn app.main:app --port 8000
```

**6. Start the frontend** (terminal 2)

```
cd frontend
npm install
npm run dev
```

**7. Open** <http://localhost:5173/>. It opens as user U005 (Regional Sales Manager, BR-South). A distributor page to try: <http://localhost:5173/distributors/D1021?as=U005>.

The frontend proxies `/api/...` to the backend on port 8000.

## Tests

```
python -m pytest backend
```

All 315 backend tests and 35 eval tests passed on 18 Oct 2026 (the backend ones in a new virtual environment too), with `GEMINI_API_KEY` and `GEMINI_MODEL` empty: the tests do not call Gemini, but they do need the pack from step 2. The frontend checks are `npm run build` (type-check and build) and `npm run lint`, both run from `frontend/`.

`backend/scripts/check_examples.py` checks which users get an answer to all four example questions (`--check` fails if the default user no longer does). Mapping the questions with `--map` calls Gemini.

## Evals

[`evals/results.md`](evals/results.md) compares the governed analyst with a naive text-to-SQL baseline (the same Gemini model, given the raw table schemas and the data dictionary, with no cleaning rules, metric layer or access control in code) on 41 questions. The answer key is hand-written SQL on the raw tables in `evals/gold/`. The responses from Gemini are cached in `evals/cache/`, so the results reproduce without a key.

```
.venv/bin/python evals/run.py              # offline replay from the cache: no Gemini calls; rewrites evals/results.md
.venv/bin/python -m pytest evals           # gold SQL pinned to the findings, coverage rules, scoring rules; no key needed
.venv/bin/python evals/run.py --cost-check # 6 baseline + 2 governed live calls: measured tokens and an estimated cost
.venv/bin/python evals/run.py --live       # fills any missing cache entries (needs GEMINI_API_KEY and GEMINI_MODEL)
```

`--live` makes 3 governed and 1 baseline call per question and stops cleanly on a quota error (429); run it again to resume. The full run was 156 new calls. Its estimated cost was about USD 1.33 (the billed amount was not checked), at USD 0.75 per million input tokens and USD 3.75 per million output tokens for `gemini-3.8-flash` (standard tier through 31 Dec 2026). Most of that is hidden thinking tokens, about 5,000 per baseline call, which are billed as output. Three baseline samples would have cost about USD 3.07. A change to the mapper prompt or the metric catalog changes the cache key, so only then does a new live run become necessary.

The headline is the governed analyst's first sample against the baseline's one sample. The first-run score (32 against 13 of 41) is the one to trust: the fixes afterwards were made on the same 41 questions. Details, the three-stage table and the change log are in `evals/results.md`.

## Repository layout

| Path | What is there |
|---|---|
| `backend/` | FastAPI app, metric definitions, SQL guard, access rules, tests |
| `frontend/` | React, Vite and TypeScript, one screen plus the distributor page |
| `notes/` | The problem statement, options, assumptions and decisions, findings, research, progress |
| `chat-history/` | Chat history of the build phases |
| `docs/screens/` | Screenshots of each UI state |
| `evals/` | The 41-question eval, hand-written gold SQL, the baseline, cached Gemini responses, `results.md` |
| `deck/` | The 10-slide deck (PDF and PPTX) and the script that builds it |
| `pack/` | The case pack (not committed) |

[`notes/assumptions.md`](notes/assumptions.md) lists every assumption and decision with where it is enforced; [`notes/PROGRESS.md`](notes/PROGRESS.md) is the log of what was built and checked.

## Known limits

- **A period past the data and an undefined metric show the same card.** Asking for FY2030, or for gross margin, both give the "I don't know" card; only the sentence differs, and both are logged for the data team.
- **The early-warning evidence is thin.** The sell-through rank and peer comparison were backtested over four sub-regions and fourteen months, and the case rests on Brazil South against Brazil Centre ([`notes/research.md`](notes/research.md)). There is no alert and no threshold: the rank is indicative. Scans cover enrolled dealers only ([`notes/problem.md`](notes/problem.md)), and single months are noisy.
- **Brazil data is stale after 21 Sep 2026.** Sales, returns, scheme credits and scans are loaded through 21 Sep, and Brazil's 31 Aug receivables are unverified. Answers that reach past that show an amber warning with the load-log detail.
- **`MAPPER=fake` does not answer the example questions.** It is a keyword stub (sales, net sales, target, gross margin) for tests and offline runs. With it, the first chip returns plain target achievement rather than the figure net of later returns, and the other three return "I could not understand that reliably".
- **Who is asking is not authenticated.** The role switcher sends a user id with each request, so access is enforced for that id but nobody signs in. A real deployment would put sign-in in front of it.
- **The language model is not fully deterministic.** Even at temperature 0, Gemini sometimes omits a period the question states. An explicit fiscal year, quarter or month-and-year in the text now fills it in (assumption C7), and an ambiguous question is still a clarifying question. The text checks read English month names only.
- **Comparing two seasons for one distributor is not supported.** "How much did this distributor buy this season versus last season?" gets a clarifying question (eval Q5). The metrics take dates, not a season, and only the seasonal return rate knows the season windows, which differ by region (India has two).
- **"Which credit notes are pending?" gets a per-distributor summary, not a list of credit notes.** In the eval (Q4) the numbers were right (13 credit notes, INR 11,730,619 for an India West territory manager) but the answer is split by distributor, one row each. The list of individual credit notes exists only on the distributor page. The eval scores this as wrong ([`evals/results.md`](evals/results.md)).
- **Not built:** voice and meeting mode, a distributor-level risk score, and incentive payouts, for the reasons in [`notes/options.md`](notes/options.md).
- **Desktop first.** It works at phone width with no sideways page scroll; the month chart scrolls sideways there.
