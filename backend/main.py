from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.v1.routes.auth import router as auth_router
from api.v1.routes.calendar import router as calendar_router
from api.v1.routes.documents import router as documents_router
from api.v1.routes.google_calendar import router as google_calendar_router
from api.v1.routes.orchestrator import router as orchestrator_router
from api.v1.routes.plans import router as plans_router
from api.v1.routes.progress import router as progress_router
from api.v1.routes.recall import router as recall_router
from api.v1.routes.study import router as study_router
from api.v1.routes.tests import router as tests_router
from core.config.settings import get_settings
from core.metrics import setup_metrics

app = FastAPI(title="Backend API")

setup_metrics(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in get_settings().cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(calendar_router, prefix="/api/v1")
app.include_router(documents_router, prefix="/api/v1")
app.include_router(google_calendar_router, prefix="/api/v1")
app.include_router(orchestrator_router, prefix="/api/v1")
app.include_router(plans_router, prefix="/api/v1")
app.include_router(progress_router, prefix="/api/v1")
app.include_router(recall_router, prefix="/api/v1")
app.include_router(study_router, prefix="/api/v1")
app.include_router(tests_router, prefix="/api/v1")
