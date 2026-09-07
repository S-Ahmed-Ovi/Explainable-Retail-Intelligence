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
    """

    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")

        self.client = None

        if self.api_key:
            self.client = genai.Client(api_key=self.api_key)

        self.model = os.getenv(
            "GEMINI_MODEL",
            "gemini-2.5-flash",
        )

    def build_prompt(
        self,
        question: str,
        evidence_package: dict[str, Any],
    ) -> dict[str, str]:

        user_prompt = USER_PROMPT_TEMPLATE.format(
            question=question,
            facts=evidence_package.get("facts", []),
            calculations=evidence_package.get("calculations", []),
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

    def _fallback_explanation(
        self,
        evidence_package: dict[str, Any],
    ) -> str:

        facts = evidence_package.get("facts", [])

        sales = None
        previous_sales = None
        sales_change = None
        sales_change_percent = None

        for fact in facts:
            metric = fact.get("metric")
            value = fact.get("value")

            if metric == "sales":
                sales = value
            elif metric == "previous_sales":
                previous_sales = value
            elif metric == "sales_change":
                sales_change = value
            elif metric == "sales_change_percent":
                sales_change_percent = value

        root_cause = evidence_package.get("root_cause")

        cause = None
        confidence = evidence_package.get("confidence")
        cause_evidence = []

        if root_cause:
            cause = root_cause.get("cause")
            cause_evidence = root_cause.get(
                "evidence",
                [],
            )

        validation = evidence_package.get(
            "validation",
            {},
        )

        validation_status = validation.get("status")

        if (
            sales is not None
            and previous_sales is not None
            and sales_change_percent is not None
        ):
            summary = (
                f"Sales decreased from {previous_sales} "
                f"to {sales}, representing a "
                f"{abs(sales_change_percent):g}% decline."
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

        supporting_facts = []

        if sales is not None:
            supporting_facts.append(
                f"Current sales: {sales}"
            )

        if previous_sales is not None:
            supporting_facts.append(
                f"Previous sales: {previous_sales}"
            )

        if sales_change is not None:
            supporting_facts.append(
                f"Sales change: {sales_change}"
            )

        if sales_change_percent is not None:
            supporting_facts.append(
                f"Sales change percentage: "
                f"{sales_change_percent:g}%"
            )

        if cause:
            potential_cause = (
                f"{cause} is identified as a potential "
                f"cause with confidence {confidence}."
            )
        else:
            potential_cause = (
                "No potential cause was identified "
                "from the available evidence."
            )

        if cause_evidence:
            evidence_text = (
                "The potential cause is supported by: "
                + "; ".join(cause_evidence)
                + "."
            )
        else:
            evidence_text = (
                "No specific evidence was available "
                "to support a potential cause."
            )

        limitation = (
            "The selected cause is a potential cause, "
            "not a proven actual root cause."
        )

        if validation_status == "passed_with_warnings":
            limitation += (
                " Validation passed with warnings, "
                "including a causal-safety warning."
            )
        elif validation_status == "failed":
            limitation += (
                " The analysis contains validation failures, "
                "so the result should be treated cautiously."
            )

        return (
            f"Summary: {summary}\n\n"
            f"Supporting facts:\n"
            + "\n".join(
                f"- {fact}"
                for fact in supporting_facts
            )
            + "\n\n"
            f"Potential cause: {potential_cause}\n\n"
            f"Evidence: {evidence_text}\n\n"
            f"Limitation: {limitation}"
        )

    def explain(
        self,
        question: str,
        evidence_package: dict[str, Any],
    ) -> dict[str, Any]:

        prompt = self.build_prompt(
            question=question,
            evidence_package=evidence_package,
        )

        # ---------------------------------------------------------
        # Gemini LLM
        # ---------------------------------------------------------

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

        # ---------------------------------------------------------
        # No API key -> deterministic fallback
        # ---------------------------------------------------------

        fallback = self._fallback_explanation(
            evidence_package
        )

        return {
            "status": "generated",
            "mode": "deterministic_fallback",
            "explanation": fallback,
            "prompt": prompt,
        }