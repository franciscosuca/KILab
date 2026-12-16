# LLM router benchmark artifacts

This suite compares LLM routing scenarios with the same prompt tasks. It is separate from the Inspect AI suite at `benchmarks/inspect-ai/`.

The `prompt*` folders hold the generated application and test artifacts for each prompt and scenario. The main run plan and results table live in the Obsidian note `00_INBOX/LLM router test/README.md`. The LiteLLM-only test plan is in that note folder's `litellm-setup-maxTokens.md`.

Current and planned comparisons include local-only, cloud-only, Hermes mixture, context-size routing, task-type routing, embedding routing, and OmniRoute fallback. Run details and scores remain in the Obsidian note. This folder keeps benchmark code and outputs.

| Folder | Prompt and variant |
| --- | --- |
| `prompt1-review/` | Prompt 1: race-condition review and fix |
| `prompt2-local/` | Prompt 2: local-only build |
| `prompt2-cloud/` | Prompt 2: cloud-only build |
| `prompt2-mixture/` | Prompt 2: Hermes mixture |
| `prompt2-router/` | Prompt 2: LiteLLM router |
| `prompt3-final/` | Prompt 3: cloud and mixture results |
| `prompt3-router/` | Prompt 3: router result |

See the [benchmarks index](../README.md) for the other suite, Inspect AI.

---


| Folder | Prompt | Scenario | Source | Tests |
| --- | --- | --- | --- | --- |
| `prompt1-review` | 1 — debug long codebase | Review and lock fix (scenario 1–4 runs share this code) | `/Users/fco/.hermes/cache/scratch/review` | `test_pipeline_race.py` (2 passed) |
| `prompt2-local` | 2 — build from zero | 1 — local only | `/Users/fco/work/link-saver` | 7 passed |
| `prompt2-cloud` | 2 — build from zero | 2 — cloud only | `/Users/fco/link-saver` | 12 passed |
| `prompt2-mixture` | 2 — build from zero | 3 — Hermes mixture | `/Users/fco/.hermes/cache/scratch/linksaver` | 12 passed |
| `prompt2-router` | 2 — build from zero | 4 — router, automatic | `00_INBOX/LLM router test/logs/4-router/run-02/work/link-saver` | 12 passed |
| `prompt3-final` | 3 — full-stack blog | 2 cloud and 3 mixture | `/Users/fco/work/blogapp` | 15 passed |
| `prompt3-router` | 3 — full-stack blog | 4 — router, automatic | `00_INBOX/LLM router test/logs/4-router/run-03/work/blog` | 17 passed |

`prompt3-final` is one folder because the cloud and mixture runs both used `/Users/fco/work/blogapp`. The mixture run edited it last, so it holds the final version.

Scenario 4 for prompt 1 wrote the same `original.py` and `fixed.py` as this folder, so no separate copy exists.

## Refinements (this pass)

- `prompt1-review`: replaced `test_run.py` with `test_pipeline_race.py`. The old test used the default thread switch interval and passed on the buggy code, so it did not catch the bug. The new test lowers the switch interval. It requires the fixed version to count every record, and it requires the original version to undercount at least once in 10 rounds.
- `prompt1-review`: renamed `test_variant.py` to `variant_check.py`. It is a command-line script (`python3 variant_check.py original.py`), not a pytest file.
- `prompt1-review/race/files`: deleted. It held about 1,000 generated `.bin` files (7.8 MB) left over from stress runs. The probe scripts in `race/` are kept as history.
- Excluded `.venv`, `__pycache__`, `.pytest_cache`, `*.db`, and `.env` again, as in the first copy.

Test counts come from `pytest` in a clean Python 3.9 venv with fastapi 0.128, pytest 8.4, and httpx. The Docker run for scenario 4 was not used, because the agent sandbox could not start Docker.

## Race measurement (`variant_check.py`, 3,000 files, 100 bytes each)

| Version | Runs | Records lost per run |
| --- | --- | --- |
| `original.py` | 6 | 40 to 74 (every run undercounted) |
| `fixed.py` | 3 | 0 |

Run results live in `00_INBOX/LLM router test/README.md` and `logs/results.csv`.
