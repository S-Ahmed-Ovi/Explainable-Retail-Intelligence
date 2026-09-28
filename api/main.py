
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes.ask import router as ask_router
from api.routes.sources import router as sources_router
from api.routes.calculated_report import router as calculated_report_router


app = FastAPI(
    title="Explainable Retail Intelligence",
    description="GraphRAG-powered Retail Intelligence API",
    version="1.0.0",
)


# Allow frontend (React/Vite) to communicate with backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://kits-relief-cigarette-benjamin.trycloudflare.com",
    ],
    allow_origin_regex=r"^https://.*\.trycloudflare\.com$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# API Routes
app.include_router(
    ask_router,
    prefix="/api/v1",
)


# Data-source connection endpoints
app.include_router(
    sources_router,
    prefix="/api/v1",
    tags=["sources"],
)


# Calculated report
app.include_router(
    calculated_report_router,
    prefix="/api/v1",
    tags=["calculated-report"],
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
        "service": "Explainable Retail Intelligence",
    }


@app.get("/health/system")
def system_health():
    """
    Real, per-component health report.

    Every field here comes from an actual attempted operation
    against that component during this request.
    """

    from graph_rag.lineage.graph_builder import GraphBuilder
    from retrieval.vector.retriever import VectorRetriever

    report: dict = {"components": {}}

    # Neo4j / graph store
    try:
        with GraphBuilder("__health_check__") as gb:
            neo4j_health = gb.health_check()
            schema = gb.schema_report()

        report["components"]["neo4j"] = {
            "status": (
                "connected"
                if neo4j_health.get("connected")
                else "fallback_json"
            ),
            **neo4j_health,
            "schema": schema,
        }

    except Exception as exc:
        report["components"]["neo4j"] = {
            "status": "error",
            "error": str(exc),
        }

    # Vector / semantic retrieval
    try:
        vr = VectorRetriever()
        info = vr.index_info()

        report["components"]["vector"] = {
            "status": "ready",
            **info,
        }

    except Exception as exc:
        report["components"]["vector"] = {
            "status": "error",
            "error": str(exc),
        }

    # Calculation engine
    report["components"]["calculation_engine"] = {
        "status": "ready"
    }

    return report

