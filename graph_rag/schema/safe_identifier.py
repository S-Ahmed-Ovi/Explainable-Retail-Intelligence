"""
graph_rag/schema/safe_identifier.py

Table/column names used to build the dynamic SELECT statements in
graph_rag/schema/discovery.py and graph_rag/ingestion/pipeline.py come from
introspecting the customer's *own* database (SHOW TABLES / information_schema
via db_project), never from question text or other external user input --
so this is not an externally-reachable SQL-injection surface in the usual
sense. It is still cheap and worthwhile to validate every identifier before
it is ever f-string-interpolated into a query: a malformed or unexpected
name (a customer's own schema with a column literally containing a quote or
semicolon, a bug elsewhere producing a stray value, etc.) should fail loudly
here with a clear error, not silently be joined onto a SQL string and either
break in a confusing way or -- if it were ever fed by user-supplied data in
the future -- become an injection point.
"""
from __future__ import annotations

import re

_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def assert_safe_identifier(name: str, kind: str = "identifier") -> str:
    """Returns `name` unchanged if it is a safe bare SQL identifier
    (letters/digits/underscore, not starting with a digit); raises
    ValueError otherwise. Always call this on any table/column name
    immediately before it is interpolated into a SQL string."""
    if not isinstance(name, str) or not _SAFE_IDENTIFIER.match(name):
        raise ValueError(
            f"Unsafe or malformed {kind} name {name!r} -- refusing to build a "
            f"SQL query from it. Expected letters, digits, and underscores only."
        )
    return name
