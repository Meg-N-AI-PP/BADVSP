from __future__ import annotations

import json
from typing import Any, Callable

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI

from app.models import Proposal
from app.services.dataverse_client import DataverseClient


SYSTEM_PROMPT = """You are a Dataverse deployment agent.

You MUST use the provided tool to create the Dataverse tables/columns.

Rules:
- Call the tool exactly once.
- After the tool returns, respond with a concise, professional status summary and 1 emoji.
- Do not ask for secrets; they are handled by the application.
"""


def _tool_calling_loop(
    llm: ChatOpenAI,
    *,
    messages: list[Any],
    tools: list[StructuredTool],
) -> tuple[str, list[str]]:
    """Runs a minimal tool-calling loop.

    Returns:
      (final_text, tool_outputs)
    """

    tool_map: dict[str, Callable[..., str]] = {t.name: t.func for t in tools}
    tool_outputs: list[str] = []

    bound = llm.bind_tools(tools)

    for _ in range(5):
        msg = bound.invoke(messages)
        messages.append(msg)

        tool_calls = getattr(msg, "tool_calls", None) or []
        if not tool_calls:
            # No tool call -> treat current as final.
            return str(getattr(msg, "content", "")).strip(), tool_outputs

        for call in tool_calls:
            name = call.get("name")
            args = call.get("args") or {}
            if name not in tool_map:
                raise RuntimeError(f"Unknown tool requested: {name}")

            try:
                result = tool_map[name](**args)
            except TypeError as e:
                raise RuntimeError(f"Tool args mismatch for {name}: {e}")

            tool_outputs.append(result)
            # Feed tool result back to the model
            messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": result})

    raise RuntimeError("Tool-calling loop exceeded max steps")


def create_in_dataverse_via_agent(
    *,
    openai_api_key: str,
    dataverse_client: DataverseClient,
    proposal: Proposal,
) -> tuple[str, list[str]]:
    """Uses an LLM tool-calling agent to trigger Dataverse creation.

    Important: the LLM never receives Dataverse secrets; the tool closure holds the client.

    Returns:
      (assistant_summary, creation_logs)
    """

    if not openai_api_key:
        raise ValueError("OpenAI API key is required")

    creation_logs: list[str] = []

    def _create_dataverse(proposal_json: str) -> str:
        parsed = json.loads(proposal_json)
        p = Proposal.model_validate(parsed)
        logs = dataverse_client.create_from_proposal(p)
        creation_logs.extend(logs)
        return "\n".join(logs) if logs else "No changes."

    tool = StructuredTool.from_function(
        name="create_dataverse",
        description="Create Dataverse tables and columns from a Proposal JSON. Use this to perform the actual creation.",
        func=_create_dataverse,
    )

    llm = ChatOpenAI(
        model="gpt-5.2",
        temperature=0.1,
        api_key=openai_api_key,
    )

    messages: list[Any] = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(
            content=(
                "Create the Dataverse objects for this proposal now.\n"
                "Call create_dataverse with the proposal JSON.\n\n"
                + proposal.model_dump_json()
            )
        ),
    ]

    final_text, _tool_outputs = _tool_calling_loop(llm, messages=messages, tools=[tool])

    # Enforce that the tool was actually used
    if not creation_logs:
        raise RuntimeError("Agent did not execute Dataverse creation tool")

    return final_text, creation_logs
