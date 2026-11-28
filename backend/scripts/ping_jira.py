"""Vérifie que le token Atlassian fonctionne : python scripts/ping_jira.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402

from app.config import get_settings  # noqa: E402

s = get_settings()
auth = (s.atlassian_email, s.atlassian_api_token.get_secret_value())
base = s.atlassian_base_url.rstrip("/")

# 1) Est-ce que mon token est accepté ?
me = httpx.get(f"{base}/rest/api/3/myself", auth=auth, timeout=20)
if me.is_success:
    print("Connecté en tant que :", me.json()["displayName"])
else:
    print("Échec", me.status_code, "- vérifie l'URL, l'email et le token")
    sys.exit(1)

# 2) Quels projets puis-je voir ?
projects = httpx.get(f"{base}/rest/api/3/project/search", auth=auth, timeout=20)
print("Projets accessibles :")
for p in projects.json()["values"]:
    print(f"  - {p['key']} : {p['name']}")
    