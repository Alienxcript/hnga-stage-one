import asyncio
from uuid_extensions import uuid7
from datetime import datetime, timezone
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from database import init_db, get_db_pool

app = FastAPI(title="Profile API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Startup ─────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    await init_db()
    app.state.pool = await get_db_pool()


@app.on_event("shutdown")
async def shutdown():
    await app.state.pool.close()


# ── Helpers ──────────────────────────────────────────────────────────────────

def get_age_group(age: int) -> str:
    if age <= 12:
        return "child"
    elif age <= 19:
        return "teenager"
    elif age <= 59:
        return "adult"
    else:
        return "senior"


async def fetch_external_apis(name: str):
    """Call all three external APIs concurrently."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        gender_task = client.get(f"https://api.genderize.io?name={name}")
        age_task    = client.get(f"https://api.agify.io?name={name}")
        nation_task = client.get(f"https://api.nationalize.io?name={name}")

        results = await asyncio.gather(gender_task, age_task, nation_task, return_exceptions=True)

    gender_resp, age_resp, nation_resp = results

    # Genderize
    if isinstance(gender_resp, Exception):
        raise HTTPException(502, detail="Genderize returned an invalid response")
    gender_data = gender_resp.json()
    if not gender_data.get("gender") or not gender_data.get("count"):
        raise HTTPException(502, detail="Genderize returned an invalid response")

    # Agify
    if isinstance(age_resp, Exception):
        raise HTTPException(502, detail="Agify returned an invalid response")
    age_data = age_resp.json()
    if age_data.get("age") is None:
        raise HTTPException(502, detail="Agify returned an invalid response")

    # Nationalize
    if isinstance(nation_resp, Exception):
        raise HTTPException(502, detail="Nationalize returned an invalid response")
    nation_data = nation_resp.json()
    countries = nation_data.get("country") or []
    if not countries:
        raise HTTPException(502, detail="Nationalize returned an invalid response")

    top_country = max(countries, key=lambda c: c["probability"])

    return {
        "gender":              gender_data["gender"],
        "gender_probability":  gender_data["probability"],
        "sample_size":         gender_data["count"],
        "age":                 age_data["age"],
        "age_group":           get_age_group(age_data["age"]),
        "country_id":          top_country["country_id"],
        "country_probability": top_country["probability"],
    }


# ── Request / Response models ────────────────────────────────────────────────

class CreateProfileRequest(BaseModel):
    name: str


# ── Routes ───────────────────────────────────────────────────────────────────

@app.post("/api/profiles", status_code=201)
async def create_profile(body: CreateProfileRequest):
    name = body.name.strip() if body.name else ""
    if not name:
        raise HTTPException(400, detail="Name is required")

    pool = app.state.pool

    # Check for existing profile (case-insensitive)
    async with pool.acquire() as conn:
        existing = await conn.fetchrow(
            "SELECT * FROM profiles WHERE LOWER(name) = LOWER($1)", name
        )

    if existing:
        return {
            "status": "success",
            "message": "Profile already exists",
            "data": dict(existing),
        }

    # Fetch from external APIs
    api_data = await fetch_external_apis(name)

    profile_id  = str(uuid7())
    created_at  = datetime.now(timezone.utc)

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO profiles
                (id, name, gender, gender_probability, sample_size,
                 age, age_group, country_id, country_probability, created_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
            RETURNING *
            """,
            profile_id,
            name,
            api_data["gender"],
            api_data["gender_probability"],
            api_data["sample_size"],
            api_data["age"],
            api_data["age_group"],
            api_data["country_id"],
            api_data["country_probability"],
            created_at,
        )

    return {"status": "success", "data": dict(row)}


@app.get("/api/profiles/{profile_id}")
async def get_profile(profile_id: str):
    pool = app.state.pool
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM profiles WHERE id = $1", profile_id)

    if not row:
        raise HTTPException(404, detail="Profile not found")

    return {"status": "success", "data": dict(row)}


@app.get("/api/profiles")
async def list_profiles(
    gender:     Optional[str] = Query(None),
    country_id: Optional[str] = Query(None),
    age_group:  Optional[str] = Query(None),
):
    pool = app.state.pool

    conditions = []
    params     = []

    if gender:
        params.append(gender.lower())
        conditions.append(f"LOWER(gender) = ${len(params)}")
    if country_id:
        params.append(country_id.upper())
        conditions.append(f"UPPER(country_id) = ${len(params)}")
    if age_group:
        params.append(age_group.lower())
        conditions.append(f"LOWER(age_group) = ${len(params)}")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    query = f"""
        SELECT id, name, gender, age, age_group, country_id
        FROM profiles
        {where}
        ORDER BY created_at DESC
    """

    async with pool.acquire() as conn:
        rows = await conn.fetch(query, *params)

    data = [dict(r) for r in rows]
    return {"status": "success", "count": len(data), "data": data}


@app.delete("/api/profiles/{profile_id}", status_code=204)
async def delete_profile(profile_id: str):
    pool = app.state.pool
    async with pool.acquire() as conn:
        result = await conn.execute("DELETE FROM profiles WHERE id = $1", profile_id)

    if result == "DELETE 0":
        raise HTTPException(404, detail="Profile not found")


# ── Global error handler for validation errors ───────────────────────────────

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    errors = exc.errors()
    # Check if it's a type error vs missing field
    for e in errors:
        if e["type"] in ("missing", "value_error"):
            return JSONResponse(status_code=400, content={"status": "error", "message": "Name is required"})
    return JSONResponse(status_code=422, content={"status": "error", "message": "Invalid type"})


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"status": "error", "message": exc.detail},
    )
