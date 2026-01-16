from __future__ import annotations

from app.models import Proposal


def normalize_publisher_prefix(prefix: str) -> str:
    p = (prefix or "").strip().lower()
    if not p:
        return ""
    if not p.endswith("_"):
        p += "_"
    return p


def apply_publisher_prefix(proposal: Proposal, prefix: str) -> Proposal:
    p = normalize_publisher_prefix(prefix)
    if not p:
        return proposal

    data = proposal.model_dump()
    for table in data.get("tables", []):
        table_logical = (table.get("logical_name") or "").strip().lower()
        if table_logical and not table_logical.startswith(p):
            table["logical_name"] = p + table_logical

        for field in table.get("fields", []) or []:
            field_logical = (field.get("logical_name") or "").strip().lower()
            if field_logical and not field_logical.startswith(p):
                field["logical_name"] = p + field_logical

    return Proposal.model_validate(data)
