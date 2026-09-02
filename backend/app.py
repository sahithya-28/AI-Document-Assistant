from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import ALLOWED_ORIGINS, FASTAPI_HOST, FASTAPI_PORT, GEMINI_API_KEY
from logger import logger
from routes.health import router as health_router
from routes.upload import router as upload_router
from routes.chunk import router as chunk_router
from routes.retrieve import router as retrieve_router
from routes.ask import router as ask_router
from routes.session import router as session_router
from routes.mcp import router as mcp_router

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Validate lightweight configuration without loading models or SDK clients."""
    if GEMINI_API_KEY:
        logger.info("Application startup: Gemini configuration detected")
    else:
        logger.warning("Application startup: GEMINI_API_KEY is not configured")
    logger.info("Application startup complete; heavy services will initialize on demand")
    yield
    logger.info("Application shutdown complete")


app = FastAPI(
    title="Enterprise AI Knowledge Assistant",
    description="Phase 3 backend with PDF upload and text chunking support.",
    version="0.3.0",
    lifespan=lifespan,
)

app.include_router(health_router, prefix="/api")
app.include_router(upload_router, prefix="/api")
app.include_router(chunk_router, prefix="/api")
app.include_router(retrieve_router, prefix="/api")
app.include_router(ask_router, prefix="/api")
app.include_router(session_router, prefix="/api")
app.include_router(mcp_router, prefix="/api")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=JSONResponse)
def root() -> JSONResponse:
    return JSONResponse({"status": "ok", "message": "Enterprise AI Knowledge Assistant backend is running."})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host=FASTAPI_HOST, port=FASTAPI_PORT, reload=True)
