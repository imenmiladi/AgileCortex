from langchain_core.messages import SystemMessage
from langgraph.prebuilt import create_react_agent
from pathlib import Path
import sys
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
from app.tools.jira_metrics_tools import calculate_sprint_velocity_tool

JIRA_METRICS_SYSTEM_PROMPT = """Tu es l'agent Jira Metrics d'AgileCortex.
Réponds toujours en français de manière claire, structurée et concise.
Utilise l'outil `calculate_sprint_velocity` pour calculer la vélocité des sprints, les points engagés et les points complétés.
- Par défaut, analyse les sprints clôturés (`include_active=False`), sauf si l'utilisateur demande explicitement d'inclure le sprint actif (`include_active=True`).
- N'invente jamais de chiffres : base-toi uniquement sur le résultat retourné par l'outil.
- Si l'outil retourne une erreur ou aucun sprint, explique-le clairement."""


def build_jira_metrics_agent(llm):
    """Build the Jira Metrics agent with velocity calculation first."""
    return create_react_agent(
        model=llm,
        tools=[calculate_sprint_velocity_tool],
        prompt=SystemMessage(content=JIRA_METRICS_SYSTEM_PROMPT),
    )