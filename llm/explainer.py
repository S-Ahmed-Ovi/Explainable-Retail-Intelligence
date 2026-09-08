
import os

from typing import Any

from dotenv import load_dotenv
from google import genai

from llm.prompts import (
    SYSTEM_PROMPT,
    USER_PROMPT_TEMPLATE,
)

load_dotenv()


class LLMExplainer:
    """
    Generates grounded explanations from an Evidence Package.

    The LLM explains only the verified evidence and must not
    invent unsupported facts or causal relationships.

    Supports:
        - Gemini explanation
        - Deterministic fallback
        - Analytical questions
        - Diagnostic questions
        - Safe causal language
    """

    def __init__(self):

        self.api_key = os.getenv("GEMINI_API_KEY")

        self.client = None

        if self.api_key:
            self.client = genai.Client(
                api_key=self.api_key
            )

        self.model = os.getenv(
            "GEMINI_MODEL",
            "gemini-2.5-flash",
        )

    # =========================================================
    # Build Prompt
    # =========================================================

    def build_prompt(
        self,
        question: str,
        evidence_package: dict[str, Any],
    ) -> dict[str, str]:
        """
        Build the system and user prompt for the LLM.
        """

        user_prompt = USER_PROMPT_TEMPLATE.format(
            question=question,

            facts=evidence_package.get(
                "facts",
                [],
            ),

            calculations=evidence_package.get(
                "calculations",
                [],
            ),

            graph_evidence=evidence_package.get(
                "graph_evidence",
                [],
            ),

            business_rules=evidence_package.get(
                "business_rules",
                [],
            ),

            root_cause=evidence_package.get(
                "root_cause",
            ),

            confidence=evidence_package.get(
                "confidence",
            ),

            validation=evidence_package.get(
                "validation",
                {},
            ),
        )

        return {
            "system_prompt": SYSTEM_PROMPT,
            "user_prompt": user_prompt,
        }

    # =========================================================
    # Extract Intent
    # =========================================================

    def _detect_intent(
        self,
        evidence_package: dict[str, Any],
    ) -> str:
        """
        Get intent from the evidence package.

        The pipeline should normally provide this information.
        Defaults to analytical when enough sales calculations exist.
        """

        intent = evidence_package.get(
            "intent"
        )

        if intent:
            return intent

        validation = evidence_package.get(
            "validation",
            {},
        )

        validation_intent = validation.get(
            "intent"
        )

        if validation_intent:
            return validation_intent

        # If no explicit intent exists, infer from root cause.
        if evidence_package.get("root_cause"):
            return "diagnostic"

        # Sales calculation usually represents analytical analysis.
        calculations = evidence_package.get(
            "calculations",
            [],
        )

        if calculations:
            return "analytical"

        return "general"

    # =========================================================
    # Fallback Explanation
    # =========================================================

    def _fallback_explanation(
        self,
        evidence_package: dict[str, Any],
    ) -> str:
        """
        Generate a deterministic explanation when Gemini
        is unavailable or quota is exceeded.
        """

        # -----------------------------------------------------
        # Extract facts
        # -----------------------------------------------------

        facts = evidence_package.get(
            "facts",
            [],
        )

        sales = None
        previous_sales = None
        sales_change = None
        sales_change_percent = None

        for fact in facts:

            if not isinstance(fact, dict):
                continue

            metric = fact.get(
                "metric"
            )

            value = fact.get(
                "value"
            )

            if metric == "sales":
                sales = value

            elif metric == "previous_sales":
                previous_sales = value

            elif metric == "sales_change":
                sales_change = value

            elif metric == "sales_change_percent":
                sales_change_percent = value

        # -----------------------------------------------------
        # Intent
        # -----------------------------------------------------

        intent = self._detect_intent(
            evidence_package
        )

        # -----------------------------------------------------
        # Root cause
        # -----------------------------------------------------

        root_cause = evidence_package.get(
            "root_cause"
        )

        cause = None
        confidence = evidence_package.get(
            "confidence"
        )

        cause_evidence = []

        if root_cause:

            if isinstance(root_cause, dict):

                cause = root_cause.get(
                    "cause"
                )

                cause_evidence = root_cause.get(
                    "evidence",
                    [],
                )

                # Root cause may contain confidence itself.
                if confidence is None:
                    confidence = root_cause.get(
                        "confidence"
                    )

        # -----------------------------------------------------
        # Validation
        # -----------------------------------------------------

        validation = evidence_package.get(
            "validation",
            {},
        )

        validation_status = validation.get(
            "status"
        )

        # -----------------------------------------------------
        # Summary
        # -----------------------------------------------------

        if (
            sales is not None
            and previous_sales is not None
            and sales_change_percent is not None
        ):

            if sales_change_percent < 0:

                summary = (
                    f"Sales decreased from "
                    f"{previous_sales:,.0f} "
                    f"to {sales:,.0f}, representing a "
                    f"{abs(sales_change_percent):g}% decline."
                )

            elif sales_change_percent > 0:

                summary = (
                    f"Sales increased from "
                    f"{previous_sales:,.0f} "
                    f"to {sales:,.0f}, representing a "
                    f"{sales_change_percent:g}% increase."
                )

            else:

                summary = (
                    f"Sales remained unchanged at "
                    f"{sales:,.0f}."
                )

        elif sales_change_percent is not None:

            summary = (
                f"Sales changed by "
                f"{sales_change_percent:g}%."
            )

        else:

            summary = (
                "The available evidence does not contain "
                "enough sales data to quantify the change."
            )

        # -----------------------------------------------------
        # Supporting facts
        # -----------------------------------------------------

        supporting_facts = []

        if sales is not None:

            supporting_facts.append(
                f"Current sales: {sales:,.0f}"
            )

        if previous_sales is not None:

            supporting_facts.append(
                f"Previous sales: {previous_sales:,.0f}"
            )

        if sales_change is not None:

            supporting_facts.append(
                f"Sales change: {sales_change:,.0f}"
            )

        if sales_change_percent is not None:

            supporting_facts.append(
                "Sales change percentage: "
                f"{sales_change_percent:g}%"
            )

        # -----------------------------------------------------
        # Potential cause
        # -----------------------------------------------------

        if intent == "diagnostic":

            if cause:

                if confidence is not None:

                    potential_cause = (
                        f"{cause} is identified as a "
                        f"potential cause with confidence "
                        f"{confidence}."
                    )

                else:

                    potential_cause = (
                        f"{cause} is identified as a "
                        f"potential cause."
                    )

            else:

                potential_cause = (
                    "No potential cause was identified "
                    "from the available evidence."
                )

        else:

            potential_cause = (
                "Root-cause analysis was not required "
                "for this analytical question."
            )

        # -----------------------------------------------------
        # Cause evidence
        # -----------------------------------------------------

        if cause and cause_evidence:

            evidence_text = (
                "The potential cause is supported by: "
                + "; ".join(
                    str(item)
                    for item in cause_evidence
                )
                + "."
            )

        elif cause and not cause_evidence:

            evidence_text = (
                "A potential cause was identified, "
                "but no specific supporting evidence "
                "was available."
            )

        elif intent == "diagnostic":

            evidence_text = (
                "No specific evidence was available "
                "to support a potential cause."
            )

        else:

            evidence_text = (
                "The available evidence supports the "
                "reported sales metrics and calculations."
            )

        # -----------------------------------------------------
        # Limitation
        # -----------------------------------------------------

        if intent == "diagnostic":

            if cause:

                limitation = (
                    "The identified cause is a potential "
                    "cause, not a proven actual root cause."
                )

            else:

                limitation = (
                    "No proven root cause was established "
                    "from the available evidence."
                )

        elif intent == "analytical":

            limitation = (
                "This analysis describes the observed "
                "sales performance and does not establish "
                "a causal explanation."
            )

        else:

            limitation = (
                "The explanation is limited to the "
                "evidence available in the analysis."
            )

        # -----------------------------------------------------
        # Validation information
        # -----------------------------------------------------

        if validation_status == "passed_with_warnings":

            limitation += (
                " Validation passed with warnings."
            )

        elif validation_status == "failed":

            limitation += (
                " Some validation checks failed, "
                "so the result should be treated cautiously."
            )

        # -----------------------------------------------------
        # Build final fallback
        # -----------------------------------------------------

        supporting_text = "\n".join(
            f"- {fact}"
            for fact in supporting_facts
        )

        return (
            f"Summary: {summary}\n\n"

            f"Supporting facts:\n"
            f"{supporting_text}\n\n"

            f"Potential cause: "
            f"{potential_cause}\n\n"

            f"Evidence: "
            f"{evidence_text}\n\n"

            f"Limitation: "
            f"{limitation}"
        )

    # =========================================================
    # Explain
    # =========================================================

    def explain(
        self,
        question: str,
        evidence_package: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Generate explanation using Gemini.

        If Gemini is unavailable, quota is exceeded,
        or another API error occurs, deterministic
        fallback explanation is returned.
        """

        prompt = self.build_prompt(
            question=question,
            evidence_package=evidence_package,
        )

        # -----------------------------------------------------
        # Gemini LLM
        # -----------------------------------------------------

        if self.client:

            try:

                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt["user_prompt"],
                    config={
                        "system_instruction": prompt[
                            "system_prompt"
                        ],
                        "temperature": 0.1,
                    },
                )

                explanation = response.text

                return {
                    "status": "generated",
                    "mode": "gemini",
                    "model": self.model,
                    "explanation": explanation,
                    "prompt": prompt,
                }

            except Exception as exc:

                print(
                    "\n[LLM] Gemini request failed."
                )

                print(
                    "[LLM] Using deterministic fallback."
                )

                print(
                    "[LLM] Error:",
                    str(exc),
                )

                fallback = self._fallback_explanation(
                    evidence_package
                )

                return {
                    "status": "generated",
                    "mode": "deterministic_fallback",
                    "model": self.model,
                    "error": str(exc),
                    "explanation": fallback,
                    "prompt": prompt,
                }

        # -----------------------------------------------------
        # No API key
        # -----------------------------------------------------

        print(
            "\n[LLM] GEMINI_API_KEY not configured."
        )

        print(
            "[LLM] Using deterministic fallback."
        )

        fallback = self._fallback_explanation(
            evidence_package
        )

        return {
            "status": "generated",
            "mode": "deterministic_fallback",
            "model": self.model,
            "explanation": fallback,
            "prompt": prompt,
        }

