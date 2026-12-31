# Phase 2 router copy and test evidence

This directory contains a source copy of the local `@yeliu84/pi-model-router@0.6.1` project. The router files, tests, and package documentation are preserved here. No files under `~/.pi/agent/` were changed. Generated dependencies, local test-agent configuration, and secrets are not included.

## Phase 2 changes

- `extensions/bionic-classifier.ts` calls local Bionic native chat at `http://localhost:1235/api/v1/chat` with the frozen 1.4.3 system prompt, model instance `qwen3.5-2b`, reasoning off, temperature 0, no streaming, and no storage. It wraps the user request as data to classify rather than a question to answer. Invalid label text gets one retry within the same 5-second deadline; persistent invalid output, wrong model, malformed responses, HTTP errors, timeout, cancellation, and oversized input still fail closed.
- `extensions/provider.ts` invokes the Bionic classifier for fresh automatic routes configured with `classifierModel.model: "bionic/qwen3.5-2b"`. Classifier errors throw before any answer-model lookup. Tool continuations keep the prior target. The low tier retries Luna only when the failed primary Muse error explicitly indicates unavailability; other Muse errors retain Muse.
- `extensions/routing.ts` builds the tier decision directly from the Qwen label instead of using keyword or built-in classifier decisions. After selection, the provider payload updates the router-owned model section with the actual physical model identity when its model id matches the selected target; user messages are not changed.

## Tests

Install the package dependencies in this directory, then run:

```sh
bun test tests
node tests/manual-bypass.mjs
```

Evidence from the repository import on 2026-12-31:

- `bun test model-router/tests`: 26 passed, 0 failed. This covered the Bionic classifier and routing integration suites.
- The first Bun test run failed because `@earendil-works/pi-ai` was unavailable. After installing package dependencies with `npm install --no-save --no-package-lock --ignore-scripts`, the suite passed.
- `npm test` failed before running tests because the test files import `bun:test`, which Vitest cannot resolve. Use Bun for this test suite.
- `node model-router/tests/manual-bypass.mjs`: passed. Pi returned the mock answer, made one answer-provider call, and made zero classifier calls.
- No real local Bionic request was run during this repository import.

The manual bypass test uses the router under this directory. The private test `models.json` described in the original local notes is not included. Do not use any private test configuration for live sessions.

## Limits

The identity section is best-effort: only supported system/developer payload shapes and a matching target id are rewritten, and a model can still produce an incorrect answer. The Qwen prompt framing is not a security boundary and cannot guarantee correct classification for every input. Earlier memory estimates did not verify Muse's effective context or runtime memory at 262,144 tokens; a later check showed Muse loaded with that configured context, but no stress or two-slot test was done.
