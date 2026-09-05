#!/usr/bin/env python3
"""
RazorGrowth AI - Startup Script
Run this script to start the backend and web server.
"""

import sys
import uvicorn
from backend.app.config import settings

def main():
    print("=" * 70)
    print(" 🚀 Starting RazorGrowth AI (Track 01: AI Growth & Agentic Commerce)")
    print("=" * 70)
    print(f" • Shopper Storefront & AI Concierge: http://localhost:{settings.PORT}/")
    print(f" • Merchant Growth Dashboard:        http://localhost:{settings.PORT}/merchant")
    print(f" • Cryptographic Audit Ledger:       http://localhost:{settings.PORT}/audit")
    print(f" • Interactive API Docs:             http://localhost:{settings.PORT}/docs")
    print("=" * 70)
    print(" Press Ctrl+C to stop the server.\n")

    uvicorn.run(
        "backend.app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=True
    )

if __name__ == "__main__":
    main()
