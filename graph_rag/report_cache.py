"""
graph_rag/report_cache.py

One shared, process-wide cache of IngestionRunResult per project/source, so
every consumer -- /api/v1/calculated-report, /api/v1/ask's SQLRetriever, and
GraphRetriever (which reads what ingestion wrote into the graph) -- runs the
real schema-discovery -> calculation pipeline exactly once per source
instead of each maintaining its own copy or re-running it per request.

The first computation for a given source can take anywhere from a second
to a few minutes depending on data volume, network latency to the customer's
database, and whether an SSL renegotiation retry was needed -- there is no
size limit on "any database" a customer might connect. Rather than holding
one HTTP request (and, in front of most real deployments, a reverse proxy
or load balancer with its own much shorter idle-connection timeout) open
for however long that takes, computation runs in a background thread and
callers poll get_status()/get_report() -- see api/routes/calculated_report.py
for the polling contract used by the console.

There is no mock fallback here: if discovery or the calculation chain
fails, the failure is recorded and surfaced to callers, never silently
swallowed.
"""
from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Optional

from db_project.manager import ProjectManager
from graph_rag.ingestion.pipeline import IngestionPipeline, IngestionRunResult

_pm = ProjectManager()
_cache: dict[str, IngestionRunResult] = {}
_jobs: dict[str, Future] = {}
_jobs_lock = threading.Lock()
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="report-ingest")


def _key(project_id: str, source_name: str) -> str:
    return f"{project_id}:{source_name}"


def _run(project_id: str, source_name: str) -> IngestionRunResult:
    pipeline = IngestionPipeline(project_id, pm=_pm)
    pipeline.run_schema_discovery(source_name)
    result = pipeline.run_full_pipeline(source_name)
    _cache[_key(project_id, source_name)] = result
    return result


def get_status(project_id: str, source_name: str, refresh: bool = False) -> dict:
    """
    Non-blocking. Starts the ingestion pipeline in the background the first
    time it's asked for (or when refresh=True), and immediately reports:
      - {"status": "done", "result": IngestionRunResult}
      - {"status": "running"}
      - {"status": "error", "error": "..."}
    """
    key = _key(project_id, source_name)

    if not refresh and key in _cache:
        return {"status": "done", "result": _cache[key]}

    with _jobs_lock:
        fut = _jobs.get(key)
        if fut is None or (refresh and fut.done()):
            fut = _executor.submit(_run, project_id, source_name)
            _jobs[key] = fut

    if not fut.done():
        return {"status": "running"}

    try:
        return {"status": "done", "result": fut.result()}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def get_report(project_id: str, source_name: str, refresh: bool = False, wait: bool = True) -> IngestionRunResult:
    """
    Blocking convenience wrapper for internal, non-HTTP callers (e.g.
    retrieval/sql/retriever.py, retrieval/graph/retriever.py) that need the
    result directly rather than a polling handle. Reuses the same
    background job -- calling this while a poller elsewhere is checking
    get_status() for the same project/source shares one computation, not
    two.
    """
    status = get_status(project_id, source_name, refresh=refresh)
    if status["status"] == "done":
        return status["result"]
    if status["status"] == "error":
        raise RuntimeError(status["error"])
    if not wait:
        raise TimeoutError("Report is still being computed.")

    key = _key(project_id, source_name)
    fut = _jobs[key]
    return fut.result()  # blocks until the background job finishes


def invalidate(project_id: str, source_name: str) -> None:
    key = _key(project_id, source_name)
    _cache.pop(key, None)
    with _jobs_lock:
        _jobs.pop(key, None)


def project_manager() -> ProjectManager:
    return _pm
