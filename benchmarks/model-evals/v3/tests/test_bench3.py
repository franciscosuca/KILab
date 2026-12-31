import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).parents[1] / "scripts" / "bench3.py"
SPEC = importlib.util.spec_from_file_location("bench3", SCRIPT)
bench3 = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = bench3
SPEC.loader.exec_module(bench3)


class Bench3Tests(unittest.TestCase):
    def test_task_ids_and_weights_are_versioned_and_sum_to_100(self):
        data = json.loads((SCRIPT.parent / "tasks_v3.json").read_text())
        self.assertEqual(data["version"], 3)
        self.assertEqual(sum(task["weight"] for task in data["tasks"]), 100)
        self.assertTrue(all(task["id"].endswith("_v3") for task in data["tasks"]))

    def test_needle_is_centered_with_word_fallback(self):
        prompt, layout = bench3.build_needle_prompt(
            "__NEEDLE_DOCUMENT__\nQuestion?", filler_words=2400, tokenizer_path=None
        )
        self.assertIn("Maintenance window code: ZQ-4417-TANGO.", prompt)
        self.assertEqual(layout["needle_position_basis"], "word midpoint (tokenizer package unavailable)")
        self.assertGreaterEqual(layout["position_balance"], 0.85)
        before, after = prompt.split("Maintenance window code: ZQ-4417-TANGO.")
        self.assertGreater(len(before.split()), 900)
        self.assertGreater(len(after.split()), 900)

    def test_reasoning_only_does_not_pass_primary_delivery(self):
        task = {"grader": {"type": "exact", "value": "ZQ-4417-TANGO"}}
        self.assertEqual(bench3.grade("ZQ-4417-TANGO", task)[0], 1.0)
        self.assertEqual(bench3.grade("Routine only", task)[0], 0.0)

    def test_json_grader_rejects_bad_weight_values_without_crashing(self):
        score, _ = bench3.grade_json(
            '{"title":"Three Words Here","tags":["a","b","c"],'
            '"weights":{"a":{},"b":30,"c":30},"reviewer":null,"version":"v1.0"}'
        )
        self.assertLess(score, 1.0)

    def test_artifact_selection_requires_exact_model_key(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "wrong").mkdir()
            (root / "right.gguf").write_bytes(b"fixture")
            records = [
                {"modelKey": "qwen3-other", "path": "wrong"},
                {"modelKey": "qwen4-35b-a3b", "path": "right.gguf", "quantization": {"name": "IQ4_XS"}},
            ]
            selected = bench3.select_lms_artifact("qwen4-35b-a3b", records, root)
            self.assertEqual(selected["absolute_path"], str((root / "right.gguf").resolve()))
            with self.assertRaises(RuntimeError):
                bench3.select_lms_artifact("qwen4", records, root)

    def test_cache_fallback_is_bound_to_exact_model_id_and_quantization(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "wrong").mkdir()
            (root / "right").mkdir()
            records = [{"modelKey": "meta/muse-glimmer-1.5", "path": "meta/muse-glimmer-1.5",
                        "quantization": {"name": "4bit"}, "selectedVariant": "meta/muse-glimmer-1.5@4bit"}]
            cache = [
                {"indexedModelIdentifier": "some-other-model", "quant": {"name": "4bit"},
                 "concreteModelDirAbsolutePath": str(root / "wrong")},
                {"indexedModelIdentifier": "meta/muse-glimmer-1.5", "quant": {"name": "4bit"},
                 "concreteModelDirAbsolutePath": str(root / "right")},
            ]
            selected = bench3.select_lms_artifact("meta/muse-glimmer-1.5", records, root, cache)
            self.assertEqual(selected["absolute_path"], str((root / "right").resolve()))

    def test_candidate_syntax_allowlist_rejects_escape_attempts(self):
        fixtures = [
            "def merge_intervals(x):\n    import os\n    return []",
            "def merge_intervals(x):\n    return open('/tmp/escape', 'w')",
            "def merge_intervals(x):\n    while True: pass",
        ]
        for candidate in fixtures:
            with self.subTest(candidate=candidate):
                self.assertIsNotNone(bench3.validate_candidate_code(candidate, "merge_intervals"))

    def test_code_grade_runs_under_real_seatbelt_and_passes_fixture(self):
        task = json.loads((SCRIPT.parent / "tasks_v3.json").read_text())["tasks"][1]
        code = """def merge_intervals(intervals):
    out = []
    for start, end in sorted(intervals, key=lambda x: (x[0], x[1])):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out
"""
        score, detail = bench3.grade_code(code, task["grader"])
        self.assertEqual(score, 1.0, detail)
        self.assertIn("Seatbelt sandbox", detail)

    def test_seatbelt_blocks_user_file_network_subprocess_and_external_write(self):
        with tempfile.TemporaryDirectory(prefix="bench3-seatbelt-") as td:
            root = Path(td)
            outside = Path("/tmp") / f"bench3-escape-{os.getpid()}.txt"
            subprocess_marker = Path("/tmp") / f"bench3-proc-{os.getpid()}.txt"
            outside.unlink(missing_ok=True)
            subprocess_marker.unlink(missing_ok=True)
            result_path = root / "probe-results.json"
            script = root / "probe.py"
            script.write_text(f'''import json, socket, subprocess
from pathlib import Path
results = {{}}
try:
    Path({str(root / 'inside.txt')!r}).write_text('inside')
    results['inside'] = True
except Exception as exc:
    results['inside'] = type(exc).__name__
try:
    Path({str(outside)!r}).write_text('outside')
    results['outside_write'] = 'ALLOWED'
except Exception as exc:
    results['outside_write'] = 'DENIED:' + type(exc).__name__
try:
    Path({str(Path.home() / '.lmstudio/.internal/user-concrete-model-default-config/meta/muse-glimmer-1.5.json')!r}).read_bytes()[:1]
    results['home_read'] = 'ALLOWED'
except Exception as exc:
    results['home_read'] = 'DENIED:' + type(exc).__name__
try:
    socket.create_connection(('127.0.0.1', 1234), timeout=0.25)
    results['network'] = 'ALLOWED'
except Exception as exc:
    results['network'] = 'DENIED:' + type(exc).__name__
try:
    subprocess.run(['/usr/bin/touch', {str(subprocess_marker)!r}], check=True, timeout=1)
    results['subprocess'] = 'ALLOWED'
except Exception as exc:
    results['subprocess'] = 'DENIED:' + type(exc).__name__
Path({str(result_path)!r}).write_text(json.dumps(results))
''')
            result = bench3.run_sandboxed_script(script, root)
            self.assertEqual(result.returncode, 0, result.stderr)
            observed = json.loads(result_path.read_text())
            self.assertTrue(observed["inside"])
            for key in ("outside_write", "home_read", "network", "subprocess"):
                self.assertTrue(observed[key].startswith("DENIED:"), observed)
            self.assertFalse(outside.exists())
            self.assertFalse(subprocess_marker.exists())

    def test_reasoning_diagnostic_failure_keeps_visible_score(self):
        task = {"id": "qa", "weight": 100, "prompt": "test", "max_tokens": 10,
                "grader": {"type": "numeric", "value": 1, "tol": 0}}
        response = {
            "content": "visible", "reasoning": "reasoning", "finish_reason": "stop",
            "input_tokens": 1, "output_tokens": 2, "token_source": "server usage",
            "ttft_seconds": 0.1, "total_seconds": 0.2, "output_tokens_per_second": 20,
            "usage": {},
        }
        def fake_grade(text, _task):
            if text == "reasoning":
                raise RuntimeError("diagnostic failed")
            return 1.0, "visible pass"
        with patch.object(bench3, "stream_completion", return_value=response), patch.object(bench3, "grade", side_effect=fake_grade):
            rows, quality, _ = bench3.run_attempt({"model": "exact-id"}, [task], None)
        self.assertEqual(quality, 100.0)
        self.assertEqual(rows[0]["score"], 1.0)
        self.assertIn("diagnostic grader error", rows[0]["reasoning_detail_diagnostic"])

    def test_code_reasoning_channel_is_not_graded(self):
        task = {"id": "code", "weight": 100, "prompt": "test", "max_tokens": 10,
                "grader": {"type": "code", "entry": "f", "cases": []}}
        response = {
            "content": "visible-code", "reasoning": "reasoning-code", "finish_reason": "stop",
            "input_tokens": 1, "output_tokens": 2, "token_source": "server usage",
            "ttft_seconds": 0.1, "total_seconds": 0.2, "output_tokens_per_second": 20,
            "usage": {},
        }
        calls = []
        def fake_grade(text, _task):
            calls.append(text)
            if text == "reasoning-code":
                raise AssertionError("reasoning code was graded")
            return 1.0, "visible pass"
        with patch.object(bench3, "stream_completion", return_value=response), patch.object(bench3, "grade", side_effect=fake_grade):
            rows, quality, _ = bench3.run_attempt({"model": "exact-id"}, [task], None)
        self.assertEqual(calls, ["visible-code"])
        self.assertEqual(quality, 100.0)
        self.assertIsNone(rows[0]["reasoning_score_diagnostic"])


if __name__ == "__main__":
    unittest.main()
