"""Étape 7 - L'agent DocuMind : un seul agent, trois outils.

Usage :
    python -m documind.agent create     # crée (ou versionne) l'agent dans le projet Foundry
    python -m documind.agent chat       # discute avec l'agent

Outils :
- Azure AI Search (outil intégré) : exécuté par Foundry, via la connexion de projet "search"
- extract_invoice (function tool)  : exécuté par CE code (Document Intelligence, étape 3)
- analyze_contract (function tool) : exécuté par CE code (layout + structured outputs, étape 4b)

API Foundry actuelle (azure-ai-projects >= 2.0) :
    project.agents.create_version(...)                    -> agent versionné, stocké dans le projet
    openai.conversations.create()                         -> état multi-tour
    openai.responses.create(..., extra_body=agent_reference) -> exécute l'agent
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import (
    AISearchIndexResource,
    AzureAISearchQueryType,
    AzureAISearchTool,
    AzureAISearchToolResource,
    FunctionTool,
    PromptAgentDefinition,
)
from openai.types.responses.response_input_param import FunctionCallOutput

from .auth import credential
from .config import settings
from .contract_fields import extract_contract as analyze_contract
from .extract import extract_invoice

AGENT_NAME = "documind-agent"
DATA_DIR = Path("data")
MAX_TOOL_ROUNDS = 5  # garde-fou : nombre max d'allers-retours function_call -> output par question

INSTRUCTIONS = """You are DocuMind, an assistant for Contoso Outdoor employees.
Choose the right tool:
- Policy or product questions (HR, IT, travel, warranty): use the Azure AI Search tool, answer only
  from the retrieved documents and cite them.
- Questions about an invoice (amounts, dates, vendor): call extract_invoice.
- Questions about a contract (supplier, end date, risk): call analyze_contract.
Available files: invoice-fabrikam.pdf (invoice), supplier-contract.pdf (contract).
If no tool gives the answer, say you can't find it in the company documents.
If a field confidence is below 0.8, tell the user the value must be checked by a human.
Answer in the language of the question."""


# ---------- Function tools : le schéma que le MODÈLE voit ----------

def _file_tool(name: str, description: str) -> FunctionTool:
    return FunctionTool(
        name=name,
        description=description,  # le modèle choisit l'outil en lisant cette description
        parameters={
            "type": "object",
            "properties": {
                "file_name": {"type": "string", "description": "PDF file name, e.g. invoice-fabrikam.pdf"},
            },
            # TODO 1 : règles du mode strict (vues à l'étape 4b) -> quels champs sont obligatoires,
            # et faut-il autoriser des propriétés supplémentaires ?
            "required": ["file_name"],
            "additionalProperties": False,
        },
        strict=True,
    )


def build_tools(project: AIProjectClient) -> list:
    s = settings()
    connection = project.connections.get(s.search_connection_name)
    search_tool = AzureAISearchTool(
        azure_ai_search=AzureAISearchToolResource(
            indexes=[
                AISearchIndexResource(
                    project_connection_id=connection.id,
                    index_name=s.search_index,
                    query_type=AzureAISearchQueryType.VECTOR_SEMANTIC_HYBRID,
                    top_k=5,
                )
            ]
        )
    )
    return [
        search_tool,
        _file_tool("extract_invoice", "Extract fields (vendor, customer, dates, total) from an invoice PDF."),
        _file_tool("analyze_contract", "Extract supplier, end date, summary and risk level from a contract PDF."),
    ]


# ---------- Exécution locale des function tools ----------

def _safe_path(file_name: str) -> Path:
    """Les arguments viennent du MODÈLE : on ne leur fait pas confiance."""
    path = (DATA_DIR / Path(file_name).name).resolve()  # .name supprime tout chemin ("../../.env")
    if path.suffix.lower() != ".pdf" or not path.exists():
        raise ValueError(f"Unknown document: {file_name}")
    return path


TOOL_FUNCTIONS = {
    "extract_invoice": lambda args: extract_invoice(_safe_path(args["file_name"])),
    "analyze_contract": lambda args: analyze_contract(_safe_path(args["file_name"])),
}


def run_tool(name: str, arguments: str) -> str:
    print(f"  [outil] {name}({arguments})")
    try:
        # TODO 4 : `arguments` est une CHAÎNE JSON produite par le modèle -> la convertir en dict
        args = json.loads(arguments)
        result = TOOL_FUNCTIONS[name](args)
        return json.dumps(result, ensure_ascii=False, default=str)
    except Exception as exc:  # on renvoie l'erreur AU MODÈLE au lieu de faire planter l'appli
        return json.dumps({"error": str(exc)})


# ---------- Agent ----------

def project_client() -> AIProjectClient:
    return AIProjectClient(endpoint=settings().project_endpoint, credential=credential())


def create_agent() -> None:
    with project_client() as project:
        agent = project.agents.create_version(
            agent_name=AGENT_NAME,
            definition=PromptAgentDefinition(
                # TODO 5 : nom du déploiement de chat (toujours le même piège)
                model=settings().chat_deployment,
                instructions=INSTRUCTIONS,
                tools=build_tools(project),
            ),
        )
        print(f"Agent '{agent.name}' version {agent.version} créé.")


def ask(openai, conversation_id: str, question: str) -> str:
    agent_ref = {"agent_reference": {"name": AGENT_NAME, "type": "agent_reference"}}
    response = openai.responses.create(conversation=conversation_id, input=question, extra_body=agent_ref)

    for _ in range(MAX_TOOL_ROUNDS):
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            break  # plus de demande d'outil : la réponse finale est prête
        outputs = [
            FunctionCallOutput(
                type="function_call_output",
                call_id=item.call_id,
                output=run_tool(item.name, item.arguments),
            )
            for item in calls
        ]
        response = openai.responses.create(conversation=conversation_id, input=outputs, extra_body=agent_ref)

    _print_search_citations(response)
    return response.output_text


def _print_search_citations(response) -> None:
    """Citations renvoyées par l'outil Azure AI Search (annotations url_citation)."""
    seen = set()
    for item in response.output or []:
        for part in getattr(item, "content", None) or []:
            for ann in getattr(part, "annotations", None) or []:
                title = getattr(ann, "title", None) or getattr(ann, "url", None)
                if title and title not in seen:
                    seen.add(title)
                    print(f"  [source] {title}")


def chat() -> None:
    with project_client() as project, project.get_openai_client() as openai:
        conversation = openai.conversations.create()
        print("DocuMind - tape 'exit' pour quitter.")
        while (question := input("\nToi : ").strip()).lower() not in {"exit", "quit", ""}:
            print(f"\nDocuMind : {ask(openai, conversation.id, question)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="DocuMind Foundry agent")
    parser.add_argument("cmd", choices=["create", "chat"])
    args = parser.parse_args()
    create_agent() if args.cmd == "create" else chat()


if __name__ == "__main__":
    main()