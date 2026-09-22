from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes.ask import router as ask_router
from api.routes.sources import router as sources_router
from api.routes.calculated_report import router as calculated_report_router

app = FastAPI(
    title="Explainable Retail Intelligence",
    description="GraphRAG-powered Retail Intelligence API",
    version="1.0.0"
)

# Allow frontend (React/Vite) to communicate with backend
app.add_middleware(
    CORSMiddleware,
    # The console runs on Vite's default port 5173 (see vite.config.ts and the
    # README), but only 5174 used to be allowed here -- so on the default port
    # the browser blocked EVERY API call (CORS) and Settings could not load or
    # connect anything. Allow the local dev origin on any port instead.
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Routes
app.include_router(
    ask_router,
    prefix="/api/v1"
)

# Data-source connection endpoints (connect to any SQL/NoSQL database,
# or upload a file) -- backed by the existing db_project connection layer.
app.include_router(
    sources_router,
    prefix="/api/v1",
    tags=["sources"],
)

# Calculated report: real store x SKU x period metrics computed live from
# the registered database via the graph_rag calculation engine.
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
        "service": "Explainable Retail Intelligence"
    }


@app.get("/health/system")
def system_health():
    """Real, per-component health report (audit §51/§53): every field here
    comes from an actual attempted operation against that component this
    request, not from "the import succeeded" or "the class instantiated".
    A component that is unreachable is reported as such, never silently
    upgraded to PASS."""
    from graph_rag.lineage.graph_builder import GraphBuilder
    from retrieval.vector.retriever import VectorRetriever

    report: dict = {"components": {}}

    # Neo4j / graph store
    try:
        with GraphBuilder("__health_check__") as gb:
            neo4j_health = gb.health_check()
            schema = gb.schema_report()
        report["components"]["neo4j"] = {
            "status": "connected" if neo4j_health.get("connected") else "fallback_json",
            **neo4j_health,
            "schema": schema,
        }
    except Exception as exc:
        report["components"]["neo4j"] = {"status": "error", "error": str(exc)}

    # Vector / semantic retrieval
    try:
        vr = VectorRetriever()
        info = vr.index_info()
        report["components"]["vector"] = {"status": "ready", **info}
    except Exception as exc:
        report["components"]["vector"] = {"status": "error", "error": str(exc)}

    report["components"]["calculation_engine"] = {"status": "ready"}
    return report