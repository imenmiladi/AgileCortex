from langchain_core.messages import HumanMessage, SystemMessage

from app.graph.llm import get_llm
from app.graph.state import GraphState, RoutingDecision

SUPERVISOR_PROMPT = """
Tu es le superviseur d'AgileCortex. Tu routes la demande vers un seul spécialiste.

Spécialistes :
- rag : documentation Confluence, procédures et erreurs techniques
- jira : tickets, backlog, statuts, affectations et user stories Jira
- risk : vélocité, métriques Scrum, blockers et risque de retard
- finish : la demande est déjà traitée, ou ne nécessite aucun spécialiste

Choisis finish après qu'un spécialiste a répondu, sauf si une étape métier
supplémentaire est clairement nécessaire. Ne réponds pas directement à la demande.
"""


def supervisor_node(state: GraphState) -> dict:
    messages = [
        SystemMessage(content=SUPERVISOR_PROMPT),
        *state.messages,
    ]

    decision: RoutingDecision = (
        get_llm()
        .with_structured_output(
            RoutingDecision,
            method="json_schema",
            strict=True,
        )
        .invoke(messages)
    )

    return {
        "next_agent": decision.next,
        "subtask": decision.subtask,
        "routing_history": [decision],
    }
