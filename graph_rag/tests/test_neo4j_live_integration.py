"""
graph_rag/tests/test_neo4j_live_integration.py

Real, live Neo4j integration tests -- not the fake-driver unit test in
test_lineage_neo4j_properties.py, and not the JSON-fallback tests every
other suite exercises. These connect to an actual Neo4j instance (see
docker-compose.yml at repo root) and are automatically skipped if one
isn't reachable, so `pytest` stays green in this sandbox (no live Neo4j
available here) while still giving a real pass/fail the moment you run
`docker compose up -d` and re-run:

    docker compose up -d
    pytest graph_rag/tests/test_neo4j_live_integration.py -v

A skipped run here must never be reported as "PASS" anywhere -- see
SYSTEM_HEALTH.md's distinction between code-level verification and live
integration.
"""
from __future__ import annotations

import socket

import pytest

from graph_rag.lineage.graph_builder import GraphBuilder
from graph_rag.calculations.records import Calculation


def _neo4j_reachable() -> bool:
    try:
        s = socket.create_connection(("localhost", 7687), timeout=1.5)
        s.close()
        return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(
    not _neo4j_reachable(),
    reason="No live Neo4j reachable on bolt://localhost:7687 -- run `docker compose up -d` "
           "to execute this test suite for real. It is SKIPPED, not passed, without it.",
)


@pytest.fixture
def gb():
    builder = GraphBuilder("neo4j_live_test")
    assert not builder.using_fallback, (
        "Neo4j port is open but GraphBuilder still fell back -- check "
        "GRAPH_RAG_NEO4J_USER/PASSWORD match docker-compose.yml"
    )
    yield builder
    # Clean up this test's nodes so re-runs are idempotent.
    with builder._driver.session() as session:
        session.run(
            "MATCH (n {project_id: $pid}) DETACH DELETE n", pid=builder.project_id
        )
    builder.close()


def test_health_check_reports_connected(gb):
    health = gb.health_check()
    assert health["connected"] is True
    assert health["mode"] == "neo4j"


def test_schema_constraints_were_created(gb):
    report = gb.schema_report()
    assert report["mode"] == "neo4j"
    assert report["constraints"] > 0, "expected _ensure_schema() to have created constraints on startup"


def test_upsert_and_read_relationship(gb):
    gb.upsert_entity("Store", "109", {"tier": "vulnerable", "region": "South"})
    gb.upsert_entity("SKU", "1001", {"category": "Beverages"})
    gb.upsert_relationship("SELLS", "Store", "109", "SKU", "1001", {"since": "2026-01-01"})

    rels = gb.get_relationships("Store", "109")
    assert any(r["relationship"] == "SELLS" and r["to"] == "1001" for r in rels), rels


def test_merge_semantics_prevent_duplicates_on_repeated_ingestion(gb):
    for _ in range(2):
        gb.upsert_entity("Store", "110", {"tier": "vulnerable"})
        gb.upsert_entity("SKU", "1002", {"category": "Beverages"})
        gb.upsert_relationship("SELLS", "Store", "110", "SKU", "1002")

    with gb._driver.session() as session:
        node_count = session.run(
            "MATCH (n:Store {id: '110', project_id: $pid}) RETURN count(n) AS c",
            pid=gb.project_id,
        ).single()["c"]
        rel_count = session.run(
            "MATCH (:Store {id: '110', project_id: $pid})-[r:SELLS]->(:SKU {id: '1002', project_id: $pid}) "
            "RETURN count(r) AS c",
            pid=gb.project_id,
        ).single()["c"]
    assert node_count == 1, "MERGE should not have created a duplicate Store node"
    assert rel_count == 1, "MERGE should not have created a duplicate SELLS relationship"


def test_project_isolation_prevents_cross_project_reads():
    gb_a = GraphBuilder("project_a_isolation_test")
    gb_b = GraphBuilder("project_b_isolation_test")
    try:
        gb_a.upsert_entity("Store", "109", {"tier": "vulnerable_A"})
        gb_b.upsert_entity("Store", "109", {"tier": "vulnerable_B"})

        with gb_a._driver.session() as session:
            row = session.run(
                "MATCH (n:Store {id: '109', project_id: $pid}) RETURN n.tier AS tier",
                pid="project_a_isolation_test",
            ).single()
        assert row["tier"] == "vulnerable_A", "project A's Store 109 must not see project B's data"
    finally:
        for gb in (gb_a, gb_b):
            with gb._driver.session() as session:
                session.run("MATCH (n {project_id: $pid}) DETACH DELETE n", pid=gb.project_id)
            gb.close()


def test_upsert_calculation_writes_full_lineage_chain(gb):
    calc = Calculation(
        metric_name="Baseline",
        project_id=gb.project_id,
        store_id="109", sku="1001",
        period_start="2026-06-01", period_end="2026-06-01",
        formula="baseline_trailing_window.v1.2",
        parameters={"window_periods": 70},
        business_rule="baseline_trailing_window",
        business_rule_version="v1.2",
        output_value=42.0,
        input_refs=["sales:109:1001"],
    )
    gb.upsert_calculation(calc)

    node = gb._get_calculation_node(calc.calculation_id)
    assert node is not None
    assert node["metric_name"] == "Baseline"

    rels = gb.get_relationships("Calculation", calc.calculation_id)
    rel_types = {r["relationship"] for r in rels}
    assert "FOLLOWS" in rel_types
    assert "USES" in rel_types
