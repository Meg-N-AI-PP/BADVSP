from __future__ import annotations

from dataclasses import dataclass

from app.models import Proposal


@dataclass
class ValidationResult:
    proposal: Proposal


def _normalize_logical_name(name: str) -> str:
    return (name or "").strip().lower().replace(" ", "_").replace("-", "_")


def _schema_name(logical_name: str) -> str:
    parts = [p for p in _normalize_logical_name(logical_name).split("_") if p]
    return "".join(p[:1].upper() + p[1:] for p in parts)


def validate_and_enrich_relationships(
    proposal: Proposal
) -> ValidationResult:
    """Ensure lookup fields have targets and stable relationship schema names.

    Behavior:
    - If a lookup field has no target table, add a question to the proposal.
    - If a target table is given but not part of the proposal, add a question asking if it exists.
    - If relationship_schema_name is missing, generate a deterministic one.

    Note: This does not guarantee Dataverse creation support; it only validates/enriches the proposal.
    """

    data = proposal.model_dump()
    questions: list[str] = list(data.get("questions", []) or [])

    # Map of proposed tables for quick checks
    proposed_tables: set[str] = set()
    for t in data.get("tables", []) or []:
        proposed_tables.add(_normalize_logical_name(t.get("logical_name") or ""))

    for t in data.get("tables", []) or []:
        table_logical = _normalize_logical_name(t.get("logical_name") or "")
        for f in t.get("fields", []) or []:
            dt = (f.get("data_type") or "").strip().lower()
            if dt != "lookup":
                continue

            target = _normalize_logical_name(f.get("lookup_target_table") or "")
            if not target:
                questions.append(
                    f"Lookup field '{f.get('display_name')}' on table '{t.get('display_name')}' needs a target table logical name. What table should it reference?"
                )
                continue

            if target not in proposed_tables:
                questions.append(
                    f"Lookup field '{f.get('display_name')}' targets table '{target}'. Does this table already exist in Dataverse, or should it be created in this proposal?"
                )

            rel_schema = (f.get("relationship_schema_name") or "").strip()
            if not rel_schema:
                # Deterministic schema name derived from table + field.
                rel_schema = _schema_name(f"{table_logical}_{_normalize_logical_name(f.get('logical_name') or '')}")
                f["relationship_schema_name"] = rel_schema

    data["questions"] = list(dict.fromkeys(questions))
    enriched = Proposal.model_validate(data)
    return ValidationResult(proposal=enriched)
