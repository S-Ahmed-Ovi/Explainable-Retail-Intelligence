from fastapi import APIRouter

from api.schemas.ask import AskRequest
from orchestration.pipeline import RetailIntelligencePipeline

router = APIRouter()

pipeline = RetailIntelligencePipeline()


@router.post("/ask")
def ask_question(request: AskRequest):
    """
    Process a retail intelligence question.
    """

    # Run complete pipeline
    result = pipeline.run(request.question)

    # -----------------------------------------
    # Extract root cause
    # -----------------------------------------

    root_cause_analysis = result.get(
        "root_cause_analysis",
        {}
    )

    root_cause = root_cause_analysis.get(
        "top_potential_cause"
    )

    # -----------------------------------------
    # Extract retrieval data
    # -----------------------------------------

    retrieval = result.get(
        "retrieval",
        {}
    )

    retrieval_results = retrieval.get(
        "results",
        {}
    )

    sql_result = retrieval_results.get(
        "sql",
        {}
    )

    supporting_metrics = sql_result.get(
        "data",
        {}
    )

    # -----------------------------------------
    # Calculation trace
    # -----------------------------------------

    calculation_trace = result.get(
        "calculation_trace",
        []
    )

    # -----------------------------------------
    # Evidence
    # -----------------------------------------

    evidence = []

    if root_cause:
        evidence = root_cause.get(
            "evidence",
            []
        )

    # -----------------------------------------
    # IMPORTANT:
    # Always initialize these values
    # -----------------------------------------

    validation = result.get(
        "validation",
        {}
    )

    evidence_package = result.get(
        "evidence_package",
        {}
    )

    explanation = result.get(
        "explanation",
        {}
    )

    # -----------------------------------------
    # Final API response
    # -----------------------------------------

    return {
        "answer": "Question processed successfully.",

        "root_cause": root_cause,

        "supporting_metrics": supporting_metrics,

        "calculation_trace": calculation_trace,

        "evidence": evidence,

        "analysis": result,

        "validation": validation,

        "evidence_package": evidence_package,

        "explanation": explanation,
    }