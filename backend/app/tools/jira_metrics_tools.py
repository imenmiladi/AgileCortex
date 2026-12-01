from typing import Any
from langchain_core.tools import tool
from pydantic import BaseModel, Field
from datetime import datetime , timezone
from pathlib import Path
import sys
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
from app.integrations.jira_client import  JiraError, _request, get_board_id, list_sprints
from app.config import get_settings
DONE_STATUS_NAMES = {
    "done",
    "closed",
    "resolved",
    "terminé",
    "fermé",
    "termine",
    "ferme"
}
BLOCKER_PRIORITIES = {"highest","high","blocker","critical"}
BLOCKER_KEYWORDS = ("blocker","blocked","bloqué","bloque","impediment")

def _parse_jira_timestamp(ts: str | None) -> datetime | None :
    if not ts:
        return None
    try:
        normalized = ts.replace("Z","+00:00")
        dt = datetime.fromtimestamp(normalized)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError :
        return None


def _get_sprint_issues_full(sprint_id: int | None = None) -> list [dict[str,Any]]:
    points_field = get_settings().jira_story_points_field
    

def _is_issue_done(status_name: str | None) -> bool :
    return (status_name or "").strip().lower() in DONE_STATUS_NAMES

def _to_float_points(value: Any) -> float:
    if value is None:
        return 0.0
    try:
        return float(value)
    except (TypeError,ValueError):
        return 0.0

def _get_sprints_for_velocity(include_active: bool = False) -> list[dict[str,Any]]:
    board_id = get_board_id()
    states = 'closed,active' if include_active else 'closed'
    data = _request("GET",f"/rest/agile/1.0/board/{board_id}/sprint",params={"state":states})
    sprints = sorted(data.get("values",[]),key=lambda sp: sp["id"])

    return [{"id": sp["id"], "name": sp["name"] , "state": sp["state"]} for sp in sprints]

def _get_sprint_issues_with_points(sprint_id: int) -> list[dict[str,Any]]:
    points_field = get_settings().jira_story_points_field

    data = _request(
        "GET",
        f"/rest/agile/1.0/sprint/{sprint_id}/issue",
        params={
            "fields": f"summary,status,issuetype,{points_field}",
            "maxResults": 100,
        })
    normalized: list[dict[str,Any]] = []

    for raw in data.get("issues",[]):
        fields = raw.get("fields") or {}
        normalized.append({
            "key": raw.get("key"),
            "title": raw.get("summary",""),
            "type": (fields.get("issuetype") or {}).get("name"),
            "status": (fields.get("status") or {}).get("name"),
            "points": fields.get(points_field)
        })
    return normalized

def calculate_sprint_velocity(sprint_count: int = 5, include_active: bool = False) -> dict[str,Any]:
    try:
        sprints = _get_sprints_for_velocity(include_active=include_active)
    except JiraError as exc :
        return {
            "error": str(exc),
            "sprints_analyzed": 0 ,
            "average_velocity": 0.0,
            "average_commited_points": 0.0,
            "total_completed_points": 0.0,
            "total_commited_points": 0.0,
            "sprints": []
        }
    selected_sprints = sprints[-sprint_count:] if sprint_count > 0 else sprints

    sprint_breakdown : list[dict[str,Any]] = []
    total_committed = 0.0
    total_completed = 0.0

    for sprint in selected_sprints:
        sprint_id = sprint["id"]
        issues = _get_sprint_issues_with_points(sprint_id=sprint_id)

        committed = 0.0
        completed = 0.0
        completed_issues = 0

        for issue in issues:
            pts = _to_float_points(issue.get("points"))
            committed += pts

            if _is_issue_done(issue.get("status")):
                completed += pts
                completed_issues += 1

        completion_rate = round((completed / committed) * 100 , 1) if committed > 0 else 0.0

        sprint_breakdown.append(
            {
                "sprint_id": sprint_id,
                "name": sprint["name"] ,
                "state": sprint["state"],
                "issue_count": len(issues),
                "completed_issues": completed_issues,
                "committed_points": round(committed,2),
                "completed_points": round(completed,2),
                "completion_rate_pct": completion_rate
            }
        )

        total_committed += committed
        total_completed += completed

    num_sprints = len (sprint_breakdown)
    average_velocity = round(total_completed / num_sprints,2) if num_sprints > 0 else 0.0
    average_committed = round (total_committed / num_sprints , 2) if num_sprints > 0 else 0.0

    return {
        "sprints_analyzed": num_sprints ,
        "average_velocity": average_velocity,
        "average_commited_points": average_committed,
        "total_completed_points": round(total_completed,2),
        "total_commited_points": round(total_committed,2),
        "sprints": sprint_breakdown
    }
class CalculateSprintVelocityInput(BaseModel):
    sprint_count: int = Field(default=5,ge=1,le=20,description="Nombre de sprints clôturés récents à analyser pour claculer la vélocité.")
    include_active: bool = Field(default=False,description="Inclure ou non le sprint actif en cours dans le calcul.")

@tool("calculate_sprint_velocity",args_schema=CalculateSprintVelocityInput)
def calculate_sprint_velocity_tool(sprint_count: int = 5 , include_active: bool = False) -> dict[str,Any]:
    """Calcule la vélocité des sprints Jira (points complétés vs points engagés) sur les sprints seedés."""
    return calculate_sprint_velocity(sprint_count=sprint_count,include_active=include_active)