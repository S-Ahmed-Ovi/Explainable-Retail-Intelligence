"""
tests/test_audit_fixes.py

Regression tests for the Phase-2 backend audit fixes:
  1. Baseline cold-start no longer leaks current actual into current
     baseline; it's flagged insufficient_history and excluded from OOS
     scoring instead.
  2. Graph evidence is honestly labeled neo4j vs graph_fallback_json, and
     that label survives into the evidence package (it isn't dropped).
  3. Vector retrieval is real embedding similarity search, not keyword
     overlap -- it must find paraphrases with zero shared keywords.
"""
from __future__ import annotations

import pandas as pd
import pytest

from graph_rag.calculations.stages import baseline, corrected_sales
from graph_rag.calculations import engine as calc_engine
from evidence.builder import EvidenceBuilder
from retrieval.vector.retriever import VectorRetriever


def _corrected_df(store, sku, qtys, start="2026-01-01"):
    dates = pd.date_range(start, periods=len(qtys), freq="D")
    return pd.DataFrame({
        "store_id": store, "sku": sku,
        "period_start": dates, "period_end": dates,
        "qty_sold": qtys, "is_outlier": 0, "corrected_qty": qtys,
    })


# ── 1. Baseline cold-start leakage ──────────────────────────────────────

def test_cold_start_baseline_is_not_leaked_from_current_actual():
    df = _corrected_df("1", "SKU-A", [50])
    out = baseline.run(df, window=5, min_periods=1)
    assert pd.isna(out.iloc[0]["baseline_rate"]), (
        "baseline must not fall back to the current period's own actual "
        "sales -- that is look-ahead leakage"
    )
    assert out.iloc[0]["baseline_status"] == "insufficient_history"


def test_insufficient_history_rows_never_score_as_oos():
    """End-to-end: a store/SKU with zero prior history and zero peers
    must not produce a spurious OOS flag or lost-sales value just because
    its (undefined) baseline compared unfavorably to its own actual."""
    raw = pd.DataFrame({
        "store_id": ["1"], "sku": ["SKU-A"],
        "ts": pd.to_datetime(["2026-01-01"]),
        "qty": [5], "sold_price_each": [10.0],
    })
    result = calc_engine.CalculationEngine(project_id="test").run(raw_sales=raw)
    row = result.report_df.iloc[0]
    assert row["is_oos"] == 0
    assert row["lost_sales_volume"] == 0
    assert pd.isna(row["lost_sales_value"]) or row["lost_sales_value"] == 0


# ── 2. Graph evidence source labeling survives into the evidence package ─

def test_evidence_builder_preserves_graph_source_label():
    retrieval_result = {
        "results": {
            "graph": {
                "source": "graph_fallback_json",
                "is_live_graph_db": False,
                "relationships": [{"from": "Store 1", "relationship": "SELLS", "to": "SKU-A"}],
            },
            "vector": {"documents": [], "method": "tfidf_truncated_svd"},
            "sql": {"data": {}},
        }
    }
    package = EvidenceBuilder().build(
        retrieval_result=retrieval_result,
        calculation_trace=[],
        root_cause_result={},
        validation_result={},
    )
    assert package["graph_evidence"][0]["source"] == "graph_fallback_json"
    assert package["graph_evidence"][0]["is_live_graph_db"] is False


def test_evidence_builder_marks_live_neo4j_when_flagged():
    retrieval_result = {
        "results": {
            "graph": {
                "source": "neo4j",
                "is_live_graph_db": True,
                "relationships": [{"from": "Store 1", "relationship": "SELLS", "to": "SKU-A"}],
            },
        }
    }
    package = EvidenceBuilder().build(
        retrieval_result=retrieval_result,
        calculation_trace=[],
        root_cause_result={},
        validation_result={},
    )
    assert package["graph_evidence"][0]["source"] == "neo4j"
    assert package["graph_evidence"][0]["is_live_graph_db"] is True


# ── 3. Vector retrieval is real semantic search ─────────────────────────

def test_vector_retrieval_finds_paraphrase_with_no_shared_keywords():
    vr = VectorRetriever(top_k=1)
    # "unavailable demand" shares zero keyword stems with the OSA rule
    # text ("actual sales", "lost sales volume", "availability"), so a
    # keyword-overlap retriever would return nothing; a semantic embedding
    # retriever should still surface the OSA/availability document.
    result = vr.retrieve("How do you estimate unavailable demand?")
    assert result["status"] == "live"
    assert result["method"] == "tfidf_truncated_svd"
    titles = [d["title"].lower() for d in result["documents"]]
    assert any("osa" in t or "availab" in t for t in titles)


def test_vector_retrieval_reports_similarity_scores():
    vr = VectorRetriever(top_k=3)
    result = vr.retrieve("What does OOS mean?")
    assert all(0.0 <= d["similarity"] <= 1.0 for d in result["documents"])
    assert result["documents"] == sorted(result["documents"], key=lambda d: -d["similarity"])
