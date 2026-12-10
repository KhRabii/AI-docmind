"""Extraction functions for processing documents."""
import argparse
from pathlib import Path

from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeResult

from .auth import credential
from .config import settings

INVOICE_FIELDS = ["VendorName", "CustomerName", "InvoiceId", "InvoiceDate", "DueDate", "InvoiceTotal"]


def get_client() -> DocumentIntelligenceClient:
    return DocumentIntelligenceClient(endpoint=settings().services_endpoint, credential=credential())


def layout_to_markdown(path: Path, pages: str | None = None) -> str:
    with path.open("rb") as f:
        poller = get_client().begin_analyze_document(
            "prebuilt-layout", body=f, output_content_format="markdown", pages=pages,
        )
    result: AnalyzeResult = poller.result()
    print(f"Pages : {len(result.pages or [])} | Tableaux : {len(result.tables or [])}")
    return result.content


def extract_invoice(path: Path) -> dict:
    """Renvoie {champ: {"value": ..., "confidence": ...}}. N'affiche rien."""
    with path.open("rb") as f:
        poller = get_client().begin_analyze_document("prebuilt-invoice", body=f)
    result: AnalyzeResult = poller.result()

    if not result.documents:
        return {"error": "No invoice detected in this document."}

    fields = result.documents[0].fields or {}
    extracted = {}
    for name in INVOICE_FIELDS:
        field = fields.get(name)
        extracted[name] = {
            "value": field.content if field else None,
            "confidence": round(field.confidence, 2) if field and field.confidence is not None else None,
        }
    return extracted


def main() -> None:
    parser = argparse.ArgumentParser(description="Démos Document Intelligence")
    parser.add_argument("mode", choices=["layout", "invoice"])
    parser.add_argument("file", type=Path)
    parser.add_argument("--pages", default=None, help='Pages à analyser, ex. "1-2"')
    args = parser.parse_args()

    if args.mode == "layout":
        markdown = layout_to_markdown(args.file, args.pages)
        output = args.file.with_suffix(".md")
        output.write_text(markdown, encoding="utf-8")
        print(f"Markdown écrit dans {output}")
    else:
        data = extract_invoice(args.file)       # l'affichage est déplacé ici
        if "error" in data:
            print(data["error"])
            return
        for name, f in data.items():
            conf = f"{f['confidence']:.2f}" if f["confidence"] is not None else "-"
            print(f"{name:<14} {str(f['value']):<30} confiance={conf}")


if __name__ == "__main__":
    main()