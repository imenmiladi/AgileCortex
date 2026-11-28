from typing import Any

from app.config import get_settings


def get_llm() -> Any:
    """Renvoie le modèle d'IA choisi dans le .env (Groq en ligne ou Ollama en local).

    temperature=0 : l'IA répond de façon stable, sans improviser.
    """
    s = get_settings()

    if s.llm_provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=s.llm_model,
            api_key=s.groq_api_key.get_secret_value(),
            temperature=0,
        )

    from langchain_ollama import ChatOllama

    return ChatOllama(model=s.llm_model, base_url=s.ollama_base_url, temperature=0)