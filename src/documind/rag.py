from __future__ import annotations

import argparse
from dataclasses import dataclass

from azure.identity import get_bearer_token_provider
from azure.search.documents import SearchClient
from azure.search.documents.models import QueryType, VectorizableTextQuery
from openai import AzureOpenAI

from .auth import COGNITIVE_SERVICES_SCOPE, credential
from .config import settings

# Prompt d'ancrage (grounding) : 3 règles = sources uniquement, citations, repli si introuvable
SYSTEM_PROMPT = """You are DocuMind, an assistant for Contoso Outdoor employees.
Answer ONLY with information from the sources below.
Cite each fact with the source title in square brackets, for example [hr-remote-work-policy.pdf].
If the sources do not contain the answer, reply: "I can't find this in the company documents."
Answer in the language of the question.
"""

MIN_RERANKER_SCORE = 2.0

@dataclass
class Source:
    title: str
    chunk: str
    score: float | None


def search_client() -> SearchClient:
    s = settings()
    # Keyless : le SearchClient accepte directement un TokenCredential
    return SearchClient(endpoint=s.search_endpoint, index_name=s.search_index, credential=credential())


def retrieve(question: str, top: int = 5) -> list[Source]:
    results = search_client().search(
        search_text=question,
        vector_queries=[
            VectorizableTextQuery(text=question, k_nearest_neighbors=50, fields="text_vector"),
        ],
        query_type=QueryType.SEMANTIC,
        semantic_configuration_name="default",
        select=["title", "chunk"],
        top=top,
    )
    sources = [Source(r["title"], r["chunk"], r.get("@search.reranker_score")) for r in results]
    return [s for s in sources if s.score is None or s.score >= MIN_RERANKER_SCORE]


def build_context(sources: list[Source]) -> str:
    # Chaque passage est précédé de son titre, pour que le modèle puisse le citer
    return "\n\n".join(f"SOURCE: [{src.title}]\n{src.chunk}" for src in sources)


def chat_client() -> AzureOpenAI:
    return AzureOpenAI(
        azure_endpoint=settings().openai_endpoint,
        azure_ad_token_provider=get_bearer_token_provider(credential(), COGNITIVE_SERVICES_SCOPE),
        api_version="2024-10-21",
        max_retries=5,  # retries automatiques avec backoff sur HTTP 429
    )


def answer(question: str, show_sources: bool = False) -> str:
    sources = retrieve(question)
    if show_sources:
        for src in sources:
            print(f"--- {src.title}  (reranker={src.score})")
            print(src.chunk[:200].replace("\n", " "), "...\n")

    completion = chat_client().chat.completions.create(
        model=settings().chat_deployment,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT + "\nSources:\n" + build_context(sources)},
            {"role": "user", "content": question},
        ],
        temperature=0.2,
        max_tokens=500,
    )
    usage = completion.usage
    if usage:
        print(f"[tokens] in={usage.prompt_tokens} out={usage.completion_tokens}")
    return completion.choices[0].message.content or ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask DocuMind (manual RAG)")
    parser.add_argument("question")
    parser.add_argument("--show-sources", action="store_true", help="affiche les passages retrouvés")
    args = parser.parse_args()
    print(answer(args.question, args.show_sources))


if __name__ == "__main__":
    main()