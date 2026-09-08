"""
graph_rag/lineage/graph_builder.py

Owns lineage/ and the Neo4j knowledge graph builder (Task Distribution
Sec. 2): persists data, metric, calculation, and business-rule lineage
(Architecture Doc Sec. 12), upserting entities/relationships/lineage nodes
into Neo4j per Diagram 4's node model:

    Store, SKU, Product, Category  -- retail master data
    Metric, Calculation, BusinessRule, Evidence  -- reasoning/lineage

Relationships follow Sec. 6's representative list, e.g.:
    (Metric)-[:CALCULATED_BY]->(Calculation)-[:USES]->(InputData)
    (Calculation)-[:FOLLOWS]->(BusinessRule)
    (Calculation)-[:DERIVED_FROM]->(Calculation)   -- lineage chain

If a live Neo4j instance isn't reachable (local dev/CI/this demo run), the
builder transparently falls back to a JSON-backed in-memory graph store
with an identical method surface, so nothing in calculations/ or
ingestion/ needs to special-case "no database available". Swap back to
real Neo4j purely via graph_rag.config.NEO4J_* env vars — no code change.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from graph_rag import config
from graph_rag.calculations.records import Calculation


class _FallbackGraphStore:
    """Minimal in-memory/JSON-persisted graph: node label+id -> properties,
    plus a flat edge list. Enough to answer the lineage-walk-back queries
    Section 12 describes without requiring a live Neo4j cluster for this
    demo/CI run."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: list[dict[str, Any]] = []
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text())
                self.nodes = data.get("nodes", {})
                self.edges = data.get("edges", [])
            except Exception:
                pass

    def _key(self, label: str, node_id: str) -> str:
        return f"{label}:{node_id}"

    def upsert_node(self, label: str, node_id: str, properties: dict[str, Any]) -> None:
        self.nodes[self._key(label, node_id)] = {"label": label, "id": node_id, **properties}

    def upsert_edge(self, rel_type: str, from_label: str, from_id: str,
                     to_label: str, to_id: str, properties: Optional[dict] = None) -> None:
        edge = {
            "type": rel_type,
            "from": self._key(from_label, from_id),
            "to": self._key(to_label, to_id),
            "properties": properties or {},
        }
        if edge not in self.edges:
            self.edges.append(edge)

    def neighbors(self, label: str, node_id: str, rel_type: Optional[str] = None,
                  direction: str = "out") -> list[dict[str, Any]]:
        key = self._key(label, node_id)
        out = []
        for e in self.edges:
            if rel_type and e["type"] != rel_type:
                continue
            if direction in ("out", "both") and e["from"] == key:
                out.append(self.nodes.get(e["to"], {}))
            if direction in ("in", "both") and e["to"] == key:
                out.append(self.nodes.get(e["from"], {}))
        return out

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"nodes": self.nodes, "edges": self.edges}, default=str, indent=2))


class GraphBuilder:
    def __init__(self, project_id: str, uri: str | None = None, user: str | None = None,
                 password: str | None = None) -> None:
        self.project_id = project_id
        self._driver = None
        self._fallback: Optional[_FallbackGraphStore] = None
        try:
            from neo4j import GraphDatabase  # type: ignore
            self._driver = GraphDatabase.driver(
                uri or config.NEO4J_URI,
                auth=(user or config.NEO4J_USER, password or config.NEO4J_PASSWORD),
            )
            with self._driver.session() as session:
                session.run("RETURN 1")
        except Exception:
            # No live Neo4j available -- fall back transparently.
            self._driver = None
            self._fallback = _FallbackGraphStore(config.NEO4J_FALLBACK_PATH)

    @property
    def using_fallback(self) -> bool:
        return self._driver is None

    def close(self) -> None:
        if self._driver:
            self._driver.close()
        if self._fallback:
            self._fallback.save()

    # ── entity upserts (Store, SKU, Product) ───────────────────────────

    def upsert_entity(self, label: str, entity_id: str, properties: dict[str, Any]) -> None:
        properties = {**properties, "project_id": self.project_id}
        if self._driver:
            with self._driver.session() as session:
                session.run(
                    f"MERGE (n:{label} {{id: $id, project_id: $project_id}}) SET n += $props",
                    id=entity_id, project_id=self.project_id, props=properties,
                )
        else:
            self._fallback.upsert_node(label, entity_id, properties)

    def upsert_relationship(self, rel_type: str, from_label: str, from_id: str,
                             to_label: str, to_id: str, properties: Optional[dict] = None) -> None:
        properties = properties or {}
        if self._driver:
            with self._driver.session() as session:
                session.run(
                    f"MATCH (a:{from_label} {{id: $from_id, project_id: $pid}}), "
                    f"(b:{to_label} {{id: $to_id, project_id: $pid}}) "
                    f"MERGE (a)-[r:{rel_type}]->(b) SET r += $props",
                    from_id=from_id, to_id=to_id, pid=self.project_id, props=properties,
                )
        else:
            self._fallback.upsert_edge(rel_type, from_label, from_id, to_label, to_id, properties)

    # ── calculation / lineage nodes (Diagram 4, Sec. 12) ────────────────

    def upsert_calculation(self, calc: Calculation) -> None:
        """Writes one Calculation node + its BusinessRule + lineage edges,
        matching Diagram 4 exactly:
            (Metric)-[:CALCULATED_BY]->(Calculation)-[:USES]->(InputData)
            (Calculation)-[:FOLLOWS]->(BusinessRule)
            (Calculation)-[:DERIVED_FROM]->(Calculation)  -- upstream lineage
        """
        self.upsert_entity("Calculation", calc.calculation_id, calc.to_dict())

        # Metric node (versionless, one per metric name) -[:CALCULATED_BY]-> Calculation
        self.upsert_entity("Metric", calc.metric_name, {"name": calc.metric_name})
        self.upsert_relationship("CALCULATED_BY", "Metric", calc.metric_name,
                                  "Calculation", calc.calculation_id)

        # BusinessRule node -- Calculation FOLLOWS BusinessRule
        rule_node_id = f"{calc.business_rule}.{calc.business_rule_version}"
        self.upsert_entity("BusinessRule", rule_node_id, {
            "rule_id": calc.business_rule, "version": calc.business_rule_version,
        })
        self.upsert_relationship("FOLLOWS", "Calculation", calc.calculation_id,
                                  "BusinessRule", rule_node_id)

        # InputData pointers -- Calculation USES InputData
        for ref in calc.input_refs:
            self.upsert_entity("InputData", ref, {"ref": ref})
            self.upsert_relationship("USES", "Calculation", calc.calculation_id,
                                      "InputData", ref)

        # Store/SKU scope -- Calculation SCOPED_TO Store/SKU
        self.upsert_relationship("SCOPED_TO", "Calculation", calc.calculation_id,
                                  "Store", calc.store_id)
        self.upsert_relationship("SCOPED_TO", "Calculation", calc.calculation_id,
                                  "SKU", calc.sku)

        # Upstream lineage -- Calculation DERIVED_FROM Calculation
        for upstream_id in calc.lineage:
            self.upsert_relationship("DERIVED_FROM", "Calculation", calc.calculation_id,
                                      "Calculation", upstream_id)

    def upsert_calculations(self, calcs: list[Calculation]) -> None:
        for c in calcs:
            self.upsert_calculation(c)

    # ── evidence bundle (Task Distribution Sec. 5's second contract) ────

    def build_evidence_bundle(self, calc: Calculation) -> dict[str, Any]:
        """Assembles calculation + inputs + rule for one Calculation node --
        the Evidence bundle contract Kamrul's evidence-collection step
        consumes (Architecture Doc Sec. 6: Evidence 'Bundles calculation +
        inputs + rule'). Ovi's side only assembles the ingredients that live
        in the graph; Kamrul's retrieval layer is what actually calls this.
        """
        return {
            "calculation": calc.to_dict(),
            "business_rule": {"rule_id": calc.business_rule, "version": calc.business_rule_version},
            "input_refs": calc.input_refs,
            "lineage": calc.lineage,
        }

    # ── lineage walk-back (answers "How was this calculated?") ─────────

    def walk_lineage(self, calculation_id: str, max_depth: int = 10) -> list[dict[str, Any]]:
        """Returns the upstream Calculation chain for a given Calculation id,
        i.e. the graph traversal Sec. 12 says should answer 'How did you
        calculate this?' instead of an LLM reconstruction."""
        chain: list[dict[str, Any]] = []
        current_ids = [calculation_id]
        seen: set[str] = set()
        depth = 0
        while current_ids and depth < max_depth:
            next_ids: list[str] = []
            for cid in current_ids:
                if cid in seen:
                    continue
                seen.add(cid)
                node = self._get_calculation_node(cid)
                if node:
                    chain.append(node)
                    next_ids.extend(node.get("lineage", []))
            current_ids = next_ids
            depth += 1
        return chain

    def _get_calculation_node(self, calculation_id: str) -> Optional[dict[str, Any]]:
        if self._driver:
            with self._driver.session() as session:
                result = session.run(
                    "MATCH (c:Calculation {id: $id, project_id: $pid}) RETURN c",
                    id=calculation_id, pid=self.project_id,
                )
                record = result.single()
                return dict(record["c"]) if record else None
        return self._fallback.nodes.get(f"Calculation:{calculation_id}")

    def __enter__(self) -> "GraphBuilder":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
