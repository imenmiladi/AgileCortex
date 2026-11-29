from langchain_core.messages import HumanMessage
from pathlib import Path
import sys
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
from app.agents.rag_agent import confluence_agent


def main() -> None:
    question = "What is the Human-in-the-Loop rule for Jira mutations, and what is the main objective of the project?"
    result = confluence_agent.invoke(
        {"messages": [HumanMessage(content=question)]}
    )

    for msg in result["messages"]:
        msg.pretty_print()


if __name__ == "__main__":
    main()