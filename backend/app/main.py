import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse

from .config import settings
from .api.shopper_routes import router as shopper_router
from .api.checkout_routes import router as checkout_router
from .api.merchant_routes import router as merchant_router

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Production-Grade AI Merchant Growth & Agentic Commerce Platform for Razorpay AI Buildathon (Track 01)"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API Routers
app.include_router(shopper_router, prefix=settings.API_PREFIX)
app.include_router(checkout_router, prefix=settings.API_PREFIX)
app.include_router(merchant_router, prefix=settings.API_PREFIX)

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_DIR.mkdir(exist_ok=True, parents=True)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.get("/", response_class=HTMLResponse)
async def serve_storefront():
    """Serves the Shopper Storefront & AI Concierge interface."""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return HTMLResponse("<h1>RazorGrowth AI Storefront</h1><p>Static UI loading...</p>")

@app.get("/merchant", response_class=HTMLResponse)
async def serve_merchant_dashboard():
    """Serves the Merchant Growth Dashboard."""
    merchant_file = STATIC_DIR / "merchant.html"
    if merchant_file.exists():
        return FileResponse(merchant_file)
    return HTMLResponse("<h1>RazorGrowth AI Merchant Dashboard</h1>")

@app.get("/audit", response_class=HTMLResponse)
async def serve_audit_explorer():
    """Serves the Hash-Chained Audit Ledger Explorer."""
    audit_file = STATIC_DIR / "audit.html"
    if audit_file.exists():
        return FileResponse(audit_file)
    return HTMLResponse("<h1>RazorGrowth AI Audit Ledger Explorer</h1>")

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "mode": "test_mode"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host=settings.HOST, port=settings.PORT, reload=True)
