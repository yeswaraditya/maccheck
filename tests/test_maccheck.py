"""Focused checks for the maccheck command-line interface and helpers."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "maccheck.py"
SPEC = importlib.util.spec_from_file_location("maccheck", SCRIPT)
maccheck = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = maccheck
SPEC.loader.exec_module(maccheck)


class CliTests(unittest.TestCase):
    def run_main(self, args):
        output = io.StringIO()
        with mock.patch.object(sys, "argv", [str(SCRIPT), *args]), contextlib.redirect_stdout(output):
            result = maccheck.main()
        return result, output.getvalue()

    def test_help(self):
        result, output = self.run_main(["--help"])
        self.assertEqual(result, 0)
        self.assertIn("Usage:", output)
        self.assertIn("--json", output)

    def test_version(self):
        result, output = self.run_main(["--version"])
        self.assertEqual(result, 0)
        self.assertEqual(output.strip(), f"maccheck {maccheck.VERSION}")
        self.assertEqual(maccheck.VERSION, "0.4.0")

    def test_manual(self):
        result, output = self.run_main(["--manual"])
        self.assertEqual(result, 0)
        self.assertIn("User Manual", output)
        self.assertIn("--update", output)

    def test_update_dispatches_to_self_update(self):
        with mock.patch.object(maccheck, "self_update", return_value=0) as update:
            result, _ = self.run_main(["--update"])
        self.assertEqual(result, 0)
        update.assert_called_once_with()

        with mock.patch.object(maccheck, "self_update", return_value=0) as update:
            result, _ = self.run_main(["update"])
        self.assertEqual(result, 0)
        update.assert_called_once_with()

    def test_json_output_has_expected_top_level_structure(self):
        with (
            mock.patch.object(maccheck, "check_hardware", return_value={"model": "Test Mac"}),
            mock.patch.object(maccheck, "check_mdm", return_value="None (PASS)"),
            mock.patch.object(maccheck, "check_battery", return_value={"health_pct": 95, "cycles": 100}),
            mock.patch.object(maccheck, "check_disk", return_value={"smart": "Verified"}),
            mock.patch.object(maccheck, "check_peripherals", return_value={"displays": 1}),
            mock.patch.object(maccheck, "check_cpu_quick", return_value=0.1),
            mock.patch.object(maccheck, "check_security_integrity", return_value={"sip": "Enabled"}),
            mock.patch.object(maccheck, "check_swap_and_thermal", return_value={"thermal": "Normal"}),
        ):
            result, output = self.run_main(["--json"])

        payload = json.loads(output)
        self.assertEqual(result, 0)
        self.assertEqual(
            set(payload),
            {
                "version", "hardware", "mdm", "battery", "disk", "peripherals",
                "cpu_bench_s", "security", "battery_lifespan", "recommended_macos",
                "swap_and_thermal", "score", "verdict", "warnings",
                "stress_test",
            },
        )
        self.assertEqual(payload["version"], maccheck.VERSION)
        self.assertIsInstance(payload["score"], int)
        self.assertIsInstance(payload["warnings"], list)


class HelperTests(unittest.TestCase):
    def test_battery_lifespan_unknown_without_health_percentage(self):
        self.assertEqual(maccheck.estimate_battery_lifespan({"cycles": 100}), "Unknown")

    def test_battery_lifespan_recommends_service_for_low_health_or_high_cycles(self):
        expected = "0 days (Service / Replace now)"
        self.assertEqual(maccheck.estimate_battery_lifespan({"health_pct": 79, "cycles": 100}), expected)
        self.assertEqual(maccheck.estimate_battery_lifespan({"health_pct": 80, "cycles": 1000}), expected)

    def test_battery_lifespan_estimate_uses_remaining_cycles(self):
        self.assertEqual(
            maccheck.estimate_battery_lifespan({"health_pct": 90, "cycles": 300}),
            "~1000 days (~700 cycles left to 1000)",
        )

    def test_recommend_macos_for_memory_and_chip(self):
        low_ram = maccheck.recommend_macos({"ram": "8 GB", "chip": "Apple M1"})
        apple_high_ram = maccheck.recommend_macos({"ram": "16 GB", "chip": "Apple M3"})
        intel_high_ram = maccheck.recommend_macos({"ram": "16 GB", "chip": "Intel Core i7"})
        self.assertIn("best for 8 GB RAM", low_ram)
        self.assertIn("Latest macOS", apple_high_ram)
        self.assertIn("macOS 14 (Sonoma) / 15 (Sequoia)", intel_high_ram)


class SelfUpdateTests(unittest.TestCase):
    def run_self_update(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = maccheck.self_update()
        return result, output.getvalue()

    def test_self_update_requires_shutil(self):
        self.assertTrue(hasattr(maccheck, "shutil"))
        self.assertTrue(callable(maccheck.shutil.which))

    def test_self_update_without_homebrew_returns_error(self):
        with mock.patch.object(maccheck.shutil, "which", return_value=None) as which:
            result, output = self.run_self_update()
        which.assert_called_once_with("brew")
        self.assertEqual(result, 1)
        self.assertIn("Homebrew not found", output)

    def test_self_update_runs_brew_update_and_upgrade(self):
        completed = mock.Mock(returncode=0)
        with (
            mock.patch.object(maccheck.shutil, "which", return_value="/opt/homebrew/bin/brew"),
            mock.patch.object(maccheck.subprocess, "run", return_value=completed) as run,
        ):
            result, output = self.run_self_update()
        self.assertEqual(result, 0)
        self.assertEqual(
            [call.args[0] for call in run.call_args_list],
            [
                ["brew", "update"],
                ["brew", "upgrade", "yeswaraditya/maccheck/maccheck"],
            ],
        )
        self.assertIn("maccheck update complete.", output)

    def test_self_update_stops_when_brew_update_fails(self):
        failed = mock.Mock(returncode=2)
        with (
            mock.patch.object(maccheck.shutil, "which", return_value="/opt/homebrew/bin/brew"),
            mock.patch.object(maccheck.subprocess, "run", return_value=failed) as run,
        ):
            result, output = self.run_self_update()
        self.assertEqual(result, 2)
        run.assert_called_once_with(["brew", "update"], check=False)
        self.assertIn("Failed to run 'brew update'.", output)

    def test_self_update_reports_upgrade_failure(self):
        update_ok = mock.Mock(returncode=0)
        upgrade_failed = mock.Mock(returncode=1)
        with (
            mock.patch.object(maccheck.shutil, "which", return_value="/opt/homebrew/bin/brew"),
            mock.patch.object(maccheck.subprocess, "run", side_effect=[update_ok, upgrade_failed]),
        ):
            result, output = self.run_self_update()
        self.assertEqual(result, 1)
        self.assertIn("Failed to upgrade maccheck via Homebrew.", output)


if __name__ == "__main__":
    unittest.main()
