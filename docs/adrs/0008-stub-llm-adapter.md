# ADR-0008: A deterministic stub LLM adapter as the default for CI/tests/demo

**Status:** Accepted · **Date:** 2026-06-30

## Context

Tests and CI must be fast, free, network-free, and reproducible. But the platform
is an LLM system — most of its behavior only exists when *some* model answers.
Mocking at every call site would be brittle and wouldn't exercise the real
orchestration/retrieval/guard/eval code paths.

## Decision

Ship a `StubLLM` that satisfies the `LLM` port exactly like `OpenAILLM`, and make
it the **default provider**. It synthesizes deterministically by extracting the
strongest evidence lines from the prompt (so groundedness behaves realistically),
and produces deterministic hashed bag-of-words embeddings (so dense retrieval has
signal offline). Token accounting is derived from text length; cost is $0.

## Rejected alternatives

- **Mock the LLM per test with `unittest.mock`.** Couples tests to call internals,
  doesn't run the real end-to-end path, and each test re-invents the fake.
- **Record/replay real API responses (VCR-style cassettes).** Cassettes rot,
  bloat the repo, and still require a key to (re)record. Non-deterministic across
  model updates.
- **Require an API key in CI.** Slow, costs money, flaky, and blocks external
  contributors. Fails the "network-free CI" requirement.

## Consequences

- (+) The full slice — including the integration test — runs offline and
  deterministically; 57 tests, no network, sub-second.
- (+) The same core code runs under the stub and under OpenAI, so CI genuinely
  covers production logic; only the injected adapter differs.
- (+) `results/` receipts are labeled with the provider, so stub numbers are never
  mistaken for a model-quality claim.
- (−) The stub is not a language model — its answers are extractive, so it can't
  validate genuine generation quality. That's the job of the real OpenAI eval run,
  which is committed alongside.
