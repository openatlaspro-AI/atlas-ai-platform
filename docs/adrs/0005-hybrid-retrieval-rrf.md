# ADR-0005: Hybrid retrieval (dense + BM25) fused with Reciprocal Rank Fusion

**Status:** Accepted · **Date:** 2026-06-30

## Context

Policy questions mix semantic paraphrase ("how is on-time defined?") with exact
lexical terms ("reefer", "PARS", "demurrage"). Dense embeddings handle the former;
BM25 handles the latter. Neither alone is robust across the eval set.

## Decision

Run both a `DenseRetriever` (embeddings) and a `BM25Retriever`, then fuse with
**Reciprocal Rank Fusion**: `score(d) = Σ_r 1/(k + rank_r(d))`, `k=60`. RRF is
rank-based, so it combines two retrievers with incomparable score scales without
tuning or normalization.

## Rejected alternatives

- **Dense only.** Misses exact-term/acronym matches; embeddings blur rare tokens.
- **BM25 only.** Misses paraphrase; brittle to vocabulary mismatch.
- **Weighted score fusion (α·dense + (1−α)·lexical).** Requires normalizing two
  different score distributions and tuning α — a hyperparameter we'd have to
  justify. RRF sidesteps this entirely and is a strong, well-cited default.
- **A cross-encoder reranker.** Higher quality but adds a model call per candidate
  and latency; deferred to Phase 2 as a rerank seam behind the `Retriever` port.

## Consequences

- (+) Retrieval hit-rate is 100% on the labeled set (real OpenAI run).
- (+) Works identically offline: the stub's deterministic hashed embeddings give
  dense a signal, so CI exercises the real fusion path.
- (−) No reranking yet; RRF can over-reward a doc that ranks middling in both
  lists. Acceptable at this corpus size; reranker is roadmapped.
