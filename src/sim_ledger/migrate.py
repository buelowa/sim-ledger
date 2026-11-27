"""Schema migrations. v1 is the first published version, so nothing to do yet."""

from __future__ import annotations

from .ledger import SCHEMA_VERSION, SchemaError


def migrate(data: dict, target: int = SCHEMA_VERSION) -> dict:
    current = data.get("schema_version")
    if current == target:
        return data
    raise SchemaError(
        f"no migration path from schema_version {current!r} to {target}; "
        "write one here before bumping SCHEMA_VERSION"
    )
