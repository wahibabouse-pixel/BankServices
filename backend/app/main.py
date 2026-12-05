from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from sqlalchemy import text
from app.core.config import get_settings
from app.core.database import engine
from app.routers import auth, client, admin

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure extra demo tables exist
    async with engine.begin() as conn:
        await conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS bank.account_requests (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    first_name TEXT NOT NULL,
                    last_name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    phone TEXT,
                    role TEXT NOT NULL DEFAULT 'CLIENT',
                    password_hash TEXT,
                    pin_hash TEXT,
                    national_id TEXT,
                    account_type TEXT,
                    currency CHAR(3),
                    secret_code_hash TEXT,
                    message TEXT,
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    decided_at TIMESTAMPTZ,
                    decided_by UUID
                )
                """
            )
        )
        await conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS bank.system_parameters (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
        )
        # seed professional codes if missing
        await conn.execute(
            text(
                """
                INSERT INTO bank.system_parameters (key, value)
                VALUES ('agent_code', :a), ('admin_code', :b)
                ON CONFLICT (key) DO NOTHING
                """
            ),
            {"a": settings.AGENT_CODE, "b": settings.ADMIN_CODE},
        )
        # ensure CURRENT / SAVINGS account types
        await conn.execute(
            text(
                """
                INSERT INTO bank.account_types (code, name)
                VALUES ('CURRENT', 'Courant'), ('SAVINGS', 'Épargne')
                ON CONFLICT (code) DO NOTHING
                """
            )
        )
    yield
    await engine.dispose()


app = FastAPI(
    title="BNA BankServices API",
    description="API de démonstration — Banque Nationale d'Algérie",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(client.router, prefix="/api")
app.include_router(admin.router, prefix="/api")


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "BNA BankServices"}


# Optional: serve frontend in production-like mode
frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
