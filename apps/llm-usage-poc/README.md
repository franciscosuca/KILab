# Local LLM usage · PoC

One page for token use on this Mac. No dependencies beyond Python 3.9 or later. It does not change Hermes, oMLX, routing, or model settings.

```sh
cd ~/workspaces/KILab/apps/llm-usage-poc
python3 app.py --serve
```

Open [http://127.0.0.1:8766/](http://127.0.0.1:8766/). **Refresh** reads the current sources on demand. Press Ctrl-C to stop. For a snapshot with no server, run `python3 app.py` and open `dashboard.html`. Run the command again to refresh that file. Keep the generated file private: it shows model names, session IDs, timestamps, and usage, but never prompt text, responses, or API keys.

To show OpenRouter spend separately, add `--openrouter`. This reads `OPENROUTER_API_KEY` from the environment only and sends it only to OpenRouter's key-metadata endpoint. OpenRouter returns credit usage for the whole key, including other machines. The page does not add it to this Mac's totals and does not use it for model or prompt attribution. No network request by default.

## Architecture

```mermaid
flowchart LR
  O["omlx log<br/>model, tokens, time"] --> C["Collector<br/>usage.py"]
  H["Hermes session_model_usage<br/>profile databases"] --> C
  T["MoA traces<br/>model and token accounting"] --> C
  P["Optional: OpenRouter /api/v1/key<br/>environment key only"] --> C
  C --> F["One flat snapshot<br/>tokens by model and day"]
  F --> D["Dashboard<br/>local page on 127.0.0.1:8766"]
  D --> You["You"]
```

- **Collector** (`usage.py`, with `app.py`) reads oMLX logs, each Hermes profile's `session_model_usage`, and MoA traces. It writes one snapshot and never writes to the sources.
- **Dashboard** (`dashboard.template.html` → `dashboard.html`) shows per-model totals, a local-versus-cloud share, and each recorded MoA run by prompt. The browser stays local.
- **OpenRouter** is the only network read. It adds key-wide credit totals, never local attribution.

## What the page counts

- **Models:** provider and exact recorded model ID, with local, cloud, or unclassified execution. A routing alias is not an exact upstream model; it stays unclassified when Hermes does not record the route.
- **oMLX:** local chat completions from current and rotated text logs. These log lines do not separate cache reads. If a Hermes oMLX row overlaps an oMLX log day for the same model, the page prefers the log and omits that row. This avoids double counting but can undercount around log rotation. Other local providers use Hermes counters.
- **Hermes:** read-only `session_model_usage` from the default and named profiles. A row is a cumulative counter, not daily usage. An exact-day filter includes only rows contained in that day and reports rows it cannot split.
- **MoA:** for each recorded trace, show references and the aggregator by model. This Hermes version folds reference tokens into its call log. The collector matches the trace to the nearest unambiguous MoA call for the same session and preset, groups later calls until the next boundary, and subtracts recorded reference tokens. It never guesses when the match is missing, ambiguous, or negative. Old or rotated logs can leave a split incomplete; an untraced or multi-day remainder stays unclassified. Prompt numbers are message positions, not prompt text.
- **Local share is not savings.** Enter cloud tokens from a cloud-only run of the same task to see cloud tokens avoided or added. That does not show that total token use or cost fell. Compare runs of comparable quality.

`HERMES_HOME` and `OMLX_LOG_DIR` can override source locations. To record future MoA traces, see [Mixture of Agents](https://hermes-agent.nousresearch.com/docs/user-guide/features/mixture-of-agents). Traces can contain full prompts and outputs; this PoC does not enable tracing or change its privacy settings.
