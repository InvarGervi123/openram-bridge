<!-- SPDX-License-Identifier: CERN-OHL-S-2.0 -->
<!-- Copyright (c) 2026 OpenRAM Bridge contributors -->

# Proposed hardware architecture

Status: preliminary design for review. No schematic, PCB, firmware, gateware or prototype exists.

## Data path

OpenRAM Bridge would expose one volatile, byte-addressed memory region to one host application. The host would keep the inference runtime and its working state in local memory. A host-side library would stage model weights in the external pool and fetch chunks into host buffers as needed. The v0 design uses explicit user-space I/O, with no operating-system memory registration or paging. A disconnect invalidates every external allocation, so the host needs a local copy of the model to rebuild the pool.

~~~mermaid
flowchart LR
    Model["Local model file"] --> Runtime["Host AI runtime"]
    Runtime <--> Buffer["Host weight buffer and USB client"]
    subgraph Bridge["Proposed bridge"]
        USB["USB device and firmware"]
        Staging["Request and response staging"]
        Ctrl["DDR controller and PHY"]
        DIMM["One keyed DIMM slot"]
        Power["External supply and sequenced rails"]
        USB <--> Staging
        Staging <--> Ctrl
        Ctrl <--> DIMM
        DIMM -->|SPD| Ctrl
        Power --> USB
        Power --> Ctrl
        Power --> DIMM
    end
    Buffer <-->|"USB bulk OUT and IN"| USB
~~~

## Board and host boundaries

| Block | Proposed choice |
| --- | --- |
| USB device | One vendor-specific USB 3.x interface with bulk OUT and IN endpoints. Aim for USB 5 Gbit/s signaling first. |
| Buffering | One request at a time. Choose a bounded staging size the hardware can hold. The wire protocol caps that size at 1 MiB. |
| DDR | Prototype one supported DDR3 non-ECC unbuffered DIMM and controller/PHY first. Treat DDR2 and DDR4 as separate board or validated daughterboard variants. |
| Module detection | Check the keyed slot and board variant. Read SPD, validate geometry and supported timings, configure the controller and expose capacity only after initialization and memory checks. |
| Power | Use a dedicated external supply as the proposed starting point. Specify generation-appropriate rails, termination, reset and sequencing during hardware design. Prevent backfeed into USB VBUS. Insert or remove DIMMs with power disconnected. |
| Host | Use a user-space USB client with exclusive access to the device. Keep a local copy of model weights and treat USB allocations as disposable. |

Each generation needs its own verified connector, pinout, voltage, timing and controller support. Any adapter needs engineering review. The memory controller owns refresh and initialization. Firmware must expose failures and never advertise uninitialized memory. Reinitialize and clear the exposed region before handing it to a new session. No DMA into host address space is exposed by the protocol.

## Prototype milestones

1. Choose a controller/PHY combination and one supported DIMM. Review timing margins, signal integrity, power budget and part availability before building.
2. Validate DDR initialization and test for data integrity, address aliasing, refresh stability and fault recovery at the target clock.
3. Validate the USB protocol with data round trips, range errors and disconnect/reset cases. Measure latency and sustained payload bandwidth at multiple request sizes.
4. Integrate one offline inference runtime. Report the model, quantization, system RAM, link and request size with measured token rates. Compare the total cost and energy use with locally available alternatives before claiming a reuse benefit.

[USB firmware protocol](firmware.md) · [Memory-controller interface](memory-controller.md) · [Simulator assumptions](../docs/model.md)
