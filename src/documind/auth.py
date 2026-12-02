from functools import lru_cache

from azure.identity import DefaultAzureCredential


@lru_cache
def credential() -> DefaultAzureCredential:
    # En local : utilise ta session `az login`
    # Dans Azure : utilise l'identité managée de l'application
    return DefaultAzureCredential()

COGNITIVE_SERVICES_SCOPE = "https://cognitiveservices.azure.com/.default"
SEARCH_SCOPE = "https://search.azure.com/.default"

def bearer(scope: str) -> str:
    """Demande un token Entra ID pour la ressource cible (le scope)."""
    return credential().get_token(scope).token