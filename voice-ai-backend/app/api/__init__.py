"""
API router aggregator - mounts all controllers under /api prefix
"""
from fastapi import APIRouter
from app.controllers import supervisor, requests, transfers

# Create the main API router with /api prefix
api_router = APIRouter(prefix="/api")

# Include all controller routers (they will be mounted under /api)
api_router.include_router(supervisor.router)
api_router.include_router(requests.router)
api_router.include_router(transfers.router)
