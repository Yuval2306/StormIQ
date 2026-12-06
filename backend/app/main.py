from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import auth
from app.api import chat, operational, speech, storms, strategic
from app.config import get_settings
from app.scoring.methodology import METHODOLOGY_VERSION


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="StormIQ API", version="0.1.0")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
    app.include_router(auth.router)
    app.include_router(strategic.router)
    app.include_router(chat.router)
    app.include_router(operational.router)
    app.include_router(storms.router)
    app.include_router(speech.router)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "methodology_version": METHODOLOGY_VERSION}

    return app


app = create_app()
