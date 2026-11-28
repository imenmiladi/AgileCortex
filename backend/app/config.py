from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration centralisée, lue depuis les variables d'environnement / .env."""

    # Le dernier fichier de la liste a la priorité
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["dev", "test", "prod"] = "dev"

    # Atlassian
    atlassian_base_url: str = ""
    atlassian_email: str = ""
    atlassian_api_token: SecretStr = SecretStr("")
    jira_project_demo: str = "DEMO"
    jira_project_sandbox: str = "SBX"
    confluence_space_key: str = "DOCS"
    # Champ personnalisé des story points (varie selon l'instance Jira)
    jira_story_points_field: str = "customfield_10016"
    jira_default_issue_type: str = "Story"

    # LLM & RAG
    llm_provider: Literal["ollama", "groq"] = "ollama"
    groq_api_key: SecretStr = SecretStr("")
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "llama3.1"
    embedding_model: str = "BAAI/bge-large-en-v1.5"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "confluence_docs"

    # Webhook & auth
    webhook_secret: SecretStr = SecretStr("")
    auth_enabled: bool = False
    aws_region: str = "eu-west-1"
    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""

    def is_jira_write_allowed(self, project_key: str) -> bool:
        """Règle d'or : en dev/test, on n'écrit que dans le projet sandbox."""
        if self.app_env == "prod":
            return True
        return project_key == self.jira_project_sandbox


@lru_cache
def get_settings() -> Settings:
    return Settings()