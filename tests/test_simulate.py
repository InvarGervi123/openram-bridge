# SPDX-License-Identifier: MIT
import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path

from simulate import DDR5, GIB, LEGACY, MIB, UsbLink, Workload, estimate

SCRIPT = Path(__file__).resolve().parents[1] / "simulate.py"


class TransferTests(unittest.TestCase):
    def test_profile_peaks_use_one_64_bit_path(self):
        profiles = (*LEGACY, DDR5)
        self.assertEqual(
            [memory.peak_bytes_per_s for memory in profiles],
            [6.4e9, 12.8e9, 25.6e9, 44.8e9],
        )

    def test_read_includes_both_transfers_and_setup(self):
        link = UsbLink(5)
        size = 4096
        self.assertAlmostEqual(
            link.read_s(LEGACY[0], size, MIB),
            (80e-6 + 90e-9) + size / 4.48e9 + size / 437.5e6,
            places=12,
        )

    def test_partial_chunk_incurred_one_more_setup(self):
        link = UsbLink()
        memory = LEGACY[1]
        extra_s = link.read_s(memory, MIB + 1, MIB) - link.read_s(memory, MIB, MIB)
        self.assertAlmostEqual(
            extra_s, 80e-6 + 75e-9 + 1 / link.path_bytes_per_s(memory), places=12
        )

    def test_empty_read_has_no_setup_or_transfer(self):
        self.assertEqual(UsbLink().read_s(LEGACY[0], 0, MIB), 0)


class InferenceTests(unittest.TestCase):
    def test_weight_packing_rounds_up_to_whole_bytes(self):
        workload = Workload(parameters=3, weight_bits=3, weight_overhead_mib=1)
        self.assertEqual(workload.weight_bytes, MIB + 2)

    def test_default_placement_and_rate(self):
        workload = Workload()
        link = UsbLink()
        memory = LEGACY[0]
        result = estimate(workload, memory, link)
        external_bytes = 1_500_000_000 + 128 * MIB - GIB
        chunks = (external_bytes + MIB - 1) // MIB
        token_s = (
            0.060 + 60e-9 + GIB / 31.36e9
            + external_bytes / 4.48e9 + external_bytes / 437.5e6
            + chunks * (80e-6 + 90e-9)
        )
        self.assertEqual(result.weight_budget_bytes, 3 * GIB)
        self.assertEqual(result.external_bytes, external_bytes)
        self.assertAlmostEqual(result.token_s, token_s, places=12)
        self.assertAlmostEqual(result.tokens_per_s, 1 / token_s, places=12)

    def test_exact_combined_capacity_and_one_byte_over(self):
        budget = 3 * GIB
        workload = Workload(parameters=budget, weight_bits=8, weight_overhead_mib=0)
        self.assertEqual(estimate(workload, LEGACY[0], UsbLink()).external_bytes, 2 * GIB)
        result = estimate(replace(workload, parameters=budget + 1), LEGACY[0], UsbLink())
        self.assertIsNone(result.external_bytes)
        self.assertIsNone(result.tokens_per_s)

    def test_runtime_must_fit_entirely_in_host(self):
        workload = Workload(runtime_mib=1537)
        result = estimate(workload, LEGACY[2], UsbLink())
        self.assertIsNone(result.token_s)
        self.assertEqual(result.weight_budget_bytes, 0)
        self.assertIsNotNone(estimate(workload, DDR5).token_s)

    def test_weights_that_fit_locally_use_no_usb(self):
        workload = Workload(parameters=1_000_000_000)
        slow = estimate(workload, LEGACY[0], UsbLink(5))
        fast = estimate(workload, LEGACY[0], UsbLink(10))
        self.assertEqual(slow.external_bytes, 0)
        self.assertEqual(slow.token_s, fast.token_s)
        self.assertEqual(slow.token_s, estimate(workload, DDR5).token_s)

    def test_native_reference_has_its_own_capacity(self):
        result = estimate(Workload(host_mib=0), DDR5)
        self.assertEqual(result.weight_budget_bytes, 16 * GIB - 512 * MIB)
        self.assertEqual(result.external_bytes, 0)
        self.assertGreater(result.tokens_per_s, 0)

    def test_usb_and_request_size_change_decode_time(self):
        workload = Workload()
        default = estimate(workload, LEGACY[1], UsbLink(5))
        self.assertLess(estimate(workload, LEGACY[1], UsbLink(10)).token_s, default.token_s)
        small_chunks = replace(workload, chunk_kib=4)
        self.assertGreater(estimate(small_chunks, LEGACY[1], UsbLink()).token_s, default.token_s)


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cli_compares_all_profiles_and_marks_no_fit(self):
        result = self.run_cli("--parameters", "7000000000")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Simulated estimates only", result.stdout)
        for path in ("DDR2-800 USB", "DDR3-1600 USB", "DDR4-3200 USB", "DDR5-5600 native"):
            self.assertIn(path, result.stdout)
        self.assertEqual(result.stdout.count("NO FIT"), 1)

    def test_cli_rejects_invalid_assumptions(self):
        for flag, value in (
            ("--parameters", "0"),
            ("--host-mib", "-1"),
            ("--compute-ms", "nan"),
            ("--chunk-kib", "2048"),
            ("--usb-gbps", "20"),
        ):
            with self.subTest(flag=flag, value=value):
                result = self.run_cli(flag, value)
                self.assertEqual(result.returncode, 2)
                self.assertIn(flag, result.stderr)


if __name__ == "__main__":
    unittest.main()
