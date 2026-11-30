# AskBoard

> A conversational business intelligence dashboard. Upload a CSV or Excel file, ask a question in plain English, and get a chart, a one-line takeaway, and the exact SQL that produced the result.

---

## 📑 Table of Contents
1. [What It Does](#-what-it-does)
2. [Design Rules](#-design-rules)
3. [Technology Stack](#-technology-stack)
4. [Project Layout](#-project-layout)
5. [Getting Started](#-getting-started)
6. [How a Question is Answered](#-how-a-question-is-answered)

---

## ✨ What It Does

- **📊 Data Health Reports**: Upload a CSV or Excel file and receive an instant health report: row count, column types, missing values, duplicate rows, and the automatic fixes that were applied.
- **💬 Plain English to SQL**: Ask a question in natural language. AskBoard writes one SQL query, validates it, runs it, and renders the answer.
- **📈 Rich Visual Answers**: Each answer includes a chart, a short summary, a one-line takeaway, and the execution plan + SQL under a collapsed *"How this was calculated"* panel.
- **📅 Smart Date Grouping**: Long date ranges are grouped automatically by month or week so the chart stays readable.
- **🧠 Advanced Analytics**: Anomaly cards, a three-period forecast with a range, a *"why did it change"* waterfall, and recommendation cards appear dynamically when the result supports them, and stay hidden when it does not.
- **💾 Persistent Conversations**: Conversations are saved and titled from their first question. Rename, delete, and start a new chat from the sidebar. Each chat remembers its dataset.
- **⚙️ User Management**: Profile and settings pages cover display name, password, theme, and account deletion.

---

## 🛡️ Design Rules

*These are strict constraints on the code, not preferences.*

1. **No LLM Computation**: The language model *never* computes a number. Every figure shown comes from a query result, or from arithmetic in `backend/app/services/facts.py`.
2. **Fact-Checked Summaries**: A summary that quotes a number not present in the result is replaced by a templated sentence built from real values.
3. **Strict Scope Refusal**: Unrelated prompts are refused with the exact sentence:  
   > `I cannot answer that from this data.`
4. **Secure SQL Generation**: Generated SQL is `SELECT`-only, a single statement, targets the table `data`, and is row-limited.
5. **Display Date Formatting**: Dates are formatted for display. ISO strings do not reach the interface.
6. **Forecast Threshold**: A forecast needs at least **12 time points**. Below that, the answer states this explicitly and draws nothing rather than inventing a trend.
7. **Anomaly Detection Threshold**: Anomaly detection needs at least **12 time points** for the same reason.

---

## 🛠️ Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python, FastAPI, SQLAlchemy 2 |
| **Storage** | SQLite (application data), DuckDB (query engine over uploaded files) |
| **Data Handling** | `pandas`, `openpyxl` |
| **SQL Validation** | `sqlglot` + custom guard |
| **Language Model** | Groq (Default: `llama-3.3-70b-versatile`) |
| **Forecasting** | `statsmodels` |
| **Frontend** | Plain ES modules, Plotly 2.32 (from CDN), hand-written CSS |
| **Authentication** | JWT in an `httpOnly` cookie, `argon2` password hashing |

---

## 📂 Project Layout

```text
AskBoard/
├── backend/
│   ├── app/
│   │   ├── main.py                 # Application setup, middleware, error handlers
│   │   ├── config.py               # Settings; resolves the project root
│   │   ├── database.py             # Engine, session, table creation
│   │   ├── core/                   # Dependencies, security, rate limiting
│   │   ├── models/                 # User, dataset, conversation
│   │   ├── routes/                 # Auth, account, pages, datasets, ask, glossary
│   │   ├── schemas/                # Request and response models
│   │   └── services/
│   │       ├── planner.py          # Question to plan, plan to SQL
│   │       ├── sql_guard.py        # SELECT-only validation
│   │       ├── executor.py         # Runs SQL in DuckDB, cleans values for JSON
│   │       ├── ingestion.py        # Upload parsing, date format, category casing
│   │       ├── datecoerce.py       # Format-aware date parsing inside queries
│   │       ├── facts.py            # Every number quoted to the reader
│   │       ├── insights.py         # Summary generation and number checking
│   │       ├── explain.py          # Why-did-it-change waterfall data
│   │       ├── recommend.py        # Recommendation cards
│   │       ├── anomalies.py        # Robust median-based spike and drop detection
│   │       └── forecast.py         # Three-period forecast with a range
│   ├── scripts/
│   │   └── repair_dates.py         # One-off date column conversion
│   ├── data/                       # Database, DuckDB files, uploads (not committed)
│   └── requirements.txt
└── frontend/
    ├── pages/                      # Landing, login, register, app, profile, settings
    └── static/
        ├── css/                    # base.css, app.css
        └── js/
            ├── app/                # main, chat, charts, datasets, history, profile, profile-page, settings, insights
            └── common/             # api, dom, theme, toast
```
🚀 Getting Started
Prerequisites: Requires Python 3.12 or newer.
1. Clone and Setup Environment
git clone <repository-url>
cd AskBoard

# Create virtual environment
python -m venv .venv

# Activate it
# Windows:
.venv\Scripts\activate
# macOS and Linux:
source .venv/bin/activate

2. Install Dependencies
pip install -r backend/requirements.txt

3. Configure Environment Variables
Create a backend/.env file with the variables backend/app/config.py reads. At minimum:
ENVIRONMENT=development
GROQ_API_KEY=your_key_here
GROQ_MODEL=llama-3.3-70b-versatile
SECRET_KEY=a_long_random_string

4. Create Data Directory
If the data/ directory does not exist after cloning, create it at the project root. Tables are created automatically on first start, but the folder itself is not tracked.
mkdir data

5. Start the Server
Start the server from the backend directory (not from the project root) so that app resolves as a package
cd backend
uvicorn app.main:app --reload
Open http://127.0.0.1:8000. Register an account, then upload a CSV or Excel file to begin.

⚙️ How a Question is Answered:

The pipeline transforms a natural language question into a verified, visualized insight through the following steps:
1. Planning: planner.create_plan turns the question into a structured plan: intent, metrics, group_by, filters, and columns used. The plan is validated against the dataset's real columns.
2. SQL Generation: planner.generate_sql writes one DuckDB query from the plan.
3. Security Validation: sql_guard.validate_sql rejects anything that is not a single SELECT statement against the data table.
4. Execution: executor.execute_query runs the query in DuckDB. datecoerce rewrites text date casts using the format detected in the stored column, ensuring DD/MM/YYYY text groups correctly.
5. Fact Extraction: facts.build_facts computes totals, highest, lowest, change, gaps, and per-group series from the rows. The summary, footer, and chart note all read from this single source of truth.
6. Chart Selection: ask._choose_chart picks the chart type based on the column values, not the column names
7. Advanced Insights: insights, explain, recommend, anomalies, and forecast modules add supporting sections. Each is gracefully skipped when the data shape does not fit the requirements.
8. State Persistence: The whole dashboard state is stored on the message row, so reopening a chat restores the charts instantly without re-running the query.
 
