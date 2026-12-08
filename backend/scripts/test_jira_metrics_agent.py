import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

load_dotenv(dotenv_path=ROOT_DIR / ".env", override=False)

from app.agents.risk_agent import build_jira_metrics_agent_graph
from app.config import get_settings


def get_test_llm():
    settings = get_settings()
    api_key = getattr(settings, "groq_api_key", None) or os.getenv("GROQ_API_KEY")
    key_value = api_key.get_secret_value() if hasattr(api_key, "get_secret_value") else api_key
    model_name = (
        os.getenv("CHAT_MODEL")
        or getattr(settings, "groq_model", None)
        or "llama-3.3-70b-versatile"
    )
    return ChatGroq(model=str(model_name), api_key=key_value, temperature=0)


TEST_PROMPTS = [
    "Quelle est la vélocité des sprints sur le projet ? Inclus le sprint actif.",
    "Quel est le cycle time moyen et médian par colonne sur le sprint 4 ?",
    "Y a-t-il des tickets bloquants ou critiques non assignés sur le sprint 4 ou le projet ?",
    "Calcule le score de risque de retard (entre 0 et 1) pour le sprint 4 et explique les facteurs.",
]


async def main() -> None:
    agent = build_jira_metrics_agent_graph()

    for idx, prompt in enumerate(TEST_PROMPTS, start=1):
        print(f"\n==================== TEST {idx} ====================")
        print(f"Prompt: {prompt}\n")
        result = await agent.ainvoke({"messages": [HumanMessage(content=prompt)]})
        for msg in result["messages"]:
            msg.pretty_print()


if __name__ == "__main__":
    asyncio.run(main())