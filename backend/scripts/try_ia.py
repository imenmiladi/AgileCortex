"""Étape 2 : l'IA comprend une phrase (sans toucher à Jira).

Usage : python scripts/try_ai.py "Ajoute une tâche Export PDF en priorité haute"
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_core.messages import HumanMessage, SystemMessage  # noqa: E402

from app.agents.jira_agent import EXTRACT_PROMPT, TicketRequest  # noqa: E402
from app.graph.llm import get_llm  # noqa: E402

sentence = " ".join(sys.argv[1:]) or "Crée Page de recherche pour Wajd, priorité basse, dans le sprint en cours"
print("Phrase :", sentence)

extractor = get_llm().with_structured_output(TicketRequest)
try:
    request = extractor.invoke([SystemMessage(EXTRACT_PROMPT), HumanMessage(sentence)])
except Exception as exc:
    sys.exit(f"Échec : {type(exc).__name__} - {exc}")

print("\nL'IA a compris :")
print("  titre        :", request.title)
print("  priorité     :", request.priority)
print("  assigné à    :", request.assignee or "(personne)")
print("  destination  :", request.destination)