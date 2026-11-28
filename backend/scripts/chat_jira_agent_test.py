"""Discuter avec l'agent Jira dans le terminal : python scripts/chat_jira.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_core.messages import AIMessage  # noqa: E402
from langgraph.types import Command  # noqa: E402

from app.agents.jira_agent import build_jira_agent  # noqa: E402

agent = build_jira_agent()
config = {"configurable": {"thread_id": "terminal"}}
print("Agent Jira prêt (Ctrl+C pour quitter). Exemple : Montre-moi les tickets du projet")

while True:
    text = input("\nVous > ").strip()
    if not text:
        continue

    before = len(agent.get_state(config).values.get("messages", []))
    result = agent.invoke({"messages": [("user", text)]}, config)

    # Tant que l'agent attend une confirmation, on pose la question
    while result.get("__interrupt__"):
        answers = {}
        for pause in result["__interrupt__"]:
            print(f"\n⚠️  {pause.value['question']}")
            answers[pause.id] = input("Confirmer ? (oui/non) > ").strip()
        resume = next(iter(answers.values())) if len(answers) == 1 else answers
        result = agent.invoke(Command(resume=resume), config)

    # Pour comprendre : on affiche les outils que l'IA a choisis
    for message in result["messages"][before:]:
        if isinstance(message, AIMessage) and message.tool_calls:
            for call in message.tool_calls:
                print(f"   [outil] {call['name']}({call['args']})")
    print(f"\nAgent > {result['messages'][-1].content}")