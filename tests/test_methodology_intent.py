"""
Regression tests for the "methodology" intent -- "how is OSA calculated?",
"what's the formula for baseline?" and similar questions about the
DEFINITION/METHOD behind a metric, as opposed to a computed value for a
particular store/SKU.

Before this existed, "how is OSA calculated?" was misrouted to the same
`osa` intent as "what is OSA for store 109?" (matched on the bare word
"OSA") and went looking for a store-scoped number instead of explaining
the method. "How is baseline calculated?" matched no intent pattern at
all and fell through to a generic sales summary. Neither case reached
the business-rule text (`graph_rag/business_rules/rules.py`) that
actually describes the calculation, because vector retrieval was never
queried for those intents.
"""
from __future__ import annotations

from unittest import mock

import pytest

from llm.explainer import LLMExplainer
from orchestration.pipeline import RetailIntelligencePipeline


# ── intent detection ────────────────────────────────────────────────────

@pytest.mark.parametrize("question", [
    "How is OSA calculated?",
    "how is osa calculated",
    "What is the formula for baseline rate of sale?",
    "How do you calculate lost sales value?",
    "Explain how expected sales is computed",
    "How is out of stock detected?",
    "How is OOS flagged?",
    "What's the methodology behind the trending index?",
    "How do you determine on-shelf availability?",
])
def test_methodology_questions_are_detected(question):
    pipeline = RetailIntelligencePipeline()
    assert pipeline.detect_intent({"normalized_question": question.lower()}) == "methodology"


@pytest.mark.parametrize("question", [
    "What is OSA for store 109?",
    "How many units were sold in store 101?",
    "Why did sales drop in Store 109?",
    "Did sales decrease last week?",
    "Show me the sales trend for Bread 500g",
])
def test_data_questions_are_not_misrouted_to_methodology(question):
    """These questions ask for a computed value, not a definition, and must
    keep going to their original intent -- the methodology check must not
    swallow ordinary data questions just because they contain "how" or
    overlap loosely with metric names."""
    pipeline = RetailIntelligencePipeline()
    intent = pipeline.detect_intent({"normalized_question": question.lower()})
    assert intent != "methodology"


# ── end-to-end pipeline (vector-only, no DB/SQL needed) ─────────────────

def test_methodology_pipeline_bypasses_sql_and_root_cause():
    """A methodology question needs no store/SKU scope, so it must never
    touch SQL, graph, calculation trace, or root-cause analysis -- only
    vector retrieval over the business-rule / data-dictionary corpus."""
    pipeline = RetailIntelligencePipeline()
    result = pipeline.run("How is OSA calculated?")

    assert result["intent"] == "methodology"
    assert result["retrieval"]["sources_used"] == ["vector"]
    assert result["calculation_trace"] == []
    assert result["root_cause_analysis"]["status"] == "not_required"
    assert result["evidence_package"]["facts"] == []
    assert len(result["evidence_package"]["business_rules"]) > 0


def test_osa_methodology_answer_distinguishes_measured_from_proxy():
    """The project's central OSA distinction -- real inventory-based OSA
    vs. the sales-based estimate -- must survive into the methodology
    answer, not just the store-scoped OSA answer."""
    pipeline = RetailIntelligencePipeline()
    result = pipeline.run("How is OSA calculated?")
    text = result["explanation"]["explanation"].lower()

    assert "in-stock observations" in text or "in stock observations" in text
    assert "estimate" in text or "proxy" in text
    assert "never" in text or "not a physically measured" in text or "not measured" in text


def test_baseline_methodology_answer_leads_with_the_baseline_rule():
    """Regression guard for the tiny-corpus ranking bug: a short, lexically
    -similar document (Expected Sales' one-line 'baseline x trend') must
    not outrank the actual Baseline rule when the question is about
    baseline specifically."""
    pipeline = RetailIntelligencePipeline()
    result = pipeline.run("What is the formula for baseline rate of sale?")
    text = result["explanation"]["explanation"]

    assert text.lower().startswith("**baseline")
    assert "recency-weighted trailing average" in text.lower()


def test_methodology_with_no_matching_rule_is_deterministic_and_honest():
    """No invented formula for a term that isn't in the approved rule set
    -- this must be the deterministic writer, never a live LLM call, even
    when Groq is configured. Uses a made-up term with no vocabulary
    overlap with the business-rule/data-dictionary corpus at all (unlike
    e.g. "...loyalty index", which would legitimately score high against
    "trending index" on the shared word "index" alone -- that's a correct
    closest-match result, not a false positive)."""
    pipeline = RetailIntelligencePipeline()
    result = pipeline.run("How is the frobnicator wobble coefficient calculated?")

    assert result["explanation"]["mode"] == "deterministic"
    assert "don't have an approved definition" in result["explanation"]["explanation"]


# ── LLMExplainer unit tests ──────────────────────────────────────────────

def _rule(title, content, similarity):
    return {"title": title, "content": content, "source": "vector",
            "method": "tfidf_truncated_svd", "similarity": similarity}


def test_write_methodology_reranks_by_title_keyword_overlap():
    """Reproduces the real corpus ranking bug this feature was built to
    fix: on raw cosine similarity alone, 'expected_sales_baseline_x_trend'
    (0.89, a rule about EXPECTED SALES that happens to mention baseline in
    passing) outranks both actual Baseline documents. Preferring the
    document whose title shares the MOST words with the question fixes
    this: "baseline rate of sale" (the question) shares three words with
    the "Baseline Rate of Sale" data-dictionary title (baseline, rate,
    sale) but only one word ("baseline") with the Expected Sales rule's
    title, so it must be preferred even though its raw similarity is
    lower."""
    explainer = LLMExplainer()
    evidence_package = {
        "intent": "methodology",
        "business_rules": [
            _rule("expected_sales_baseline_x_trend",
                  "Expected Sales = Baseline Rate of Sale x Trending Index. Never baseline alone.",
                  0.89),
            _rule("Expected Sales",
                  "Baseline Rate of Sale multiplied by the Trending Index for that store/SKU/period.",
                  0.55),
            _rule("Baseline Rate of Sale",
                  "A recency-weighted trailing average of corrected quantity sold...",
                  0.37),
            _rule("baseline_trailing_window",
                  "Baseline rate of sale is a recency-weighted trailing average...",
                  0.44),
        ],
    }
    text = explainer._write_methodology(
        evidence_package, "what is the formula for baseline rate of sale?"
    )
    assert text.startswith("**Baseline Rate Of Sale**")


def test_write_methodology_no_documents_is_honest_not_invented():
    explainer = LLMExplainer()
    text = explainer._write_methodology({"business_rules": []}, "how is the foo index calculated?")
    assert "don't have an approved definition" in text


def test_explain_bypasses_llm_when_no_matching_rule():
    """Same guarantee as the OSA-unavailable bypass: with zero matching
    business rules, the LLM is never called -- there's nothing grounded
    for it to explain, so it must not be given the chance to guess."""
    explainer = LLMExplainer()
    with mock.patch.object(explainer, "client", mock.Mock()) as fake_client:
        result = explainer.explain(
            question="How is the foo index calculated?",
            evidence_package={"intent": "methodology", "business_rules": [], "facts": []},
        )
    assert result["mode"] == "deterministic"
    fake_client.chat.completions.create.assert_not_called()
