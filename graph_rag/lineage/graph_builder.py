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
        self._edge_keys: set[tuple[str, str, str]] = set()
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text())
                self.nodes = data.get("nodes", {})
                self.edges = data.get("edges", [])
                self._edge_keys = {(e["type"], e["from"], e["to"]) for e in self.edges}
            except Exception:
                pass

    def _key(self, label: str, node_id: str) -> str:
        return f"{label}:{node_id}"

    def upsert_node(self, label: str, node_id: str, properties: dict[str, Any]) -> None:
        self.nodes[self._key(label, node_id)] = {"label": label, "id": node_id, **properties}

    def upsert_edge(self, rel_type: str, from_label: str, from_id: str,
                     to_label: str, to_id: str, properties: Optional[dict] = None) -> None:
        from_key = self._key(from_label, from_id)
        to_key = self._key(to_label, to_id)
        edge_key = (rel_type, from_key, to_key)
        # O(1) dedup via a key set -- an "edge not in self.edges" list scan
        # is O(n) per call and made ingestion of any real-sized dataset
        # (thousands of Calculation records, each with several edges)
        # effectively O(n^2).
        if edge_key in self._edge_keys:
            return
        self._edge_keys.add(edge_key)
        self.edges.append({
            "type": rel_type,
            "from": from_key,
            "to": to_key,
            "properties": properties or {},
        })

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
            self._ensure_schema()
        except Exception:
            # No live Neo4j available -- fall back transparently.
            self._driver = None
            self._fallback = _FallbackGraphStore(config.NEO4J_FALLBACK_PATH)

    # ── schema (constraints + indexes) — §10 ────────────────────────────

    _SCHEMA_LABELS = [
        "Store", "SKU", "Product", "Category", "Region", "Tier",
        "Ranging", "Promotion", "Calculation", "Metric", "BusinessRule",
        "InputData",
    ]

    def _ensure_schema(self) -> None:
        """Creates a uniqueness constraint (which also creates a backing
        index) on (label, id, project_id) for every node label the graph
        model uses (§14), so multi-project isolation is enforced by the
        database itself, not just by application code always remembering
        to filter on project_id. Idempotent: `IF NOT EXISTS` means running
        this on every startup (including against an already-initialized
        database) is always safe."""
        if not self._driver:
            return
        with self._driver.session() as session:
            for label in self._SCHEMA_LABELS:
                session.run(
                    f"CREATE CONSTRAINT {label.lower()}_id_project_unique IF NOT EXISTS "
                    f"FOR (n:{label}) REQUIRE (n.id, n.project_id) IS UNIQUE"
                )

    def schema_report(self) -> dict[str, Any]:
        """Reports what's actually in the database right now (§10): used
        by /api health/diagnostics endpoints so "Neo4j: CONNECTED" claims
        are backed by an actual query, not just a successful driver
        instantiation."""
        if not self._driver:
            return {"mode": "fallback_json", "constraints": [], "indexes": [],
                     "node_count": len(self._fallback.nodes) if self._fallback else 0,
                     "relationship_count": len(self._fallback.edges) if self._fallback else 0}
        with self._driver.session() as session:
            constraints = [dict(r) for r in session.run("SHOW CONSTRAINTS")]
            indexes = [dict(r) for r in session.run("SHOW INDEXES")]
            node_count = session.run("MATCH (n) WHERE n.project_id = $pid RETURN count(n) AS c",
                                      pid=self.project_id).single()["c"]
            rel_count = session.run(
                "MATCH (a)-[r]->(b) WHERE a.project_id = $pid RETURN count(r) AS c",
                pid=self.project_id).single()["c"]
        return {
            "mode": "neo4j", "constraints": len(constraints), "indexes": len(indexes),
            "node_count": node_count, "relationship_count": rel_count,
        }

    @property
    def using_fallback(self) -> bool:
        return self._driver is None

    @property
    def source_label(self) -> str:
        """Honest source tag for evidence bundles (audit finding: retrieval
        used to report "source": "graph"/"live" identically whether the
        result came from a real Neo4j query or the local JSON fallback
        store, so the LLM had no way to know whether "Neo4j evidence"
        claims were true). Everything downstream that surfaces graph
        evidence to the LLM/user must use this instead of a hardcoded
        string."""
        return "graph_fallback_json" if self.using_fallback else "neo4j"

    def health_check(self) -> dict[str, Any]:
        """Real Neo4j health check (audit finding #9): actually executes a
        query and confirms it works, rather than just confirming the
        driver object was instantiated. Also reports the fallback path
        honestly if no live database is reachable."""
        if not self._driver:
            return {
                "connected": False,
                "database": None,
                "mode": "fallback_json",
                "fallback_path": str(self._fallback.path) if self._fallback else None,
                "reachable": False,
            }
        try:
            with self._driver.session() as session:
                record = session.run("RETURN 1 AS health").single()
                ok = bool(record and record["health"] == 1)
            return {
                "connected": ok,
                "database": config.NEO4J_URI,
                "mode": "neo4j",
                "reachable": ok,
            }
        except Exception as exc:
            return {
                "connected": False,
                "database": config.NEO4J_URI,
                "mode": "neo4j",
                "reachable": False,
                "error": str(exc),
            }

    def close(self) -> None:
        if self._driver:
            self._driver.close()
        if self._fallback:
            self._fallback.save()

    # ── Neo4j property coercion ──────────────────────────────────────────

    @staticmethod
    def _to_neo4j_properties(properties: dict[str, Any]) -> dict[str, Any]:
        """Neo4j node/relationship properties may only be primitive types
        (str, int, float, bool) or arrays of a single primitive type --
        NEVER a nested map. `Calculation.to_dict()` (records.py) includes
        `parameters`, a plain dict (e.g. {"window_periods": 70, ...}), and
        upsert_entity()/upsert_calculation() used to hand that dict straight
        to `SET n += $props`. Against a real Neo4j instance that raises
        `Neo.ClientError.Statement.TypeError: Property values can only be
        of primitive types or arrays thereof` -- every single Calculation
        upsert would fail in production, even though every test here
        passes, because the local JSON fallback store (which every test
        and demo run actually exercises) happily stores native Python
        dicts and never hit this. This coercion (JSON-encoding anything
        that isn't already a valid Neo4j property type) is applied only on
        the live-driver write path; the fallback store is left untouched.
        """
        safe: dict[str, Any] = {}
        for key, value in properties.items():
            if isinstance(value, dict):
                safe[key] = json.dumps(value, default=str)
            elif isinstance(value, list):
                if all(v is None or isinstance(v, (str, int, float, bool)) for v in value):
                    safe[key] = value
                else:
                    safe[key] = json.dumps(value, default=str)
            elif value is None or isinstance(value, (str, int, float, bool)):
                safe[key] = value
            else:
                safe[key] = json.dumps(value, default=str)
        return safe

    # ── entity upserts (Store, SKU, Product) ───────────────────────────

    def upsert_entity(self, label: str, entity_id: str, properties: dict[str, Any]) -> None:
        properties = {**properties, "project_id": self.project_id}
        if self._driver:
            safe_props = self._to_neo4j_properties(properties)
            with self._driver.session() as session:
                session.run(
                    f"MERGE (n:{label} {{id: $id, project_id: $project_id}}) SET n += $props",
                    id=entity_id, project_id=self.project_id, props=safe_props,
                )
        else:
            self._fallback.upsert_node(label, entity_id, properties)

    def upsert_entities_batch(self, label: str, entities: list[tuple[str, dict[str, Any]]]) -> None:
        """Same effect as calling upsert_entity() once per (entity_id,
        properties) pair, but as ONE network round-trip against a live
        Neo4j driver (via UNWIND) instead of one per entity. This matters:
        a real customer dataset can produce thousands of Calculation/Metric/
        BusinessRule/InputData nodes per ingestion run, and one Bolt session
        + query per node (the naive per-record loop this replaces) turns
        into thousands of blocking round-trips -- fine against the in-memory
        JSON fallback store, but the difference between a live Neo4j
        ingestion finishing in ~1 second vs. minutes-to-timing-out on
        anything beyond a toy dataset.
        """
        if not entities:
            return
        if self._driver:
            rows = [
                {"id": eid, "props": self._to_neo4j_properties({**props, "project_id": self.project_id})}
                for eid, props in entities
            ]
            with self._driver.session() as session:
                session.run(
                    f"UNWIND $rows AS row "
                    f"MERGE (n:{label} {{id: row.id, project_id: $project_id}}) "
                    f"SET n += row.props",
                    rows=rows, project_id=self.project_id,
                )
        else:
            for eid, props in entities:
                self._fallback.upsert_node(label, eid, {**props, "project_id": self.project_id})

    def upsert_relationship(self, rel_type: str, from_label: str, from_id: str,
                             to_label: str, to_id: str, properties: Optional[dict] = None) -> None:
        properties = properties or {}
        if self._driver:
            safe_props = self._to_neo4j_properties(properties)
            with self._driver.session() as session:
                session.run(
                    f"MATCH (a:{from_label} {{id: $from_id, project_id: $pid}}), "
                    f"(b:{to_label} {{id: $to_id, project_id: $pid}}) "
                    f"MERGE (a)-[r:{rel_type}]->(b) SET r += $props",
                    from_id=from_id, to_id=to_id, pid=self.project_id, props=safe_props,
                )
        else:
            self._fallback.upsert_edge(rel_type, from_label, from_id, to_label, to_id, properties)

    def upsert_relationships_batch(self, rel_type: str, from_label: str, to_label: str,
                                    rels: list[tuple[str, str, Optional[dict]]]) -> None:
        """Batched form of upsert_relationship() -- see upsert_entities_batch()
        for why this matters. `rels` is a list of (from_id, to_id, properties)
        for edges that all share the same (rel_type, from_label, to_label),
        written as one UNWIND query instead of one MATCH+MERGE per edge."""
        if not rels:
            return
        if self._driver:
            rows = [
                {"from_id": fid, "to_id": tid, "props": self._to_neo4j_properties(props or {})}
                for fid, tid, props in rels
            ]
            with self._driver.session() as session:
                session.run(
                    f"UNWIND $rows AS row "
                    f"MATCH (a:{from_label} {{id: row.from_id, project_id: $pid}}), "
                    f"(b:{to_label} {{id: row.to_id, project_id: $pid}}) "
                    f"MERGE (a)-[r:{rel_type}]->(b) SET r += row.props",
                    rows=rows, pid=self.project_id,
                )
        else:
            for fid, tid, props in rels:
                self._fallback.upsert_edge(rel_type, from_label, fid, to_label, tid, props)

    # ── generic relationship read (used by retrieval/graph.py,
    #    Task Distribution Sec. 3: retrieval "calls" this graph builder to
    #    fetch evidence, never writes to it) ─────────────────────────────

    def get_relationships(self, label: str, node_id: str,
                           rel_type: Optional[str] = None) -> list[dict[str, Any]]:
        """Returns relationships touching one entity node (both directions --
        e.g. a Store is the *target* of Calculation-[:SCOPED_TO]->Store
        edges, Section 12, as well as the source of Store-[:SELLS]->SKU
        edges, Section 6). Works identically whether backed by live Neo4j
        or the local JSON fallback store."""
        if self._driver:
            cypher = (
                f"MATCH (a:{label} {{id: $id, project_id: $pid}})-[r{':' + rel_type if rel_type else ''}]-(b) "
                "RETURN type(r) AS rel_type, startNode(r) = a AS outgoing, "
                "labels(b) AS to_labels, b.id AS to_id"
            )
            with self._driver.session() as session:
                result = session.run(cypher, id=node_id, pid=self.project_id)
                relationships = []
                for row in result:
                    other = row["to_id"] or (row["to_labels"][0] if row["to_labels"] else None)
                    if row["outgoing"]:
                        relationships.append({
                            "from": f"{label} {node_id}", "relationship": row["rel_type"], "to": other,
                        })
                    else:
                        relationships.append({
                            "from": other, "relationship": row["rel_type"], "to": f"{label} {node_id}",
                        })
                return relationships

        # Fallback JSON graph store
        key = self._fallback._key(label, node_id)
        out = []
        for e in self._fallback.edges:
            if rel_type and e["type"] != rel_type:
                continue
            if e["from"] == key:
                to_node = self._fallback.nodes.get(e["to"], {})
                out.append({
                    "from": f"{label} {node_id}",
                    "relationship": e["type"],
                    "to": to_node.get("id", e["to"]),
                })
            elif e["to"] == key:
                from_node = self._fallback.nodes.get(e["from"], {})
                out.append({
                    "from": from_node.get("id", e["from"]),
                    "relationship": e["type"],
                    "to": f"{label} {node_id}",
                })
        return out

    # ── calculation / lineage nodes (Diagram 4, Sec. 12) ────────────────

    def upsert_calculation(self, calc: Calculation) -> None:
        """Writes one Calculation node + its BusinessRule + lineage edges,
        matching Diagram 4 exactly:
            (Metric)-[:CALCULATED_BY]->(Calculation)-[:USES]->(InputData)
            (Calculation)-[:FOLLOWS]->(BusinessRule)
            (Calculation)-[:DERIVED_FROM]->(Calculation)  -- upstream lineage
        Single-record convenience wrapper around upsert_calculations() --
        prefer that for anything writing more than one record (which is
        almost always, in this codebase), since this issues one round-trip
        per node/edge and does not batch.
        """
        self.upsert_calculations([calc])

    def upsert_calculations(self, calcs: list[Calculation]) -> None:
        """Batched version of calling upsert_calculation() once per record.
        Against a live Neo4j driver this is a small constant number of
        UNWIND queries (one per node label, one per relationship group)
        regardless of how many Calculation records there are, instead of
        ~8-12 individual network round-trips *per record* -- the previous
        implementation (a plain `for c in calcs: upsert_calculation(c)`
        loop) turned a dataset with a few thousand calculations into tens
        of thousands of blocking Bolt round-trips, which is fine against
        the in-memory JSON fallback store but made ingestion against a
        real live Neo4j instance take minutes instead of seconds -- the
        difference only shows up once Neo4j is actually connected, which
        is exactly why this was invisible during fallback-only testing.
        """
        if not calcs:
            return

        calculation_nodes: list[tuple[str, dict]] = []
        metric_nodes: dict[str, tuple[str, dict]] = {}
        rule_nodes: dict[str, tuple[str, dict]] = {}
        input_nodes: dict[str, tuple[str, dict]] = {}

        calculated_by_rels: list[tuple[str, str, dict]] = []   # Metric -> Calculation
        follows_rels: list[tuple[str, str, dict]] = []          # Calculation -> BusinessRule
        uses_rels: list[tuple[str, str, dict]] = []              # Calculation -> InputData
        scoped_to_store_rels: list[tuple[str, str, dict]] = []   # Calculation -> Store
        scoped_to_sku_rels: list[tuple[str, str, dict]] = []     # Calculation -> SKU
        derived_from_rels: list[tuple[str, str, dict]] = []      # Calculation -> Calculation

        for calc in calcs:
            calculation_nodes.append((calc.calculation_id, calc.to_dict()))
            metric_nodes[calc.metric_name] = (calc.metric_name, {"name": calc.metric_name})

            rule_node_id = f"{calc.business_rule}.{calc.business_rule_version}"
            rule_nodes[rule_node_id] = (rule_node_id, {
                "rule_id": calc.business_rule, "version": calc.business_rule_version,
            })

            calculated_by_rels.append((calc.metric_name, calc.calculation_id, {}))
            follows_rels.append((calc.calculation_id, rule_node_id, {}))

            for ref in calc.input_refs:
                input_nodes[ref] = (ref, {"ref": ref})
                uses_rels.append((calc.calculation_id, ref, {}))

            scoped_to_store_rels.append((calc.calculation_id, calc.store_id, {}))
            scoped_to_sku_rels.append((calc.calculation_id, calc.sku, {}))

            for upstream_id in calc.lineage:
                derived_from_rels.append((calc.calculation_id, upstream_id, {}))

        # Nodes first (relationships below MATCH on them existing).
        self.upsert_entities_batch("Calculation", calculation_nodes)
        self.upsert_entities_batch("Metric", list(metric_nodes.values()))
        self.upsert_entities_batch("BusinessRule", list(rule_nodes.values()))
        self.upsert_entities_batch("InputData", list(input_nodes.values()))

        # Then relationships, grouped by (rel_type, from_label, to_label)
        # since that's what a single Cypher MATCH pattern can express.
        self.upsert_relationships_batch("CALCULATED_BY", "Metric", "Calculation", calculated_by_rels)
        self.upsert_relationships_batch("FOLLOWS", "Calculation", "BusinessRule", follows_rels)
        self.upsert_relationships_batch("USES", "Calculation", "InputData", uses_rels)
        self.upsert_relationships_batch("SCOPED_TO", "Calculation", "Store", scoped_to_store_rels)
        self.upsert_relationships_batch("SCOPED_TO", "Calculation", "SKU", scoped_to_sku_rels)
        self.upsert_relationships_batch("DERIVED_FROM", "Calculation", "Calculation", derived_from_rels)

    # ── evidence bundle (Task Distribution Sec. 5's second contract) ────

    def build_evidence_bundle(self, calc: Calculation) -> dict[str, Any]:
        """Assembles calculation + inputs + rule for one Calculation node --
        the Evidence bundle contract the evidence-collection step
        consumes (Architecture Doc Sec. 6: Evidence 'Bundles calculation +
        inputs + rule'). This module only assembles the ingredients that live
        in the graph; the retrieval layer is what actually calls this.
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
