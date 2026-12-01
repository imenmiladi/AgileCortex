import asyncio
import sys
from pathlib import Path
import os
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.agents.risk_agent import build_jira_metrics_agent
from app.config import get_settings

from langchain_groq import ChatGroq

load_dotenv()


def get_test_llm():
    settings = get_settings()
    api_key = getattr(settings, "groq_api_key", None)
    key_value = api_key.get_secret_value() if hasattr(api_key, "get_secret_value") else api_key
    model_name = os.getenv("CHAT_MODEL")
    return ChatGroq(model=model_name, api_key=key_value, temperature=0)


async def main() -> None:
    llm = get_test_llm()
    agent = build_jira_metrics_agent(llm)

    prompt = "Quelle est la vélocité des sprints sur le projet ? Tu peux aussi inclure le sprint actif."
    result = await agent.ainvoke({"messages": [HumanMessage(content=prompt)]})

    for msg in result["messages"]:
        msg.pretty_print()


if __name__ == "__main__":
    asyncio.run(main())