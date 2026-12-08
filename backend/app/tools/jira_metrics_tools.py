from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any

from langchain_core.tools import tool
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import get_settings
from app.integrations.jira_client import JiraError, _request, get_board_id

DONE_STATUS_NAMES = {
    "done",
    "closed",
    "resolved",
    "terminé",
    "fermé",
    "termine",
    "ferme",
}
BLOCKER_PRIORITIES = {"highest", "high", "blocker", "critical"}
BLOCKER_KEYWORDS = ("blocker", "blocked", "bloqué", "bloque", "impediment")


def _is_issue_done(status_name: str | None) -> bool:
    return (status_name or "").strip().lower() in DONE_STATUS_NAMES


def _to_float_points(value: Any) -> float:
    if value is None:
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _parse_jira_timestamp(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        normalized = ts.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _get_sprint_issues_full(sprint_id: int | None = None) -> list[dict[str, Any]]:
    """Fetch issues (for a sprint or the sandbox project) with changelog and assignee info."""
    settings = get_settings()
    points_field = settings.jira_story_points_field
    fields = f"summary,status,assignee,priority,issuetype,created,labels,{points_field}"

    if sprint_id is not None:
        data = _request(
            "GET",
            f"/rest/agile/1.0/sprint/{sprint_id}/issue",
            params={
                "fields": fields,
                "expand": "changelog",
                "maxResults": 100,
            },
        )
    else:
        project_key = settings.jira_project_sandbox
        data = _request(
            "GET",
            "/rest/api/3/search/jql",
            params={
                "jql": f"project = {project_key} ORDER BY updated DESC",
                "fields": fields,
                "expand": "changelog",
                "maxResults": 100,
            },
        )

    raw_issues = (data or {}).get("issues") or []
    items: list[dict[str, Any]] = []
    for raw in raw_issues:
        if not isinstance(raw, dict):
            continue
        f = raw.get("fields") or {}
        assignee_obj = f.get("assignee")
        items.append(
            {
                "key": raw.get("key"),
                "title": f.get("summary", ""),
                "type": ((f.get("issuetype") or {}).get("name") or ""),
                "status": ((f.get("status") or {}).get("name") or "Unknown"),
                "assignee": (assignee_obj or {}).get("displayName"),
                "is_unassigned": assignee_obj is None,
                "priority": ((f.get("priority") or {}).get("name") or ""),
                "created": f.get("created"),
                "labels": f.get("labels") or [],
                "points": _to_float_points(f.get(points_field)),
                "changelog": raw.get("changelog") or {},
            }
        )
    return items


def _extract_status_intervals(issue: dict[str, Any], now: datetime) -> list[tuple[str, float]]:
    """Return (status_name, hours_spent) intervals from Jira transition history."""
    created_dt = _parse_jira_timestamp(issue.get("created")) or now
    histories = (issue.get("changelog") or {}).get("histories") or []

    status_changes: list[tuple[datetime, str, str]] = []
    for h in histories:
        if not isinstance(h, dict):
            continue
        changed_at = _parse_jira_timestamp(h.get("created"))
        if not changed_at:
            continue
        for item in h.get("items") or []:
            if not isinstance(item, dict):
                continue
            if (item.get("field") or "").lower() == "status":
                from_s = (item.get("fromString") or "").strip()
                to_s = (item.get("toString") or "").strip()
                if to_s:
                    status_changes.append((changed_at, from_s, to_s))

    status_changes.sort(key=lambda x: x[0])

    if not status_changes:
        current_status = issue.get("status") or "Unknown"
        hours = max(0.0, (now - created_dt).total_seconds() / 3600.0)
        return [(current_status, hours)]

    intervals: list[tuple[str, float]] = []
    initial_status = status_changes[0][1] or issue.get("status") or "Backlog"
    prev_status = initial_status
    cursor = created_dt

    for changed_at, _, to_status in status_changes:
        if changed_at > cursor:
            hours = max(0.0, (changed_at - cursor).total_seconds() / 3600.0)
            intervals.append((prev_status, hours))
        prev_status = to_status
        cursor = changed_at

    final_status = status_changes[-1][2] or issue.get("status") or "Unknown"
    if now > cursor:
        hours = max(0.0, (now - cursor).total_seconds() / 3600.0)
        intervals.append((final_status, hours))

    return intervals


def get_cycle_time_metrics(sprint_id: int | None = None) -> dict[str, Any]:
    """Compute average and median cycle time (in hours) per Jira status column."""
    try:
        issues = _get_sprint_issues_full(sprint_id=sprint_id) or []
    except JiraError as exc:
        return {"error": str(exc), "sprint_id": sprint_id, "columns": {}, "issues_analyzed": 0}

    now = datetime.now(timezone.utc)
    column_durations: dict[str, list[float]] = {}

    for issue in issues:
        per_issue_col_hours: dict[str, float] = {}
        for status_name, hours in _extract_status_intervals(issue, now):
            per_issue_col_hours[status_name] = per_issue_col_hours.get(status_name, 0.0) + hours

        for col_name, total_hours in per_issue_col_hours.items():
            column_durations.setdefault(col_name, []).append(total_hours)

    columns_summary: dict[str, dict[str, Any]] = {}
    for col_name, durations in sorted(column_durations.items()):
        sorted_d = sorted(durations)
        n = len(sorted_d)
        mid = n // 2
        median_h = sorted_d[mid] if n % 2 == 1 else (sorted_d[mid - 1] + sorted_d[mid]) / 2.0
        avg_h = sum(sorted_d) / n
        columns_summary[col_name] = {
            "issue_count": n,
            "avg_hours": round(avg_h, 2),
            "median_hours": round(median_h, 2),
        }

    return {
        "sprint_id": sprint_id,
        "issues_analyzed": len(issues),
        "columns": columns_summary,
    }


def _is_blocker_issue(issue: dict[str, Any]) -> bool:
    priority = (issue.get("priority") or "").strip().lower()
    issue_type = (issue.get("type") or "").strip().lower()
    status = (issue.get("status") or "").strip().lower()
    title = (issue.get("title") or "").strip().lower()
    labels = [str(lbl).lower() for lbl in (issue.get("labels") or [])]

    if priority in BLOCKER_PRIORITIES or issue_type == "blocker":
        return True
    if any(kw in title or kw in status for kw in BLOCKER_KEYWORDS):
        return True
    if any(any(kw in lbl for kw in BLOCKER_KEYWORDS) for lbl in labels):
        return True
    return False


def check_unassigned_blockers(sprint_id: int | None = None) -> dict[str, Any]:
    """Detect blocker or high-severity issues that have no assignee."""
    try:
        issues = _get_sprint_issues_full(sprint_id=sprint_id) or []
    except JiraError as exc:
        return {
            "error": str(exc),
            "sprint_id": sprint_id,
            "unassigned_blockers_count": 0,
            "blockers": [],
        }

    blockers: list[dict[str, Any]] = []
    for issue in issues:
        if _is_issue_done(issue.get("status")):
            continue
        if _is_blocker_issue(issue) and issue.get("is_unassigned"):
            blockers.append(
                {
                    "key": issue.get("key"),
                    "title": issue.get("title"),
                    "type": issue.get("type"),
                    "status": issue.get("status"),
                    "priority": issue.get("priority"),
                    "points": issue.get("points"),
                }
            )

    return {
        "sprint_id": sprint_id,
        "unassigned_blockers_count": len(blockers),
        "blockers": blockers,
    }


def compute_delay_risk_score(sprint_id: int | None = None) -> dict[str, Any]:
    """Compute a delay risk score between 0.0 and 1.0 based on completion, unassigned blockers, and workload."""
    try:
        issues = _get_sprint_issues_full(sprint_id=sprint_id) or []
    except JiraError as exc:
        return {"error": str(exc), "sprint_id": sprint_id, "risk_score": 0.0, "risk_level": "unknown"}

    if not issues:
        return {
            "sprint_id": sprint_id,
            "risk_score": 0.0,
            "risk_level": "low",
            "factors": {
                "incomplete_points_ratio": 0.0,
                "unassigned_blocker_ratio": 0.0,
                "unassigned_issue_ratio": 0.0,
                "unassigned_blockers_count": 0,
            },
        }

    total_points = sum(i["points"] for i in issues)
    incomplete_points = sum(i["points"] for i in issues if not _is_issue_done(i.get("status")))
    unassigned_count = sum(
        1 for i in issues if i.get("is_unassigned") and not _is_issue_done(i.get("status"))
    )
    unassigned_blockers = sum(
        1
        for i in issues
        if not _is_issue_done(i.get("status")) and _is_blocker_issue(i) and i.get("is_unassigned")
    )

    incomplete_ratio = (
        (incomplete_points / total_points)
        if total_points > 0
        else (sum(1 for i in issues if not _is_issue_done(i.get("status"))) / len(issues))
    )
    blocker_ratio = min(1.0, unassigned_blockers / 2.0)
    unassigned_ratio = unassigned_count / len(issues)

    raw_score = (0.45 * incomplete_ratio) + (0.35 * blocker_ratio) + (0.20 * unassigned_ratio)
    risk_score = round(max(0.0, min(1.0, raw_score)), 2)

    if risk_score >= 0.7:
        risk_level = "high"
    elif risk_score >= 0.4:
        risk_level = "medium"
    else:
        risk_level = "low"

    return {
        "sprint_id": sprint_id,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "factors": {
            "incomplete_points_ratio": round(incomplete_ratio, 2),
            "unassigned_blocker_ratio": round(blocker_ratio, 2),
            "unassigned_issue_ratio": round(unassigned_ratio, 2),
            "unassigned_blockers_count": unassigned_blockers,
        },
    }


def _get_sprints_for_velocity(include_active: bool = False) -> list[dict[str, Any]]:
    board_id = get_board_id()
    states = "closed,active" if include_active else "closed"
    data = _request("GET", f"/rest/agile/1.0/board/{board_id}/sprint", params={"state": states})
    sprints = sorted((data or {}).get("values") or [], key=lambda sp: sp["id"])
    return [{"id": sp["id"], "name": sp["name"], "state": sp["state"]} for sp in sprints]


def _get_sprint_issues_with_points(sprint_id: int) -> list[dict[str, Any]]:
    points_field = get_settings().jira_story_points_field
    data = _request(
        "GET",
        f"/rest/agile/1.0/sprint/{sprint_id}/issue",
        params={
            "fields": f"summary,status,issuetype,{points_field}",
            "maxResults": 100,
        },
    )
    normalized: list[dict[str, Any]] = []
    for raw in (data or {}).get("issues") or []:
        if not isinstance(raw, dict):
            continue
        fields = raw.get("fields") or {}
        normalized.append(
            {
                "key": raw.get("key"),
                "title": raw.get("summary", ""),
                "type": (fields.get("issuetype") or {}).get("name"),
                "status": (fields.get("status") or {}).get("name"),
                "points": fields.get(points_field),
            }
        )
    return normalized


def calculate_sprint_velocity(sprint_count: int = 5, include_active: bool = False) -> dict[str, Any]:
    try:
        sprints = _get_sprints_for_velocity(include_active=include_active)
    except JiraError as exc:
        return {
            "error": str(exc),
            "sprints_analyzed": 0,
            "average_velocity": 0.0,
            "average_commited_points": 0.0,
            "total_completed_points": 0.0,
            "total_commited_points": 0.0,
            "sprints": [],
        }

    selected_sprints = sprints[-sprint_count:] if sprint_count > 0 else sprints

    sprint_breakdown: list[dict[str, Any]] = []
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

        completion_rate = round((completed / committed) * 100, 1) if committed > 0 else 0.0

        sprint_breakdown.append(
            {
                "sprint_id": sprint_id,
                "name": sprint["name"],
                "state": sprint["state"],
                "issue_count": len(issues),
                "completed_issues": completed_issues,
                "committed_points": round(committed, 2),
                "completed_points": round(completed, 2),
                "completion_rate_pct": completion_rate,
            }
        )

        total_committed += committed
        total_completed += completed

    num_sprints = len(sprint_breakdown)
    average_velocity = round(total_completed / num_sprints, 2) if num_sprints > 0 else 0.0
    average_committed = round(total_committed / num_sprints, 2) if num_sprints > 0 else 0.0

    return {
        "sprints_analyzed": num_sprints,
        "average_velocity": average_velocity,
        "average_commited_points": average_committed,
        "total_completed_points": round(total_completed, 2),
        "total_commited_points": round(total_committed, 2),
        "sprints": sprint_breakdown,
    }


class CalculateSprintVelocityInput(BaseModel):
    sprint_count: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Nombre de sprints clôturés récents à analyser pour calculer la vélocité.",
    )
    include_active: bool = Field(
        default=False,
        description="Inclure ou non le sprint actif en cours dans le calcul.",
    )


@tool("calculate_sprint_velocity", args_schema=CalculateSprintVelocityInput)
def calculate_sprint_velocity_tool(sprint_count: int = 5, include_active: bool = False) -> dict[str, Any]:
    """Calcule la vélocité des sprints Jira (points complétés vs points engagés) sur les sprints seedés."""
    return calculate_sprint_velocity(sprint_count=sprint_count, include_active=include_active)


class SprintOptionalInput(BaseModel):
    sprint_id: int | None = Field(
        default=None,
        description="ID du sprint Jira à analyser. Laisser vide pour analyser le projet sandbox.",
    )


@tool("get_cycle_time_metrics", args_schema=SprintOptionalInput)
def get_cycle_time_metrics_tool(sprint_id: int | None = None) -> dict[str, Any]:
    """Calcule le cycle time moyen et médian (en heures) par colonne/statut Jira via l'historique de transitions."""
    return get_cycle_time_metrics(sprint_id=sprint_id)


@tool("check_unassigned_blockers", args_schema=SprintOptionalInput)
def check_unassigned_blockers_tool(sprint_id: int | None = None) -> dict[str, Any]:
    """Détecte les tickets bloquants ou haute priorité non assignés dans le sprint ou le projet Jira."""
    return check_unassigned_blockers(sprint_id=sprint_id)


@tool("compute_delay_risk_score", args_schema=SprintOptionalInput)
def compute_delay_risk_score_tool(sprint_id: int | None = None) -> dict[str, Any]:
    """Calcule un score de risque de retard entre 0.0 et 1.0 à partir de l'avancement, des bloqueurs non assignés et de la charge non assignée."""
    return compute_delay_risk_score(sprint_id=sprint_id)