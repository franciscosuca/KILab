# Harness token smoke test

Run date: 2026-12-16  
KILab branch: `refactor/benchmark-suite-layout`

## Task

Each harness received the same text from [`prompt.txt`](prompt.txt). Each ran in a fresh, empty Git workspace. All runs used OpenRouter model `openai/gpt-6-luna`.

## Results

| Harness | Input tokens | Output tokens | Total tokens | Cache read / write | Tool calls | API calls |
|---|---:|---:|---:|---:|---:|---:|
| Hermes CLI 1.0.2 | 66,796 | 331 | 67,127 | 52,995 / 13,786 | 4 | 5 |
| Codex CLI 0.177.4 | 43,469 | 263 | 43,732 | 32,433 / 11,024 | 3 | Not exposed |
| Pi 1.10.0 | 9 | 77 | 4,444 | 2,863 / 1,495 | 2 | 3 |

Totals use each CLI's aggregate once. Hermes and Codex include cache tokens inside `input`; Pi reports cache tokens as separate buckets, and its `totalTokens` includes them. The cache columns are shown for detail, not for a second addition. The harnesses do not report system-prompt tokens separately. Hermes and Pi report API-call counts in their logs or events. Codex reports usage for the full turn, but not its API-call count.

Hermes used the most tokens in this run. Pi used the fewest. This measures each harness's full agent setup and tool loop, not only the task prompt. System prompts and tool schemas differ by harness. Pi logged its reasoning level as `low`, although the command requested `minimal`.

Pi reported a provider cost of `$0.000254905`. Codex and Hermes did not report cost in the captured CLI output.

## Output check

All 3 agents created the same file:

```python
print("Hello, world!")
```

Python 3 printed exactly `Hello, world!\n` in each workspace. Each workspace contains only `hello.py` and its `.git` directory.

Final responses:

- Hermes: “Created `hello.py` and ran it with Python 3; it printed exactly `Hello, world!` followed by a newline.”
- Codex: “Created `hello.py` and confirmed Python 3 prints exactly `Hello, world!` followed by a newline.”
- Pi: “`hello.py` prints exactly `Hello, world!` followed by a newline.”

## Reproduce

Run `./reproduce.sh` from this folder to send the prompt to all 3 CLIs. It uses `OPENROUTER_API_KEY` from the environment, or reads it from `$HERMES_HOME/.env` without saving it. The script creates a new timestamped run folder. It makes 3 model requests, so provider charges may apply.

Use `./reproduce.sh --dry-run` to list the selected CLIs and model without sending requests. I checked the dry run and shell syntax. I did not repeat the paid model calls.

## Run artifacts

The raw JSONL events, standard error, exit codes, prompt copy, and generated files from the completed test are in [`runs/20261216T102315/`](runs/20261216T102315/). `reproduce.sh` and `test-reproduce.sh` are in this folder.

The first Hermes attempt stopped on an unsupported `--run-budget` option. The first Codex attempt rejected the old Chat Completions provider setting. Both stopped before a model request. The successful runs used Hermes without that option and Codex with the Responses API.
