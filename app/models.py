from __future__ import annotations

from pydantic import BaseModel, Field


class FieldSpec(BaseModel):
    logical_name: str = Field(..., description="Dataverse logical name (lowercase, no spaces)")
    display_name: str
    data_type: str = Field(
        ...,
        description="Dataverse type: string, integer, decimal, boolean, datetime, choice, lookup",
    )
    required: bool = False
    max_length: int | None = None

    # For lookup/relationship fields
    lookup_target_table: str | None = Field(
        default=None,
        description="Target table logical name for lookup fields (e.g. account, new_customer)",
    )
    relationship_schema_name: str | None = Field(
        default=None,
        description="Schema name for the relationship (if known); can be generated.",
    )


class TableSpec(BaseModel):
    logical_name: str
    display_name: str
    plural_display_name: str | None = None
    description: str | None = None
    fields: list[FieldSpec] = Field(default_factory=list)


class Proposal(BaseModel):
    tables: list[TableSpec] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
