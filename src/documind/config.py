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

@lru_cache  # lit la configuration une seule fois, puis réutilise le résultat
def settings() -> Settings:
    return Settings(
        services_endpoint=_required("AZURE_AI_SERVICES_ENDPOINT"),
        openai_endpoint=_required("AZURE_OPENAI_ENDPOINT"),
        chat_deployment=_required("CHAT_DEPLOYMENT"),

    )