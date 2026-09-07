from fastapi import FastAPI

from api.routes.ask import router as ask_router


app = FastAPI(
    title="Explainable Retail Intelligence",
    description="GraphRAG-powered Retail Intelligence API",
    version="1.0.0"
)


app.include_router(
    ask_router,
    prefix="/api/v1"
)


@app.get("/")
def root():
    return {
        "message": "Explainable Retail Intelligence API is running."
    }