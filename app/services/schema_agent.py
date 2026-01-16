from __future__ import annotations

import json
from typing import Any

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from app.models import Proposal


SYSTEM_PROMPT = """You are a Dataverse solution assistant.

Goal:
- Convert BA-provided text into a proposal of Dataverse tables and fields.

Output rules:
- Output ONLY valid JSON matching this schema:
  {"tables": [...], "assumptions": [...], "questions": [...]}
- Tables:
  - logical_name: lowercase, underscore, starts with a letter
  - display_name: Title Case
  - fields: list of fields (exclude primary key; Dataverse will manage it)
- Fields:
  - data_type must be one of: string, integer, decimal, boolean, datetime, choice, lookup
  - max_length only when data_type is string
  - If data_type is lookup, include:
      - lookup_target_table: target table logical name (e.g. account, contact, new_customer)
      - relationship_schema_name: optional (can be null)

If a lookup is mentioned but the target table is unclear, set lookup_target_table to null and add a question.

Be conservative: if unclear, add an assumption or a question.
"""


def _safe_json_loads(text: str) -> Any:
    # Try strict first; if the model wraps in code fences, strip them.
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        raw = raw.replace("json\n", "", 1).strip()
    return json.loads(raw)


def generate_proposal(*, openai_api_key: str, input_text: str) -> Proposal:
    if not openai_api_key:
        raise ValueError("OPENAI_API_KEY is not set")
    if not input_text.strip():
        raise ValueError("No input provided")

    llm = ChatOpenAI(
        model="gpt-5.2",
        temperature=0.2,
        api_key=openai_api_key,
    )

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=input_text),
    ]

    resp = llm.invoke(messages)
    data = _safe_json_loads(resp.content)
    return Proposal.model_validate(data)
