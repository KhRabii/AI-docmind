from functools import lru_cache

from azure.identity import DefaultAzureCredential


@lru_cache
def credential() -> DefaultAzureCredential:
    # En local : utilise ta session `az login`
    # Dans Azure : utilise l'identité managée de l'application
    return DefaultAzureCredential()