"""Étape 4b : extraire les champs d'un contrat avec Document Intelligence + gpt-4.1-mini.

Équivalent de l'analyzer Content Understanding (extract / generate / classify),
construit avec des structured outputs.

Usage :
    python -m documind.contract_fields data/supplier-contract.pdf
"""
import argparse
import json
from pathlib import Path

from azure.identity import get_bearer_token_provider
from openai import AzureOpenAI

from .auth import COGNITIVE_SERVICES_SCOPE, credential
from .config import settings
from .extract import layout_to_markdown  # réutilise ton code de l'étape 3

# ---------- Le schéma : l'équivalent du fieldSchema de Content Understanding ----------
CONTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "SupplierName": {                      # ≈ method: extract
            "type": ["string", "null"],
            "description": "Raison sociale du fournisseur, recopiée exactement",
        },
        "ContractEndDate": {                   # ≈ method: extract
            "type": ["string", "null"],
            "description": "Date de fin du contrat au format YYYY-MM-DD",
        },
        "Summary": {                           # ≈ method: generate
            "type": "string",
            "description": "Résumé des obligations en deux phrases",
        },
        "RiskLevel": {                         # ≈ method: classify
            "type": "string",
            "enum": ["low", "medium", "high"],
            "description": "Niveau de risque contractuel global pour l'acheteur",
        },
    },
    "required": ["SupplierName", "ContractEndDate", "Summary", "RiskLevel"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """Tu analyses des contrats fournisseurs pour Contoso Outdoor.
Règles :
- SupplierName et ContractEndDate : recopie EXACTEMENT ce qui est écrit dans le contrat.
  N'invente rien. Si l'information est absente, renvoie null.
- Summary : rédige un résumé de deux phrases des obligations principales.
- RiskLevel : évalue le risque global pour l'acheteur (Contoso), en tenant compte de
  l'exclusivité, des engagements de volume, des pénalités et des conditions de résiliation."""


def get_client() -> AzureOpenAI:
    token_provider = get_bearer_token_provider(credential(), COGNITIVE_SERVICES_SCOPE)
    return AzureOpenAI(
        azure_endpoint=settings().openai_endpoint,
        azure_ad_token_provider=token_provider,           # authentification sans clé
        api_version="2024-10-21",
    )


def extract_contract(path: Path) -> dict:
    # 1. Document Intelligence : PDF -> Markdown (≈ baseAnalyzerId: prebuilt-document)
    markdown = layout_to_markdown(path)

    # 2. gpt-4.1-mini avec structured outputs (≈ fieldSchema + models.completion)
    completion = get_client().chat.completions.create(
        model=settings().chat_deployment,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": markdown},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "contract",
                "schema": CONTRACT_SCHEMA,
                "strict": True,
            },
        },
        temperature=0,
    )

    data = json.loads(completion.choices[0].message.content)
    usage = completion.usage
    print(f"Tokens : {usage.prompt_tokens} en entrée, {usage.completion_tokens} en sortie\n")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="Champs d'un contrat (DI + structured outputs)")
    parser.add_argument("file", type=Path)
    args = parser.parse_args()

    data = extract_contract(args.file)
    for name, value in data.items():
        print(f"{name:<16} {value}")


if __name__ == "__main__":
    main()