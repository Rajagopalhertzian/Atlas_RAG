# ADR-007: LLM Provider Comparison

## Status
Adopted (multi-provider)

## Date
2026-12-25

## Context
AtlasRAG supports multiple LLM providers via the model gateway. An experiment compared providers on quality-per-dollar to determine the optimal default provider.

## Decision
Adopt a multi-provider strategy: use the best provider per task type rather than a single default.

## Experiment Results (quality per $1k tokens)
- **Groq**: 15.6 quality/$ (quality=0.78, cost=$0.05/1k tokens, latency=400ms)
- **OpenAI**: 5.7 quality/$ (quality=0.85, cost=$0.15/1k tokens, latency=800ms)
- **Anthropic**: 10.4 quality/$ (quality=0.83, cost=$0.08/1k tokens, latency=700ms)
- **Ollama (local)**: ∞ quality/$ (quality=0.65, cost=$0.00/1k tokens, latency=1200ms)

## Rationale
Groq offers the best quality-per-dollar for high-throughput tasks. OpenAI has the highest absolute quality but at 3x the cost. Ollama is free but lowest quality. Recommendation: route simple queries to Groq, complex reasoning to OpenAI/Anthropic, and local dev to Ollama.

## Consequences
- Positive: Cost optimization (~60% savings vs OpenAI-only for simple queries)
- Negative: Multi-provider complexity, need for provider-specific error handling
- Multi-tenancy: Tenant can configure preferred provider in tenant settings

## Implementation
See `scripts/experiments/run_experiments.py` — `run_provider_comparison()`
