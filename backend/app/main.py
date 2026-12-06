from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import auth
from app.api import chat, internal, operational, speech, storms, strategic
from app.config import get_settings
from app.scoring.methodology import METHODOLOGY_VERSION


def create_app() -> FastAPI:
    s = get_settings()
    if s.environment == "worker":  # that mode skips the login checks; it must never serve requests
        raise RuntimeError("ENVIRONMENT=worker is for scheduled jobs; the API needs production or development")
    docs = {} if not s.is_production else {"docs_url": None, "redoc_url": None, "openapi_url": None}  # no public schema
    app = FastAPI(title="StormIQ API", version="0.1.0", **docs)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
    app.include_router(auth.router)
    app.include_router(strategic.router)
    app.include_router(chat.router)
    app.include_router(operational.router)
    app.include_router(storms.router)
    app.include_router(speech.router)
    app.include_router(internal.router)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "methodology_version": METHODOLOGY_VERSION}

    return app


app = create_app()
