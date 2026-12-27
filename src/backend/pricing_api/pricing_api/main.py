from fastapi import FastAPI

from pricing_api.routers import admin, deals, pricing, status
from pricing_api.settings import get_settings


def create_app() -> FastAPI:
    get_settings()  # Fail before serving requests if configuration is invalid.
    app = FastAPI(title="CapStone Pricing")
    app.include_router(status.router, prefix="/api")
    app.include_router(pricing.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")
    app.include_router(deals.router, prefix="/api")
    return app


app = create_app()
