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

    # =============================================================
    # Main Pipeline
    # =============================================================

    def run(self, question: str) -> dict[str, Any]:
        """
        Run the complete retail intelligence pipeline.
        """

        print("\n========================================")
        print("RETAIL INTELLIGENCE PIPELINE STARTED")
        print("========================================")
        print("Question:", question)

        # ---------------------------------------------------------
        # Step 1: Understand the question
        # ---------------------------------------------------------

        print("\n[STEP 1] Understanding question...")

        question_data = self.understand_question(
            question
        )

        print("Question data:", question_data)

        # ---------------------------------------------------------
        # Step 2: Detect intent
        # ---------------------------------------------------------

        print("\n[STEP 2] Detecting intent...")

        intent = self.detect_intent(
            question_data
        )

        print("Detected intent:", intent)

        # ---------------------------------------------------------
        # Step 3: Extract entities
        # ---------------------------------------------------------

        print("\n[STEP 3] Extracting entities...")

        entities = self.extract_entities(
            question_data
        )

        print("Extracted entities:", entities)

        # ---------------------------------------------------------
        # Step 4: Create query plan
        # ---------------------------------------------------------

        print("\n[STEP 4] Creating query plan...")

        query_plan = self.create_query_plan(
            question_data=question_data,
            intent=intent,
            entities=entities,
        )

        print("Query plan:", query_plan)

        # ---------------------------------------------------------
        # Step 5: Retrieve data
        # ---------------------------------------------------------

        print("\n[STEP 5] Retrieving data...")

        print(
            "Retrieval sources:",
            query_plan["sources"]
        )

        retrieval_result = self.retrieval_manager.retrieve(
            question=question,
            entities=entities,
            sources=query_plan["sources"],
        )

        print("[STEP 5] Retrieval completed")

        # ---------------------------------------------------------
        # Step 6: Build calculation trace
        # ---------------------------------------------------------

        print("\n[STEP 6] Building calculation trace...")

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

        print("[STEP 6] Calculation trace completed")

        # ---------------------------------------------------------
        # Step 7: Analyze root causes
        # ---------------------------------------------------------

        print("\n[STEP 7] Analyzing root causes...")

        root_cause_result = (
            self.root_cause_analyzer.analyze(
                retrieval_result
            )
        )

        print("[STEP 7] Root cause analysis completed")

        # ---------------------------------------------------------
        # Step 8: Validate analysis
        # ---------------------------------------------------------

        print("\n[STEP 8] Validating analysis...")

        validation_result = self.validator.validate(
            retrieval_result=retrieval_result,
            calculation_trace=calculation_trace,
            root_cause_result=root_cause_result,
            intent=intent,
        )

        print("[STEP 8] Validation completed")

        # ---------------------------------------------------------
        # Step 9: Build evidence package
        # ---------------------------------------------------------

        print("\n[STEP 9] Building evidence package...")

        evidence_package = self.evidence_builder.build(
            retrieval_result=retrieval_result,
            calculation_trace=calculation_trace,
            root_cause_result=root_cause_result,
            validation_result=validation_result,
        )

        print("[STEP 9] Evidence package completed")

        # ---------------------------------------------------------
        # Step 10: Generate explanation
        # ---------------------------------------------------------

        print("\n[STEP 10] Generating LLM explanation...")

        explanation_result = self.llm_explainer.explain(
            question=question,
            evidence_package=evidence_package,
        )

        print("[STEP 10] LLM explanation completed")

        # ---------------------------------------------------------
        # Final result
        # ---------------------------------------------------------

        print("\n========================================")
        print("PIPELINE COMPLETED SUCCESSFULLY")
        print("========================================")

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

        # ---------------------------------------------------------
        # Diagnostic / Root Cause questions
        # ---------------------------------------------------------

        diagnostic_patterns = [
            "why",
            "why did",
            "why is",
            "why are",
            "what is causing",
            "what causes",
            "what caused",
            "causing",
            "cause",
            "root cause",
            "reason for",
            "reason behind",
            "what factor",
            "which factor",
            "factors affecting",
            "factors causing",
            "affecting sales",
            "impacting sales",
        ]

        if any(
            pattern in question
            for pattern in diagnostic_patterns
        ):
            return "diagnostic"

        # ---------------------------------------------------------
        # Comparison questions
        # ---------------------------------------------------------

        comparison_patterns = [
            "compare",
            "comparison",
            "versus",
            "vs",
            "difference between",
            "compare sales",
            "compare store",
            "compare stores",
        ]

        if any(
            pattern in question
            for pattern in comparison_patterns
        ):
            return "comparison"

        # ---------------------------------------------------------
        # Analytical questions
        # ---------------------------------------------------------

        analytical_patterns = [
            "how much",
            "how many",
            "what is the sales",
            "what are the sales",
            "show sales",
            "show inventory",
            "show stock",
            "sales amount",
            "total sales",

            # Sales performance
            "sales performance",
            "sales performance gap",
            "performance gap",
            "sales gap",
            "sales change",
            "sales decline",
            "sales decrease",
            "sales increase",
            "sales trend",

            # Performance questions
            "show performance",
            "performance of sales",
            "sales performance report",
            "sales performance summary",
        ]

        if any(
            pattern in question
            for pattern in analytical_patterns
        ):
            return "analytical"

        # ---------------------------------------------------------
        # Default
        # ---------------------------------------------------------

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
        # Detect store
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
        """

        sources = []

        # ---------------------------------------------------------
        # Diagnostic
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
        # Analytical
        # ---------------------------------------------------------

        elif intent == "analytical":

            sources.append("sql")

        # ---------------------------------------------------------
        # Comparison
        # ---------------------------------------------------------

        elif intent == "comparison":

            sources.extend(
                [
                    "sql",
                    "graph",
                ]
            )

        # ---------------------------------------------------------
        # General
        # ---------------------------------------------------------

        else:

            sources.append("sql")

        return {
            "intent": intent,
            "entities": entities,
            "sources": sources,
            "status": "planned",
        }