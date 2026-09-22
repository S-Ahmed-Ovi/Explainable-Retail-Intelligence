import re
from typing import Any

from retrieval.retriever import RetrievalManager
from retrieval.vector.retriever import VectorRetriever
from root_cause.analyzer import RootCauseAnalyzer
from validation.validator import RetailIntelligenceValidator
from calculation_trace.trace import CalculationTraceBuilder
from evidence.builder import EvidenceBuilder
from llm.explainer import LLMExplainer
from orchestration.answer_view import build_answer_view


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

        # A dedicated, wider-recall vector retriever for methodology
        # questions only. The default RetrievalManager.vector (top_k=3)
        # is tuned for diagnostic root-cause support, where 1-3 close
        # matches are enough. For "how is X calculated?" the corpus is
        # small and a short, lexically-similar document (e.g. Expected
        # Sales' one-line "= Baseline x Trend" rule) can outrank the
        # actual Baseline rule itself on raw cosine similarity -- casting
        # a wider net (top_k=6) and re-ranking in
        # LLMExplainer._write_methodology (title keyword overlap with
        # the question, then similarity) fixes that without touching the
        # shared retriever every other intent relies on.
        self.methodology_vector = VectorRetriever(top_k=6, min_score=0.08)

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
        # Step 2b: Casual conversation short-circuit.
        #
        # Greetings / thanks / "who are you?" get a direct reply. This
        # returns BEFORE entity extraction (which can consult the product
        # catalog), query planning and retrieval, so no SQL, graph or
        # vector query, root-cause analysis or calculation ever runs.
        # ---------------------------------------------------------

        if intent == "casual_conversation":

            print("[STEP 2b] Casual conversation -- answering directly, no retrieval.")

            reply = self._casual_response(question)

            return {
                "question": question,
                "intent": intent,
                "entities": {
                    "store": None, "product": None, "products": None,
                    "date_range": None, "metric": None, "rank": None,
                },
                "query_plan": {
                    "intent": intent, "entities": {}, "sources": [], "status": "skipped",
                },
                "retrieval": {"sources_used": [], "results": {}},
                "calculation_trace": [],
                "root_cause_analysis": {"status": "not_required", "top_potential_cause": None},
                "validation": {"status": "skipped", "intent": intent},
                "evidence_package": {"intent": intent, "facts": [], "calculations": []},
                "explanation": {
                    "explanation": reply,
                    "source": "conversation",
                },
                "answer_view": {
                    "intent": intent, "status": "answered",
                    "badge": {"label": "Conversation", "tone": "neutral"},
                    "headline": reply,
                    "scope": {}, "metric_cards": [], "table": None, "chart": None,
                    "data_gaps": None, "diagnosis": None, "notes": [],
                },
            }

        # ---------------------------------------------------------
        # Step 2c: Methodology short-circuit.
        #
        # "How is OSA calculated?" / "What's the baseline formula?" is a
        # question about the approved business-rule DEFINITION, not a
        # computed value for any store/SKU -- so it never needs entity
        # extraction, SQL, graph, calculation trace, or root-cause
        # analysis. It goes straight to vector retrieval over the
        # business-rule / data-dictionary corpus (the same corpus every
        # other diagnostic answer already cites), then the same
        # LLM/deterministic explainer used everywhere else -- so the
        # wording is fluent when Groq is configured, and still
        # evidence-grounded (built only from the retrieved rule text,
        # never a fabricated formula) when it isn't.
        # ---------------------------------------------------------

        if intent == "methodology":

            print("[STEP 2c] Methodology question -- vector retrieval only, no SQL/graph.")

            vector_result = self.methodology_vector.retrieve(question=question)
            retrieval_result = {
                "sources_used": ["vector"],
                "results": {"vector": vector_result},
            }

            evidence_package = self.evidence_builder.build(
                retrieval_result=retrieval_result,
                calculation_trace=[],
                root_cause_result={},
                validation_result={"status": "not_applicable", "intent": intent},
                intent=intent,
                scoped_facts={},
            )

            explanation_result = self.llm_explainer.explain(
                question=question,
                evidence_package=evidence_package,
            )

            matched_rules = evidence_package.get("business_rules", [])
            found_any = bool(matched_rules)

            return {
                "question": question,
                "intent": intent,
                "entities": {
                    "store": None, "product": None, "products": None,
                    "date_range": None, "metric": None, "rank": None,
                },
                "query_plan": {
                    "intent": intent, "entities": {}, "sources": ["vector"], "status": "planned",
                },
                "retrieval": retrieval_result,
                "calculation_trace": [],
                "root_cause_analysis": {"status": "not_required", "top_potential_cause": None},
                "validation": {"status": "not_applicable", "intent": intent},
                "evidence_package": evidence_package,
                "explanation": explanation_result,
                "answer_view": {
                    "intent": intent, "status": "answered" if found_any else "no_definition_on_file",
                    "badge": {
                        "label": "Methodology" if found_any else "No Definition On File",
                        "tone": "info" if found_any else "neutral",
                    },
                    "headline": (matched_rules[0]["title"].replace("_", " ").title()
                                 if found_any else "No matching definition found"),
                    "scope": {}, "metric_cards": [], "table": None, "chart": None,
                    "data_gaps": None if found_any else {
                        "title": "No approved definition matched",
                        "message": "No business rule or data-dictionary entry matched this question.",
                        "tables_found": [],
                        "required": [
                            "Try naming the metric directly, e.g. \"baseline\", \"expected sales\", "
                            "\"OSA\", \"lost sales volume\", \"lost sales value\", or \"trending index\".",
                        ],
                    },
                    "diagnosis": None,
                    "notes": [
                        f"Matched: {r['title'].replace('_', ' ').title()} "
                        f"(similarity {r.get('similarity'):.2f})" if r.get("similarity") is not None
                        else f"Matched: {r['title'].replace('_', ' ').title()}"
                        for r in matched_rules
                    ],
                },
            }

        # ---------------------------------------------------------
        # Step 3: Extract entities
        # ---------------------------------------------------------

        print("\n[STEP 3] Extracting entities...")

        entities = self.extract_entities(
            question_data
        )

        print("Extracted entities:", entities)

        # ---------------------------------------------------------
        # Step 3b: Ask for clarification instead of silently guessing
        # a scope.
        #
        # A root-cause ("why did X happen") question with no store and
        # no product mentioned, and nothing carried over from the
        # current conversation context, has no defined scope to
        # analyze. Silently running root-cause analysis over the
        # ENTIRE dataset and presenting that as "the" answer would
        # implicitly assume a product/store the user never specified
        # -- exactly what must not happen. Ask instead.
        #
        # Other intents (osa, ranking, "average across the whole
        # chain", etc.) legitimately can be chain-wide with no store/
        # product, so this guard is intentionally scoped to
        # "diagnostic" only.
        # ---------------------------------------------------------

        if (
            intent == "diagnostic"
            and not entities.get("store")
            and not entities.get("product")
            and not entities.get("products")
        ):

            print(
                "[STEP 3b] No store/product resolved for a root-cause "
                "question -- asking for clarification instead of "
                "guessing a scope."
            )

            clarification_text = (
                "I can look into a root-cause analysis, but I need to know "
                "which store and/or product you're asking about -- the "
                "available data spans multiple stores and products, and "
                "picking one for you would risk answering a question you "
                "didn't ask. Could you specify a store (e.g. \"Store 101\") "
                "and/or a product (e.g. \"Bread 500g\" or \"SKU-1002\")?"
            )

            return {
                "question": question,
                "intent": intent,
                "entities": entities,
                "query_plan": None,
                "retrieval": {"sources_used": [], "results": {}},
                "calculation_trace": [],
                "root_cause_analysis": {"status": "not_required", "top_potential_cause": None},
                "validation": {"status": "skipped", "intent": intent},
                "evidence_package": {"intent": intent, "facts": [], "calculations": []},
                "explanation": {
                    "explanation": clarification_text,
                    "source": "clarification_needed",
                },
                "needs_clarification": True,
                "answer_view": {
                    "intent": intent, "status": "needs_clarification",
                    "badge": {"label": "More Detail Needed", "tone": "neutral"},
                    "headline": "Which store or product should I look at?",
                    "scope": {}, "metric_cards": [], "table": None, "chart": None,
                    "data_gaps": None, "diagnosis": None, "notes": [],
                },
            }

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
            intent=intent,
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

        availability = (
            retrieval_result
            .get("results", {})
            .get("sql", {})
            .get("availability")
        )

        calculation_trace = (
            self.calculation_trace_builder.build(
                sql_data,
                store=entities.get("store"),
                product=entities.get("product"),
                intent=intent,
                availability=availability,
            )
        )

        print("[STEP 6] Calculation trace completed")

        # ---------------------------------------------------------
        # Step 6b: Surface the calculation engine's Lost-Sales-Value /
        # Lost-Sales-Volume figures into the SQL facts payload for a
        # lost-sales question.
        #
        # There is no raw "lost sales" column in the connected
        # database to aggregate (see the module docstring on
        # retrieval/sql/retriever.py's _METRIC_COLUMNS) -- the only
        # place these numbers exist is as derived
        # LostSalesValue/LostSalesVolume Calculation records the
        # deterministic calculation engine already produced
        # (calculation_trace step(s) with source == "calculation_engine",
        # ultimately from graph_rag/calculations/stages/lost_sales_value.py
        # and lost_sales_volume.py). Reading them here -- never
        # recomputing -- and folding them into the same `sql_data`
        # dict the evidence package turns into "facts" is what lets a
        # lost-sales question actually get a lost-sales-focused answer
        # instead of only the generic sales-change numbers.
        # ---------------------------------------------------------

        if intent == "lost_sales":

            engine_steps_by_metric = {
                step.get("metric"): step
                for step in calculation_trace
                if step.get("source") == "calculation_engine"
            }

            lost_value_step = engine_steps_by_metric.get("LostSalesValue")
            lost_volume_step = engine_steps_by_metric.get("LostSalesVolume")

            if lost_value_step is not None and lost_value_step.get("result") is not None:
                sql_data["lost_sales_value"] = lost_value_step["result"]
                sql_data["lost_sales_value_basis"] = (
                    "derived/calculated: calculation engine "
                    f"({lost_value_step.get('business_rule')}), "
                    f"{lost_value_step.get('n_records')} record(s), "
                    f"{lost_value_step.get('aggregation')} over the scoped period"
                )

            if lost_volume_step is not None and lost_volume_step.get("result") is not None:
                sql_data["lost_sales_volume"] = lost_volume_step["result"]
                sql_data["lost_sales_volume_basis"] = (
                    "derived/calculated: calculation engine "
                    f"({lost_volume_step.get('business_rule')}), "
                    f"{lost_volume_step.get('n_records')} record(s), "
                    f"{lost_volume_step.get('aggregation')} over the scoped period"
                )

            if lost_value_step is None and lost_volume_step is None:
                sql_data["lost_sales_warning"] = (
                    "No lost-sales figures were available from the calculation "
                    "engine for this scope (e.g. no store/product could be "
                    "resolved from the question, or the engine has not run for "
                    "this source yet)."
                )

        # ---------------------------------------------------------
        # Step 6b-2: For a sales-improvement question, fold in the
        # calculation engine's estimated lost-sales figures IF the
        # calculation trace already produced them (same source and same
        # "read, never recompute" rule as above). If they are absent
        # nothing is added and the answer says lost-sales evidence was
        # not available.
        # ---------------------------------------------------------

        if intent == "sales_improvement":

            engine_steps_by_metric = {
                step.get("metric"): step
                for step in calculation_trace
                if step.get("source") == "calculation_engine"
            }

            for metric_name, key in (
                ("LostSalesValue", "lost_sales_value"),
                ("LostSalesVolume", "lost_sales_volume"),
            ):
                step = engine_steps_by_metric.get(metric_name)
                if step is not None and step.get("result") is not None:
                    sql_data[key] = step["result"]
                    sql_data[key + "_basis"] = (
                        "derived/calculated: calculation engine "
                        f"({step.get('business_rule')}), "
                        f"{step.get('n_records')} record(s), "
                        f"{step.get('aggregation')} over the scoped period"
                    )

        # ---------------------------------------------------------
        # Step 6c: Surface per-product comparison figures for a
        # comparison question. RetrievalManager already fetched these
        # (retrieval/retriever.py, when entities["products"] names 2+
        # items) into results["sql"]["comparison"]["items"] -- a
        # sibling of "data", not inside it, so it isn't picked up by
        # evidence/builder.py's generic sql_data -> facts loop unless
        # folded in here, the same way the lost-sales figures are
        # above.
        # ---------------------------------------------------------

        if intent == "comparison":

            comparison_result = (
                retrieval_result
                .get("results", {})
                .get("sql", {})
                .get("comparison")
            )

            if comparison_result:
                sql_data["comparison_items"] = comparison_result.get("items", [])

        # ---------------------------------------------------------
        # Step 7: Analyze root causes
        # ---------------------------------------------------------

        print("\n[STEP 7] Analyzing root causes...")

        root_cause_result = (
            self.root_cause_analyzer.analyze(
                retrieval_result,
                calculation_trace=calculation_trace,
                intent=intent,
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

        # The answer view decides which metrics/tables/charts this question
        # shows, and yields the ONLY sales/availability facts the evidence
        # package (and therefore the LLM explanation) may use -- so a units
        # question can't drag in sales-change or OSA figures.
        built = build_answer_view(
            intent=intent,
            entities=entities,
            retrieval_result=retrieval_result,
            root_cause_result=root_cause_result,
        )
        answer_view = built["view"]

        evidence_package = self.evidence_builder.build(
            retrieval_result=retrieval_result,
            calculation_trace=calculation_trace,
            root_cause_result=root_cause_result,
            validation_result=validation_result,
            intent=intent,
            scoped_facts=built["facts"],
        )

        print("[STEP 9] Evidence package completed")

        # ---------------------------------------------------------
        # Step 10: Generate explanation
        # ---------------------------------------------------------

        print("\n[STEP 10] Generating LLM explanation...")

        if intent == "sales_improvement" and answer_view.get("narrative"):
            # Recommendations are written deterministically from the retrieved
            # evidence (answer_view) so no unsupported cause can be invented.
            explanation_result = {
                "explanation": answer_view["narrative"],
                "source": "sales_improvement_evidence",
            }
        else:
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
            "answer_view": answer_view,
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

    # Words that ask about a *change* in sales over time.
    _CHANGE_WORDS = (
        r"decreas\w*|drop\w*|fall\w*|fell|declin\w*|increas\w*|ris(?:e|es|en|ing)|rose|grow\w*|grew|"
        r"improv\w*|dip\w*|slump\w*|go(?:es|ne)? (?:down|up)|went (?:down|up)|change[ds]?|lower|higher"
    )
    _SALES_CHANGE_RE = re.compile(
        r"\b(?:sales|units|revenue|demand|sell|selling|sold)\b.*\b(?:%s)\b|"
        r"\b(?:%s)\b.*\b(?:sales|units|revenue)\b|"
        r"\b(?:compared (?:to|with)|period over period|(?:week|month|day) over (?:week|month|day)|"
        r"vs\.? (?:last|previous|prior)|than (?:last|the previous|the prior))\b" % (_CHANGE_WORDS, _CHANGE_WORDS)
    )
    _REVENUE_RE = re.compile(
        r"\b(?:revenue|turnover|income|takings)\b|sales (?:value|amount|figure)s?|"
        r"how much (?:money|revenue)|how much .*\b(?:earn|make|made|bring|brought)\b|dollar sales|"
        r"how much did .* sell for"
    )
    _PRODUCT_LIST_RE = re.compile(
        r"\b(?:what|which)\s+(?:products?|items?|skus?)\b|"
        r"\b(?:list|show)\s+(?:me\s+)?(?:all\s+)?(?:the\s+)?(?:products?|items?|skus?)\b|"
        r"\b(?:products?|items?)\s+(?:were|are|was|got)?\s*(?:sold|sell)\b|"
        r"\bwhat\s+(?:did|does)\s+.*\bsell\b|\bwhat\s+sold\b"
    )
    _QUANTITY_RE = re.compile(
        r"\bhow many\b.*\b(?:sold|sell|sales?|purchased|bought)\b|"
        r"\b(?:number of|total) units\b|\bunits? (?:were |was |did )?(?:sold|sell)\b|"
        r"\bquantity (?:sold|of)\b|\bhow many units\b|\bhow many did\b"
    )

    # ---- sales-improvement (advice-seeking) questions ----
    _IMPROVE_VERBS = (
        r"(?:improv(?:e|ing)|increas(?:e|ing)|boost(?:ing)?|grow(?:ing)?|rais(?:e|ing)|"
        r"maximi[sz](?:e|ing)|enhanc(?:e|ing)|lift(?:ing)?)"
    )
    _SALES_IMPROVEMENT_RES = (
        # "how can I increase sales", "what should I do to improve revenue",
        # "what actions can improve sales" -- an asking/advice word, then an
        # improve verb, then sales/revenue (in that order, so "which product
        # increased its sales" / "how did sales grow" do not match).
        re.compile(
            r"\b(?:how|what|which|where|ways?|actions?|steps?|ideas?|strateg\w+|tips?|"
            r"recommend\w*|suggest\w*|should|could|can|need|want|to)\b.*\b" + _IMPROVE_VERBS +
            r"\b.*\b(?:sales|revenue|turnover)\b"
        ),
        # "what are my biggest sales opportunities?"
        re.compile(r"\b(?:sales|revenue|growth)\s+opportunit\w*\b|\bopportunit\w*\b.*\b(?:sales|revenue|growth)\b"),
        # "what should I improve in Store 101?", "how can we improve", "how to improve"
        re.compile(r"\b(?:how|what|where|which)\b.*\b(?:should|can|could|would|do|to)\s+(?:i|we)?\s*improve\b"),
        # "how can I get more sales?", "how do I get more revenue?" -- "get"
        # is not in _IMPROVE_VERBS (it's too generic on its own: "how can I
        # get sales data" isn't advice-seeking), so it only counts alongside
        # "more" naming the metric directly.
        re.compile(r"\bget\s+more\b.*\b(?:sales|revenue|customers|business)\b"),
    )
    _NOUN_USE_RE = re.compile(r"\b(?:increase|improvement|growth|rise|decrease|drop|decline)\s+(?:in|of)\b")

    def _is_sales_improvement_question(self, question_lower: str) -> bool:
        if re.search(r"\bwhy\b", question_lower) or self._NOUN_USE_RE.search(question_lower):
            return False
        return any(rx.search(question_lower) for rx in self._SALES_IMPROVEMENT_RES)

    # ---- casual conversation ----
    # Alternatives are matched against the WHOLE normalised message
    # (lower-cased, punctuation and apostrophes removed).
    _CASUAL_PHRASES = (
        r"hi(?: there)?", r"hello(?: there)?", r"hey(?: there)?", r"hiya", r"howdy", r"greetings",
        r"good (?:morning|afternoon|evening|night|day)",
        r"how are you(?: doing)?(?: today)?", r"how do you do", r"how is it going", r"hows it going",
        r"hows everything", r"whats up",
        r"nice to meet you", r"pleased to meet you",
        r"thank you(?: so much| very much)?", r"thanks(?: a lot| so much| a bunch)?", r"thx", r"many thanks",
        r"you are welcome", r"youre welcome", r"no problem",
        r"who are you", r"what are you", r"what is your name", r"whats your name",
        r"what can you do", r"what do you do", r"what can you help me with", r"what can you help with",
        r"how can you help(?: me)?", r"can you help(?: me)?", r"could you help(?: me)?",
        r"are you there", r"are you (?:ready|available)",
        r"please", r"again", r"friend", r"assistant", r"bot",
    )
    _CASUAL_RE = re.compile(r"(?:(?:" + "|".join(_CASUAL_PHRASES) + r")\b\s*)+")

    # (kind, substrings) -- first match wins, so the more specific
    # questions ("what can you do") beat the plain greeting they may contain.
    _CASUAL_KINDS = (
        ("capabilities", ("what can you do", "what do you do", "help me with", "help with", "how can you help")),
        ("identity", ("who are you", "what are you", "your name")),
        ("help", ("can you help", "could you help")),
        ("thanks", ("thank", "thx")),
        ("welcome", ("welcome", "no problem")),
        ("nice_to_meet", ("nice to meet", "pleased to meet")),
        ("how_are_you", ("how are you", "how do you do", "how is it going", "hows it going",
                         "hows everything", "whats up")),
        ("presence", ("are you there", "are you ready", "are you available")),
        ("morning", ("good morning",)),
        ("afternoon", ("good afternoon",)),
        ("evening", ("good evening",)),
        ("night", ("good night",)),
        ("day", ("good day",)),
    )

    _CASUAL_RESPONSES = {
        "greeting": "Hi! I'm your Retail Intelligence Analyst. How can I help you analyze your sales data?",
        "morning": "Good morning! How can I help you with your retail data today?",
        "afternoon": "Good afternoon! How can I help you with your retail data today?",
        "evening": "Good evening! How can I help you with your retail data today?",
        "day": "Good day! How can I help you with your retail data today?",
        "night": "Good night! Come back any time you'd like to explore your retail data.",
        "how_are_you": "I'm doing well! I'm ready to help you analyze your retail data.",
        "thanks": "You're welcome! Let me know if you'd like to explore your sales data.",
        "welcome": "Glad I could help! Let me know if you'd like to explore your sales data.",
        "nice_to_meet": "Nice to meet you too! I'm your Retail Intelligence Analyst. What would you like to know about your sales data?",
        "identity": (
            "I'm your Retail Intelligence Analyst. I answer questions about your sales data "
            "and show the evidence behind each answer."
        ),
        "capabilities": (
            "I can help analyze sales, products, revenue, store performance, availability, "
            "lost sales, trends, and potential sales-improvement opportunities."
        ),
        "help": (
            "Of course! I can help analyze sales, products, revenue, store performance, availability, "
            "lost sales, and trends. What would you like to know?"
        ),
        "presence": "Yes, I'm here! What would you like to know about your retail data?",
    }

    @staticmethod
    def _casual_normalize(question: str) -> str:
        text = question.lower().replace("\u2019", "'").replace("'", "")
        text = re.sub(r"[^a-z\s]", " ", text)
        return re.sub(r"\s+", " ", text).strip()

    def _casual_kind(self, question: str) -> str | None:
        """Kind of casual message, or None if the message is not purely casual."""
        text = self._casual_normalize(question)
        if not text or not self._CASUAL_RE.fullmatch(text):
            return None
        for kind, needles in self._CASUAL_KINDS:
            if any(needle in text for needle in needles):
                return kind
        return "greeting"

    def _casual_response(self, question: str) -> str:
        return self._CASUAL_RESPONSES[self._casual_kind(question) or "greeting"]

    def detect_intent(
        self,
        question_data: dict[str, Any],
    ) -> str:
        """
        Detect the main intent of the user's question. The intent decides
        which calculation runs and which cards/tables are shown, so each
        question gets only the analysis it asked for.

        Intents:
        - casual_conversation     greetings / thanks / "who are you?" -> answered directly,
                                  never reaches SQL, graph or vector retrieval
        - methodology    "how is OSA calculated?", "what's the formula for
                          baseline?" -> explains the DEFINITION/METHOD from
                          the approved business rules (vector retrieval
                          only); never a computed number for any store/SKU
        - ranking        "which store performs worst?"
        - best_selling_product    "best-selling product?"      -> highest total units sold
        - least_selling_product   "which product sold least?"  -> lowest positive total units sold
        - mid_selling_product     "products with mid-level sales?" -> products around the middle
                                  of the product sales distribution (NOT the numeric average metric)
        - best_revenue_product    "which product made the most revenue?" -> highest total revenue
        - least_revenue_product   "which product made the least revenue?" -> lowest positive revenue
        - sales_improvement       "how can I improve sales?"   -> evidence-grounded opportunities
        - diagnostic     "why did ... happen?"       -> root-cause analysis
        - lost_sales     "estimated lost sales value"
        - osa            "on-shelf availability / out of stock / stock level"
        - comparison     "compare A and B"
        - product_list   "what products were sold in store X?"
        - revenue        "what was the sales revenue?"
        - trend          "show me the sales trend"
        - quantity       "how many units were sold?"
        - sales_change   "did sales decrease?"       -> latest vs previous period
        - analytical     generic sales lookups ("how much", "show sales")
        - general        anything else (compact summary)
        """

        question = question_data[
            "normalized_question"
        ].lower()

        # Casual conversation ("hi", "thanks", "who are you?") is recognised
        # before anything else so it can never reach SQL / graph / vector
        # retrieval. Only a message that is *entirely* casual matches, so
        # "hi, which product sold the most?" is still an analytical question.
        if self._casual_kind(question) is not None:
            return "casual_conversation"

        # ---------------------------------------------------------
        # Methodology -- "how is OSA calculated?", "what's the formula
        # for baseline?", "how do you determine lost sales?". This is a
        # question about the DEFINITION/METHOD behind a metric, not a
        # request for a computed value for any particular store/SKU --
        # so it must be caught before the "osa" / "lost_sales" keyword
        # checks below, which would otherwise route "how is OSA
        # calculated" to the same intent as "what is OSA for store 109"
        # and go looking for a number that was never asked for.
        # Detected before "diagnostic" too, since diagnostic is about
        # "why did something happen", not "how does this metric work".
        # ---------------------------------------------------------
        _METHOD_VERBS = (
            r"calculat\w*|comput\w*|determin\w*|deriv\w*|defin\w*|measur\w*|"
            r"work(?:s|ed)?|detect\w*|identif\w*|flag\w*|classif\w*|assess\w*|"
            r"estimat\w*"
        )
        if re.search(
            rf"\bhow\s+(?:is|are|do you|does|was|were|can i|do i)\b[^?.!]{{0,60}}\b"
            rf"(?:{_METHOD_VERBS})\b"
            r"|\b(?:formula|methodology)\s+(?:for|behind|of|used)\b"
            r"|\bwhat(?:'s| is)\s+the\s+(?:formula|methodology|definition)\b"
            rf"|\bexplain\s+how\b[^?.!]{{0,60}}\b(?:{_METHOD_VERBS})\b"
            r"|\bhow\s+(?:do|does)\s+(?:you|the\s+system|this)\s+"
            r"(?:define|calculate|compute|determine|detect|identify|flag|classify|assess|estimate)\b",
            question,
        ):
            return "methodology"

        # Ranking must be detected first: it ranks *every* store.
        if self._is_ranking_question(question):
            return "ranking"

        # ---------------------------------------------------------
        # Best-selling product
        # "best sales product" means the product with the
        # highest total units sold.
        # ---------------------------------------------------------
        best_selling_product_patterns = [
            "best sales product",
            "best-selling product",
            "best selling product",
            "top selling product",
            "top-selling product",
            "highest selling product",
            "product sold the most",
            "which product sold the most",
            "what product sold the most",
            "which product has the highest sales",
            "which product has the most sales",
            "product with the highest sales",
        ]
        if any(pattern in question for pattern in best_selling_product_patterns):
            return "best_selling_product"

        # ---------------------------------------------------------
        # Least-selling product
        # Means: the product with the lowest total units sold.
        # ---------------------------------------------------------
        least_selling_product_patterns = [
            "least selling product",
            "least-selling product",
            "lowest selling product",
            "lowest-selling product",
            "worst selling product",
            "worst-selling product",
            "product sold the least",
            "which product sold the least",
            "what product sold the least",
            "which product has the lowest sales",
            "which product has the least sales",
            "product with the lowest sales",
        ]
        if any(pattern in question for pattern in least_selling_product_patterns):
            return "least_selling_product"

        # ---------------------------------------------------------
        # Mid-selling product
        # Means: products in the middle of the product sales
        # distribution. "average sales" here is NOT the numeric
        # average metric.
        # ---------------------------------------------------------
        mid_selling_product_patterns = [
            "mid selling product",
            "mid-selling product",
            "middle selling product",
            "middle-selling product",
            "mid sales product",
            "middle sales product",
            "products with mid sales",
            "products with middle sales",
            "products in the middle range of sales",
            "middle range sales",
            "mid-level sales",
            "mid level sales",
            "average selling products",
            "products with average sales",
        ]
        if any(pattern in question for pattern in mid_selling_product_patterns):
            return "mid_selling_product"

        # ---------------------------------------------------------
        # Best-revenue product
        # Means: the product with the highest total revenue.
        # Must come BEFORE the generic _REVENUE_RE check below.
        # ---------------------------------------------------------
        best_revenue_product_patterns = [
            "best revenue product",
            "best-revenue product",
            "highest revenue product",
            "highest-revenue product",
            "top revenue product",
            "top-revenue product",
            "product with the highest revenue",
            "product that generated the most revenue",
            "which product generated the most revenue",
            "what product generated the most revenue",
            "product with the most revenue",
        ]
        if any(pattern in question for pattern in best_revenue_product_patterns):
            return "best_revenue_product"

        # ---------------------------------------------------------
        # Least-revenue product
        # Means: the product with the lowest positive revenue.
        # ---------------------------------------------------------
        least_revenue_product_patterns = [
            "lowest revenue product",
            "lowest-revenue product",
            "least revenue product",
            "least-revenue product",
            "bottom revenue product",
            "bottom-revenue product",
            "product with the lowest revenue",
            "product that generated the least revenue",
            "which product generated the least revenue",
            "what product generated the least revenue",
            "product with the least revenue",
        ]
        if any(pattern in question for pattern in least_revenue_product_patterns):
            return "least_revenue_product"

        # ---------------------------------------------------------
        # Sales improvement ("how can I increase sales?",
        # "what should I improve in Store 101?").
        # Advice-seeking questions, NOT change / revenue / analytical
        # lookups. "why ..." questions and "the increase in sales" style
        # questions are left to the diagnostic / sales_change logic.
        # ---------------------------------------------------------
        if self._is_sales_improvement_question(question):
            return "sales_improvement"

        # ---------------------------------------------------------
        # Diagnostic / root-cause ("why ...")
        # ---------------------------------------------------------
        diagnostic_patterns = [
            "why", "what is causing", "what causes", "what caused", "causing",
            "root cause", "reason for", "reason behind", "what factor",
            "which factor", "factors affecting", "factors causing",
            "affecting sales", "impacting sales",
        ]
        if re.search(r"\bwhy\b", question) or any(
            pattern in question for pattern in diagnostic_patterns if pattern != "why"
        ) or re.search(r"\bcause[sd]?\b", question):
            return "diagnostic"

        # ---------------------------------------------------------
        # Lost sales -- before OSA/analytical (lost sales is derived from
        # the shortfall model, but the user asked for the lost-sales figure).
        # ---------------------------------------------------------
        lost_sales_patterns = [
            "lost sales", "lost sales value", "lost sales volume",
            "estimated lost sales", "revenue lost", "lost revenue",
        ]
        if any(pattern in question for pattern in lost_sales_patterns):
            return "lost_sales"

        # ---------------------------------------------------------
        # On-shelf availability / stock. Answered ONLY from real inventory
        # records; with none connected the answer is "cannot be determined".
        # ---------------------------------------------------------
        osa_patterns = [
            "on-shelf availability", "on shelf availability", "shelf availability",
            "out of stock", "out-of-stock", "stockout", "stock-out", "stock out",
            "in stock", "availability of", "product availability", "stock availability",
            "stock level", "inventory level", "on hand", "on-hand",
            "show inventory", "show stock", "inventory of", "stock of",
        ]
        if re.search(r"\bosa\b", question) or any(pattern in question for pattern in osa_patterns):
            return "osa"

        # ---------------------------------------------------------
        # Comparison ("compare A and B"). A bare " vs " only counts when it
        # isn't "vs last week / vs previous period" (a change question).
        # ---------------------------------------------------------
        if any(p in question for p in ("compare", "comparison", "versus", "difference between")):
            return "comparison"
        if re.search(r"\bvs\.?\b", question) and not re.search(
            r"\bvs\.? (?:last|previous|prior|yesterday|the previous)\b", question
        ):
            return "comparison"

        if self._PRODUCT_LIST_RE.search(question):
            return "product_list"

        has_change = bool(self._SALES_CHANGE_RE.search(question))

        # Revenue (incl. "revenue trend"); a revenue *change* question is a
        # sales-change question.
        if self._REVENUE_RE.search(question) and not has_change:
            return "revenue"

        # ---------------------------------------------------------
        # Trend / history
        # ---------------------------------------------------------
        trend_patterns = [
            "trend", "history", "sales history", "history of sales", "over time",
            "day by day", "daily sales", "how did sales change", "each day", "per day",
        ]
        if any(pattern in question for pattern in trend_patterns) or (
            "how did" in question and "change" in question
        ):
            return "trend"

        # ---------------------------------------------------------
        # Quantity ("how many units were sold")
        # ---------------------------------------------------------
        if self._QUANTITY_RE.search(question):
            return "quantity"

        # ---------------------------------------------------------
        # Sales change ("did sales decrease?")
        # ---------------------------------------------------------
        sales_change_patterns = [
            "sales change", "sales decline", "sales decrease", "sales increase",
            "performance gap", "sales gap", "sales performance", "show performance",
            "performance of sales",
        ]
        if has_change or any(pattern in question for pattern in sales_change_patterns):
            return "sales_change"

        # ---------------------------------------------------------
        # Generic sales lookups
        # ---------------------------------------------------------
        analytical_patterns = [
            "how much", "how many", "what is the sales", "what are the sales",
            "show sales", "total sales", "sales amount",
        ]
        if any(pattern in question for pattern in analytical_patterns):
            return "analytical"

        return "general"

    # =============================================================
    # Ranking detection
    # =============================================================

    # Words that mean "rank across every store" rather than "look up
    # one named store". Kept as simple substrings (not a store-ID
    # pattern) since these are ordinary English phrases, not
    # identifiers.
    _RANKING_PATTERNS = [
        "which store",
        "which stores",
        "what store",
        "best store",
        "worst store",
        "best performing store",
        "worst performing store",
        "top store",
        "top stores",
        "bottom store",
        "bottom stores",
        "highest performing store",
        "lowest performing store",
        "underperforming store",
        "underperforming stores",
        "rank stores",
        "rank the stores",
        "store ranking",
        "store rankings",
        "store leaderboard",
    ]

    _WORST_WORDS = ["worst", "bottom", "lowest", "underperform"]
    _BEST_WORDS = ["best", "top", "highest"]

    def _is_ranking_question(self, question_lower: str) -> bool:
        return any(
            pattern in question_lower
            for pattern in self._RANKING_PATTERNS
        )

    def _ranking_direction(self, question_lower: str) -> str:
        """
        'worst' (ascending -- lowest metric first) is the default
        direction for a bare ranking question, since "which store
        performs worst" is the common phrasing; an explicit "best" /
        "top" / "highest" flips it to descending.
        """

        if any(word in question_lower for word in self._BEST_WORDS):
            return "best"

        return "worst"

    # =============================================================
    # Entity Extraction
    # =============================================================

    # A real store identifier looks like "17", "A203", "S-04" --
    # some letters plus at least one digit. Plain English words that
    # happen to follow the word "store" ("tier", "performance",
    # "manager", "comparison", ...) never match this and are
    # correctly ignored instead of being treated as a store ID.
    _STORE_ID_PATTERN = re.compile(r"^[A-Za-z]{0,4}[-#]?\d+[A-Za-z0-9\-]*$")

    # Extra guard: even if a word happened to satisfy the pattern
    # above, these are never store identifiers in normal English.
    _STORE_ID_STOPWORDS = {
        "tier", "tiers", "level", "levels", "performance", "performances",
        "comparison", "comparisons", "manager", "managers", "report",
        "reports", "trend", "trends", "data", "number", "numbers",
    }

    def _extract_store_id(self, words: list[str]) -> str | None:
        for index, word in enumerate(words):

            if word.lower() not in ("store", "stores"):
                continue

            if index + 1 >= len(words):
                continue

            candidate = words[index + 1].strip(".,?!:;\"'")

            # Strip a trailing possessive ("17's manager" -> "17").
            if candidate.lower().endswith("'s"):
                candidate = candidate[:-2]

            if not candidate:
                continue

            if candidate.lower() in self._STORE_ID_STOPWORDS:
                continue

            if self._STORE_ID_PATTERN.match(candidate):
                return candidate

        return None

    # A literal SKU token ("SKU-1002") needs no database lookup at all --
    # unlike a product *name* ("Sourdough Loaf"), the identifier is
    # right there in the question.
    _SKU_TOKEN_PATTERN = re.compile(r"\bSKU-[A-Za-z0-9]+\b", re.IGNORECASE)

    def _extract_products(self, question: str, question_lower: str) -> list[dict[str, str]]:
        """
        Return EVERY product mentioned in the question, as a list of
        {"sku": ..., "product_name": ...} dicts, in the order they
        appear. Used by both `_extract_product` (single-product
        callers keep getting just the first match, unchanged) and
        comparison questions ("Compare A and B sales..."), which need
        every named product, not only the first one.
        """
        found: list[dict[str, str]] = []
        seen_skus: set[str] = set()

        for match in self._SKU_TOKEN_PATTERN.finditer(question):
            sku = match.group(0).upper()
            if sku not in seen_skus:
                seen_skus.add(sku)
                found.append({"sku": sku, "product_name": None})

        # No literal SKU token(s) -- also try resolving product *names*
        # mentioned in the question (e.g. "Bread 500g", "Milk 1 Liter")
        # against the project's Product table, the same way "store 17"
        # resolves to a store_id. Best-effort: any failure (no source
        # configured yet, no Product table mapped, ingestion still
        # running) just means no name-based product entity is added --
        # it never blocks or breaks entity extraction.
        try:
            from db_project.defaults import resolve_default_source
            from graph_rag import report_cache

            project_id, source_name = resolve_default_source(None, None)
            if project_id and source_name:
                # wait=True: retrieval blocks on this same computation anyway. With
                # wait=False the first question after (re)start hit TimeoutError, was
                # swallowed below, and the product was silently dropped -- so
                # "units of Bread 500g in Store 101" was answered with the WHOLE
                # store's units.
                result = report_cache.get_report(project_id, source_name, wait=True)
                products_df = getattr(result, "products_df", None)
                if products_df is not None and not products_df.empty:
                    # Match longer names first so "Milk 1 Liter" isn't
                    # shadowed by a shorter "Milk" product also present
                    # in the catalog, and preserve question order for
                    # ties.
                    candidates = []
                    for _, row in products_df.iterrows():
                        name = str(row.get("product_name", "")).strip()
                        sku = str(row.get("sku", "")).strip()
                        if not name or not sku or sku.upper() in seen_skus:
                            continue
                        position = question_lower.find(name.lower())
                        if position != -1:
                            candidates.append((position, -len(name), name, sku))

                    candidates.sort()
                    for _, _, name, sku in candidates:
                        if sku.upper() in seen_skus:
                            continue
                        seen_skus.add(sku.upper())
                        found.append({"sku": sku.upper(), "product_name": name})

                    # Re-sort by actual position in the question so SKU
                    # tokens and name matches interleave correctly.
                    found.sort(
                        key=lambda item: question_lower.find(
                            (item["product_name"] or item["sku"]).lower()
                        )
                    )
        except Exception:
            pass

        return found

    def _extract_product(self, question: str, question_lower: str) -> str | None:
        match = self._SKU_TOKEN_PATTERN.search(question)
        if match:
            return match.group(0).upper()

        products = self._extract_products(question, question_lower)
        return products[0]["sku"] if products else None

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
            "products": None,
            "date_range": None,
            "metric": None,
            "rank": None,
        }

        words = question.split()
        question_lower = question.lower()

        # ---------------------------------------------------------
        # Detect store (safe: only accepts tokens that look like an
        # identifier -- see _STORE_ID_PATTERN / _STORE_ID_STOPWORDS)
        # ---------------------------------------------------------

        entities["store"] = self._extract_store_id(words)

        # ---------------------------------------------------------
        # Detect product / SKU
        #
        # `products` (plural) carries EVERY product mentioned, needed
        # for a comparison question ("Compare A and B..."); `product`
        # (singular) keeps carrying just the first one, unchanged, so
        # every existing single-product code path keeps working.
        # ---------------------------------------------------------

        all_products = self._extract_products(question, question_lower)
        entities["product"] = all_products[0]["sku"] if all_products else None
        if len(all_products) >= 2:
            entities["products"] = all_products

        # ---------------------------------------------------------
        # Detect ranking request ("which store performs worst?")
        # A ranking question has no single store to scope to, so it
        # is mutually exclusive with entities["store"] above -- if
        # both somehow matched, the question named a specific store,
        # so prefer that.
        # ---------------------------------------------------------

        if (
            entities["store"] is None
            and self._is_ranking_question(question_lower)
        ):
            entities["rank"] = self._ranking_direction(question_lower)

        # ---------------------------------------------------------
        # Detect metric
        # ---------------------------------------------------------

        # "lost sales" must be checked before the generic "sales" branch
        # below -- the phrase "lost sales" contains the substring "sales",
        # so without this earlier check a lost-sales question would always
        # be mis-tagged with metric="sales" and never surface its actual
        # lost-sales figure (see llm/explainer.py's lost_sales branch,
        # which is what actually answers this kind of question, sourced
        # from the calculation engine's LostSalesValue/LostSalesVolume
        # records -- there is no raw "lost sales" column to aggregate).
        if (
            "lost sales" in question_lower
            or "lost-sales" in question_lower
            or "lost revenue" in question_lower
            or "revenue lost" in question_lower
        ):

            entities["metric"] = "lost_sales"

        elif (
            re.search(r"\bosa\b", question_lower)
            or "on-shelf" in question_lower
            or "on shelf" in question_lower
            or "out of stock" in question_lower
            or "out-of-stock" in question_lower
        ):

            entities["metric"] = "osa"

        elif "inventory" in question_lower:

            entities["metric"] = "inventory"

        elif "stock" in question_lower:

            entities["metric"] = "stock"

        elif self._REVENUE_RE.search(question_lower):

            entities["metric"] = "revenue"

        elif "sales" in question_lower or "units" in question_lower or "sold" in question_lower:

            entities["metric"] = "sales"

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
        # Casual conversation -- no retrieval at all
        # ---------------------------------------------------------

        if intent == "casual_conversation":

            pass

        # ---------------------------------------------------------
        # Methodology -- vector only (business-rule definitions). In
        # practice this intent is short-circuited earlier in run()
        # before create_query_plan is even called, but this branch is
        # kept so the mapping stays accurate for anything that calls
        # create_query_plan directly (e.g. tests).
        # ---------------------------------------------------------

        elif intent == "methodology":

            sources.append("vector")

        # ---------------------------------------------------------
        # Ranking
        # ---------------------------------------------------------

        elif intent == "ranking":

            sources.append("sql")

        # ---------------------------------------------------------
        # Diagnostic
        # ---------------------------------------------------------

        elif intent == "diagnostic":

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
        # OSA / Lost-sales / Trend / Quantity -- all single-metric
        # lookups against the same report data as "analytical"; none
        # of these need graph/vector evidence since they aren't
        # root-cause questions (root_cause/analyzer.py only builds
        # candidates when intent == "diagnostic" regardless of these
        # sources).
        # ---------------------------------------------------------

        elif intent in (
            "osa", "lost_sales", "trend", "quantity",
            "sales_change", "revenue", "product_list",
            "best_selling_product", "least_selling_product",
            "mid_selling_product", "best_revenue_product", "least_revenue_product",
            "sales_improvement",
        ):

            sources.append("sql")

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