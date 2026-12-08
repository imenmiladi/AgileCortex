from pprint import pformat
from uuid import uuid4

from fastapi import APIRouter
from langchain_core.messages import HumanMessage
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.graph.builder import graph

router = APIRouter()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    thread_id: str | None = None


class ApprovalRequest(BaseModel):
    thread_id: str = Field(min_length=1)
    approved: bool


def _thread_config(thread_id: str) -> dict:
    return {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 12,
    }


def _stream_graph(graph_input, config) -> str | None:
    pending_approval = None
    for namespace, update in graph.stream(
        graph_input,
        config=config,
        stream_mode="updates",
        subgraphs=True,
    ):
        location = " > ".join(namespace) if namespace else "graphe"
        print(
            f"\n[LangGraph] {location}\n{pformat(update, sort_dicts=False)}",
            flush=True,
        )
        for interruption in update.get("__interrupt__", ()):
            value = getattr(interruption, "value", None)
            if isinstance(value, dict):
                pending_approval = value.get("question") or str(value)
            elif value is not None:
                pending_approval = str(value)

    return pending_approval


def _chat_response(thread_id: str, config, pending_approval: str | None) -> dict:
    state = graph.get_state(config).values
    return {
        "answer": "" if pending_approval else state.get("final_answer", ""),
        "thread_id": thread_id,
        "pending_approval": pending_approval,
    }


@router.post("/chat")
def chat(request: ChatRequest) -> dict:
    thread_id = request.thread_id or str(uuid4())
    config = _thread_config(thread_id)
    graph_input = {
        "messages": [HumanMessage(content=request.message)],
        "thread_id": thread_id,
    }
    pending_approval = _stream_graph(graph_input, config)
    return _chat_response(thread_id, config, pending_approval)


@router.post("/chat/approval")
def respond_to_approval(request: ApprovalRequest) -> dict:
    config = _thread_config(request.thread_id)
    resume_value = "oui" if request.approved else "non"
    pending_approval = _stream_graph(Command(resume=resume_value), config)
    return _chat_response(request.thread_id, config, pending_approval)
