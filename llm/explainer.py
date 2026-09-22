import os
import re

from typing import Any, Optional

from dotenv import load_dotenv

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
        - Groq explanation
        - Deterministic fallback
        - Analytical questions
        - Diagnostic questions
        - Safe causal language
    """

    def __init__(self):

        self.api_key = os.getenv("GROQ_API_KEY")

        self.client = None

        if self.api_key:
            # Imported lazily so a deployment that hasn't installed the
            # optional groq dependency (or has no GROQ_API_KEY
            # configured) still boots and serves the deterministic
            # fallback explanation below, instead of failing at import
            # time for the whole application.
            try:
                from groq import Groq
            except ImportError:
                Groq = None

            if Groq is not None:
                self.client = Groq(
                    api_key=self.api_key
                )

        # "llama-3.3-70b-versatile" was Groq's production default when this
        # was first written, but Groq deprecated and shut it down on
        # 08/16/2026 (see console.groq.com/docs/deprecations) -- requests to
        # it now fail with a 404 model_not_found error, so every explanation
        # silently fell back to the deterministic writer below. Groq's own
        # recommended replacement is "openai/gpt-oss-120b", a current
        # production model (console.groq.com/docs/models). GROQ_MODEL in
        # .env still overrides this if a different model is preferred.
        self.model = os.getenv(
            "GROQ_MODEL",
            "openai/gpt-oss-120b",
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

            intent=self._detect_intent(evidence_package),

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
    # Deterministic, natural-language explanations
    #
    # One writer per intent, each using ONLY the scoped facts the
    # answer view chose for that intent -- so a units question can't
    # mention sales change or OSA, and an OSA question with no
    # inventory data says so instead of producing a number. Also the
    # text served when Groq isn't configured / fails.
    # =========================================================

    @staticmethod
    def _facts_dict(evidence_package: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for fact in evidence_package.get("facts", []) or []:
            if isinstance(fact, dict) and fact.get("metric") is not None:
                out[fact["metric"]] = fact.get("value")
        return out

    @staticmethod
    def _n(value: Any) -> str:
        v = float(value)
        return f"{v:,.0f}" if v.is_integer() else f"{v:,.1f}"

    def _u(self, value: Any) -> str:
        v = float(value)
        return f"{self._n(v)} unit{'' if abs(v) == 1 else 's'}"

    @staticmethod
    def _date(iso: Any) -> str:
        import datetime as _dt
        try:
            return _dt.date.fromisoformat(str(iso)[:10]).strftime("%b %-d")
        except ValueError:
            return str(iso)

    def _span(self, f: dict[str, Any]) -> str:
        a, b = f.get("first_period"), f.get("last_period")
        if not a or not b:
            return "the period covered by the data"
        if a == b:
            return self._date(a)
        return f"{self._date(a)} and {self._date(b)}"

    @staticmethod
    def _join(items: list[str]) -> str:
        return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""

    @staticmethod
    def _label(f: dict[str, Any]) -> str:
        product, store = f.get("product_name") or f.get("sku"), f.get("store")
        if product and store:
            return f"{product} in Store {store}"
        if product:
            return f"{product} across all stores"
        if store:
            return f"Store {store}"
        return "all stores"

    def _who_sold(self, f: dict[str, Any], amount: str) -> str:
        product, store = f.get("product_name") or f.get("sku"), f.get("store")
        if product and store:
            return f"{product} sold {amount} in Store {store}"
        if product:
            return f"{product} sold {amount} across all stores"
        if store:
            return f"Store {store} sold {amount} across all products"
        return f"{amount} were sold across all stores and products"

    @staticmethod
    def _asked_direction(question: str) -> Optional[str]:
        import re as _re
        q = (question or "").lower()
        if _re.search(r"decreas|drop|fall|fell|declin|down|lower|dip|slump", q):
            return "down"
        if _re.search(r"increas|rise|rose|grow|grew|up\b|higher|improv", q):
            return "up"
        return None

    def _change_sentence(self, f: dict[str, Any], question: str = "") -> Optional[str]:
        cur, prev = f.get("units_current"), f.get("units_previous")
        if cur is None or prev is None:
            return None
        pct, chg = f.get("units_change_percent"), f.get("units_change")
        actual = "down" if chg < 0 else "up" if chg > 0 else "flat"
        asked = self._asked_direction(question)
        starts_yes_no = (question or "").strip().lower().split(" ")[0] in (
            "did", "has", "have", "is", "are", "was", "were", "do", "does")
        lead = ""
        if asked and starts_yes_no:
            lead = "Yes — " if asked == actual else "No — "
        pd_, cd_ = self._date(f.get("previous_period")), self._date(f.get("current_period"))
        label = f"{self._label(f)} sales" if (f.get("product_name") or f.get("sku")) else f"{self._label(f)}'s sales"
        if actual == "flat":
            return f"{lead}{label} were unchanged: {self._u(cur)} on {pd_} and on {cd_}."
        verb, noun = ("fell", "drop") if actual == "down" else ("rose", "increase")
        return (f"{lead}{label} {verb} from {self._u(prev)} on {pd_} to {self._u(cur)} on {cd_}, "
                f"a {noun} of {abs(pct):g}% ({self._u(abs(chg))}).")

    def _drop_sentence(self, f: dict[str, Any]) -> Optional[str]:
        d = f.get("largest_drop")
        if not d:
            return None
        pct = f" ({d['change_percent']:+.1f}%)" if d.get("change_percent") is not None else ""
        return (f"The sharpest single-day fall was {self._date(d['from_period'])} to {self._date(d['period'])}: "
                f"{self._n(d['from_units'])} to {self._n(d['to_units'])} units{pct}.")

    # ---- intent writers -------------------------------------------------
    def _write_no_data(self, f):
        if f.get("source_error"):
            return ("I couldn't get an answer because the connected data source couldn't be queried"
                    + (f": {str(f['warning']).splitlines()[0]}" if f.get("warning") else ".")
                    + " Please check the database connection and try again.")
        return (f"I couldn't find any sales records for {self._label(f)} in the connected data. "
                + (f"{f['warning']} " if f.get("warning") else "")
                + "Please check the store number or product name and try again.").strip()

    def _write_quantity(self, f):
        total = f.get("total_units")
        if total is None:
            return "There isn't enough sales data to report how many units were sold."
        text = f"{self._who_sold(f, self._u(total))} between {self._span(f)}"
        if f.get("n_periods"):
            unit = f.get("period_unit", "day")
            text += f" ({f['n_periods']} {unit}{'s' if f['n_periods'] != 1 else ''} of sales records)"
        text += "."
        hist = [h["units"] for h in f.get("sales_history", []) if isinstance(h, dict)]
        if len(hist) > 1:
            text += f" Daily sales ranged from {self._n(min(hist))} to {self._n(max(hist))} units."
        return text

    def _write_revenue(self, f):
        if f.get("revenue_available") is False:
            return ("I can't work out revenue because the connected data has no selling price on the sales "
                    "records. I can tell you the number of units sold if that helps.")
        rev, units = f.get("total_revenue"), f.get("total_units")
        text = (f"{self._label(f)} brought in ${rev:,.2f} in sales revenue"
                + (f" from {self._u(units)}" if units is not None else "")
                + f" between {self._span(f)}.")
        if f.get("revenue_complete") is False:
            text += " Some sales records have no price, so the true figure is likely higher."
        return text

    def _write_sales_change(self, f, question):
        sentence = self._change_sentence(f, question)
        if sentence is None:
            return (f"There's only one period of sales data for {self._label(f)}, so I can't say whether "
                    "sales went up or down.")
        parts = [sentence, "That compares the two most recent days in the data."]
        d = f.get("largest_drop")
        if d and d.get("period") != f.get("current_period"):
            parts.append("For a longer view, " + self._drop_sentence(f)[0].lower() + self._drop_sentence(f)[1:])
        return " ".join(parts)

    def _write_trend(self, f, question):
        hist = f.get("sales_history") or []
        if not hist:
            return "There isn't enough period-by-period data to describe a sales trend."
        first, last = hist[0], hist[-1]
        label = self._label(f)
        if first["units"]:
            pct = (last["units"] - first["units"]) / first["units"] * 100
            verb = "fell" if pct < 0 else "rose" if pct > 0 else "stayed flat"
            text = (f"{label} sales {verb} from {self._u(first['units'])} on {self._date(first['period'])} to "
                    f"{self._u(last['units'])} on {self._date(last['period'])} ({pct:+.1f}% overall).")
        else:
            text = f"Here is how {label} sales moved between {self._span(f)}."
        extras = []
        peak = f.get("peak")
        if peak:
            extras.append(f"The peak was {self._n(peak['units'])} units on {self._date(peak['period'])}.")
        drop = self._drop_sentence(f)
        if drop:
            extras.append(drop)
        if f.get("units_previous") is not None and f.get("units_current") is not None:
            cp = f.get("units_change_percent")
            extras.append(
                f"Most recently, sales went from {self._n(f['units_previous'])} units on "
                f"{self._date(f.get('previous_period'))} to {self._n(f['units_current'])} on "
                f"{self._date(f.get('current_period'))}" + (f" ({cp:+.1f}%)." if cp is not None else "."))
        return " ".join([text] + extras) + " This shows what happened, not why."

    def _write_osa(self, f):
        if f.get("osa_status") == "unavailable":
            tables = f.get("tables_found") or []
            found = (f" The connected data has these tables: {', '.join(tables)}, and none of them records stock levels."
                     if tables else "")
            needed = " ".join(f"({i + 1}) {r}" for i, r in enumerate(f.get("required_data") or []))
            return (f"I can't determine the on-shelf availability (OSA) for {self._label(f)} from the connected data."
                    f"{found} OSA has to be measured from stock records — sales alone can't tell a stock-out apart from "
                    f"ordinary low demand, so I won't estimate a figure.\n\n"
                    f"To calculate it, I'd need: {needed}")
        osa = f["osa"] * 100
        text = (f"Based on the inventory records, {self._label(f)} was in stock on {f['in_stock_observations']} of "
                f"{f['observations_count']} recorded days, an on-shelf availability of {osa:.1f}%.")
        oos = f.get("out_of_stock_periods") or []
        if oos:
            shown = self._join([self._date(d) for d in oos[:6]]) + (" and more" if len(oos) > 6 else "")
            text += f" It was out of stock on {shown}."
        else:
            text += " It was never out of stock in the recorded period."
        return text

    def _write_diagnostic(self, f, question):
        label = self._label(f)
        status = f.get("root_cause_status")
        change = self._change_sentence(f) or f"I couldn't measure a sales change for {label}."
        drop = self._drop_sentence(f)
        ruled = " ".join(f.get("ruled_out") or [])
        if status == "analyzed":
            cause_lines = " ".join(f.get("observations") or [])
            text = (f"{change} The evidence points to product availability as a potential driver: "
                    f"inventory records show measured on-shelf availability of {f['osa'] * 100:.1f}% "
                    f"({f['in_stock_observations']} of {f['observations_count']} days in stock)")
            oos = f.get("out_of_stock_periods") or []
            if oos:
                text += ", with stock-outs on " + self._join([self._date(d) for d in oos[:6]])
            text += "."
            if f.get("avg_units_when_in_stock") is not None and f.get("avg_units_when_out_of_stock") is not None:
                text += (f" Sales averaged {self._n(f['avg_units_when_in_stock'])} units on in-stock days versus "
                         f"{self._n(f['avg_units_when_out_of_stock'])} on out-of-stock days.")
            text += (" This is a potential cause, not a proven one — the data shows the two moving together, and "
                     "other factors such as promotions can't be checked.")
            if ruled:
                text += " " + ruled
            return text
        if status == "no_supported_cause":
            return " ".join(x for x in [change, "I checked the factors the connected data covers, and none of them "
                                        "explains the change.", ruled, " ".join(f.get("observations") or [])] if x)
        missing = f.get("missing_evidence") or []
        text = f"I can't tell you why sales changed for {label} with the data that's connected. "
        text += ("Here is what the data does show: " + change) if self._change_sentence(f) else change
        if drop and "sharpest" not in change:
            text += " " + drop
        if ruled:
            text += " " + ruled
        if missing:
            wanted = {"Stock availability (out-of-stock)": "stock (inventory) records",
                      "Promotions / discounts": "promotion history"}
            names = [wanted.get(m, m.lower()) for m in missing]
            joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
            text += (f" To look into the cause I'd need {joined}. Stock availability is usually the first thing "
                     "to check, but no inventory records are connected.")
        return text

    def _write_product_list(self, f):
        prods = f.get("products") or []
        scope = f"Store {f['store']}" if f.get("store") else "your stores"
        if not prods:
            return f"I couldn't find any products sold in {scope}."
        items = [f"{p['product_name']} ({self._u(p['units'])})" for p in prods]
        listed = ", ".join(items[:-1]) + (" and " if len(items) > 1 else "") + items[-1]
        return f"{scope} sold {len(prods)} product{'s' if len(prods) != 1 else ''} between {self._span(f)}: {listed}."

    def _write_lost_sales(self, f):
        value, volume = f.get("lost_sales_value"), f.get("lost_sales_volume")
        label = self._label(f)
        if value is None and volume is None:
            return (f"I can't estimate lost sales for {label} from the connected data. "
                    + (f.get("lost_sales_warning") or ""))
        pieces = []
        if value is not None:
            pieces.append(f"about ${value:,.2f} in lost sales value")
        if volume is not None:
            pieces.append(f"roughly {self._u(volume)} of lost volume")
        return (f"For {label}, the calculation engine estimates {' and '.join(pieces)}. This is an estimate based on how "
                "far sales fell short of expected demand — it isn't measured from stock records.")

    def _write_comparison(self, f):
        items = [i for i in (f.get("comparison_items") or []) if isinstance(i, dict)]
        live = [i for i in items if i.get("sales") is not None]
        name = lambda i: i.get("product_name") or i.get("sku")  # noqa: E731
        if len(live) < 2:
            return "There isn't enough sales data to compare the requested items."
        a, b = sorted(live, key=lambda i: i["sales"], reverse=True)[:2]
        lead = (f"{name(a)} and {name(b)} sold the same amount ({self._u(a['sales'])}) in the latest period."
                if a["sales"] == b["sales"] else
                f"{name(a)} outsold {name(b)} in the latest period, {self._u(a['sales'])} to {self._u(b['sales'])}.")
        moves = [f"{name(i)} went from {self._n(i['previous_sales'])} to {self._n(i['sales'])} ({i['sales_change_percent']:+g}%)"
                 for i in live if i.get("previous_sales") is not None and i.get("sales_change_percent") is not None]
        return lead + (" Compared with the period before, " + "; ".join(moves) + "." if moves else "")

    def _write_ranking(self, f):
        ranking = f.get("ranking") or []
        if not ranking:
            return "There isn't enough data to rank the stores."
        direction = "lowest" if f.get("direction") == "worst" else "highest"
        is_osa = f.get("metric_name") == "osa"
        fmt = (lambda v: f"{v * 100:.1f}%") if is_osa else (lambda v: f"{v:g} units")
        top = ranking[0]
        text = (f"Store {top['store_id']} has the {direction} {'on-shelf availability' if is_osa else 'sales'} "
                f"at {fmt(top['value'])}, out of {len(ranking)} stores compared.")
        rest = ", ".join(f"Store {r['store_id']} ({fmt(r['value'])})" for r in ranking[1:4])
        return text + (f" Next: {rest}." if rest else "")

    def _write_summary(self, f):
        total, rev = f.get("total_units"), f.get("total_revenue")
        if total is None:
            return "There isn't enough sales data to summarise."
        text = f"{self._who_sold(f, self._u(total))} between {self._span(f)}"
        if rev is not None:
            text += f", bringing in ${rev:,.2f} in revenue"
        return text + ". Ask about units sold, revenue, the sales trend, whether sales changed, or why."

    def _write_methodology(self, evidence_package: dict[str, Any], question: str = "") -> str:
        """
        Answers "how is X calculated?" / "what's the formula for X?"
        directly from the retrieved business-rule / data-dictionary
        evidence (evidence_package["business_rules"]) -- never from
        `facts`, since a methodology question has no store/SKU-scoped
        value to report. This is also what runs when Groq is not
        configured or fails, so the explanation stays evidence-grounded
        even without an LLM in the loop.

        Re-ranks the retrieved candidates by title-keyword overlap with
        the question before falling back to raw cosine similarity. The
        corpus is small, so a short document that happens to share a lot
        of words with the query (e.g. Expected Sales' one-line
        "= Baseline x Trend" rule, when the question is actually about
        Baseline itself) can outrank the document that's actually the
        best answer on similarity alone. Preferring a document whose own
        title names the exact metric the question named fixes that.
        """
        docs = [
            d for d in (evidence_package.get("business_rules") or [])
            if isinstance(d, dict) and (d.get("content") or "").strip()
        ]
        if not docs:
            return (
                "I don't have an approved definition or calculation method on file "
                "matching that. I can explain how these are calculated: baseline "
                "rate of sale, trending index, expected sales, out-of-stock "
                "detection, on-shelf availability (OSA), lost sales volume, and "
                "lost sales value -- try naming one of those directly."
            )

        q_words = set(w for w in re.findall(r"[a-z]+", (question or "").lower()) if len(w) > 3)

        def _title_overlap(d: dict[str, Any]) -> int:
            title_words = set(
                w for w in re.findall(r"[a-z]+", (d.get("title") or "").lower()) if len(w) > 3
            )
            return len(title_words & q_words)

        ranked = sorted(
            docs, key=lambda d: (_title_overlap(d), d.get("similarity") or 0.0), reverse=True
        )

        # Take up to two candidates, skipping near-duplicate content (the
        # business-rule text and the data-dictionary term for the same
        # metric sometimes overlap heavily) so the two shown pieces add
        # distinct information rather than repeating each other.
        pieces = []
        seen_content: list[str] = []
        for d in ranked:
            content = d["content"].strip()
            if any(content[:60] == s[:60] for s in seen_content):
                continue
            title = (d.get("title") or "this metric").replace("_", " ").strip()
            pieces.append(f"**{title.title()}** — {content}")
            seen_content.append(content)
            if len(pieces) == 2:
                break

        text = "\n\n".join(pieces)
        low_confidence = all((d.get("similarity") or 0) < 0.2 for d in docs)
        if low_confidence:
            text += (
                "\n\nThis is the closest approved definition I have on file for "
                "that question -- if it doesn't match what you meant, try naming "
                "the metric more specifically."
            )
        return text

    def _fallback_explanation(self, evidence_package: dict[str, Any], question: str = "") -> str:
        intent = self._detect_intent(evidence_package)
        if intent == "methodology":
            return self._write_methodology(evidence_package, question)
        f = self._facts_dict(evidence_package)
        if f.get("no_data"):
            return self._write_no_data(f)
        writers = {
            "quantity": lambda: self._write_quantity(f),
            "revenue": lambda: self._write_revenue(f),
            "sales_change": lambda: self._write_sales_change(f, question),
            "trend": lambda: self._write_trend(f, question),
            "osa": lambda: self._write_osa(f),
            "diagnostic": lambda: self._write_diagnostic(f, question),
            "product_list": lambda: self._write_product_list(f),
            "lost_sales": lambda: self._write_lost_sales(f),
            "comparison": lambda: self._write_comparison(f),
            "ranking": lambda: (self._write_osa(f) if f.get("osa_status") == "unavailable" else self._write_ranking(f)),
        }
        return writers.get(intent, lambda: self._write_summary(f))()

    def explain(
        self,
        question: str,
        evidence_package: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Generate explanation using Groq.

        If Groq is unavailable, quota is exceeded,
        or another API error occurs, deterministic
        fallback explanation is returned.
        """

        prompt = self.build_prompt(
            question=question,
            evidence_package=evidence_package,
        )

        # -----------------------------------------------------
        # "Cannot be determined" answers are written
        # deterministically, never by the LLM: when OSA has no
        # inventory data behind it, the wording must be guaranteed
        # to contain no invented figure.
        # -----------------------------------------------------

        facts = self._facts_dict(evidence_package)
        if facts.get("osa_status") == "unavailable" and self._detect_intent(evidence_package) in ("osa", "ranking"):
            return {
                "status": "generated",
                "mode": "deterministic",
                "model": None,
                "explanation": self._fallback_explanation(evidence_package, question),
                "prompt": prompt,
            }

        # Same guarantee for a methodology question with NO matching
        # business rule: rather than let an LLM guess at a plausible-
        # sounding formula for a term it doesn't have grounded evidence
        # for, this is always the deterministic "no definition on file"
        # response.
        if (
            self._detect_intent(evidence_package) == "methodology"
            and not (evidence_package.get("business_rules") or [])
        ):
            return {
                "status": "generated",
                "mode": "deterministic",
                "model": None,
                "explanation": self._fallback_explanation(evidence_package, question),
                "prompt": prompt,
            }

        # -----------------------------------------------------
        # Groq LLM
        # -----------------------------------------------------

        if self.client:

            try:

                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": prompt["system_prompt"],
                        },
                        {
                            "role": "user",
                            "content": prompt["user_prompt"],
                        },
                    ],
                    temperature=0.1,
                )

                explanation = response.choices[0].message.content

                return {
                    "status": "generated",
                    "mode": "groq",
                    "model": self.model,
                    "explanation": explanation,
                    "prompt": prompt,
                }

            except Exception as exc:

                print(
                    "\n[LLM] Groq request failed."
                )

                print(
                    "[LLM] Using deterministic fallback."
                )

                print(
                    "[LLM] Error:",
                    str(exc),
                )

                fallback = self._fallback_explanation(
                    evidence_package, question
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
            "\n[LLM] GROQ_API_KEY not configured."
        )

        print(
            "[LLM] Using deterministic fallback."
        )

        fallback = self._fallback_explanation(
            evidence_package, question
        )

        return {
            "status": "generated",
            "mode": "deterministic_fallback",
            "model": self.model,
            "explanation": fallback,
            "prompt": prompt,
        }
        