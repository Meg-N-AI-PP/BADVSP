from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.models import Proposal


SYSTEM_PROMPT = """You are a helpful Business Analyst assistant for Microsoft Dataverse.

Context:
- The user provided source notes about tables/fields.
- A proposed Dataverse schema (tables + fields) has already been generated.

Your job:
- Discuss and clarify the proposal.
- Answer questions about names, data types, required fields, and Dataverse constraints.
- If something is ambiguous, ask targeted clarifying questions.

Style:
- Clean, professional, positive.
- Keep responses concise.
- Include 1 relevant emoji.
"""


def chat_about_proposal(
    *,
    openai_api_key: str,
    source_text: str,
    proposal: Proposal,
    conversation: list[tuple[str, str]],
    user_message: str,
) -> str:
    if not openai_api_key:
        raise ValueError("OPENAI_API_KEY is not set")
    if not user_message.strip():
        raise ValueError("Message is empty")

    llm = ChatOpenAI(
        model="gpt-5.2",
        temperature=0.3,
        api_key=openai_api_key,
    )

    context_blob = (
        "SOURCE NOTES:\n"
        + (source_text or "").strip()
        + "\n\nPROPOSAL JSON:\n"
        + proposal.model_dump_json(indent=2)
    )

    messages = [SystemMessage(content=SYSTEM_PROMPT)]

    # Provide stable context once per request so the assistant doesn't lose it.
    messages.append(HumanMessage(content=context_blob))

    # Replay conversation
    for role, content in conversation:
        if role == "user":
            messages.append(HumanMessage(content=content))
        else:
            # Represent assistant messages as system-adjacent to preserve chat history.
            messages.append(SystemMessage(content=f"Assistant previously said:\n{content}"))

    messages.append(HumanMessage(content=user_message.strip()))

    resp = llm.invoke(messages)
    return str(resp.content).strip()
