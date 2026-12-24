---
date: 2026-12-24
type: benchmark-summary
suite: v3
track: local-core
status: complete
tags:
  - local-models
  - benchmark-v3
  - benchmark-results
---

# Local Model Benchmark v3 — Results

V3 is a local-core benchmark for loaded models on this Apple Silicon host. It measures visible task quality and runtime performance separately. Each result uses 3 temperature-zero attempts.

## Status

All requested runs are resolved. Seven completed run entries cover five exact model IDs. The current summary includes five runs. It excludes historical Qwen4 128K and Qwen3.6 65K runs; their separate notes and raw artifacts remain available.

| Result | Exact model ID | Quantization / backend | Loaded context | Quality mean / median | Median output speed | Median TTFT | Avg. output tokens per suite |
|---|---|---|---:|---:|---:|---:|---:|
| Muse 1.5 | `meta/muse-glimmer-1.5` | 4bit / MLX | 256,000 | 84.00 / 88.00 | 140.38 tok/s | 0.104 s | 6,033 |
| Inkling 2 | `thinkingmachines/inkling-2-mini` | NVFP4 / MLX | 256,000 | **100.00 / 100.00** | 172.01 tok/s | 0.089 s | 2,564 |
| Qwen4 35B A3B · 256K | `qwen4-35b-a3b` | IQ4_XS / GGUF | 256,000 | **100.00 / 100.00** | 50.98 tok/s | 0.217 s | 1,494 |
| Qwen3.6 distilled · 256K | `qwen3.6-35b-a3b-claude-4.7-opus-reasoning-distilled-mlx-oq4-mtp` | 4bit / MLX | 256,000 | 100.00 / 100.00 | 123.15 tok/s | 0.137 s | 1,271 |
| GPT-OSS 20B | `openai/gpt-oss-20b` | MXFP4 / MLX | 131,072 | 94.00 / 94.00 | 132.77 tok/s | 0.234 s | 931 |

“Median output speed” and “Median TTFT” are task-call medians from each saved run. Output-token totals are means across 3 full-suite attempts. Cold load was not measured for any run.

## Charts

### Quality and speed

!![Quality and speed](charts/quality-vs-speed.svg)

The Y value is mean weighted quality. The X value is median output speed. Bubble area follows mean output tokens for one full suite attempt. Numbered markers identify the five included runs. They do not show a composite rank. Inkling uses a corrected offline Seatbelt grade. Qwen4 256K passed all Seatbelt attempts.

### Output tokens by task

!![Output tokens by task](charts/tokens.svg)

Bars show mean reported output tokens per task across 3 attempts. The excluded Qwen3.6 65K run emitted the same per-task output-token counts as the included 256K run, but it does not appear in the chart. The excluded Qwen4 128K result is historical and does not appear in either chart.

## Grading corrections and provenance

- Inkling's original as-run quality was `80.00/100` per attempt. Its initial AST allowlist rejected a safe `lambda` sort key. The 3 stored code answers were regraded offline under the same Seatbelt sandbox. Each passed all 8 hidden cases. Corrected mean and median are `100.00/100`. No inference ran during regrading.
- Qwen4 128K's original as-run quality was `80.00/100` per attempt. Its initial alias check rejected a safe subscript scalar assignment. The 3 stored code answers were regraded offline under the same Seatbelt sandbox. Each passed all 8 hidden cases. Corrected mean and median are `100.00/100`. No inference ran during regrading. This historical run is excluded from the current summary. Qwen4 256K passed all 8 hidden cases during its three new Seatbelt attempts.
- Muse is a historical run from before the current Seatbelt isolation. A later offline Seatbelt regrade confirmed all 3 stored code answers passed 8/8. The original aggregate remains `84.00` mean and `88.00` median. No new Muse inference ran.
- Qwen3.6 65K (`65,536` loaded tokens) is excluded from the current summary table and charts. Its separate result note and raw artifacts remain as audit history. The included Qwen3.6 run uses `256,000` loaded tokens.
- Other listed scores are the stored run scores. No result uses v2 data.

## Method

- The local-core task set contains 8 tasks with weights that sum to 100.
- Each run uses 3 attempts at `temperature=0.0`.
- The runner checks the exact LM Studio API model ID, artifact metadata, and effective loaded context before inference. It refuses to load or unload models.
- Quality uses visible final content. Reasoning-only answers do not pass primary delivery. Performance is reported separately. V3 calculates no combined quality-speed score.
- The needle task uses the local model tokenizer when available. Run manifests preserve tokenizer and input-token details.
- Generated Python code runs under macOS Seatbelt with a restricted AST and builtins plus CPU, stack, file-size, open-file, and wall-time limits. Tests deny user-file reads, external writes, network, and subprocess access. macOS did not permit a useful `RLIMIT_AS` cap on this host.
- The v3 test suite passed 11 tests, including the Seatbelt and candidate-validation tests.

## Comparability and limitations

This is the KILab v3 local-core track only. It is not the HF-inspired agentic track. It is not an OpenEvals reproduction and makes no HF leaderboard equivalence claim. Results are not directly comparable with v2 because task handling, grading, context recording, and metrics differ. Three temperature-zero attempts provide limited runtime-repeat evidence, not broad sampling estimates. The 95% intervals are exploratory with `n=3`.

## Result notes and raw artifacts

Raw run artifacts (`results.json`, `manifest.json`, and `REPORT.md`) live in the Obsidian vault and are not included in this PR. The references below identify those vault records; they do not resolve inside this repository.


- Method and safety design
- Muse note · report · `runs/2026-12-24_121153/results.json` · `runs/2026-12-24_121153/manifest.json`
- Inkling note · corrected report · `runs/2026-12-24_130708/results-regraded.json` · original report · `runs/2026-12-24_130708/results.json` · `runs/2026-12-24_130708/manifest.json`
- Qwen4 256K current note · report · `runs/2026-12-24_140325/results.json` · `runs/2026-12-24_140325/manifest.json`
- Qwen4 128K historical note; excluded from current summary · corrected report · `runs/2026-12-24_132137/results-regraded.json` · original report · `runs/2026-12-24_132137/results.json` · `runs/2026-12-24_132137/manifest.json`
- Qwen3.6 65K note · report · `runs/2026-12-24_132928/results.json` · `runs/2026-12-24_132928/manifest.json`
- Qwen3.6 256K note · report · `runs/2026-12-24_133216/results.json` · `runs/2026-12-24_133216/manifest.json`
- GPT-OSS note · report · `runs/2026-12-24_133810/results.json` · `runs/2026-12-24_133810/manifest.json`
