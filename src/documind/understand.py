"""Étape 4 : Content Understanding, avec l'API REST.
"""

import argparse
import json
import time
from pathlib import Path
from unittest import result

import requests

from .auth import COGNITIVE_SERVICES_SCOPE, bearer
from .config import settings

API_VERSION = "2025-11-01"
ANALYZER_ID = "documind-contract"
CHAT_MODEL = "gpt-4.1-mini"


def analyzer_definition()-> dict:
    return {
        "description": "Analyse de contrats",
        "baseAnalyzerId": "prebuilt-document",
        "models": {"completion": CHAT_MODEL},
        "config": {"returnDetails": True},
        "fieldSchema": {
            "fields": {
                "SupplierName": {
                    "type": "string",
                    "method": "extract",
                    "description": "Nom du fournisseur",
                },
                "ContractEndDate": {
                    "type": "date",
                    "method": "extract",
                    "description": "Date de fin du contrat",
                },
                "Summary": {
                    "type": "string",
                    "method": "generate",
                    "description": "Résumé du contrat",
                },
                "RiskLevel": {
                    "type": "string",
                    "method": "classify",
                    "description": "Niveau de risque contractuel global pour l'acheteur",
                    "enum": ["low", "medium", "high"],
                },
            }
        }
    }

def _url(path: str) -> str:
    base = settings().services_endpoint.rstrip("/")
    return f"{base}/contentunderstanding/{path}?api-version={API_VERSION}"


def _headers(content_type: str = "application/json") -> dict[str, str]:
    return {
        "Authorization": f"Bearer {bearer(COGNITIVE_SERVICES_SCOPE)}",
        "Content-Type": content_type,
    }


def _check(resp: requests.Response) -> None:
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code} : {resp.text}")

def _wait(operation_url: str, timeout_s: int = 300) -> dict:
    """Interroge l'opération jusqu'à ce qu'elle soit terminée (polling)."""
    start = time.time()
    while True:
        resp = requests.get(operation_url, headers=_headers(), timeout=30)
        _check(resp)
        body = resp.json()
        status = body.get("status", "").lower()
        print(f"  statut : {status}")
        if status == "succeeded":
            return body
        if status in {"failed", "canceled"}:
            raise RuntimeError(json.dumps(body, indent=2))
        if time.time() - start > timeout_s:
            raise TimeoutError(operation_url)
        time.sleep(3)

def set_defaults() -> None:
    """Associe le nom du modèle à ton déploiement (une fois par ressource)."""
    body = {"modelDeployments": {CHAT_MODEL: settings().chat_deployment}}
    resp = requests.patch(_url("defaults"), headers=_headers(), json=body, timeout=60)
    _check(resp)
    print("Default model deployments configurés :", body["modelDeployments"])


def create_analyzer() -> None:
    resp = requests.put(
        _url(f"analyzers/{ANALYZER_ID}"), headers=_headers(), json=analyzer_definition(), timeout=60
    )  
    _check(resp)
    if "Operation-Location" in resp.headers:
        _wait(resp.headers["Operation-Location"])
    print(f"Analyzer '{ANALYZER_ID}' prêt.")


def analyse(path: Path) -> dict:
    resp = requests.post(
        _url(f"analyzers/{ANALYZER_ID}:analyzeBinary"),
        headers=_headers("application/octet-stream"),
        data=path.read_bytes(),
        timeout=120,
    )
    _check(resp)
    result = _wait(resp.headers["Operation-Location"])

    contents = result.get("result", {}).get("contents", [{}])
    fields = contents[0].get("fields", {})
    print()
    for name, field in fields.items():
        value = field.get("valueString") or field.get("valueDate") or field
        print(f"{name:<16} {value}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Content Understanding : analyzer personnalisé")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("defaults")
    sub.add_parser("create")
    run = sub.add_parser("analyze")
    run.add_argument("file", type=Path)
    args = parser.parse_args()

    if args.cmd == "defaults":
        set_defaults()
    elif args.cmd == "create":
        create_analyzer()
    else:
        analyze(args.file)


if __name__ == "__main__":
    main()