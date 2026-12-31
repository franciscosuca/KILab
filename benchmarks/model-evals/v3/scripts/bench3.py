#!/usr/bin/env python3
"""Local Model Benchmark v3 core track. No v2 files are imported or changed."""

from __future__ import annotations

import argparse
import ast
import builtins
import datetime as dt
import hashlib
import html
import importlib.util
import json
import math
import os
import platform
import random
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASKS_FILE = HERE / "tasks_v3.json"
LMSTUDIO = "http://127.0.0.1:1234"
DEFAULT_MODEL = "meta/muse-glimmer-1.5"
DEFAULT_OUT = Path(
    "/Users/fco/Library/Mobile Documents/iCloud~md~obsidian/Documents/icloud"
    "/40_OPS/41_MODELS/42_BENCHMARKS/v3/runs"
)
TEMPERATURE = 0.0


def http_json(url: str, data: dict | None = None, timeout: float = 10.0) -> dict:
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode() or "{}")


def load_configured_context(model_id: str) -> int | None:
    path = Path.home() / ".lmstudio/.internal/user-concrete-model-default-config" / f"{model_id}.json"
    try:
        config = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    for field in config.get("load", {}).get("fields", []):
        if field.get("key") == "llm.load.contextLength":
            try:
                return int(field["value"])
            except (KeyError, TypeError, ValueError):
                return None
    return None


def select_lms_artifact(
    model_id: str,
    records: list[dict],
    models_root: Path | None = None,
    cache_records: list[dict] | None = None,
) -> dict:
    """Resolve one exact LM Studio model key to its selected local artifact."""
    matches = [item for item in records if item.get("modelKey") == model_id]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one exact `lms ls` record for {model_id!r}; found {len(matches)}")
    item = matches[0]
    path_value = item.get("path")
    if not isinstance(path_value, str) or not path_value:
        raise RuntimeError(f"LM Studio did not report an artifact path for {model_id!r}")
    root = models_root or (Path.home() / ".lmstudio/models")
    direct = Path(path_value)
    if not direct.is_absolute():
        direct = root / direct
    artifact_path = direct.resolve() if direct.exists() else None
    if artifact_path is None:
        cache_records = cache_records or []
        cache_matches = [record for record in cache_records if (
            record.get("indexedModelIdentifier") == model_id
            or record.get("originalIndexedModelIdentifier") == path_value
            or record.get("indexedModelIdentifier") == path_value
        )]
        quant = str((item.get("quantization") or {}).get("name") or "").casefold()
        cache_matches = [record for record in cache_matches
                         if str((record.get("quant") or {}).get("name") or "").casefold() == quant]
        paths = {str(record.get("concreteModelDirAbsolutePath")) for record in cache_matches
                 if record.get("concreteModelDirAbsolutePath")}
        if len(paths) != 1:
            raise RuntimeError(
                f"Cannot uniquely map exact model {model_id!r} to an on-disk artifact; found {len(paths)} cached paths"
            )
        artifact_path = Path(paths.pop()).resolve()
    if not artifact_path.exists():
        raise RuntimeError(f"Exact artifact for {model_id!r} is missing: {artifact_path}")
    variants = item.get("variants") or []
    selected_variant = item.get("selectedVariant")
    if len(variants) > 1 and not selected_variant:
        raise RuntimeError(f"Model {model_id!r} has multiple variants and no selected variant")
    return {
        "model_key": model_id,
        "display_name": item.get("displayName"),
        "publisher": item.get("publisher"),
        "relative_path": path_value,
        "absolute_path": str(artifact_path),
        "format": item.get("format"),
        "quantization": (item.get("quantization") or {}).get("name"),
        "selected_variant": selected_variant,
        "variants": variants,
    }


def read_lms_artifact(model_id: str) -> dict:
    cli = Path.home() / ".lmstudio/bin/lms"
    try:
        result = subprocess.run([str(cli), "ls", "--json"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Cannot inspect exact LM Studio artifacts: {type(exc).__name__}: {exc}") from exc
    if result.returncode:
        raise RuntimeError(f"`lms ls --json` failed: {result.stderr.strip()}")
    try:
        records = json.loads(result.stdout)
        cache_doc = json.loads((Path.home() / ".lmstudio/.internal/model-index-cache.json").read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot read exact LM Studio artifact index: {exc}") from exc
    return select_lms_artifact(model_id, records, cache_records=cache_doc.get("models", []))


def discover_exact(model_id: str) -> dict:
    """Require exact API and disk IDs; use effective loaded context."""
    data = http_json(f"{LMSTUDIO}/api/v0/models")
    matches = [m for m in data.get("data", []) if m.get("id") == model_id]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one exact LM Studio API ID for {model_id!r}; found {len(matches)}")
    model = matches[0]
    if model.get("state") != "loaded":
        raise RuntimeError(
            f"Model {model_id!r} is available but not loaded; v3 does not load or change models"
        )
    runtime_context = model.get("loaded_context_length")
    if not runtime_context:
        raise RuntimeError("LM Studio did not report loaded_context_length; refusing a guessed value")
    api_models = http_json(f"{LMSTUDIO}/v1/models").get("data", [])
    if sum(m.get("id") == model_id for m in api_models) != 1:
        raise RuntimeError(f"Expected one exact OpenAI-compatible model ID for {model_id!r}")
    artifact = read_lms_artifact(model_id)
    api_quant = str(model.get("quantization") or "").casefold()
    disk_quant = str(artifact.get("quantization") or "").casefold()
    if not api_quant or api_quant != disk_quant:
        raise RuntimeError(
            f"Loaded quantization {api_quant!r} does not match exact disk artifact {disk_quant!r}"
        )
    return {
        "model": model_id,
        "backend": "LM Studio",
        "api_base": LMSTUDIO,
        "state": model.get("state"),
        "arch": model.get("arch"),
        "format": model.get("compatibility_type"),
        "quantization": model.get("quantization"),
        "max_context_length": model.get("max_context_length"),
        "loaded_context_length": int(runtime_context),
        "configured_context_length": load_configured_context(model_id),
        "capabilities": model.get("capabilities", []),
        "artifact": artifact,
    }


def read_runtime_version() -> dict:
    cli = Path.home() / ".lmstudio/bin/lms"
    try:
        result = subprocess.run([str(cli), "--version"], capture_output=True, text=True, timeout=5)
        cli_info = (result.stdout or result.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        cli_info = f"unavailable: {type(exc).__name__}"
    app_version = "unknown"
    for app in (Path("/Applications/LM Studio.app"), Path.home() / "Applications/LM Studio.app"):
        info = app / "Contents/Info.plist"
        if info.exists():
            try:
                result = subprocess.run(
                    ["/usr/libexec/PlistBuddy", "-c", "Print :CFBundleShortVersionString", str(info)],
                    capture_output=True, text=True, timeout=5,
                )
                if result.returncode == 0:
                    app_version = result.stdout.strip()
                    break
            except (OSError, subprocess.TimeoutExpired):
                pass
    return {"lm_studio_app": app_version, "lms_cli": cli_info}


def machine_info() -> dict:
    def command(args: list[str]) -> str | None:
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=5)
            return result.stdout.strip() if result.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            return None

    return {
        "machine": platform.machine(),
        "processor": platform.processor() or None,
        "os": platform.platform(),
        "chip": command(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"]),
        "ram_bytes": command(["/usr/sbin/sysctl", "-n", "hw.memsize"]),
    }


def build_needle_prompt(prompt_tpl: str, filler_words: int, tokenizer_path: str | None) -> tuple[str, dict]:
    rng = random.Random(4417)
    vocab = (
        "the edge node logged a routine heartbeat and the queue depth stayed nominal while "
        "the scheduler advanced its cursor across the shard map and the replica caught up"
    ).split()
    line_width = 60
    lines = []
    while sum(len(line.split()) for line in lines) < filler_words:
        remaining = filler_words - sum(len(line.split()) for line in lines)
        lines.append(" ".join(rng.choice(vocab) for _ in range(min(line_width, remaining))) + ".")

    tokenizers = None
    if tokenizer_path:
        try:
            from tokenizers import Tokenizer  # optional, local-only dependency
            loaded = Tokenizer.from_file(tokenizer_path)
            tokenizers = loaded.compile() if hasattr(loaded, "compile") else loaded
        except (ImportError, OSError, ValueError):
            tokenizers = None

    candidates = []
    for cut in range(1, len(lines)):
        before = "\n".join(lines[:cut])
        after = "\n".join(lines[cut:])
        if tokenizers:
            left_n = len(tokenizers.encode(before, add_special_tokens=False).ids)
            right_n = len(tokenizers.encode(after, add_special_tokens=False).ids)
            basis = "local tokenizer midpoint"
            imbalance = abs(left_n - right_n)
        else:
            left_n = sum(len(line.split()) for line in lines[:cut])
            right_n = sum(len(line.split()) for line in lines[cut:])
            basis = "word midpoint (tokenizer package unavailable)"
            imbalance = abs(left_n - right_n)
        candidates.append((imbalance, cut, before, after, left_n, right_n, basis))
    if not candidates:
        raise ValueError("needle filler needs at least two lines")
    _, cut, before, after, left_n, right_n, basis = min(candidates)
    needle = "Maintenance window code: ZQ-4417-TANGO."
    doc = f"{before}\n{needle}\n{after}"
    expanded = prompt_tpl.replace("__NEEDLE_DOCUMENT__", doc)
    info = {
        "seed": 4417,
        "filler_words_requested": filler_words,
        "filler_words_actual": sum(len(line.split()) for line in lines),
        "filler_lines": len(lines),
        "needle_after_line": cut,
        "needle_position_basis": basis,
        "before_position_units": left_n,
        "after_position_units": right_n,
        "position_balance": min(left_n, right_n) / max(left_n, right_n),
        "filler_sha256": hashlib.sha256(doc.encode()).hexdigest(),
    }
    if info["position_balance"] < 0.85:
        raise AssertionError(f"needle placement is not central enough: {info['position_balance']:.3f}")
    return expanded, info


def numeric(text: str, spec: dict) -> tuple[float, str]:
    match = re.search(r"ANSWER:\s*(-?\d+(?:[.,]\d+)?)", text, re.I)
    value = float(match.group(1).replace(",", ".")) if match else None
    if value is None:
        return 0.0, "no parseable ANSWER line"
    ok = abs(value - spec["value"]) <= spec["tol"]
    return float(ok), f"got {value} want {spec['value']}±{spec['tol']}"


def code_block(text: str) -> str:
    blocks = re.findall(r"```(?:python)?\s*(.*?)```", text, re.S)
    return (blocks[0] if blocks else text).replace("```", "").strip()


SAFE_CODE_CALLS = {
    "abs", "all", "any", "bool", "dict", "enumerate", "float", "int", "isinstance",
    "len", "list", "max", "min", "range", "reversed", "round", "set", "sorted",
    "str", "sum", "tuple", "zip",
}
SAFE_CODE_METHODS = {"append", "extend", "sort", "copy", "get", "pop", "count", "index"}
SAFE_CODE_NODES = tuple(getattr(ast, name) for name in (
    "Module", "FunctionDef", "Lambda", "arguments", "arg", "Return", "Expr", "Constant", "Assign",
    "AnnAssign", "AugAssign", "If", "For", "While", "Break", "Continue", "Pass", "Name",
    "Load", "Store", "List", "Tuple", "Set", "Dict", "UnaryOp", "BoolOp",
    "Compare", "Subscript", "Slice", "Call", "Attribute", "IfExp", "ListComp", "SetComp", "DictComp",
    "GeneratorExp", "comprehension", "keyword", "UAdd", "USub", "Not", "And", "Or", "Eq", "NotEq", "Lt", "LtE",
    "Gt", "GtE", "In", "NotIn", "Is", "IsNot",
))


def validate_candidate_code(code: str, entry: str) -> str | None:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"syntax error: {exc.msg}"
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == entry]
    other = [node for node in tree.body if not (
        isinstance(node, ast.FunctionDef) and node.name == entry
    ) and not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
              and isinstance(node.value.value, str))]
    if len(functions) != 1 or other:
        return f"expected only function `{entry}` and an optional docstring"
    if functions[0].decorator_list or functions[0].returns or functions[0].type_comment:
        return "function decorators and annotations are not allowed"
    if any(isinstance(node, ast.While) for node in ast.walk(tree)):
        return "unbounded while loops are not allowed"
    if sum(isinstance(node, ast.FunctionDef) for node in ast.walk(tree)) != 1:
        return "nested functions are not allowed"
    nodes = list(ast.walk(tree))
    if len(nodes) > 2000:
        return "candidate syntax exceeds 2000 AST nodes"
    if any(isinstance(node, ast.Constant) and isinstance(node.value, int) and abs(node.value) > 1_000_000
           for node in nodes):
        return "integer constants above 1000000 are not allowed"
    if any(isinstance(node, ast.Constant) and isinstance(node.value, str) for node in nodes):
        return "string literals inside generated functions are not allowed"
    if any(isinstance(node, ast.IfExp) for node in nodes):
        return "conditional expressions are not allowed"
    if any(isinstance(node, ast.Assign) and isinstance(node.value, ast.Name)
           and any(isinstance(target, ast.Name) for target in node.targets) for node in nodes):
        return "direct container aliases are not allowed"
    if any(isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
           and isinstance(node.value, ast.Name) for node in nodes):
        return "direct container aliases are not allowed"
    iter_names = {node.iter.id for node in nodes if isinstance(node, ast.For) and isinstance(node.iter, ast.Name)}
    if any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
           and isinstance(node.func.value, ast.Name) and node.func.value.id in iter_names
           and node.func.attr in {"append", "extend", "insert", "pop", "remove", "clear", "sort"}
           for node in nodes):
        return "a loop cannot mutate its own iterable"
    for node in ast.walk(tree):
        if not isinstance(node, SAFE_CODE_NODES):
            return f"disallowed syntax: {type(node).__name__}"
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            return "private names are not allowed"
        if isinstance(node, ast.Attribute) and (
            node.attr not in SAFE_CODE_METHODS or not isinstance(node.value, ast.Name)
            or node.value.id.startswith("_")
        ):
            return "only approved builtin container methods are allowed"
        if isinstance(node, ast.Call):
            builtin_call = isinstance(node.func, ast.Name) and node.func.id in SAFE_CODE_CALLS
            method_call = isinstance(node.func, ast.Attribute) and node.func.attr in SAFE_CODE_METHODS
            if not (builtin_call or method_call):
                return "only approved builtin and container calls are allowed"
    return None


def resource_limits() -> None:
    limits = (
        (resource.RLIMIT_CPU, (2, 2)),
        (resource.RLIMIT_STACK, (16 * 1024 * 1024, 32 * 1024 * 1024)),
        (resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024)),
        (resource.RLIMIT_NOFILE, (32, 32)),
        (resource.RLIMIT_CORE, (0, 0)),
    )
    for kind, value in limits:
        resource.setrlimit(kind, value)


def sandbox_profile(temp_dir: Path) -> str:
    """Seatbelt profile: no home/volume reads, no external writes, sockets, or child processes."""
    python_exec = Path(sys.executable).resolve()
    python_app = python_exec.parent.parent / "Resources/Python.app/Contents/MacOS/Python"
    if not shutil.which("sandbox-exec") or not python_exec.exists() or not python_app.exists():
        raise RuntimeError("macOS sandbox-exec or its Python interpreter paths are unavailable")
    temp = json.dumps(str(temp_dir.resolve()))
    exec_paths = [json.dumps(str(p)) for p in (python_exec, python_app)]
    return "\n".join([
        "(version 1)",
        "(allow default)",
        '(deny file-read* (subpath "/Users"))',
        '(deny file-read* (subpath "/System/Volumes/Data/Users"))',
        '(deny file-read* (subpath "/Volumes"))',
        '(deny file-read* (subpath "/private/var"))',
        f"(allow file-read* (subpath {temp}))",
        "(deny file-write*)",
        f"(allow file-write* (subpath {temp}))",
        "(deny network*)",
        "(deny process-fork)",
        "(deny process-exec)",
        *(f"(allow process-exec (literal {path}))" for path in exec_paths),
        "(deny mach-lookup)",
    ]) + "\n"


def run_sandboxed_script(script_path: Path, temp_dir: Path, timeout: float = 5.0) -> subprocess.CompletedProcess:
    if platform.system() != "Darwin":
        raise RuntimeError("v3 code grading requires the tested macOS Seatbelt sandbox")
    sandbox_exec = shutil.which("sandbox-exec")
    if not sandbox_exec:
        raise RuntimeError("sandbox-exec is unavailable; refusing to execute generated code")
    profile_path = temp_dir / "seatbelt.sb"
    profile_path.write_text(sandbox_profile(temp_dir))
    command = [sandbox_exec, "-f", str(profile_path), sys.executable, "-I", "-B", str(script_path)]
    env = {"HOME": str(temp_dir), "TMPDIR": str(temp_dir), "PATH": "/usr/bin:/bin", "LC_ALL": "C"}
    return subprocess.run(
        command, cwd=temp_dir, env=env, capture_output=True, text=True, timeout=timeout,
        start_new_session=True, preexec_fn=resource_limits,
    )


def grade_code(text: str, spec: dict) -> tuple[float, str]:
    code = code_block(text)
    invalid = validate_candidate_code(code, spec["entry"])
    if invalid:
        return 0.0, f"candidate rejected: {invalid}"
    harness = "\n".join([
        "import builtins as _builtins",
        "import json",
        f"candidate = {code!r}",
        f"cases = {spec['cases']!r}",
        f"entry_name = {spec['entry']!r}",
        "safe_names = " + repr(sorted(SAFE_CODE_CALLS)),
        "def bounded_range(*args):",
        "    value = _builtins.range(*args)",
        "    if len(value) > 1000: raise ValueError('range limit exceeded')",
        "    return value",
        "safe = {name: getattr(_builtins, name) for name in safe_names}",
        "safe['range'] = bounded_range",
        "namespace = {'__builtins__': safe}",
        "exec(compile(candidate, '<generated-code>', 'exec'), namespace, namespace)",
        "entry = namespace[entry_name]",
        "verdicts = []",
        "for inp, expected in cases:",
        "    try:",
        "        got = entry(inp)",
        "        norm = [list(x) if isinstance(x, (tuple, list)) else x for x in (got or [])]",
        "        verdicts.append('pass' if norm == expected else 'fail')",
        "    except Exception as exc:",
        "        verdicts.append('error:' + type(exc).__name__)",
        "print(json.dumps(verdicts))",
    ])
    with tempfile.TemporaryDirectory(prefix="bench3-code-") as temp:
        td = Path(temp)
        script = td / "grader.py"
        script.write_text(harness)
        try:
            run = run_sandboxed_script(script, td)
        except subprocess.TimeoutExpired:
            return 0.0, "candidate exceeded 5 s sandbox wall limit"
        except Exception as exc:
            return 0.0, f"OS sandbox refused/unavailable: {type(exc).__name__}: {exc}"
    if run.returncode:
        return 0.0, f"sandboxed grader failed (exit {run.returncode})"
    try:
        verdicts = json.loads(run.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return 0.0, "sandboxed grader produced no verdict"
    passed = sum(v == "pass" for v in verdicts)
    return passed / len(verdicts), f"{passed}/{len(verdicts)} hidden cases pass (Seatbelt sandbox)"


def grade_json(text: str) -> tuple[float, str]:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return 0.0, "no JSON object found"
    try:
        obj = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        return 0.0, f"invalid JSON: {exc.msg}"
    weights = obj.get("weights") if isinstance(obj.get("weights"), dict) else {}
    try:
        weights_ok = set(weights) == {"a", "b", "c"} and abs(sum(float(x) for x in weights.values()) - 100) < 0.01
    except (TypeError, ValueError):
        weights_ok = False
    checks = [
        set(obj) == {"title", "tags", "weights", "reviewer", "version"},
        isinstance(obj.get("title"), str) and 3 <= len(obj["title"].split()) <= 5,
        isinstance(obj.get("tags"), list) and len(obj["tags"]) == 3
        and all(isinstance(t, str) and t.islower() for t in obj["tags"])
        and len(set(obj["tags"])) == 3,
        weights_ok,
        obj.get("reviewer", "missing") is None,
        isinstance(obj.get("version"), str) and re.fullmatch(r"v\d+\.\d+", obj["version"]) is not None,
    ]
    passed = sum(bool(check) for check in checks)
    return passed / len(checks), f"{passed}/{len(checks)} constraints"


def grade_qa(text: str, spec: dict) -> tuple[float, str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    answers = []
    for item in spec["items"]:
        number = re.sub(r"\D", "", item["line"])
        pattern = re.compile(rf"^\s*(?:[QA]?\s*{number})\s*[:.)\-]\s*(.*)$", re.I)
        hit = next((m.group(1) for line in lines if (m := pattern.match(line))), "")
        answers.append(hit)
    if not any(answers):
        answers = (lines + [""] * len(spec["items"]))[:len(spec["items"])]
    passed, detail = 0, []
    for item, answer in zip(spec["items"], answers):
        low = answer.lower()
        ok = ("not stated" in low) if item["kind"] == "abstain" else any(x.lower() in low for x in item["expect"])
        passed += int(ok)
        detail.append(f"{item['line']}: {'ok' if ok else 'wrong'}")
    return passed / len(spec["items"]), "; ".join(detail)


def grade_exact(text: str, spec: dict) -> tuple[float, str]:
    found = spec["value"].casefold() in text.casefold()
    return float(found), f"{'found' if found else 'missing'} {spec['value']}"


def grade_toolcall(text: str, spec: dict) -> tuple[float, str]:
    cleaned = re.sub(r"<\|[^|]*\|>", " ", text)
    match = re.search(r"\[.*?\]|\{.*\}", cleaned, re.S)
    if not match:
        return 0.0, "no JSON found"
    try:
        got = json.loads(match.group(0))
    except json.JSONDecodeError:
        return 0.0, "invalid JSON"
    if isinstance(got, dict):
        for key in ("calls", "tool_calls", "tools", "actions"):
            if isinstance(got.get(key), list):
                got = got[key]
                break
        else:
            got = [got] if "name" in got or "tool" in got else []
    if not isinstance(got, list):
        return 0.0, "tool-call output is not an array"
    passed = 0
    details = []
    for index, want in enumerate(spec["calls"]):
        call = got[index] if index < len(got) and isinstance(got[index], dict) else {}
        name = str(call.get("name") or call.get("tool") or "").casefold()
        args = call.get("arguments", call.get("args", {}))
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {}
        args = {str(k).casefold(): str(v).casefold().strip() for k, v in (args or {}).items()}
        ok = name == want["name"]
        for key, value in want["args"].items():
            actual = args.get(key)
            if actual is None:
                ok = False
            elif isinstance(value, (int, float)):
                try:
                    ok &= abs(float(actual) - value) < 1e-9
                except ValueError:
                    ok = False
            else:
                ok &= actual == str(value).casefold()
        passed += int(ok)
        details.append(f"{want['name']}: {'ok' if ok else 'bad'}")
    return passed / len(spec["calls"]), f"{passed}/{len(spec['calls'])} calls ({', '.join(details)})"


def grade_constraints(text: str, checks: list[str]) -> tuple[float, str]:
    body = text.strip()
    results = []
    for check in checks:
        name, _, arg = check.partition(":")
        if name == "words_max":
            ok = len(body.split()) <= int(arg)
        elif name == "contains":
            ok = arg.casefold() in body.casefold()
        elif name == "no_digits":
            ok = re.search(r"\d", body) is None
        elif name == "no_commas":
            ok = "," not in body
        elif name == "lowercase":
            ok = body == body.lower() and any(char.isalpha() for char in body)
        elif name == "ends_with":
            ok = body.rstrip(" .!\"'").split()[-1:] == [arg.casefold()]
        else:
            ok = False
        results.append(ok)
    passed = sum(results)
    return passed / len(results), f"{passed}/{len(results)} constraints"


def grade(text: str, task: dict) -> tuple[float, str]:
    grader = task["grader"]
    kind = grader["type"]
    if kind == "numeric": return numeric(text, grader)
    if kind == "code": return grade_code(text, grader)
    if kind == "json_schema": return grade_json(text)
    if kind == "qa": return grade_qa(text, grader)
    if kind == "exact": return grade_exact(text, grader)
    if kind == "toolcall": return grade_toolcall(text, grader)
    if kind == "constraints": return grade_constraints(text, grader["checks"])
    raise ValueError(f"unknown grader type: {kind}")


def stream_completion(model_id: str, system: str, prompt: str, max_tokens: int) -> dict:
    payload = {
        "model": model_id,
        "messages": ([{"role": "system", "content": system}] if system else [])
        + [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": TEMPERATURE,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    request = urllib.request.Request(
        f"{LMSTUDIO}/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
    )
    text, reasoning, usage, finish = [], [], {}, None
    started = time.perf_counter()
    ttft = None
    with urllib.request.urlopen(request, timeout=900) as response:
        for raw in response:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if chunk == "[DONE]":
                break
            try:
                data = json.loads(chunk)
            except json.JSONDecodeError:
                continue
            if data.get("usage"):
                usage = data["usage"]
            for choice in data.get("choices") or []:
                delta = choice.get("delta") or {}
                piece = delta.get("content") or ""
                thought = delta.get("reasoning_content") or delta.get("reasoning") or ""
                if piece or thought:
                    if ttft is None:
                        ttft = time.perf_counter() - started
                    if piece: text.append(piece)
                    if thought: reasoning.append(thought)
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
    elapsed = time.perf_counter() - started
    content, thought = "".join(text).strip(), "".join(reasoning).strip()
    output_tokens = usage.get("completion_tokens")
    token_source = "server usage"
    if output_tokens is None:
        output_tokens = max(1, round(len(content + thought) / 4))
        token_source = "estimated chars/4 (server usage absent)"
    generated_seconds = max(elapsed - (ttft or 0.0), 1e-6)
    return {
        "content": content,
        "reasoning": thought,
        "finish_reason": finish,
        "ttft_seconds": ttft,
        "total_seconds": elapsed,
        "output_tokens": output_tokens,
        "input_tokens": usage.get("prompt_tokens"),
        "token_source": token_source,
        "output_tokens_per_second": output_tokens / generated_seconds,
        "usage": usage,
    }


def percentile_interval(values: list[float]) -> dict:
    if len(values) < 2:
        return {"low": None, "high": None, "method": "requires at least two attempts"}
    mean = sum(values) / len(values)
    variance = sum((x - mean) ** 2 for x in values) / (len(values) - 1)
    sd = math.sqrt(variance)
    t95 = {2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}.get(
        len(values) - 1, 1.96
    )
    half = t95 * sd / math.sqrt(len(values))
    return {"low": max(0.0, mean - half), "high": min(100.0, mean + half),
            "method": "two-sided Student-t interval across run-level quality scores; exploratory small n"}


def median(values: list[float]) -> float | None:
    if not values: return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def run_attempt(model: dict, tasks: list[dict], tokenizer_path: str | None) -> tuple[list[dict], float, float]:
    task_results = []
    for task in tasks:
        prompt = task["prompt"]
        needle = None
        if task["grader"]["type"] == "exact":
            prompt, needle = build_needle_prompt(prompt, task["grader"]["filler_words"], tokenizer_path)
        prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()
        try:
            response = stream_completion(model["model"], task.get("system", ""), prompt, task["max_tokens"])
            content_score, content_detail = grade(response["content"], task)
            reasoning_score = None
            reasoning_detail = None
            if response["reasoning"] and task["grader"]["type"] != "code":
                try:
                    reasoning_score, reasoning_detail = grade(response["reasoning"], task)
                except Exception as diagnostic_exc:
                    reasoning_detail = f"diagnostic grader error: {type(diagnostic_exc).__name__}: {diagnostic_exc}"
            source = "visible" if response["content"] else ("reasoning-only" if response["reasoning"] else "empty")
            primary = content_score if response["content"] else 0.0
            row = {
                "task_id": task["id"], "weight": task["weight"], "score": round(primary, 4),
                "detail": content_detail if response["content"] else "no visible final content",
                "reasoning_score_diagnostic": round(reasoning_score, 4) if reasoning_score is not None else None,
                "reasoning_detail_diagnostic": reasoning_detail,
                "delivery_source": source, "finish_reason": response["finish_reason"],
                "input_tokens": response["input_tokens"], "output_tokens": response["output_tokens"],
                "token_source": response["token_source"], "ttft_seconds": response["ttft_seconds"],
                "total_seconds": response["total_seconds"],
                "output_tokens_per_second": response["output_tokens_per_second"],
                "prompt_sha256": prompt_hash, "content": response["content"],
                "reasoning": response["reasoning"], "usage": response["usage"],
            }
            if needle:
                row["needle_layout"] = needle
            task_results.append(row)
        except Exception as exc:
            task_results.append({
                "task_id": task["id"], "weight": task["weight"], "score": 0.0,
                "detail": f"request error: {type(exc).__name__}: {exc}",
                "reasoning_score_diagnostic": None, "delivery_source": "error",
                "finish_reason": None, "input_tokens": None, "output_tokens": None,
                "ttft_seconds": None, "total_seconds": None,
                "output_tokens_per_second": None, "prompt_sha256": prompt_hash,
            })
    weight_sum = sum(row["weight"] for row in task_results)
    quality = sum(row["weight"] * row["score"] for row in task_results) / weight_sum * 100
    speed = median([row["output_tokens_per_second"] for row in task_results
                    if row.get("output_tokens_per_second") is not None]) or 0.0
    return task_results, quality, speed


def write_report(out_dir: Path, manifest: dict, attempts: list[dict], tasks: list[dict]) -> None:
    qualities = [attempt["quality"] for attempt in attempts]
    quality_mean = sum(qualities) / len(qualities)
    interval = percentile_interval(qualities)
    speed_medians = [attempt["median_output_tokens_per_second"] for attempt in attempts]
    all_ttft = [row["ttft_seconds"] for attempt in attempts for row in attempt["tasks"]
                if row.get("ttft_seconds") is not None]
    all_speeds = [row["output_tokens_per_second"] for attempt in attempts for row in attempt["tasks"]
                  if row.get("output_tokens_per_second") is not None]
    all_elapsed = [row["total_seconds"] for attempt in attempts for row in attempt["tasks"]
                   if row.get("total_seconds") is not None]
    reasoning_only = sum(row["delivery_source"] == "reasoning-only"
                         for attempt in attempts for row in attempt["tasks"])
    report = [
        f"# Local Model Benchmark v3 — {manifest['model_requested']} result", "",
        "Real run. Local core track only. No agentic subset was run.", "",
        "## Run manifest", "",
        f"- Run ID: `{manifest['run_id']}`",
        f"- Timestamp: `{manifest['started_at']}` to `{manifest['finished_at']}`",
        f"- Command: `{manifest['command']}`",
        f"- Model: `{manifest['runtime']['model']}`",
        f"- Runtime: LM Studio {manifest['runtime_version']['lm_studio_app']} (lms CLI: {manifest['runtime_version']['lms_cli']})",
        f"- Artifact: `{manifest['runtime']['artifact']['absolute_path']}`; selected variant `{manifest['runtime']['artifact']['selected_variant']}`; quant `{manifest['runtime']['quantization']}`; format `{manifest['runtime']['format']}`",
        f"- Context: max `{manifest['runtime']['max_context_length']}`, configured `{manifest['runtime']['configured_context_length']}`, loaded `{manifest['runtime']['loaded_context_length']}`",
        f"- Sampling: temperature `{manifest['temperature']}`; `top_p` and `reasoning_effort` not sent by this harness",
        f"- Needle tokenizer: `{manifest.get('needle_tokenizer_package_version') or 'unavailable'}`; position uses the model tokenizer when present, otherwise word midpoint",
        f"- Start state: `{manifest['start_state']}`; cold load not measured",
        f"- Machine: `{manifest['machine']['chip']}`, `{manifest['machine']['ram_bytes']}` bytes RAM, `{manifest['machine']['os']}`",
        f"- Attempts: {len(attempts)}; task set: `{manifest['tasks_sha256']}`",
        "", "## Quality — separate from performance", "",
        f"- Mean weighted quality: **{quality_mean:.2f}/100**",
        f"- Median run quality: **{median(qualities):.2f}/100**",
        f"- 95% interval: **{interval['low']:.2f}–{interval['high']:.2f}** (`{interval['method']}`)",
        f"- Reasoning-only cases: {reasoning_only} of {len(attempts) * len(tasks)}; these score 0 in primary quality.",
        "- No combined quality-speed total is calculated.",
        "", "| Attempt | Weighted quality | Median output tok/s | Reasoning-only | Errors |",
        "|---:|---:|---:|---:|---:|",
    ]
    for attempt in attempts:
        ro = sum(r["delivery_source"] == "reasoning-only" for r in attempt["tasks"])
        errors = sum(r["delivery_source"] == "error" for r in attempt["tasks"])
        report.append(f"| {attempt['attempt']} | {attempt['quality']:.2f} | {attempt['median_output_tokens_per_second']:.2f} | {ro} | {errors} |")
    report += ["", "## Per-task outcomes", "",
               "| Attempt | Task | Weight | Score | Delivered source | Finish | Input tokens | Output tokens | Detail |",
               "|---:|---|---:|---:|---|---|---:|---:|---|"]
    for attempt in attempts:
        for row in attempt["tasks"]:
            detail = str(row["detail"])
            if row.get("needle_layout"):
                layout = row["needle_layout"]
                detail += f"; needle {layout['needle_position_basis']} {layout['before_position_units']}:{layout['after_position_units']}"
            report.append(
                f"| {attempt['attempt']} | `{row['task_id']}` | {row['weight']} | {row['score']:.2f} | "
                f"{row['delivery_source']} | {row.get('finish_reason') or '—'} | "
                f"{row.get('input_tokens') if row.get('input_tokens') is not None else '—'} | "
                f"{row.get('output_tokens') if row.get('output_tokens') is not None else '—'} | "
                f"{html.escape(detail)} |"
            )
    report += ["", "## Performance — separate from quality", "",
               f"- Median TTFT across task calls: {median(all_ttft):.3f} s" if all_ttft else "- Median TTFT: unavailable",
               f"- Median output speed across task calls: {median(all_speeds):.2f} tok/s" if all_speeds else "- Output speed: unavailable",
               f"- Median task wall time: {median(all_elapsed):.2f} s" if all_elapsed else "- Task wall time: unavailable",
               f"- Median of per-attempt median output speeds: {median(speed_medians):.2f} tok/s",
               "- Cold load: not measured; the model was already loaded before this run.",
               "", "## Limits", "",
               "- This is the KILab v3 local-core track. The HF-inspired agentic track is not implemented or run.",
               "- Scores are not directly comparable with v2 or the OpenEvals leaderboard.",
               f"- Needle placement used `{manifest.get('needle_tokenizer_package_version') or 'word midpoint fallback'}`. LM Studio prompt-token usage is recorded per task.",
               "- Three temperature-zero attempts provide a small runtime-repeat interval, not a broad sampling interval.",
               "", f"Raw data: `runs/{manifest['run_id']}/results.json`."]
    (out_dir / "REPORT.md").write_text("\n".join(report) + "\n")
    summary = {
        "manifest": manifest,
        "aggregate": {
            "attempts": len(attempts), "quality_mean": quality_mean,
            "quality_median": median(qualities), "quality_95_percent_interval": interval,
            "median_output_tokens_per_second": median(all_speeds),
            "median_ttft_seconds": median(all_ttft), "cold_load_seconds": None,
            "reasoning_only_cases": reasoning_only,
        },
        "tasks": tasks,
        "attempts": attempts,
    }
    (out_dir / "results.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--tokenizer", help="Optional local tokenizer.json for token-balanced needle placement")
    parser.add_argument("--list", action="store_true", help="Check the requested model only; do not generate")
    args = parser.parse_args()
    if args.attempts < 1:
        parser.error("--attempts must be at least 1")
    try:
        runtime = discover_exact(args.model)
    except Exception as exc:
        print(f"BLOCKED: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(runtime, indent=2))
    if args.list:
        return 0
    tasks_doc = json.loads(TASKS_FILE.read_text())
    tasks = tasks_doc["tasks"]
    if sum(t["weight"] for t in tasks) != 100:
        raise SystemExit("task weights must sum to 100")
    artifact_path = Path(runtime["artifact"]["absolute_path"])
    model_dir = artifact_path if artifact_path.is_dir() else artifact_path.parent
    tokenizer_path = args.tokenizer
    if tokenizer_path is None and model_dir:
        candidate = Path(model_dir) / "tokenizer.json"
        tokenizer_path = str(candidate) if candidate.exists() else None
    started = dt.datetime.now().astimezone()
    run_id = started.strftime("%Y-%m-%d_%H%M%S")
    run_dir = args.out / run_id
    if run_dir.exists():
        raise SystemExit(f"run directory already exists: {run_dir}")
    run_dir.mkdir(parents=True)
    manifest = {
        "suite": "local-core-v3", "run_id": run_id,
        "started_at": started.isoformat(timespec="seconds"),
        "command": (f"PYTHONPATH={os.environ['PYTHONPATH']} " if os.environ.get("PYTHONPATH") else "")
        + "python3 benchmarks/model-evals/v3/scripts/bench3.py " + " ".join(sys.argv[1:]),
        "model_requested": args.model, "runtime": runtime,
        "runtime_version": read_runtime_version(), "machine": machine_info(),
        "local_model_path": str(model_dir), "temperature": TEMPERATURE,
        "top_p": None, "reasoning_effort": None,
        "sampling_note": "temperature=0.0 is explicit; top_p and reasoning_effort are not sent",
        "start_state": "already-loaded before benchmark; no load/unload request made",
        "attempt_count": args.attempts,
        "task_file": str(TASKS_FILE),
        "tasks_sha256": hashlib.sha256(TASKS_FILE.read_bytes()).hexdigest(),
        "needle_tokenizer_file": tokenizer_path,
        "needle_tokenizer_package_available": importlib.util.find_spec("tokenizers") is not None,
        "needle_tokenizer_package_version": getattr(__import__("tokenizers"), "__version__", None)
        if importlib.util.find_spec("tokenizers") is not None else None,
        "status": "running",
        "agentic_track": "not implemented; no HF tasks run",
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    attempts = []
    suite_started = time.perf_counter()
    try:
        for number in range(1, args.attempts + 1):
            print(f"\nAttempt {number}/{args.attempts}")
            task_results, quality, speed = run_attempt(runtime, tasks, tokenizer_path)
            attempts.append({"attempt": number, "quality": quality,
                             "median_output_tokens_per_second": speed, "tasks": task_results})
            for row in task_results:
                print(f"  {row['task_id']:<22} {row['score']:.2f} {row['delivery_source']}: {row['detail']}")
            print(f"  quality {quality:.2f}/100; median output speed {speed:.2f} tok/s")
    except Exception as exc:
        manifest["status"] = "failed"
        manifest["failure"] = f"{type(exc).__name__}: {exc}"
        manifest["finished_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        manifest["partial_attempts_completed"] = len(attempts)
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
        raise
    finished = dt.datetime.now().astimezone()
    manifest["status"] = "complete"
    manifest["finished_at"] = finished.isoformat(timespec="seconds")
    manifest["suite_wall_seconds"] = time.perf_counter() - suite_started
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    write_report(run_dir, manifest, attempts, tasks)
    print(f"\nWrote {run_dir / 'REPORT.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
