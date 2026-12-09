# SPDX-License-Identifier: MIT
"""Deterministic estimates for a host that streams model weights from USB RAM."""

import argparse
import math
from dataclasses import dataclass

MIB = 2**20
GIB = 2**30
GB = 10**9


@dataclass(frozen=True)
class Memory:
    name: str
    capacity_gib: int
    rate_mtps: int
    latency_ns: int

    @property
    def capacity_bytes(self) -> int:
        return self.capacity_gib * GIB

    @property
    def peak_bytes_per_s(self) -> float:
        # One logical 64-bit data path, including both DDR5 subchannels.
        return self.rate_mtps * 10**6 * 8

    @property
    def payload_bytes_per_s(self) -> float:
        return self.peak_bytes_per_s * 0.70

    @property
    def latency_s(self) -> float:
        return self.latency_ns / 10**9


LEGACY = (
    Memory("DDR2-800", 2, 800, 90),
    Memory("DDR3-1600", 4, 1600, 75),
    Memory("DDR4-3200", 8, 3200, 65),
)
DDR5 = Memory("DDR5-5600", 16, 5600, 60)


@dataclass(frozen=True)
class UsbLink:
    gbps: int = 5

    @property
    def payload_bytes_per_s(self) -> float:
        return self.gbps * GB * 0.70 / 8

    def path_bytes_per_s(self, memory: Memory) -> float:
        # The bridge stages the complete DDR read before sending the USB reply.
        return 1 / (1 / memory.payload_bytes_per_s + 1 / self.payload_bytes_per_s)

    def read_s(self, memory: Memory, size: int, chunk_bytes: int) -> float:
        requests = (size + chunk_bytes - 1) // chunk_bytes
        setup_s = 80 / 10**6 + memory.latency_s
        return requests * setup_s + size / self.path_bytes_per_s(memory)


@dataclass(frozen=True)
class Workload:
    parameters: int = 3_000_000_000
    weight_bits: int = 4
    weight_overhead_mib: int = 128
    host_mib: int = 1536
    runtime_mib: int = 512
    chunk_kib: int = 1024
    compute_ms: float = 60.0

    @property
    def weight_bytes(self) -> int:
        packed = (self.parameters * self.weight_bits + 7) // 8
        return packed + self.weight_overhead_mib * MIB


@dataclass(frozen=True)
class Estimate:
    weight_budget_bytes: int
    external_bytes: int | None
    token_s: float | None

    @property
    def tokens_per_s(self) -> float | None:
        if self.token_s is None:
            return None
        return 1 / self.token_s


def estimate(
    workload: Workload,
    memory: Memory,
    link: UsbLink | None = None,
) -> Estimate:
    """Estimate warm, batch-one decode after placing weights in host RAM first."""
    host_bytes = workload.host_mib * MIB if link else memory.capacity_bytes
    reserved_bytes = workload.runtime_mib * MIB
    if reserved_bytes > host_bytes:
        return Estimate(0, None, None)

    local_budget = host_bytes - reserved_bytes
    total_budget = local_budget + (memory.capacity_bytes if link else 0)
    if workload.weight_bytes > total_budget:
        return Estimate(total_budget, None, None)

    local_bytes = min(workload.weight_bytes, local_budget)
    external_bytes = workload.weight_bytes - local_bytes
    local_memory = DDR5 if link else memory
    local_s = local_bytes / local_memory.payload_bytes_per_s
    if local_bytes:
        local_s += local_memory.latency_s
    external_s = link.read_s(memory, external_bytes, workload.chunk_kib * 1024) if link else 0
    token_s = workload.compute_ms / 1000 + local_s + external_s
    return Estimate(total_budget, external_bytes, token_s)


def integer_at_least(minimum: int):
    def parse(value: str) -> int:
        number = int(value)
        if not minimum <= number <= 2**63 - 1:
            raise argparse.ArgumentTypeError(f"expected an integer from {minimum} to 2^63 - 1")
        return number

    return parse


def nonnegative_ms(value: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("expected a finite, nonnegative duration")
    return number


def main() -> None:
    defaults = Workload()
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--parameters", type=integer_at_least(1), default=defaults.parameters,
                        help="model parameter count")
    parser.add_argument("--weight-bits", type=int, choices=(2, 3, 4, 5, 6, 8, 16, 32),
                        default=defaults.weight_bits, help="bits per packed weight")
    parser.add_argument("--weight-overhead-mib", type=integer_at_least(0),
                        default=defaults.weight_overhead_mib, help="weight metadata in MiB")
    parser.add_argument("--host-mib", type=integer_at_least(0), default=defaults.host_mib,
                        help="host RAM allocated to the workload in USB scenarios")
    parser.add_argument("--runtime-mib", type=integer_at_least(0), default=defaults.runtime_mib,
                        help="host-only budget for runtime, KV cache and staging")
    parser.add_argument("--chunk-kib", type=int, choices=(4, 16, 64, 256, 1024),
                        default=defaults.chunk_kib, help="USB read request size in KiB")
    parser.add_argument("--compute-ms", type=nonnegative_ms, default=defaults.compute_ms,
                        help="compute time per decoded token in ms")
    parser.add_argument("--usb-gbps", type=int, choices=(5, 10), default=5,
                        help="USB signaling rate in Gbit/s")
    options = vars(parser.parse_args())
    link = UsbLink(options.pop("usb_gbps"))
    workload = Workload(**options)

    print("Simulated estimates only | warm, batch-one decode")
    print(f"Weights: {workload.weight_bytes / GIB:.3f} GiB | USB: {link.gbps} Gbit/s")
    print(f"USB scenarios: {workload.host_mib} MiB host allocation, {workload.chunk_kib} KiB requests")
    print(f"All scenarios: {workload.runtime_mib} MiB host runtime reserve, {workload.compute_ms:g} ms compute/token")
    print()
    headers = ("Memory path", "Module GiB", "DRAM GB/s*", "Path GB/s", "4 KiB us",
               "Weight GiB", "USB GiB/token", "Token ms", "Tokens/s")
    widths = (19, 10, 10, 9, 8, 10, 13, 8, 9)
    row_format = f"{{:<{widths[0]}}} " + " ".join(f"{{:>{width}}}" for width in widths[1:])
    print(row_format.format(*headers))

    for memory in (*LEGACY, DDR5):
        path_link = None if memory is DDR5 else link
        result = estimate(workload, memory, path_link)
        path_bytes_per_s = memory.payload_bytes_per_s
        read_s = memory.latency_s + 4096 / path_bytes_per_s
        if path_link:
            path_bytes_per_s = path_link.path_bytes_per_s(memory)
            read_s = path_link.read_s(memory, 4096, workload.chunk_kib * 1024)

        inference = ("-", "-", "NO FIT")
        if result.token_s is not None:
            inference = (f"{result.external_bytes / GIB:.3f}", f"{result.token_s * 1000:.1f}",
                         f"{result.tokens_per_s:.3f}")
        print(row_format.format(
            f"{memory.name} {'USB' if path_link else 'native'}",
            memory.capacity_gib, f"{memory.peak_bytes_per_s / GB:.2f}", f"{path_bytes_per_s / GB:.3f}",
            f"{read_s * 10**6:.2f}", f"{result.weight_budget_bytes / GIB:.3f}", *inference,
        ))
    print("\n* Theoretical DRAM peak. Path GB/s excludes per-request setup.")


if __name__ == "__main__":
    main()
