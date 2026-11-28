"""L'agent Jira : une IA qui choisit elle-même quel outil utiliser (voir tools/jira_tools.py)."""

from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import create_react_agent

from app.graph.llm import get_llm
from app.integrations.jira_client import project_key
from app.tools.jira_tools import TOOLS

SYSTEM_PROMPT = """Tu es l'agent Jira d'AgileCortex. Tu gères le projet Jira {project} (Scrum) \
avec tes outils.

Règles :
- Utilise les outils pour agir. N'invente jamais un ticket, un sprint ou une personne.
- Appelle UN SEUL outil à la fois et attends son résultat.
- Pour « le sprint en cours » ou « le prochain sprint », appelle d'abord list_sprints.
- Les outils qui modifient Jira demandent eux-mêmes la confirmation de l'utilisateur : ne la \
demande pas toi-même.
- Si un outil renvoie « Erreur », explique-la simplement et propose une solution.
- Après une action, résume ce qui a été fait (clé du ticket, sprint...).
- Priorités : « urgent » ou « très haute » = Highest, « haute » = High, « moyenne » = Medium, \
« basse » = Low. Sans précision : Medium.
- Réponds en français, de façon courte. Si la demande n'a rien à voir avec Jira, dis-le."""


def build_jira_agent(llm: Any | None = None, checkpointer: Any | None = None):
    """Construit l'agent. `checkpointer` garde la conversation et permet la pause « oui/non »."""
    return create_react_agent(
        llm or get_llm(),
        TOOLS,
        prompt=SYSTEM_PROMPT.format(project=project_key()),
        checkpointer=checkpointer or MemorySaver(),
    )