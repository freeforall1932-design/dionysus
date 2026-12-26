"""Tests for the runbook facts and the render-plan linter.

The linter's value depends on two things being true: the transcribed enums
match the runbook exactly, and the linter fires when a plan breaks one of
them. Both are proved here.

The enums are checked against the source Markdown as well as against literals,
so a future edit to the runbook that changes a preset or a model filename
cannot silently drift away from this code.
"""

import json
import pathlib
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import lint_runbook, runbook  # noqa: E402

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINTER_FILE = os.path.join(PROJECT_DIR, "tools", "lint_runbook.py")
RUNBOOK_MD = os.path.join(
    PROJECT_DIR, "REAL-Video-Enhancer Colab & Kaggle Execution Plan.md"
)
PLANS_DIR = os.path.join(PROJECT_DIR, "plans")


def codes(findings):
    return {f.code for f in findings}


class TestEnumsMatchTheRunbook(unittest.TestCase):
    """The transcribed enums must still be the ones the runbook lists."""

    @classmethod
    def setUpClass(cls):
        with open(RUNBOOK_MD, encoding="utf-8") as fh:
            cls.text = fh.read()

    def test_video_encoder_presets_are_all_documented(self):
        for preset in runbook.VIDEO_ENCODER_PRESETS:
            self.assertIn(f"`{preset}`", self.text,
                          f"{preset} is not in the runbook's preset table")

    def test_audio_and_subtitle_presets_are_documented(self):
        for preset in runbook.AUDIO_ENCODER_PRESETS + runbook.SUBTITLE_ENCODER_PRESETS:
            self.assertIn(f"`{preset}`", self.text,
                          f"{preset} is not in the runbook's preset table")

    def test_model_filenames_are_all_documented(self):
        for model in runbook.INTERPOLATE_MODELS + runbook.UPSCALE_MODELS:
            if model in self.text:
                continue
            # The runbook writes the Nomos family in shorthand, as
            # `4xNomos8k_span_otf_weak.pth` / `_medium.pth` / `_strong.pth`.
            base, _, suffix = model[:-len(".pth")].rpartition("_")
            if suffix in ("weak", "medium", "strong") and f"{base}_weak.pth" in self.text:
                continue
            self.fail(f"{model} is not in the runbook's model table")

    def test_no_preset_is_invented(self):
        """Every preset the code knows must appear in the runbook, and the
        runbook's own inline list must not contain an unknown preset."""
        block = self._table_cell(2, "Valid Values")
        documented = set(re.findall(r"`([a-z0-9_]+)`", block))
        self.assertEqual(documented, set(runbook.VIDEO_ENCODER_PRESETS))

    def _table_cell(self, section: int, header: str) -> str:
        """Return the cell of a markdown table in the given section."""
        lines = self.text.splitlines()
        start = 0
        for index, line in enumerate(lines):
            if line.startswith("## ") and f"2." in line[:6]:
                start = index
                break
        for index in range(start, len(lines)):
            if lines[index].startswith("| Variable |"):
                header_line = index
                break
        else:
            self.fail("preset table header not found")
        for index in range(header_line, len(lines)):
            if lines[index].startswith("| :--- |"):
                continue
            if not lines[index].startswith("|"):
                break
            cells = [c.strip() for c in lines[index].strip().strip("|").split("|")]
            if cells and cells[0] == "`VIDEO_ENCODER`":
                return cells[2]
        self.fail("VIDEO_ENCODER row not found")


class TestPureHelpers(unittest.TestCase):
    def test_split_times_are_even_and_ordered(self):
        times = runbook.split_times(100.0, 2)
        self.assertEqual(times, [50.0])
        self.assertEqual(runbook.split_times(90.0, 3), [30.0, 60.0])

    def test_split_times_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            runbook.split_times(0)
        with self.assertRaises(ValueError):
            runbook.split_times(10, 1)

    def test_stream_signature_comparison(self):
        good = {"codec_name": "h264", "width": 1920, "height": 1080,
                "pix_fmt": "yuv420p", "r_frame_rate": "24/1"}
        self.assertTrue(runbook.stream_signatures_match(good, dict(good)))
        for field, value in (("width", 1280), ("pix_fmt", "yuv444p"),
                             ("r_frame_rate", "30/1")):
            other = dict(good)
            other[field] = value
            self.assertFalse(runbook.stream_signatures_match(good, other), field)

    def test_model_kind_and_filename(self):
        self.assertEqual(runbook.model_kind("rife4.25.pkl"), "interpolate")
        self.assertEqual(runbook.model_kind("2x_AnimeJaNai_V2_Compact_36k.pth"), "upscale")
        self.assertEqual(runbook.model_kind("nope.pth"), "")
        self.assertEqual(
            runbook.model_filename(
                runbook.MODEL_RELEASES_URL + "/rife4.25.pkl"),
            "rife4.25.pkl")

    def test_threshold_and_factor_validation(self):
        self.assertEqual(runbook.scene_detect_threshold("3.5"), 3.5)
        self.assertEqual(runbook.interpolate_factor("2"), 2)
        with self.assertRaises(ValueError):
            runbook.scene_detect_threshold("abc")
        with self.assertRaises(ValueError):
            runbook.interpolate_factor(0)


class TestShippedPlansPass(unittest.TestCase):
    """Every plan shipped in plans/ must satisfy the linter."""

    def test_plans_directory_exists(self):
        self.assertTrue(os.path.isdir(PLANS_DIR))

    def test_all_plans_lint_clean(self):
        names = sorted(n for n in os.listdir(PLANS_DIR) if n.endswith(".json"))
        self.assertTrue(names, "no example plans shipped")
        for name in names:
            with self.subTest(plan=name):
                with open(os.path.join(PLANS_DIR, name), encoding="utf-8") as fh:
                    plan = json.load(fh)
                errors = [f for f in lint_runbook.lint(plan) if f.level == "error"]
                self.assertEqual(errors, [], f"{name}: {errors}")

    def test_both_reference_modes_are_covered(self):
        names = sorted(n for n in os.listdir(PLANS_DIR) if n.endswith(".json"))
        plans = []
        for name in names:
            with open(os.path.join(PLANS_DIR, name), encoding="utf-8") as fh:
                plans.append(json.load(fh))
        self.assertTrue(any(p.get("backend") == "pytorch" for p in plans))
        self.assertTrue(any(p.get("backend") == "tensorrt" for p in plans))


class TestLinterFires(unittest.TestCase):
    """Each rule must fire on a plan that breaks it."""

    def lint(self, **overrides):
        plan = {
            "backend": "pytorch",
            "video_encoder": "libx264",
            "audio_encoder": "copy_audio",
            "subtitle_encoder": "copy_subtitle",
            "interpolate_model": "rife4.25.pkl",
            "interpolate_factor": 2,
            "upscale_model": "2x_AnimeJaNai_V2_Compact_36k.pth",
            "scene_detect_method": "pyscenedetect",
            "scene_detect_threshold": 3.5,
            "output_container": "mkv",
            "free_disk_gb": 50,
        }
        plan.update(overrides)
        return lint_runbook.lint(plan)

    def test_ffmpeg_encoder_name_is_rejected(self):
        self.assertIn("preset-is-ffmpeg-name", codes(self.lint(video_encoder="h264_nvenc")))

    def test_unknown_preset_is_rejected(self):
        self.assertIn("preset-unknown", codes(self.lint(video_encoder="libx266")))

    def test_unknown_backend_is_rejected(self):
        self.assertIn("backend-unknown", codes(self.lint(backend="onnx")))

    def test_unknown_model_is_rejected(self):
        self.assertIn("model-unknown", codes(self.lint(interpolate_model="rife9.9.pkl")))

    def test_nvenc_preset_without_nvenc_is_rejected(self):
        self.assertIn("nvenc-preset-without-nvenc",
                      codes(self.lint(video_encoder="x264_nvenc", nvenc_ok=False)))

    def test_tensorrt_with_too_little_disk_is_rejected(self):
        self.assertIn("tensorrt-disk-short",
                      codes(self.lint(backend="tensorrt", free_disk_gb=12)))

    def test_low_disk_is_rejected(self):
        self.assertIn("disk-short", codes(self.lint(free_disk_gb=4)))

    def test_kaggle_working_cap_is_enforced(self):
        self.assertIn("kaggle-working-cap-exceeded",
                      codes(self.lint(output_size_gb=25)))

    def test_mp4_copy_audio_is_flagged(self):
        self.assertIn("mp4-copy-audio-risk",
                      codes(self.lint(output_container="mp4")))

    def test_disabled_models_are_an_error(self):
        self.assertIn("nothing-to-do",
                      codes(self.lint(interpolate_model="none", upscale_model="none")))

    def test_bad_threshold_is_rejected(self):
        self.assertIn("scene-detect-threshold-invalid",
                      codes(self.lint(scene_detect_threshold="abc")))

    def test_bad_factor_is_rejected(self):
        self.assertIn("interpolate-factor-invalid",
                      codes(self.lint(interpolate_factor="two")))

    def test_unknown_scene_detect_method_is_rejected(self):
        self.assertIn("scene-detect-method-unknown",
                      codes(self.lint(scene_detect_method="pyscenedetect2")))

    def test_plan_must_be_an_object(self):
        self.assertIn("plan-not-an-object", codes(lint_runbook.lint([])))


class TestRemainingRuleCoverage(unittest.TestCase):
    """Every remaining rule code must be provably reachable.

    Each of these rules had no test, so a regression in any of them would have
    gone unnoticed while the suite still reported green.
    """

    def lint(self, **overrides):
        plan = {
            "backend": "pytorch",
            "video_encoder": "libx264",
            "audio_encoder": "copy_audio",
            "subtitle_encoder": "copy_subtitle",
            "interpolate_model": "rife4.25.pkl",
            "interpolate_factor": 2,
            "upscale_model": "2x_AnimeJaNai_V2_Compact_36k.pth",
            "scene_detect_method": "pyscenedetect",
            "scene_detect_threshold": 3.5,
            "output_container": "mkv",
            "free_disk_gb": 50,
        }
        plan.update(overrides)
        return lint_runbook.lint(plan)

    def test_an_unusual_interpolation_factor_is_flagged(self):
        # 8x is accepted by the helper but the runbook only uses 2x
        self.assertIn("interpolate-factor-unusual",
                      codes(self.lint(interpolate_factor=8)))

    def test_a_bare_model_filename_reports_its_download_url(self):
        """The models are fetched at run time; the linter must say from where."""
        self.assertIn("model-download-url",
                      codes(self.lint(interpolate_model="rife4.25.pkl")))

    def test_copying_subtitles_into_mp4_is_flagged(self):
        self.assertIn("mp4-copy-subtitle-risk",
                      codes(self.lint(output_container="mp4")))

    def test_an_nvenc_preset_without_a_preflight_result_is_flagged(self):
        """x264_nvenc with no recorded nvenc_ok means the preflight never ran."""
        self.assertIn("nvenc-preset-unverified",
                      codes(self.lint(video_encoder="x264_nvenc")))

    def test_a_negative_scene_threshold_is_rejected(self):
        self.assertIn("scene-detect-threshold-negative",
                      codes(self.lint(scene_detect_threshold=-1)))

    def test_an_over_sensitive_scene_threshold_is_flagged(self):
        # below the runbook's 3.5 default but still a legal value
        self.assertIn("scene-detect-threshold-sensitive",
                      codes(self.lint(scene_detect_threshold=2.0)))

    def test_tensorrt_first_compile_cost_is_flagged(self):
        self.assertIn("tensorrt-slow-first-compile",
                      codes(self.lint(backend="tensorrt")))

    def test_a_wrong_two_gpu_segment_count_is_flagged(self):
        self.assertIn("two-gpu-part-count",
                      codes(self.lint(two_gpu=True, expected_parts=3)))


class TestEntryPoint(unittest.TestCase):
    def test_json_output_is_parseable(self):
        import contextlib
        import io
        buffer = io.StringIO()
        path = os.path.join(PLANS_DIR, "anime-2x-pytorch.json")
        with contextlib.redirect_stdout(buffer):
            lint_runbook.main([path, "--json"])
        payload = json.loads(buffer.getvalue())
        self.assertIsInstance(payload, list)

    def test_unreadable_plan_exits_nonzero(self):
        import contextlib
        import io
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            status = lint_runbook.main(["/nonexistent/plan.json"])
        self.assertEqual(status, 1)


if __name__ == "__main__":
    unittest.main()


class TestEveryRuleIsTested(unittest.TestCase):
    """No rule may exist without a test that proves it fires.

    A linter rule that nothing exercises is a rule that can silently break.
    This walks the linter's source for every ``Finding(level, "code", ...)``
    call and asserts each code is exercised somewhere in this test module.
    """

    def _rule_codes(self):
        import ast
        source = pathlib.Path(LINTER_FILE).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=LINTER_FILE)
        codes = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = getattr(func, "id", None) or getattr(func, "attr", None)
            if name != "Finding":
                continue
            if len(node.args) < 2:
                continue
            arg = node.args[1]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                codes.add(arg.value)
        return codes

    def test_each_rule_code_is_exercised_by_some_test(self):
        test_source = pathlib.Path(__file__).read_text(encoding="utf-8")
        codes = self._rule_codes()
        self.assertTrue(codes, "no rule codes found - the linter's calling convention changed")
        uncovered = sorted(c for c in codes if c not in test_source)
        self.assertEqual(
            uncovered, [],
            "these linter rules have no test: %s. Add a mutation test for each." % (uncovered,),
        )
