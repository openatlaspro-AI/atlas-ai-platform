# ADR-0002: Single deployable modular monolith for Phase 1

**Status:** Accepted · **Date:** 2026-06-30

## Context

The full Atlas vision is a multi-service AI operating system. Phase 1 must prove
one vertical slice end-to-end with the least operational surface, while leaving a
clean path to services later.

## Decision

Ship Phase 1 as **one process, one deployable** — a modular monolith. Modules are
separated by the hexagon (domain / adapters / apps / workloads) rather than by
network boundaries. The gateway, orchestrator, retrieval, and eval all run
in-process.

## Rejected alternatives

- **Microservices now** (separate router, retrieval, eval, gateway services).
  Rejected: premature. It would add network hops, serialization, service
  discovery, and deployment complexity to prove a single workload — cost with no
  Phase-1 benefit, and harder to keep honest.
- **Serverless functions per step.** Cold starts and fragmented observability
  would fight the "one coherent Trace per task" goal.

## Migration seam

Because components already communicate through ports and pydantic models, a
Phase-2 split is mechanical: the `Retriever`/`LLM`/`Tool` ports become the
network boundaries. A port's method call is replaced by an HTTP/gRPC client
adapter with the same signature. The `Trace`/`Task`/`Citation` models are already
the wire contract. No domain change is required — only new adapters.

## Consequences

- (+) Fastest path to a runnable, testable, Dockerized slice.
- (+) One in-process span tree = one clean Trace, ideal for the eval receipts.
- (−) No independent scaling of components yet. Documented in ATLAS_VISION as the
  Phase-2/3 distribution step (Kafka/Ray, k8s).
