import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

def _required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Variable {name} manquante. Lance : azd env get-values > .env")
    return value


@dataclass(frozen=True)
class Settings:
    services_endpoint: str
    openai_endpoint: str
    chat_deployment: str
    embedding_deployment: str
    search_endpoint: str
    search_index: str
    storage_account: str
    storage_account_id: str
    storage_container: str
    project_endpoint: str
    search_connection_name: str

@lru_cache  # lit la configuration une seule fois, puis réutilise le résultat
def settings() -> Settings:
    return Settings(
        services_endpoint=_required("AZURE_AI_SERVICES_ENDPOINT"),
        openai_endpoint=_required("AZURE_OPENAI_ENDPOINT"),
        chat_deployment=_required("CHAT_DEPLOYMENT"),
        embedding_deployment=_required("EMBEDDING_DEPLOYMENT"),
        search_endpoint=_required("AZURE_SEARCH_ENDPOINT"),
        search_index=os.getenv("SEARCH_INDEX", "documind"),  # valeur par défaut : pas dans le .env
        storage_account=_required("AZURE_STORAGE_ACCOUNT"),
        storage_account_id=_required("AZURE_STORAGE_ACCOUNT_ID"),
        storage_container=_required("STORAGE_CONTAINER"),
        project_endpoint=_required("AZURE_AI_PROJECT_ENDPOINT"),
        search_connection_name=os.getenv("SEARCH_CONNECTION_NAME", "search"),
    )