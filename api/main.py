from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes.ask import router as ask_router


app = FastAPI(
    title="Explainable Retail Intelligence",
    description="GraphRAG-powered Retail Intelligence API",
    version="1.0.0"
)


# Allow frontend (React/Vite) to communicate with backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# API Routes
app.include_router(
    ask_router,
    prefix="/api/v1"
)


@app.get("/")
def root():
    return {
        "message": "Explainable Retail Intelligence API is running."
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "Explainable Retail Intelligence"
    }