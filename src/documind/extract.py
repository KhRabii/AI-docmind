"""Extraction functions for processing documents."""
import argparse
from pathlib import Path

from azure.ai.documentintelligence import DocumentIntelligenceClient

from .auth import credential
from .config import settings


def get_client() -> "DocumentIntelligenceClient":
    return DocumentIntelligenceClient(
        endpoint=settings().services_endpoint,
        credential=credential(),
    )

def layout_to_markdown(path: Path, pages: str | None = None) -> str:
    with path.open("rb") as f:
        poller = get_client().begin_analyze_document(
            "prebuilt-layout",
            body=f,
            output_content_format="markdown",
            pages=pages,
        )
    result: AnalyzeResult = poller.result()
    print(f"Pages : {len(result.pages or [])} | Tableaux : {len(result.tables or [])}")
    return result.content


def extract_invoice(path: Path) -> None:
    with path.open("rb") as f:
        poller = get_client().begin_analyze_document("prebuilt-invoice", body=f)
    result: AnalyzeResult = poller.result()

    if not result.documents:
        print("Aucune facture détectée.")
        return

    fields = result.documents[0].fields or {}
    for name in ["VendorName", "CustomerName", "InvoiceId", "InvoiceDate", "DueDate", "InvoiceTotal"]:
        field = fields.get(name)
        if field:
            print(f"{name:<14} {field.content!s:<30} confiance={field.confidence:.2f}")
        else:
            print(f"{name:<14} (non trouvé)")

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
        extract_invoice(args.file)

if __name__ == "__main__":
    main()