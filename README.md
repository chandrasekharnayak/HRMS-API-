# HRMS Dummy App (Flask + HTML) — Teaching Project

This is a **fully working dummy Hospital Resource Management System (HRMS)** designed for:
- API Testing (GET/POST/PUT/DELETE, auth, role-based access)
- UI Testing (Signup/Login/Dashboard pages)
- Database Testing (SQLite via SQLAlchemy)

## Features
### Roles
- **Patient**: book beds, schedule appointments, view/cancel their bookings
- **Doctor**: view assigned appointments, update status + add notes
- **Management Staff**: manage departments & work orders (tasks), update bed maintenance status
- **Admin**: manage users, beds, departments; view system overview

### Authentication
- UI uses **session login** (Flask-Login)
- API uses **JWT Bearer tokens** (Flask-JWT-Extended)

---

## Quick Start (Local)

### 1) Create venv and install
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
```

### 2) Configure env
Create a `.env` file (or copy `.env.example`):
```bash
cp .env.example .env
```

### 3) Run migrations + seed demo data
```bash
flask --app app.py db init
flask --app app.py db migrate -m "init"
flask --app app.py db upgrade
flask --app app.py seed
```

### 4) Run server
```bash
flask --app app.py run --debug
```

Open:
- UI: http://127.0.0.1:5000
- API docs page: http://127.0.0.1:5000/api

---

## Demo Accounts (seed command)
- Admin: `admin@hrms.local` / `Admin@123`
- Doctor: `doc1@hrms.local` / `Doctor@123`
- Staff: `staff1@hrms.local` / `Staff@123`
- Patient: `patient1@hrms.local` / `Patient@123`

---

## API Testing Examples

### Auth
```bash
curl -X POST http://127.0.0.1:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@hrms.local","password":"Admin@123"}'
```

Response contains `access_token`. Use it like:
```bash
curl http://127.0.0.1:5000/api/users \
  -H "Authorization: Bearer <ACCESS_TOKEN>"
```

---

## Docker (Optional)
```bash
docker compose up --build
```

---

## Teaching Notes / What to Test
- UI: field validation, role-based dashboards, logout, navigation, error messages
- API: schema validation, auth/401/403, CRUD flows, negative tests, rate/latency checks
- DB: verify rows inserted/updated/deleted, constraints, ownership rules (patient can only cancel own appointment)
