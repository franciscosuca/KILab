# Local Model Benchmark v3

This folder contains the v3 local-core runner and static tests. It does not import or modify v2. See [results and methodology](RESULTS.md).

## Run the static checks

```sh
python3 -m unittest discover -s benchmarks/model-evals/v3/tests -v
python3 -m py_compile benchmarks/model-evals/v3/scripts/bench3.py
```

These checks do not call a model.

## Run one model

The runner checks the exact API ID, loaded state, selected variant, quantization, and local artifact. It does not load or unload models. It sends requests only to the requested model ID. Use `--list` to inspect availability without inference.

```sh
python3 benchmarks/model-evals/v3/scripts/bench3.py --list --model meta/muse-glimmer-1.5
```

For needle placement by the model's tokenizer, install the optional Python package in a temporary target, then pass the local tokenizer file:

```sh
uv pip install --python "$(command -v python3)" --target /tmp/bench3-tokenizers tokenizers
PYTHONPATH=/tmp/bench3-tokenizers python3 benchmarks/model-evals/v3/scripts/bench3.py \
  --model meta/muse-glimmer-1.5 --attempts 3 \
  --tokenizer "$HOME/.lmstudio/models/lmstudio-community/Muse-Glimmer-1.5-30B-MLX-4bit/tokenizer.json"
```

Without the optional package, the script places the needle at the filler-word midpoint and records that basis. It records server-reported input token counts either way.

The runner writes `manifest.json`, `results.json`, and `REPORT.md` to the Obsidian v3 `runs/<run-id>/` folder by default. `--out` can select another output folder. Do not edit global Pi or LM Studio settings for a run.

## Generated-code isolation

The code grader requires macOS `sandbox-exec`. It runs generated Python under a custom Seatbelt profile. The profile denies reads from user and mounted-volume paths, writes outside the temporary grader directory, network access, process creation, and Mach service lookup. The runner also restricts Python syntax and builtins. The grader skips reasoning-channel code.

The grader applies CPU, stack, file-size, open-file, and wall-time limits. macOS does not accept a useful `RLIMIT_AS` cap for this Python process. The syntax allowlist also rejects unbounded loops and very large integer constants. If the Seatbelt launcher is unavailable, the code grader refuses to run.

## Scope

- Implemented: 8-task local-core track, weighted quality, separate performance metrics, repeats, visible-answer grading, exact artifact binding, effective loaded-context check, OS-level code isolation, and static/adversarial tests.
- Not implemented: bounded HF-inspired agentic track. No OpenEvals comparability claim is made.
- No default combined quality-speed score is produced.
