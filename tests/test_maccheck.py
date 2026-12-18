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


if __name__ == "__main__":
    unittest.main()
