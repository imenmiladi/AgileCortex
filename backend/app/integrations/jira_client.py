"""Client Jira : des fonctions simples qui parlent à l'API Jira Cloud."""

import time
from functools import lru_cache
from typing import Any

import httpx

from app.config import get_settings


class JiraError(Exception):
    """Jira a refusé ou n'a pas pu faire l'action."""


# --------------------------------------------------------------------------- #
# Base : envoyer une requête à Jira
# --------------------------------------------------------------------------- #


def _retry_delay(response: httpx.Response) -> float:
    try:
        return min(float(response.headers.get("Retry-After", 2)), 10.0)
    except ValueError:
        return 2.0


def _request(method: str, path: str, **kwargs) -> Any:
    """Envoie une requête à Jira avec ton email + token et renvoie la réponse décodée."""
    s = get_settings()
    token = s.atlassian_api_token.get_secret_value()
    if not (s.atlassian_base_url and s.atlassian_email and token):
        raise JiraError("Jira n'est pas configuré : vérifie ATLASSIAN_* dans le .env")

    url = s.atlassian_base_url.rstrip("/") + path
    for attempt in range(3):
        response = httpx.request(method, url, auth=(s.atlassian_email, token), timeout=20, **kwargs)
        if response.status_code == 429 and attempt < 2:  # trop de requêtes : on patiente
            time.sleep(_retry_delay(response))
            continue
        break

    if response.status_code in (401, 403):
        raise JiraError("Accès Jira refusé : vérifie ATLASSIAN_EMAIL / ATLASSIAN_API_TOKEN")
    if response.status_code >= 400:
        raise JiraError(f"Jira a répondu {response.status_code} : {response.text[:300]}")
    return response.json() if response.content else {}


# --------------------------------------------------------------------------- #
# Sécurité : on n'écrit que dans le projet autorisé (sandbox)
# --------------------------------------------------------------------------- #


def project_key() -> str:
    return get_settings().jira_project_sandbox


def ensure_can_write(project: str) -> None:
    if not get_settings().is_jira_write_allowed(project):
        raise JiraError(f"Écriture refusée sur le projet {project}")


def writable_key(issue_key: str) -> str:
    """Normalise une clé (ag-3 -> AG-3) et vérifie qu'elle est dans le projet autorisé."""
    key = issue_key.strip().upper()
    ensure_can_write(key.split("-")[0])
    return key


# --------------------------------------------------------------------------- #
# Lecture
# --------------------------------------------------------------------------- #


def search_issues(jql: str, max_results: int = 20) -> list[dict]:
    s = get_settings()
    fields = ["summary", "status", "assignee", "priority", "issuetype", s.jira_story_points_field]
    data = _request(
        "GET",
        "/rest/api/3/search/jql",
        params={"jql": jql, "fields": ",".join(fields), "maxResults": max_results},
    )
    issues = []
    for raw in data.get("issues", []):
        f = raw["fields"]
        issues.append(
            {
                "key": raw["key"],
                "title": f.get("summary", ""),
                "type": (f.get("issuetype") or {}).get("name"),
                "status": (f.get("status") or {}).get("name"),
                "assignee": (f.get("assignee") or {}).get("displayName"),
                "priority": (f.get("priority") or {}).get("name"),
                "points": f.get(s.jira_story_points_field),
            }
        )
    return issues


@lru_cache
def get_board_id() -> int:
    """Board du projet. Dans un projet « équipe gérée », le board est de type « simple »
    (pas « scrum ») : on ne filtre donc pas sur le type et on préfère un board scrum s'il existe."""
    data = _request("GET", "/rest/agile/1.0/board", params={"projectKeyOrId": project_key()})
    boards = data.get("values", [])
    if not boards:
        raise JiraError(f"Aucun board trouvé pour le projet {project_key()}")
    scrum = [b for b in boards if b.get("type") == "scrum"]
    return (scrum or boards)[0]["id"]

def list_sprints() -> list[dict]:
    """Sprints actifs et à venir du projet."""
    data = _request(
        "GET",
        f"/rest/agile/1.0/board/{get_board_id()}/sprint",
        params={"state": "active,future"},
    )
    sprints = sorted(data.get("values", []), key=lambda sprint: sprint["id"])
    return [{"id": sp["id"], "name": sp["name"], "state": sp["state"]} for sp in sprints]


def find_sprint(name: str) -> dict:
    sprints = list_sprints()
    wanted = name.strip().lower()
    exact = [sp for sp in sprints if sp["name"].lower() == wanted]
    partial = [sp for sp in sprints if wanted in sp["name"].lower()]
    matches = exact or partial
    if len(matches) == 1:
        return matches[0]
    names = ", ".join(sp["name"] for sp in sprints) or "(aucun sprint)"
    raise JiraError(f"Sprint « {name} » introuvable ou ambigu. Sprints disponibles : {names}")


def find_user(name: str) -> dict:
    """Retrouve une personne du projet à partir de son nom (Jira veut un identifiant)."""
    data = _request(
        "GET",
        "/rest/api/3/user/assignable/search",
        params={"query": name, "project": project_key()},
    )
    users = [u for u in (data if isinstance(data, list) else []) if u.get("accountType") != "app"]
    if len(users) == 1:
        return users[0]
    exact = [u for u in users if u["displayName"].lower() == name.strip().lower()]
    if len(exact) == 1:
        return exact[0]
    if not users:
        raise JiraError(
            f"Personne « {name} » introuvable : elle doit être membre du projet {project_key()}"
        )
    names = ", ".join(u["displayName"] for u in users)
    raise JiraError(f"Plusieurs personnes correspondent à « {name} » : {names}. Précise le nom.")


# --------------------------------------------------------------------------- #
# Écriture (toujours appelées APRÈS la confirmation de l'utilisateur)
# --------------------------------------------------------------------------- #


def _adf(text: str) -> dict:
    """Texte au format ADF, le format de description de Jira Cloud."""
    paragraphs = [
        {"type": "paragraph", "content": [{"type": "text", "text": line}]}
        for line in text.splitlines()
        if line.strip()
    ]
    return {"type": "doc", "version": 1, "content": paragraphs}


def create_issue(title: str, issue_type: str, priority: str, description: str = ""):
    """Crée un ticket (arrive dans le backlog). Renvoie (clé, priorité_appliquée)."""
    ensure_can_write(project_key())
    fields: dict[str, Any] = {
        "project": {"key": project_key()},
        "issuetype": {"name": issue_type},
        "summary": title,
        "priority": {"name": priority},
    }
    if description.strip():
        fields["description"] = _adf(description)
    try:
        return _request("POST", "/rest/api/3/issue", json={"fields": fields})["key"], True
    except JiraError as exc:
        # Dans certains projets, la priorité n'est pas modifiable à la création
        if "priority" not in str(exc).lower():
            raise
        del fields["priority"]
        return _request("POST", "/rest/api/3/issue", json={"fields": fields})["key"], False


def assign_issue(issue_key: str, account_id: str) -> None:
    _request("PUT", f"/rest/api/3/issue/{issue_key}/assignee", json={"accountId": account_id})


def set_priority(issue_key: str, priority: str) -> None:
    _request(
        "PUT",
        f"/rest/api/3/issue/{issue_key}",
        json={"fields": {"priority": {"name": priority}}},
    )


def transition_issue(issue_key: str, target_status: str) -> str:
    data = _request("GET", f"/rest/api/3/issue/{issue_key}/transitions")
    options = data.get("transitions", [])
    wanted = target_status.strip().lower()
    for t in options:
        if wanted in (t["name"].lower(), t["to"]["name"].lower()):
            _request(
                "POST",
                f"/rest/api/3/issue/{issue_key}/transitions",
                json={"transition": {"id": t["id"]}},
            )
            return t["to"]["name"]
    possible = ", ".join(sorted({t["to"]["name"] for t in options})) or "(aucun)"
    raise JiraError(f"Statut « {target_status} » impossible pour {issue_key}. Possibles : {possible}")


def move_to_sprint(sprint_id: int, issue_keys: list[str]) -> None:
    _request("POST", f"/rest/agile/1.0/sprint/{sprint_id}/issue", json={"issues": issue_keys})


def move_to_backlog(issue_keys: list[str]) -> None:
    _request("POST", "/rest/agile/1.0/backlog/issue", json={"issues": issue_keys})


def create_sprint(name: str, goal: str = "") -> dict:
    """Crée un sprint « à venir » sur le board du projet."""
    body: dict[str, Any] = {"name": name, "originBoardId": get_board_id()}
    if goal.strip():
        body["goal"] = goal
    return _request("POST", "/rest/agile/1.0/sprint", json=body)