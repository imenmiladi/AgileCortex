from langchain_core.messages import SystemMessage

from app.graph.llm import get_llm
from app.graph.state import GraphState, RoutingDecision

SUPERVISOR_PROMPT = """
Tu es le superviseur d'AgileCortex. Tu routes la demande vers un seul spécialiste à la fois.

Spécialistes :
- rag : documentation Confluence, cahier des charges, spécifications, procédures et erreurs techniques
- jira : sprints, tickets, backlog, statuts, affectations et user stories Jira
- risk : vélocité, cycle time, métriques Scrum, blockers non assignés et risque de retard
- finish : la demande complète est déjà traitée, ou ne nécessite aucun spécialiste

Règles de routage :
1. Si la demande nécessite d'abord de lire ou extraire des informations depuis Confluence (cahier des charges, specs, runbook) avant d'agir dans Jira : route D'ABORD vers `rag` avec une `subtask` dédiée uniquement à la recherche et l'extraction du document Confluence.
2. Ne route vers `jira` qu'une fois que `rag` a déjà récupéré le contenu dans l'historique des messages (ou si la demande ne dépend d'aucun document Confluence).
3. Formule toujours `subtask` uniquement pour le spécialiste choisi (ne mets jamais d'actions Jira dans la subtask de `rag`, ni d'actions Confluence dans la subtask de `jira`).
4. Choisis `finish` uniquement lorsque toutes les étapes demandées par l'utilisateur sont terminées. Ne réponds pas directement à la demande.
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