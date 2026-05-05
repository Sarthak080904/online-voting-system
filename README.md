# Online Voting System

A Flask and PostgreSQL based online voting system for managing voter registration, elections, candidates, voting, approvals, and results.

## Features

- Voter registration and login with JWT authentication
- Admin approval flow for registered voters
- Election creation and management
- Candidate application, approval, and rejection workflow
- One-vote-per-election enforcement
- Election status updates for upcoming, ongoing, and completed elections
- Results view for ongoing elections
- PostgreSQL schema included for local setup

## Tech Stack

- Python
- Flask
- SQLAlchemy
- PostgreSQL
- Flask-JWT-Extended
- HTML, CSS, and JavaScript

## Project Structure

```text
.
├── app.py
├── schema.sql
├── requirements.txt
├── .env.example
└── static/
    ├── index.html
    ├── login.html
    ├── register.html
    ├── admin.html
    ├── voter.html
    └── style.css
```

## Getting Started

### Prerequisites

- Python 3.10 or later
- PostgreSQL
- Git

### Installation

1. Clone the repository:

```bash
git clone <repository-url>
cd online-voting-system
```

2. Create and activate a virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Create an environment file:

```bash
copy .env.example .env
```

5. Update `.env` with your PostgreSQL username, password, host, and JWT secret.

6. Start the Flask application:

```bash
python app.py
```

7. Open the app at:

```text
http://localhost:5000
```

## Default Admin

The application creates a default admin account during database initialization:

```text
Username: admin
Password: admin123
```

Change the default admin credentials before using this project outside local development.

## Environment Variables

| Variable | Description |
| --- | --- |
| `DB_NAME` | PostgreSQL database name |
| `DB_USER` | PostgreSQL username |
| `DB_PASSWORD` | PostgreSQL password |
| `DB_HOST` | PostgreSQL host |
| `DB_PORT` | PostgreSQL port |
| `DB_URL` | Full SQLAlchemy database connection URL |
| `JWT_SECRET` | Secret key used to sign JWT tokens |
| `JWT_ACCESS_TOKEN_EXPIRES` | JWT expiry time in seconds |
| `FLASK_DEBUG` | Enables Flask debug mode when set to `true` |
| `PORT` | Local server port |
| `CORS_ORIGINS` | Allowed CORS origins |

## Notes

- `.env` and `venv/` are intentionally ignored and should not be committed.
- `schema.sql` is included as a reference for the PostgreSQL database structure.
- This project is intended as a learning and portfolio project.

