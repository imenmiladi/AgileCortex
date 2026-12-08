import os
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.messages import BaseMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from pathlib import Path
import sys
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
from app.tools.jira_metrics_tools import calculate_sprint_velocity_tool,get_cycle_time_metrics,check_unassigned_blockers,compute_delay_risk_score

load_dotenv()

JIRA_METRICS_TOOLS = [
    calculate_sprint_velocity_tool,
    get_cycle_time_metrics,
    check_unassigned_blockers,
    compute_delay_risk_score
]

JIRA_METRICS_SYSTEM_PROMPT = """Tu es l'agent Jira Metrics d'AgileCortex.
Réponds toujours en français de manière claire, structurée et concise.
Utilise l'outil `calculate_sprint_velocity` pour calculer la vélocité des sprints, les points engagés et les points complétés.
- Par défaut, analyse les sprints clôturés (`include_active=False`), sauf si l'utilisateur demande explicitement d'inclure le sprint actif (`include_active=True`).
- N'invente jamais de chiffres : base-toi uniquement sur le résultat retourné par l'outil.
- Si l'outil retourne une erreur ou aucun sprint, explique-le clairement."""


class JiraMetricsState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

def _get_llm():
    model_name = os.getenv("CHAT_MODEL")
    model_provider = os.getenv("CHAT_PROVIDER")
    llm = init_chat_model(model_name, model_provider=model_provider, temperature=0)
    return llm.bind_tools(JIRA_METRICS_TOOLS)

def agent_node(state: JiraMetricsState) -> dict[str, list[BaseMessage]]:
    llm_with_tools = _get_llm()
    messages = state["messages"]
    if not messages or not isinstance(messages[0], SystemMessage):
        messages = [SystemMessage(content=JIRA_METRICS_SYSTEM_PROMPT), *messages]
    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}

def build_jira_metrics_agent_graph():
    graphe = StateGraph(JiraMetricsState)
    graphe.add_node("agent",agent_node)
    graphe.add_node("tools",ToolNode(JIRA_METRICS_TOOLS))

    graphe.add_edge(START,"agent")
    graphe.add_conditional_edges(
        "agent",
        tools_condition,
        {
            "tools": "tools",
            "__end__": END,
        },
    )
    graphe.add_edge("tools","agent")
    return graphe.compile()

jira_metrics_agent = build_jira_metrics_agent_graph()