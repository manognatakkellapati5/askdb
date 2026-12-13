# AskDB

**AskDB** is a natural-language Text-to-SQL analytics interface built with FastAPI, SQLAlchemy 2.x, `sqlglot`, Google Gemini, React, Plotly.js, and Three.js. Users ask questions in plain English over a seeded e-commerce database, and AskDB translates them into AST-verified, read-only SQL queries with automatic data visualizations.

---

## Core Features

- **Schema-Aware Natural Language to SQL**: Introspects live database tables, columns, nullability, primary/foreign keys, and sample rows (`backend/app/core/schema_introspect.py`) into a cached, compact DDL prompt (`backend/app/core/prompt_builder.py`).
- **Pluggable LLM Layer**: Abstract `LLMProvider` interface (`backend/app/core/llm/`) with a `GeminiProvider` (`gemini-3.5-flash-lite` via `google-genai` at `temperature=0.0`), markdown fence stripping, and env-based factory selection (`LLM_PROVIDER`).
- **AST-Guarded Read-Only Execution**: Parses every generated SQL statement with `sqlglot` (`backend/app/core/sql_validator.py`) and runs validated queries through a read-only SQLAlchemy executor (`backend/app/core/executor.py`).
- **Deterministic Auto-Chart Selection**: Recommends visualizations (`backend/app/core/chart_selector.py`) from result shape and column types:
  - `1x1` numeric → **KPI card**
  - Date/month + numeric → **Line chart**
  - Category (`<= 12` distinct values) + numeric → **Bar chart**
  - Two numeric columns → **Scatter plot**
  - Fallback → **Table only**
- **Obsidian & Warm Sand Frontend**: React + TypeScript + Tailwind CSS interface (`frontend/`) featuring a Three.js golden-bronze topographical wireframe wave hero (`TerrainHeroCanvas.tsx`), bridging search bar with example chips, collapsible syntax-highlighted SQL viewer, Plotly.js charts, sortable/paginated table, and a distinct **"Blocked by Safety Layer"** error banner.

---

## Architecture Flow

```text
User Question
   │
   ▼
Schema-Aware Prompt (schema_introspect + prompt_builder)
   │
   ▼
Gemini LLM (temperature=0, fence-stripped SQL)
   │
   ▼
sqlglot AST Safety Validator (allow-list + LIMIT 1000)
   │
   ▼
Read-Only SQLAlchemy Executor (URI ?mode=ro / READ ONLY tx, timeout, row cap)
   │
   ▼
Deterministic Chart Selector (kpi / line / bar / scatter / table)
   │
   ▼
React UI (Obsidian & Warm Sand + Three.js + Plotly.js)
```

---

## Security Highlights

- **AST Allow-List Instead of Regex**: Regex filters are easily bypassed with inline comments, string literals, or nested CTEs. `sqlglot` parses the full query into an AST so AskDB can enforce structural invariants across all subqueries and CTEs:
  - Exactly **one** parseable statement; root node must be `SELECT` (including `WITH ... SELECT`).
  - Full AST walk rejecting `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `TRUNCATE`, `GRANT`, `MERGE`, `COPY`, `CALL`, `SET`, `SELECT INTO`, `PRAGMA`, `ATTACH`, and unparsed `Command` nodes.
  - Blocks dangerous functions (`pg_sleep`, `pg_read_file`, `lo_import`, `load_file`, `sleep`, `benchmark`, `dblink`).
  - Rejects tables outside the introspected schema (including system catalogs such as `sqlite_master`, `pg_tables`, and `information_schema`).
  - Automatically injects `LIMIT 1000` when no `LIMIT` clause is present.
- **Read-Only Database Enforcement**:
  - **SQLite**: Opens database files in read-only URI mode (`?mode=ro`, `uri=True`) and sets `PRAGMA query_only = ON`.
  - **PostgreSQL**: Executes queries inside `SET TRANSACTION READ ONLY`.
- **Timeouts, Row Caps & Clean Errors**: Enforces configurable statement timeouts (`QUERY_TIMEOUT_SECONDS=10.0` via SQLite `set_progress_handler` / PostgreSQL `statement_timeout`) and row limits (`MAX_RESULT_ROWS=1000`), returning clean JSON errors with no stack traces leaked to the client.
- **Adversarial Red-Team Test Suite**: `backend/tests/test_security_redteam.py` verifies 41 attack scenarios (stacked SQLi, comment/case obfuscation, mutating CTEs, system catalog probing, DoS/file-access functions, and mocked prompt-injection `POST /query` requests) are blocked without ever invoking the DB executor.

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy 2.x, `sqlglot`, Pydantic v2, `pydantic-settings`, `google-genai`, Uvicorn |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Plotly.js (`react-plotly.js`), Three.js |
| **Database** | SQLite (default demo e-commerce DB: 6 tables, 5,000 orders over 2 years), PostgreSQL-compatible SQL dialect support |
| **Quality & Testing** | `pytest`, `ruff`, `tsc` |

---

## Project Structure

```text
askdb/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI dependencies & routes (/health, /schema, /query)
│   │   ├── core/
│   │   │   ├── llm/        # LLMProvider ABC, GeminiProvider, provider factory
│   │   │   ├── chart_selector.py
│   │   │   ├── config.py
│   │   │   ├── executor.py
│   │   │   ├── pipeline.py
│   │   │   ├── prompt_builder.py
│   │   │   ├── schema_introspect.py
│   │   │   └── sql_validator.py
│   │   └── main.py         # FastAPI app factory, CORS, clean exception handlers
│   └── tests/              # Unit, integration, and security red-team tests (112 tests)
├── data/
│   └── seed.py             # Deterministic e-commerce SQLite generator (5,000 orders)
├── frontend/
│   └── src/
│       ├── api/            # Typed fetch client
│       ├── components/     # TerrainHeroCanvas, QueryBox, ChartPanel, ResultTable, SqlViewer, ErrorBanner
│       └── types/          # TypeScript API & Plotly declarations
├── .env.example
└── pyproject.toml
```

---

## Quick Local Setup

### 1. Backend Environment & Dependencies
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` in the repository root and add your Gemini API key:
```bash
cp .env.example .env
```
Edit `.env`:
```env
GEMINI_API_KEY=your_gemini_api_key_here
```

### 3. Seed the Demo SQLite Database
Generates `data/askdb_demo.db` with `categories`, `customers`, `products`, `orders` (5,000 rows across 2 years), `order_items`, and `payments`:
```bash
python -m data.seed
```

### 4. Start the FastAPI Backend (Port 8000)
```bash
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

### 5. Start the Vite React Frontend (Port 5173)
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open **`http://localhost:5173`** in your browser.

---

## Running Tests & Quality Checks

```bash
# Backend lint & test suite (112 tests, mocked LLM — no external API calls)
ruff check backend data
pytest -v backend/tests

# Frontend typecheck & production build
cd frontend
npx tsc --noEmit
npm run build
```
