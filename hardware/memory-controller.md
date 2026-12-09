<!-- SPDX-License-Identifier: CERN-OHL-S-2.0 -->
<!-- Copyright (c) 2026 OpenRAM Bridge contributors -->

# Proposed memory-controller interface

This logical contract describes the boundary between firmware and the DDR controller wrapper. Use the chosen controller's native interface underneath it. Register addresses, clock speeds, bus width and PHY signals depend on the board.

| Interface item | Contract |
| --- | --- |
| Status | `INITIALIZING`, `READY` or `FAULT`. Publish generation and exposed capacity only in `READY`. |
| Request | `op` (read or write), `offset` (64-bit byte address), `length` (32-bit byte count) and staging-buffer destination or source. One outstanding command. Accept via a request/ready handshake or equivalent register doorbell. |
| Data | Byte order matches increasing addresses. Split into native bursts. Handle unaligned ends with byte enables or a serialized read-modify-write if the controller lacks byte enables. Never touch outside the allowed region. |
| Completion | One completion per accepted command, reporting success, range error or controller fault. Successful reads fill staging before completion. Successful writes are visible to the next command when completion is reported. |
| Reset | Cancel outstanding I/O and invalidate staging and exposed capacity. Reinitialize, check memory and clear the exposed range before returning to `READY`. |

The wrapper checks range and length independently of firmware. The controller manages generation-specific initialization, PHY calibration and refresh. It may backpressure transfers for refresh. Keep clock-domain crossings in a vetted bridge or FIFO if the USB and DDR interfaces use separate clocks. Firmware uses an implementation-defined deadline to handle stalled commands and moves the session to fault on expiry.

Before setting capacity, validate SPD or a board-specific allowlist against supported rank count, bus width and timings. Run address-alias and data-pattern checks, including the top of the exposed region. If identification, training, testing or clearing fails, expose no usable region. Start with one non-ECC DIMM, so successful transfer status carries no guarantee that memory errors were detected.

[Hardware architecture](architecture.md) · [USB protocol](firmware.md)
