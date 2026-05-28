from fastapi import APIRouter

from app.api.facebook import router as facebook_router

api_router = APIRouter()
api_router.include_router(facebook_router)
