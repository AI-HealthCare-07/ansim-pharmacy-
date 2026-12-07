from fastapi import APIRouter

from app.apis.v1.auth_routers import auth_router
from app.apis.v1.chat_routers import chat_router
from app.apis.v1.document_routers import document_router
from app.apis.v1.guide_routers import guide_router
from app.apis.v1.privacy_routers import privacy_router
from app.apis.v1.review_routers import drug_router, review_router
from app.apis.v1.user_routers import user_router
from app.apis.v1.verify_routers import verify_router

v1_routers = APIRouter(prefix="/api/v1")
v1_routers.include_router(auth_router)
v1_routers.include_router(user_router)
v1_routers.include_router(verify_router)
v1_routers.include_router(document_router)
v1_routers.include_router(privacy_router)
v1_routers.include_router(review_router)
v1_routers.include_router(guide_router)
v1_routers.include_router(chat_router)
v1_routers.include_router(drug_router)
