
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

    # ---------------------------------------------------------
    # Run the complete intelligence pipeline
    # ---------------------------------------------------------

    result = pipeline.run(request.question)

    # ---------------------------------------------------------
    # Get root cause analysis
    # ---------------------------------------------------------

    root_cause_analysis = result.get(
        "root_cause_analysis",
        {}
    )

    # Get the top potential root cause
    root_cause = root_cause_analysis.get(
        "top_potential_cause"
    )

    # ---------------------------------------------------------
    # Get retrieval results
    # ---------------------------------------------------------

    retrieval = result.get(
        "retrieval",
        {}
    )

    retrieval_results = retrieval.get(
        "results",
        {}
    )

    # ---------------------------------------------------------
    # Get SQL data
    # ---------------------------------------------------------

    sql_result = retrieval_results.get(
        "sql",
        {}
    )

    supporting_metrics = sql_result.get(
        "data",
        {}
    )

    # ---------------------------------------------------------
    # Get Calculation Trace
    # ---------------------------------------------------------

    calculation_trace = result.get(
        "calculation_trace",
        []
    )

    # ---------------------------------------------------------
    # Get evidence
    # ---------------------------------------------------------

    evidence = []

    if root_cause:
        evidence = root_cause.get(
            "evidence",
            []
        )
        
        # neu add for validation------------------------------------------------
        validation = result.get(
            "validation",
            {}
            )
        
        #Evidence-------------------------------------------------------------
        evidence_package = result.get(
            "evidence_package",
            {}
            )
        #explanation-----------------------------------------------------------
        explanation = result.get(
            "explanation",
            {}
            )

    # ---------------------------------------------------------
    # Return API response
    # ---------------------------------------------------------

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

