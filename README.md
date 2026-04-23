# Profile API

A REST API that accepts a name, enriches it via three external APIs (Genderize, Agify, Nationalize), persists results in PostgreSQL, and exposes CRUD endpoints.

Built with **Python + FastAPI + asyncpg + PostgreSQL**.

---

## Tech Stack

| Layer | Choice |
|-------|--------|
| Framework | FastAPI (async) |
| Server | Uvicorn |
| Database driver | asyncpg (native async PostgreSQL) |
| HTTP client | httpx (async) |
| IDs | UUID v7 (time-sortable) |

---

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/profiles` | Create a profile (idempotent by name) |
| `GET` | `/api/profiles` | List all profiles (filterable) |
| `GET` | `/api/profiles/{id}` | Get a single profile |
| `DELETE` | `/api/profiles/{id}` | Delete a profile |

### POST /api/profiles

```json
// Request
{ "name": "ella" }

// 201 Created — new profile
{
  "status": "success",
  "data": {
    "id": "b3f9c1e2-...",
    "name": "ella",
    "gender": "female",
    "gender_probability": 0.99,
    "sample_size": 1234,
    "age": 46,
    "age_group": "adult",
    "country_id": "DRC",
    "country_probability": 0.85,
    "created_at": "2026-04-01T12:00:00Z"
  }
}

// 200 OK — already exists
{
  "status": "success",
  "message": "Profile already exists",
  "data": { ...existing profile... }
}
```

### GET /api/profiles

Optional query params: `gender`, `country_id`, `age_group` (all case-insensitive).

```
GET /api/profiles?gender=male&country_id=NG&age_group=adult
```

### DELETE /api/profiles/{id}

Returns `204 No Content` on success.

---

## Classification Rules

| Field | Logic |
|-------|-------|
| `age_group` | 0–12 → child · 13–19 → teenager · 20–59 → adult · 60+ → senior |
| `country_id` | Country with highest probability from Nationalize |
| `gender` | From Genderize API |

---

## Error Responses

All errors follow:
```json
{ "status": "error", "message": "..." }
```

| Code | Trigger |
|------|---------|
| 400 | Missing or empty name |
| 422 | Invalid request type |
| 404 | Profile not found |
| 502 | External API returned invalid/null data |
| 500 | Unexpected server error |

502 message format: `"<ApiName> returned an invalid response"`

---

## Running Locally

### Prerequisites
- Python 3.11+
- PostgreSQL running locally (or a remote URL)

### Setup

```bash
# Clone & enter directory
git clone <repo-url>
cd profile-api

# Create virtual environment
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env — set DATABASE_URL

# Start server
uvicorn main:app --reload --port 8000
```

The API will be live at `http://localhost:8000`.

Interactive docs: `http://localhost:8000/docs`

---

## Deploying to Railway

1. Push this repo to GitHub
2. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub repo
3. Add a **PostgreSQL** plugin to the project
4. Railway auto-injects `DATABASE_URL` — no manual config needed
5. Set `PORT` env var if needed (Railway sets it automatically)

Your API will be live at `https://yourapp.up.railway.app`.

---

## Deploying to Heroku

```bash
heroku create your-app-name
heroku addons:create heroku-postgresql:essential-0
git push heroku main
```

---

## Testing

```bash
# Create a profile
curl -X POST https://yourapp.domain/api/profiles \
  -H "Content-Type: application/json" \
  -d '{"name": "emmanuel"}'

# Get all profiles
curl https://yourapp.domain/api/profiles

# Filter profiles
curl "https://yourapp.domain/api/profiles?gender=male&country_id=NG"

# Get single profile
curl https://yourapp.domain/api/profiles/<id>

# Delete profile
curl -X DELETE https://yourapp.domain/api/profiles/<id>
```

---

## Project Structure

```
profile-api/
├── main.py          # FastAPI app, routes, business logic
├── database.py      # asyncpg pool + schema initialisation
├── requirements.txt
├── Procfile         # For Heroku/Railway
├── railway.json     # Railway deploy config
├── .env.example
└── README.md
```
