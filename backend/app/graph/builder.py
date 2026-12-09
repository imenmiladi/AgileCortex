from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langchain_core.messages import HumanMessage, SystemMessage

from app.graph.state import GraphState
from app.graph.supervisor import supervisor_node

from langchain_core.messages import AIMessage
from langgraph.errors import GraphRecursionError

FINAL_ANSWER_PROMPT = """Tu rédiges la réponse finale d'AgileCortex en français.
Réponds directement à la dernière demande de l'utilisateur à partir des résultats
des spécialistes et des outils présents dans cette conversation.

Règles :
- Pour une salutation ou une demande simple, réponds naturellement et brièvement.
- Pour une liste renvoyée par un outil, reprends les éléments dans ta réponse. Ne dis
  jamais « la liste est ci-dessus » si tu ne l'affiches pas toi-même.
- N'invente aucune donnée et signale clairement si le résultat d'un outil est vide.
- Ne parle pas du routage interne ni des agents.
"""


def build_graph():
    from app.agents.jira_agent import build_jira_agent
    from app.agents.rag_agent import confluence_agent
    from app.agents.risk_agent import build_jira_metrics_agent_graph
    from app.graph.llm import get_llm

    jira_agent = build_jira_agent()
    risk_agent = build_jira_metrics_agent_graph()


    def run_rag(state: GraphState) -> dict:
        msgs = list(state.messages)
        if state.subtask:
            msgs.append(HumanMessage(content=f"Sous-tâche actuelle : {state.subtask}"))

        try:
            result = confluence_agent.invoke(
                {"messages": msgs},
                config={"recursion_limit": 6},
            )
            # Return only newly generated messages so state.messages stays clean
            new_messages = result["messages"][len(msgs):]
            return {"messages": new_messages}
        except GraphRecursionError:
            fallback = AIMessage(
                content="Impossible de finaliser la recherche Confluence dans la limite d'étapes autorisée."
            )
            return {"messages": [fallback]}

    def run_jira(state: GraphState) -> dict:
        result = jira_agent.invoke({"messages": state.messages})
        return {"messages": result["messages"]}

    def run_risk(state: GraphState) -> dict:
        result = risk_agent.invoke({"messages": state.messages})
        return {"messages": result["messages"]}

    def route(state: GraphState) -> str:
        return state.next_agent or "finish"

    def finish(state: GraphState) -> dict:
        last_user_index = next(
            (
                index
                for index in range(len(state.messages) - 1, -1, -1)
                if isinstance(state.messages[index], HumanMessage)
            ),
            0,
        )
        current_turn = state.messages[last_user_index:]
        response = get_llm().invoke(
            [SystemMessage(content=FINAL_ANSWER_PROMPT), *current_turn]
        )
        content = response.content
        if isinstance(content, list):
            content = "\n".join(
                block.get("text", "")
                for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            )
        return {"final_answer": str(content).strip()}

    graph = StateGraph(GraphState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("rag", run_rag)
    graph.add_node("jira", run_jira)
    graph.add_node("risk", run_risk)
    graph.add_node("finish", finish)

    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        route,
        {
            "rag": "rag",
            "jira": "jira",
            "risk": "risk",
            "finish": "finish",
        },
    )

    for agent_name in ("rag", "jira", "risk"):
        # Une décision du superviseur sélectionne un seul spécialiste.
        # Une fois sa réponse obtenue, on synthétise au lieu de re-router
        # la même demande et risquer une boucle supervisor -> spécialiste.
        graph.add_edge(agent_name, "finish")

    graph.add_edge("finish", END)

    return graph.compile(checkpointer=MemorySaver())


graph = build_graph()
