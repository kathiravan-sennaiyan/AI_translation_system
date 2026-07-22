from fastapi import APIRouter

from app.api.v1 import documents, glossary, render, review, tm, translate

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(documents.router)
api_router.include_router(tm.router)
api_router.include_router(translate.router)
api_router.include_router(review.router)
api_router.include_router(glossary.router)
api_router.include_router(render.router)
