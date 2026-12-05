import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import models  # noqa: F401  (register tables)
from .config import CORS_ORIGINS
from .database import Base, SessionLocal, engine
from .migrate import upgrade
from .routers import admin, auth, doctor, lookup, patient
from .seed import seed
from .services import ServiceError, get_settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    upgrade(engine)
    with SessionLocal() as db:
        seed(db)
        get_settings(db)
        db.commit()
    yield


app = FastAPI(title="Jeevan HealthCare Appointment Management API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


# Every state-changing call checks a slot and then writes, so two calls at the same moment could
# both pass the check (the load test showed two staff confirming one recommendation twice).
# This server runs as one process, so writes are taken one at a time; reads stay concurrent.
# Sign-in and registration are left out: they only hash passwords and rely on unique e-mail.
_write_lock = asyncio.Lock()
_UNLOCKED = ("/api/auth/",)


@app.middleware("http")
async def serialize_writes(request: Request, call_next):
    if request.method in ("GET", "HEAD", "OPTIONS") or request.url.path.startswith(_UNLOCKED):
        return await call_next(request)
    async with _write_lock:
        return await call_next(request)


@app.exception_handler(ServiceError)
async def service_error_handler(_: Request, exc: ServiceError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.get("/api/health")
def health():
    return {"status": "ok"}


for r in (auth.router, lookup.router, patient.router, doctor.router, admin.router):
    app.include_router(r)
