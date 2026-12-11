from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import IMAGES_DIR, settings
from app.core.database import Base, SessionLocal, engine
from app.models import Attempt, AttemptAnswer, Exam, Question, QuestionImage, User  # noqa: F401
from app.routers import admin_exams, admin_questions, auth, student_exams
from app.services.seed import seed_default_users


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_default_users(db)
    finally:
        db.close()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


# Expõe SOMENTE as imagens: montar storage/ inteiro publicaria o banco SQLite.
app.mount("/media/images", StaticFiles(directory=str(IMAGES_DIR)), name="media")

app.include_router(auth.router, prefix="/api")
app.include_router(admin_exams.router, prefix="/api")
app.include_router(admin_questions.router, prefix="/api")
app.include_router(student_exams.router, prefix="/api")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
