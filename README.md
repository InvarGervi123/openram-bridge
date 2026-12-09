# OpenRAM Bridge

**Give discarded memory a second life in offline AI.**

Schools, libraries, repair groups and community labs may have a supply of retired computers and an unreliable internet connection. OpenRAM Bridge explores whether the DDR2, DDR3 and DDR4 modules in those computers could make it cheaper to keep a small language model available locally. A working bridge could help extend the life of usable electronics and support lessons, reference material and local-language tools without a cloud subscription or a live connection.

Technological independence starts with designs people can inspect, repair and adapt. The simulator runs offline with Python alone. The hardware specifications can be studied and shared under an open hardware license.

## Project status

| Implemented | Proposed |
| --- | --- |
| Python simulator for capacity, throughput, read latency and estimated decode performance | USB-attached volatile memory using a salvaged DIMM |
| Repeatable DDR2, DDR3 and DDR4 comparisons against native DDR5 | USB firmware, DDR controller, and host integration |
| Automated tests and GitHub Actions CI | Board design, electrical validation and measurements |

**This proof of concept is software and design documentation. No physical bridge has been built or tested.** The simulator applies a timing model to a hypothetical workload. It neither runs a neural network nor reports measured benchmarks.

## Run the simulator

From the repository directory, run these commands with Python 3.11 or later. The simulator needs no packages, model downloads, device or internet connection.

~~~sh
python simulate.py
python simulate.py --usb-gbps 10
python simulate.py --parameters 7000000000 --weight-bits 4 --host-mib 1536
python -m unittest discover -s tests -v
~~~

The default scenario uses a 3-billion-parameter model with 4-bit weights and 128 MiB of weight metadata. It sets aside 512 MiB on the host for runtime state, KV cache and staging. The bridge scenarios start with 1,536 MiB of host RAM and stream the weight bytes that spill beyond the host's 1 GiB weight budget. The native reference uses 16 GiB of DDR5.

Each row shows the example module size, theoretical DRAM bandwidth, modeled path throughput and the completion time of an isolated 4 KiB read. It also reports the usable weight budget, the weight bytes moved across USB per decoded token, and estimated token time and rate. `NO FIT` means the modeled capacity constraints were exceeded.

The default USB path makes room for more weights on the constrained host, but bringing those weights back for each token dominates simulated decode time. Run the 10 Gbit/s case and change the chunk size to see how throughput and request overhead affect the result. [Model assumptions and comparison](docs/model.md)

## Proposed hardware

The host would access the module as an application-managed pool for model weights. Inference would run on the host CPU or accelerator. The bridge would expose byte-range reads and writes over USB, with a generation-specific DDR controller and a separately powered DIMM.

- [Hardware architecture, Mermaid diagrams and prototype milestones](hardware/architecture.md)
- [Preliminary USB firmware wire protocol](hardware/firmware.md)
- [Preliminary memory-controller interface](hardware/memory-controller.md)

A future physical prototype would need to establish whether salvaged modules, the controller, board and power supply can meet local cost and repairability goals. Useful contributions include reproducible workload assumptions, module availability reports and proposed measurements against inexpensive local alternatives.

## Licenses

- The simulator, tests, CI and general documentation use the [MIT License](LICENSE).
- The design specifications and diagrams in [hardware/](hardware/) use the [CERN Open Hardware Licence Version 2 – Strongly Reciprocal](hardware/LICENSE), SPDX `CERN-OHL-S-2.0`.
