# OpportunityShield

A FastAPI backend, with a small Streamlit frontend, that helps students check emails, job offers, internships and placement messages for **warning signs of fraud**.

Students submit the text they received. A **rule-based engine** (plain Python: no machine learning, no AI APIs) scores it, explains which warning signs were found, and recommends what to do next. Each user keeps a private history of their analyses.

> OpportunityShield gives a **risk assessment, not a verdict**. It cannot prove an opportunity is genuine or fake. Always verify independently.

<!-- Add 2 screenshots here: Swagger UI and the Streamlit result page.
![Streamlit result](docs/streamlit-result.png)
![Swagger UI](docs/swagger.png) -->

## Features

- Registration and login with **bcrypt** password hashing and **JWT** authentication
- Rule-based analysis with a transparent point system (9 rules, score 0 to 100)
- Private, per-user analysis history (list, detail, delete) with pagination
- Request logging middleware, rotating log file, and clean error handling
- Auto-generated API docs (Swagger UI)
- Automated tests with Pytest (27 tests, run on in-memory SQLite)
- Docker Compose setup (API + MySQL) and a Streamlit web interface

## Tech stack

Python 3.10+, FastAPI, SQLAlchemy 2 ORM, MySQL (PyMySQL driver), Pydantic v2, PyJWT, bcrypt, Pytest, Docker / Docker Compose, Streamlit.

## How it works

```
Streamlit UI / Swagger UI
   │  POST /analysis  (Bearer JWT + email text)
   ▼
Routers (auth.py, analysis.py)  ── get_current_user dependency checks the token
   ▼
services/analyzer.py  ── 9 rules → score, level, warning signs, recommendation
   ▼
SQLAlchemy models → MySQL (history saved against the user's id)
```

The Streamlit app never touches the database. It calls the same HTTP API as Swagger UI.

### Risk rules

| Rule | Points |
|---|---:|
| Registration / deposit / interview fee requested | 60 |
| Sensitive info requested (Aadhaar, PAN, bank details, OTP, passwords...) | 30 |
| Unrealistic salary for easy / no-experience work | 25 |
| Suspicious URL (shortener, raw IP, odd domain ending, http...) | 20 |
| Urgent or threatening language | 15 |
| "Too good to be true" phrases (no interview, guaranteed job...) | 15 |
| Free email address (gmail, yahoo...) used for recruitment | 15 |
| Asks to continue on WhatsApp / Telegram | 10 |
| Company or recruiter details missing | 10 |

Total is capped at 100. **0 to 24** = Low Risk, **25 to 59** = Suspicious, **60 and above** = Potentially Fraudulent.

Rules are simple heuristics, so they can produce false positives and false negatives. Adding or tuning a rule means editing one function and one line in the `RULES` table in `app/services/analyzer.py`.

## Setup

### Option A: Docker (API + MySQL, one command)

1. Install Docker Desktop.
2. Create a `.env` file in the project root (copy `.env.example`) and add:
   ```
   MYSQL_ROOT_PASSWORD=choose_a_simple_password   # letters and numbers only
   SECRET_KEY=a-long-random-string
   ```
   Generate a key with `python -c "import secrets; print(secrets.token_hex(32))"`.
3. Start everything:
   ```bash
   docker compose up --build
   ```
4. Open **http://127.0.0.1:8000/docs**.

Useful commands: `docker compose down` (stop, keep data), `docker compose down -v` (stop and delete the database), `docker compose logs api`.

Inside Docker the database host is `db` (the service name), not `localhost`.

### Option B: Run locally

1. Install MySQL Community Server and create a database:
   ```sql
   CREATE DATABASE opportunityshield CHARACTER SET utf8mb4;
   ```
2. Create a virtual environment and install dependencies:
   ```bash
   python -m venv venv
   source venv/bin/activate        # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Configure environment variables:
   ```bash
   cp .env.example .env            # Windows: copy .env.example .env
   ```
   Edit `.env` with your MySQL link and a random `SECRET_KEY`. If your MySQL password contains special characters, URL-encode them (`@` becomes `%40`).
4. Run:
   ```bash
   python -m uvicorn app.main:app --reload
   ```
   Tables are created automatically on startup. Open **http://127.0.0.1:8000/docs**.

## Streamlit frontend

With the API running (Docker or local):

```bash
pip install -r frontend/requirements.txt
python -m streamlit run frontend/streamlit_app.py
```

Open the URL Streamlit prints (usually http://localhost:8501). You can register, log in, analyse a message, and view or delete your history. To point it at another API address, set the `API_URL` environment variable.

## API overview

| Method | Path | Auth | Description |
|---|---|:---:|---|
| POST | `/auth/register` | No | Create an account (201) |
| POST | `/auth/login` | No | Get a JWT (form fields `username` = email, `password`) |
| POST | `/analysis` | Yes | Analyse an email and save the result (201) |
| GET | `/analysis?skip=0&limit=10` | Yes | Your history, newest first |
| GET | `/analysis/{id}` | Yes | Full details of one of your analyses |
| DELETE | `/analysis/{id}` | Yes | Delete one of your analyses (204) |
| GET | `/health` | No | Health check |

### Try it in Swagger UI

1. `POST /auth/register` with a name, email and password (min 8 characters).
2. Click **Authorize** (top right), enter the same email as *username* and your password (leave client_id and client_secret empty), then **Authorize**.
3. `POST /analysis` with:
   ```json
   {"content": "Congratulations! You have been selected for a work-from-home job with a salary of ₹50,000 per month. Pay ₹2,000 as a registration fee to confirm your position immediately."}
   ```
4. Expected result: `risk_level` **Potentially Fraudulent**, `risk_score_label` **High**, a list of warning signs, and a recommendation not to pay until the opportunity is verified.

## Security decisions

- Passwords are hashed with bcrypt (salted); plain passwords are never stored or logged.
- Login returns the same error for an unknown email and a wrong password (no account enumeration).
- Every history query filters by the logged-in user's id; other users' records return 404, not 403, so their existence is not revealed.
- Secrets come from environment variables; the app refuses to start without them. `.env` is git-ignored and excluded from the Docker image.
- The container runs the app as a non-root user.
- Logs contain user ids, scores and request info, never passwords, tokens or submitted email text.
- Unexpected errors return a generic 500 message while the full traceback goes to the log.

## Run the tests

```bash
python -m pytest
```

Tests use in-memory SQLite, so MySQL is not needed to run them.

## Project structure

```
app/
├── main.py            # app, middleware, exception handlers
├── config.py          # environment settings
├── database.py        # engine, session, get_db dependency
├── models.py          # User and Analysis tables
├── schemas.py         # Pydantic request/response models
├── security.py        # bcrypt hashing + JWT
├── dependencies.py    # get_current_user
├── logging_config.py
├── routers/           # auth.py, analysis.py
└── services/analyzer.py   # the rule engine
frontend/              # Streamlit interface
tests/                 # analyzer, auth and analysis tests
Dockerfile
docker-compose.yml
```

## Limitations and future ideas

- Rules are keyword and pattern based, so determined scammers can phrase things to avoid them.
- No rate limiting on login yet.
- Tables are created with `create_all`, which cannot change existing tables. Alembic migrations would fix this.
- Possible next steps: refresh tokens, GitHub Actions CI, free cloud deployment.