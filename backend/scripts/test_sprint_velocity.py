import pprint
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.tools.jira_metrics_tools import calculate_sprint_velocity


def main() -> None:
    print("--- Closed sprints only ---")
    closed_result = calculate_sprint_velocity(sprint_count=5, include_active=False)
    pprint.pprint(closed_result)

    print("\n--- Including active sprint ---")
    active_result = calculate_sprint_velocity(sprint_count=5, include_active=True)
    pprint.pprint(active_result)


if __name__ == "__main__":
    main()