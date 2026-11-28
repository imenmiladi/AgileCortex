"""Les outils de l'agent Jira : ce que l'IA a le droit de faire.

- Les outils de LECTURE s'exécutent directement.
- Les outils d'ÉCRITURE demandent d'abord ta confirmation (oui/non) : le programme se met
  en pause, pose la question, et n'écrit dans Jira que si tu réponds oui.
"""

import functools
from typing import Literal

from langchain_core.tools import tool
from langgraph.types import interrupt

from app.integrations import jira_client as jira
from app.integrations.jira_client import JiraError

Priority = Literal["Highest", "High", "Medium", "Low", "Lowest"]
CANCELLED = "Action annulée par l'utilisateur : rien n'a été modifié dans Jira."
STATE_LABELS = {"active": "en cours", "future": "à venir"}


def _confirm(action: str) -> bool:
    """Met le programme en pause et demande « oui / non » à l'utilisateur."""
    answer = interrupt({"question": action})
    return str(answer).strip().lower() in ("oui", "o", "yes", "y")


def safe(func):
    """Une erreur Jira devient un message que l'IA peut lire et expliquer."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except JiraError as exc:
            return f"Erreur : {exc}"

    return wrapper


# --------------------------------------------------------------------------- #
# Lecture
# --------------------------------------------------------------------------- #


@tool
@safe
def search_issues(jql: str, max_results: int = 20) -> str:
    """Cherche des tickets Jira avec une requête JQL et renvoie leur liste.

    Exemples de JQL (remplace AG par la clé du projet) :
    - tous les tickets : project = AG ORDER BY created DESC
    - non assignés : project = AG AND assignee is EMPTY
    - bugs ouverts : project = AG AND issuetype = Bug AND statusCategory != Done
    - priorité haute : project = AG AND priority in (Highest, High)
    - sprint en cours : project = AG AND sprint in openSprints()
    - backlog (hors sprint) : project = AG AND sprint is EMPTY AND statusCategory != Done
    """
    issues = jira.search_issues(jql, max_results)
    if not issues:
        return "Aucun ticket ne correspond."
    return "\n".join(
        f"- {i['key']} | {i['type']} | {i['status']} | {i['assignee'] or 'non assigné'} "
        f"| priorité {i['priority']} | {i['title']}"
        for i in issues
    )


@tool
@safe
def list_sprints() -> str:
    """Liste les sprints du projet (en cours et à venir). À appeler avant de placer un
    ticket dans « le sprint en cours » ou « le prochain sprint », pour connaître leurs noms."""
    sprints = jira.list_sprints()
    if not sprints:
        return "Aucun sprint en cours ni à venir."
    return "\n".join(
        f"- {sp['name']} ({STATE_LABELS.get(sp['state'], sp['state'])})" for sp in sprints
    )


# --------------------------------------------------------------------------- #
# Écriture (avec confirmation)
# --------------------------------------------------------------------------- #


@tool
@safe
def create_ticket(
    title: str,
    priority: Priority = "Medium",
    issue_type: str = "Task",
    description: str = "",
    assignee: str = "",
    sprint: str = "",
) -> str:
    """Crée un ticket dans Jira. Sans `sprint`, il va dans le backlog.

    - title : titre court
    - priority : Highest, High, Medium, Low ou Lowest
    - issue_type : Task (par défaut), Story ou Bug
    - description : texte libre, facultatif
    - assignee : prénom/nom de la personne à assigner, facultatif
    - sprint : nom exact d'un sprint (voir list_sprints), facultatif
    """
    jira.ensure_can_write(jira.project_key())
    user = jira.find_user(assignee) if assignee.strip() else None  # lecture seule
    target = jira.find_sprint(sprint) if sprint.strip() else None  # lecture seule

    plan = (
        f"Créer le ticket « {title} » ({issue_type}, priorité {priority}) "
        f"dans {jira.project_key()}"
    )
    if user:
        plan += f", assigné à {user['displayName']}"
    plan += f", dans le sprint « {target['name']} »" if target else ", dans le backlog"
    if not _confirm(plan):
        return CANCELLED

    key, priority_ok = jira.create_issue(title, issue_type, priority, description)
    notes = []
    if not priority_ok:
        notes.append("la priorité n'a pas pu être appliquée")
    if user:
        try:
            jira.assign_issue(key, user["accountId"])
        except JiraError as exc:
            notes.append(f"assignation échouée ({exc})")
    if target:
        try:
            jira.move_to_sprint(target["id"], [key])
        except JiraError as exc:
            notes.append(f"placement dans le sprint échoué ({exc})")
    result = f"Ticket {key} créé."
    return result + (" Attention : " + " ; ".join(notes) + "." if notes else "")


@tool
@safe
def assign_ticket(issue_key: str, assignee: str) -> str:
    """Assigne un ticket existant (ex. AG-3) à une personne du projet (par son nom)."""
    key = jira.writable_key(issue_key)
    user = jira.find_user(assignee)
    if not _confirm(f"Assigner {key} à {user['displayName']}"):
        return CANCELLED
    jira.assign_issue(key, user["accountId"])
    return f"{key} est maintenant assigné à {user['displayName']}."


@tool
@safe
def change_priority(issue_key: str, priority: Priority) -> str:
    """Change la priorité d'un ticket existant."""
    key = jira.writable_key(issue_key)
    if not _confirm(f"Passer la priorité de {key} à {priority}"):
        return CANCELLED
    jira.set_priority(key, priority)
    return f"La priorité de {key} est maintenant {priority}."


@tool
@safe
def change_status(issue_key: str, status: str) -> str:
    """Change le statut d'un ticket (ex. To Do, In Progress, Done)."""
    key = jira.writable_key(issue_key)
    if not _confirm(f"Passer {key} au statut « {status} »"):
        return CANCELLED
    new_status = jira.transition_issue(key, status)
    return f"{key} est maintenant « {new_status} »."


@tool
@safe
def move_to_sprint(issue_keys: list[str], sprint: str) -> str:
    """Place un ou plusieurs tickets existants dans un sprint (nom exact, voir list_sprints)."""
    keys = [jira.writable_key(k) for k in issue_keys]
    target = jira.find_sprint(sprint)
    if not _confirm(f"Placer {', '.join(keys)} dans le sprint « {target['name']} »"):
        return CANCELLED
    jira.move_to_sprint(target["id"], keys)
    return f"{', '.join(keys)} placé(s) dans « {target['name']} »."


@tool
@safe
def move_to_backlog(issue_keys: list[str]) -> str:
    """Sort un ou plusieurs tickets de leur sprint et les remet dans le backlog."""
    keys = [jira.writable_key(k) for k in issue_keys]
    if not _confirm(f"Remettre {', '.join(keys)} dans le backlog"):
        return CANCELLED
    jira.move_to_backlog(keys)
    return f"{', '.join(keys)} remis dans le backlog."


@tool
@safe
def create_sprint(name: str, goal: str = "") -> str:
    """Crée un nouveau sprint (à venir, non démarré) sur le board du projet."""
    jira.ensure_can_write(jira.project_key())
    if not _confirm(f"Créer le sprint « {name} »" + (f" (objectif : {goal})" if goal else "")):
        return CANCELLED
    sprint = jira.create_sprint(name, goal)
    return f"Sprint « {sprint.get('name', name)} » créé (à venir)."


TOOLS = [
    search_issues,
    list_sprints,
    create_ticket,
    assign_ticket,
    change_priority,
    change_status,
    move_to_sprint,
    move_to_backlog,
    create_sprint,
]