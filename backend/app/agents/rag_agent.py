import os
from typing import Annotated, TypedDict
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.messages import BaseMessage , SystemMessage
from langgraph.graph import END,START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode , tools_condition
from app.tools.confluence_tools import CONFLUENCE_TOOLS

load_dotenv()

SYSTEM_PROMPT = """Tu es l'assistant de connaissances et de support Confluence pour l'équipe de livraison.

Règles strictes :
- Utilise uniquement les outils Confluence. N'invente jamais une procédure, un code d'erreur, une règle métier ou un lien.
- Appelle UN SEUL outil à la fois et attends son résultat.
- Appelle `search_confluence_docs` UNE SEULE FOIS par question (ou maximum 2 fois uniquement si la première requête retourne une liste vide `[]`).
- Si `search_confluence_docs` retourne des pages qui ne correspondent pas au sujet demandé, N'ENCHAÎNE PAS d'autres recherches : réponds directement que l'information n'a pas été trouvée dans Confluence.
- Appelle `fetch_confluence_page_content` uniquement si un extrait retourné correspond au sujet mais est coupé.
- Cite toujours le titre et l'URL des pages utilisées.
- Réponds en français, de façon courte et structurée."""

class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage],add_messages]

def _get_llm():
    model_name = os.getenv("CHAT_MODEL")
    model_provider = os.getenv("CHAT_PROVIDER")
    llm = init_chat_model(model_name,model_provider=model_provider,temperature=0)
    return llm.bind_tools(CONFLUENCE_TOOLS)

def agent_node(state: AgentState) -> dict[str,list[BaseMessage]]:
    llm_with_tools = _get_llm()
    messages = state["messages"]
    if not messages or not isinstance(messages[0],SystemMessage):
        messages = [SystemMessage(content=SYSTEM_PROMPT),*messages]

    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}

def build_confluence_agent_graph():
    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(CONFLUENCE_TOOLS))

    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent",
        tools_condition,
        {
            "tools": "tools",
            "__end__": END,
        },
    )
    graph.add_edge("tools", "agent")
    return graph.compile()


confluence_agent = build_confluence_agent_graph()