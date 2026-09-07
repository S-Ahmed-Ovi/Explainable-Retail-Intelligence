
from typing import Any

from retrieval.retriever import RetrievalManager
from root_cause.analyzer import RootCauseAnalyzer
from validation.validator import RetailIntelligenceValidator
from calculation_trace.trace import CalculationTraceBuilder
from evidence.builder import EvidenceBuilder
from llm.explainer import LLMExplainer


class RetailIntelligencePipeline:
    """
    Main orchestration pipeline for the Explainable Retail Intelligence system.

    Pipeline flow:

    Question
        ↓
    Question Understanding
        ↓
    Intent Detection
        ↓
    Entity Extraction
        ↓
    Query Planning
        ↓
    SQL / Graph / Vector Retrieval
        ↓
    Calculation Trace
        ↓
    Root Cause Analysis
        ↓
    Validation
        ↓
    Evidence Package
        ↓
    LLM Explanation
        ↓
    Final Result
    """

    def __init__(self):
        # Retrieval layer
        self.retrieval_manager = RetrievalManager()

        # Root cause analysis
        self.root_cause_analyzer = RootCauseAnalyzer()

        # Calculation lineage
        self.calculation_trace_builder = CalculationTraceBuilder()

        # Validation
        self.validator = RetailIntelligenceValidator()

        # Evidence package
        self.evidence_builder = EvidenceBuilder()

        # LLM explanation
        self.llm_explainer = LLMExplainer()

    def run(self, question: str) -> dict[str, Any]:
        """
        Run the complete retail intelligence pipeline.
        """

        # ---------------------------------------------------------
        # Step 1: Understand the question
        # ---------------------------------------------------------

        question_data = self.understand_question(
            question
        )

        # ---------------------------------------------------------
        # Step 2: Detect intent
        # ---------------------------------------------------------

        intent = self.detect_intent(
            question_data
        )

        # ---------------------------------------------------------
        # Step 3: Extract entities
        # ---------------------------------------------------------

        entities = self.extract_entities(
            question_data
        )

        # ---------------------------------------------------------
        # Step 4: Create retrieval plan
        # ---------------------------------------------------------

        query_plan = self.create_query_plan(
            question_data=question_data,
            intent=intent,
            entities=entities,
        )

        # ---------------------------------------------------------
        # Step 5: Retrieve data
        # ---------------------------------------------------------

        retrieval_result = self.retrieval_manager.retrieve(
            question=question,
            entities=entities,
            sources=query_plan["sources"],
        )

        # ---------------------------------------------------------
        # Step 6: Build calculation trace
        # ---------------------------------------------------------

        sql_data = (
            retrieval_result
            .get("results", {})
            .get("sql", {})
            .get("data", {})
        )

        calculation_trace = (
            self.calculation_trace_builder.build(
                sql_data
            )
        )

        # ---------------------------------------------------------
        # Step 7: Analyze root causes
        # ---------------------------------------------------------

        root_cause_result = (
            self.root_cause_analyzer.analyze(
                retrieval_result
            )
        )

        # ---------------------------------------------------------
        # Step 8: Validate analysis
        # ---------------------------------------------------------

        validation_result = self.validator.validate(
            retrieval_result=retrieval_result,
            calculation_trace=calculation_trace,
            root_cause_result=root_cause_result,
        )

        # ---------------------------------------------------------
        # Step 9: Build Evidence Package
        # ---------------------------------------------------------

        evidence_package = self.evidence_builder.build(
            retrieval_result=retrieval_result,
            calculation_trace=calculation_trace,
            root_cause_result=root_cause_result,
            validation_result=validation_result,
        )

        # ---------------------------------------------------------
        # Step 10: Generate Explanation
        # ---------------------------------------------------------

        explanation_result = self.llm_explainer.explain(
            question=question,
            evidence_package=evidence_package,
        )

        # ---------------------------------------------------------
        # Final Pipeline Result
        # ---------------------------------------------------------

        return {
            "question": question,
            "intent": intent,
            "entities": entities,
            "query_plan": query_plan,
            "retrieval": retrieval_result,
            "calculation_trace": calculation_trace,
            "root_cause_analysis": root_cause_result,
            "validation": validation_result,
            "evidence_package": evidence_package,
            "explanation": explanation_result,
        }

    # =============================================================
    # Question Understanding
    # =============================================================

    def understand_question(
        self,
        question: str,
    ) -> dict[str, Any]:
        """
        Normalize and prepare the user question.
        """

        return {
            "original_question": question,
            "normalized_question": question.strip(),
        }

    # =============================================================
    # Intent Detection
    # =============================================================

    def detect_intent(
        self,
        question_data: dict[str, Any],
    ) -> str:
        """
        Detect the main intent of the user's question.

        Supported intents:
        - diagnostic
        - analytical
        - comparison
        - general
        """

        question = question_data[
            "normalized_question"
        ].lower()

        # Diagnostic question
        if (
            question.startswith("why")
            or "why did" in question
        ):
            return "diagnostic"

        # Analytical question
        if (
            "how much" in question
            or "what is" in question
        ):
            return "analytical"

        # Comparison question
        if "compare" in question:
            return "comparison"

        # Default
        return "general"

    # =============================================================
    # Entity Extraction
    # =============================================================

    def extract_entities(
        self,
        question_data: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Extract basic business entities from the question.

        Current supported entities:
        - store
        - product
        - date_range
        - metric
        """

        question = question_data[
            "normalized_question"
        ]

        entities = {
            "store": None,
            "product": None,
            "date_range": None,
            "metric": None,
        }

        words = question.split()

        # ---------------------------------------------------------
        # Detect Store number/name
        # ---------------------------------------------------------

        for index, word in enumerate(words):

            if (
                word.lower() == "store"
                and index + 1 < len(words)
            ):
                entities["store"] = (
                    words[index + 1]
                    .strip(".,?!")
                )

        # ---------------------------------------------------------
        # Detect metric
        # ---------------------------------------------------------

        question_lower = question.lower()

        if "sales" in question_lower:
            entities["metric"] = "sales"

        elif "inventory" in question_lower:
            entities["metric"] = "inventory"

        elif "stock" in question_lower:
            entities["metric"] = "stock"

        return entities

    # =============================================================
    # Query Planning
    # =============================================================

    def create_query_plan(
        self,
        question_data: dict[str, Any],
        intent: str,
        entities: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Decide which retrieval sources should be used
        based on the detected intent.

        Retrieval sources:
        - sql
        - graph
        - vector
        """

        sources = []

        # ---------------------------------------------------------
        # Diagnostic question
        # ---------------------------------------------------------

        if intent == "diagnostic":

            sources.extend(
                [
                    "sql",
                    "graph",
                    "vector",
                ]
            )

        # ---------------------------------------------------------
        # Analytical question
        # ---------------------------------------------------------

        elif intent == "analytical":

            sources.append("sql")

        # ---------------------------------------------------------
        # Comparison question
        # ---------------------------------------------------------

        elif intent == "comparison":

            sources.extend(
                [
                    "sql",
                    "graph",
                ]
            )

        # ---------------------------------------------------------
        # General question
        # ---------------------------------------------------------

        else:

            sources.append("sql")

        return {
            "intent": intent,
            "entities": entities,
            "sources": sources,
            "status": "planned",
        }

