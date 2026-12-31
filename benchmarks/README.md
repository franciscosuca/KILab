# Benchmarks

This folder contains 2 separate benchmark suites. Each suite has its own methods, run files, and results.

| Suite | Purpose | Guide |
| --- | --- | --- |
| Inspect AI | Standard model evaluations, such as HumanEval, with results grouped by machine. | [Inspect AI guide](inspect-ai/README.md) |
| LLM router | Compare routing and fallback approaches across prompts. It includes the existing scenario runs and future LiteLLM and OmniRoute tests. | [LLM-router benchmark](llm-router/README.md) |

Do not mix results across the suites. They use different prompts, metrics, and run formats.
