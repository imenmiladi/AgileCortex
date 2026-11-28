"""Vérifie que l'IA répond : python scripts/ping_llm.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.graph.llm import get_llm  # noqa: E402

s = get_settings()
print(f"Fournisseur : {s.llm_provider} | modèle : {s.llm_model}")

if s.llm_provider == "groq" and not s.groq_api_key.get_secret_value():
    sys.exit("GROQ_API_KEY est vide : ajoute ta clé Groq dans le .env")

try:
    reply = get_llm().invoke("Dis bonjour en une phrase, en français.")
    print("Réponse de l'IA :a", reply.content)
except Exception as exc:
    print("Échec :", type(exc).__name__, "-", exc)