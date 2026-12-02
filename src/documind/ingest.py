import argparse
import json
from pathlib import Path
from string import Template

import requests
from azure.storage.blob import BlobServiceClient

from .auth import SEARCH_SCOPE, bearer, credential
from .config import settings


API_VERSION = "2024-07-01"
ROOT = Path(__file__).resolve().parents[2]   # la racine du projet
SEARCH_DIR = ROOT / "search"
DATA_DIR = ROOT / "data"

DEFINITIONS = [
    ("datasources", "datasource.json"),
    ("indexes", "index.json"),
    ("skillsets", "skillset.json"),
    ("indexers", "indexer.json"),   
]


def render(file_name: str) -> dict:
    s = settings()
    values = {
        "SEARCH_INDEX": s.search_index,
        "AZURE_OPENAI_ENDPOINT": s.openai_endpoint,
        "EMBEDDING_DEPLOYMENT": s.embedding_deployment,
        "AZURE_STORAGE_ACCOUNT_ID": s.storage_account_id,
        "STORAGE_CONTAINER": s.storage_container,
    }
    raw = (SEARCH_DIR / file_name).read_text(encoding="utf-8")
    return json.loads(Template(raw).substitute(values))


def search_request(method: str, path: str, body: dict = None) -> requests.Response:
    url = f"{settings().search_endpoint}/{path}?api-version={API_VERSION}"
    headers = {
        "Authorization": f"Bearer {bearer(SEARCH_SCOPE)}",
        "Content-Type": "application/json",
    }
    resp = requests.request(method, url, headers=headers, json=body, timeout=60)
    if resp.status_code >= 400:
        raise RuntimeError(f"{method} {path} -> HTTP {resp.status_code} : {resp.text}")
    return resp


def blob_container():
    s = settings()
    service = BlobServiceClient(f"https://{s.storage_account}.blob.core.windows.net", credential=credential())
    return service.get_container_client(s.storage_container)


def upload() -> None:
    container = blob_container()
    files = sorted(DATA_DIR.glob("*.pdf"))
    for f in files:
        with f.open("rb") as data:
            container.upload_blob(f.name, data, overwrite=True)
        print(f"envoyé : {f.name}")
    print(f"{len(files)} fichier(s) dans le container '{settings().storage_container}'.")


def setup() -> None:
    for collection, file_name in DEFINITIONS:
        body = render(file_name)
        search_request("PUT", f"{collection}/{body['name']}", body)   # créer ou mettre à jour
        print(f"{collection:<12} {body['name']} ✓")

    indexer_name = render("indexer.json")["name"]
    search_request("POST", f"indexers/{indexer_name}/run")   # lancer l'indexer
    print(f"\nIndexer '{indexer_name}' lancé. Suis sa progression avec : python -m documind.ingest status")

def status() -> None:
    indexer_name = render("indexer.json")["name"]
    body = search_request("GET", f"indexers/{indexer_name}/status").json()
    last = body.get("lastResult") or {}
    print(f"Statut de l'indexer : {body.get('status')} | dernière exécution : {last.get('status')}")
    print(f"Documents traités : {last.get('itemsProcessed')} | en échec : {last.get('itemsFailed')}")
    for err in last.get("errors", []):
        print("ERREUR :", err.get("key"), "-", err.get("errorMessage"))
    for warn in last.get("warnings", []):
        print("AVERTISSEMENT :", warn.get("key"), "-", warn.get("message"))


def delete(blob_name: str) -> None:
    blob_container().delete_blob(blob_name)
    print(f"{blob_name} supprimé (soft delete). Relance l'indexer pour qu'il le retire de l'index :")
    print("  python -m documind.ingest setup")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline Azure AI Search")
    parser.add_argument("command", choices=["upload", "setup", "status", "delete"])
    parser.add_argument("name", nargs="?", help="nom du blob (pour delete)")
    args = parser.parse_args()

    if args.command == "delete":
        if not args.name:
            parser.error("delete a besoin d'un nom de fichier")
        delete(args.name)
    else:
        {"upload": upload, "setup": setup, "status": status}[args.command]()


if __name__ == "__main__":
    main()