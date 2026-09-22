"""
Regression test for the Neo4j property-type bug in
graph_rag/lineage/graph_builder.py: `Calculation.to_dict()` includes a
nested `parameters` dict, which used to be handed straight to Cypher's
`SET n += $props`. A real Neo4j instance rejects nested maps as node/
relationship properties ("Property values can only be of primitive types
or arrays thereof"), so every Calculation upsert would fail against a live
Neo4j instance -- invisible to every other test in this suite because the
`neo4j` package isn't installed here, so GraphBuilder always falls back to
the local JSON store (which happily persists native Python dicts).

This test injects a minimal fake `neo4j` module so GraphBuilder takes the
live-driver code path, and asserts every property payload it hands to
`session.run()` is Neo4j-safe (a primitive, or an array of primitives --
never a dict).
"""
from __future__ import annotations

import sys
import types

import pytest


def _install_fake_neo4j(captured_props: list[dict]):
    class FakeResult:
        def single(self):
            return None

        def __iter__(self):
            return iter([])

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def run(self, query, **kwargs):
            if "props" in kwargs:
                captured_props.append(kwargs["props"])
            if "rows" in kwargs:
                for row in kwargs["rows"]:
                    if "props" in row:
                        captured_props.append(row["props"])
            return FakeResult()

    class FakeDriver:
        def session(self):
            return FakeSession()

        def close(self):
            pass

    class FakeGraphDatabase:
        @staticmethod
        def driver(uri, auth=None):
            return FakeDriver()

    fake_module = types.ModuleType("neo4j")
    fake_module.GraphDatabase = FakeGraphDatabase
    sys.modules["neo4j"] = fake_module


def _is_neo4j_safe(value) -> bool:
    if value is None or isinstance(value, (str, int, float, bool)):
        return True
    if isinstance(value, list):
        return all(_is_neo4j_safe(v) for v in value)
    return False


@pytest.fixture
def fake_neo4j_props(monkeypatch):
    captured: list[dict] = []
    _install_fake_neo4j(captured)
    yield captured
    sys.modules.pop("neo4j", None)


def test_upsert_calculation_never_sends_nested_dict_properties(fake_neo4j_props):
    from graph_rag.calculations.records import Calculation
    from graph_rag.lineage.graph_builder import GraphBuilder

    gb = GraphBuilder("proj1")
    assert not gb.using_fallback, "expected the fake live Neo4j driver path to be used"

    calc = Calculation(
        metric_name="Baseline",
        project_id="proj1",
        store_id="1",
        sku="SKU-A",
        period_start="2026-01-01",
        period_end="2026-01-01",
        formula="baseline_trailing_window.v1.2",
        parameters={"window_periods": 70, "weighting": "linear_recency"},
        business_rule="baseline_trailing_window",
        business_rule_version="v1.2",
        output_value=12.5,
        input_refs=["sales:1:SKU-A"],
        lineage=[],
    )
    gb.upsert_calculation(calc)

    assert fake_neo4j_props, "expected at least one property payload to have been captured"
    for props in fake_neo4j_props:
        for key, value in props.items():
            assert _is_neo4j_safe(value), (
                f"property '{key}' has a non-Neo4j-safe value {value!r} of type "
                f"{type(value)} -- nested dicts/maps must be JSON-encoded before "
                f"being sent to Neo4j"
            )
