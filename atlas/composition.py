"""Composition root — the only place adapters meet the domain.

Builds a fully wired Orchestrator from Settings, selecting the stub or OpenAI
LLM. Everything downstream depends on ports, so this is the single seam where
concrete adapters are chosen (dependency injection by hand, no magic).
"""

from __future__ import annotations

from atlas.adapters.llm.stub_llm import StubLLM
from atlas.adapters.retrieval.bm25 import BM25Retriever
from atlas.adapters.retrieval.dense import DenseRetriever
from atlas.adapters.retrieval.hybrid import HybridRetriever
from atlas.adapters.retrieval.sql import SQLRetriever
from atlas.config import Settings, get_settings
from atlas.domain.evaluator import GroundednessEvaluator
from atlas.domain.guardrails import Guardrails
from atlas.domain.model_router import ModelPolicy, ModelRouter
from atlas.domain.orchestrator import Orchestrator
from atlas.domain.ports import LLM
from atlas.workloads.freight_ops import FreightOpsWorkload


def build_llm(settings: Settings) -> LLM:
    if settings.llm_provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("ATLAS_LLM_PROVIDER=openai but ATLAS_OPENAI_API_KEY is empty")
        from atlas.adapters.llm.openai_llm import OpenAILLM  # lazy: keep openai out of CI import

        return OpenAILLM(settings.openai_api_key)
    return StubLLM()


def build_orchestrator(settings: Settings | None = None) -> Orchestrator:
    settings = settings or get_settings()
    llm = build_llm(settings)
    use_real = settings.llm_provider == "openai"

    dense = DenseRetriever(llm, settings.docs_path, settings.embed_model)
    bm25 = BM25Retriever(settings.docs_path)
    hybrid = HybridRetriever(dense, bm25)
    sql = SQLRetriever(
        llm, settings.warehouse_path, settings.model_cheap, use_llm_sql=use_real
    )
    workload = FreightOpsWorkload(hybrid, sql)

    policy = ModelPolicy(
        cheap_model=settings.model_cheap,
        strong_model=settings.model_strong,
        fallback_chain=(settings.model_strong, settings.model_cheap),
    )
    router = ModelRouter(llm, policy)

    return Orchestrator(
        router=router,
        workload=workload,
        guardrails=Guardrails(),
        evaluator=GroundednessEvaluator(),
        retrieval_k=settings.retrieval_k,
        max_retries=settings.max_retries,
    )
