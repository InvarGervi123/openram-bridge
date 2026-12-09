# Simulator model

The Python proof of concept is a deterministic timing and capacity model for warm, batch-one autoregressive decoding. It starts with weights already placed in memory. Rates, capacities, efficiencies, latencies and compute time are scenario inputs, and all outputs are analytical estimates.

## DDR profiles

Each profile represents one logical 64-bit data path. The DDR5 row models two 32-bit subchannels as a single aggregate path. Module sizes are illustrative, and the latency column is an assumed first-data delay. The figures do not describe any particular DIMM or machine.

| Profile | Memory path | Module GiB | MT/s | Peak GB/s | Assumed first-data delay |
| --- | --- | ---: | ---: | ---: | ---: |
| DDR2-800 | USB bridge | 2 | 800 | 6.40 | 90 ns |
| DDR3-1600 | USB bridge | 4 | 1,600 | 12.80 | 75 ns |
| DDR4-3200 | USB bridge | 8 | 3,200 | 25.60 | 65 ns |
| DDR5-5600 | Native | 16 | 5,600 | 44.80 | 60 ns |

GiB and MiB are binary units. GB/s and Gbit/s are decimal units.

## Capacity and timing

1. Weight bytes equal `ceil(parameters × weight bits / 8) + metadata bytes`. Metadata represents format overhead such as scales and packing overhead beyond the packed weight array.
2. Host-only runtime memory is reserved first. The remainder holds as many weights as possible. The external module holds the rest in USB scenarios. The estimate reports `NO FIT` if the runtime reserve exceeds the host allocation or the weights exceed the combined weight budget. The native case uses the DDR5 module as the entire host allocation.
3. Peak DRAM bandwidth is `MT/s × 10^6 × 8 bytes`. DRAM payload bandwidth is assumed to be 70% of peak. USB payload bandwidth is assumed to be 70% of its signaling rate divided by eight. These two efficiencies are modeling choices. USB-IF specifies the signaling rates used here. [USB 3.2](https://www.usb.org/usb-32-0)
4. An external read is staged in the bridge before the USB reply. For `N` bytes, the model adds `N / DDR payload B/s` and `N / USB payload B/s`. Each request adds an assumed 80 µs of USB, firmware and scheduling overhead plus the profile's DRAM first-data delay. Requests are serialized. The `Path GB/s` column excludes request setup and uses the reciprocal of the sum of the two per-byte costs. The `4 KiB us` column includes setup.
5. Each decoded token reads every weight once. The local weight read is modeled as one sequential stream using the DDR5 payload rate and one first-data delay. Token time is the sum of this read, the external reads in USB-sized chunks and the configured compute time. Tokens/s is the reciprocal of token time.

## Default simulated comparison

These estimates come from running `python simulate.py` with the default 5 Gbit/s link and 1 MiB requests. The default workload fits all four configurations with about 0.522 GiB streamed per token in each USB scenario.

| Memory path | Weight budget (GiB) | Path throughput (GB/s) | 4 KiB read (µs) | Token time (ms) | Tokens/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| DDR2-800 over USB | 3.000 | 0.399 | 90.37 | 1,543.3 | 0.648 |
| DDR3-1600 over USB | 5.000 | 0.417 | 89.89 | 1,480.7 | 0.675 |
| DDR4-3200 over USB | 9.000 | 0.427 | 89.66 | 1,449.4 | 0.690 |
| Native DDR5-5600 | 15.500 | 31.360 | 0.19 | 112.1 | 8.920 |


## Interpreting the comparison

The native DDR5 row is a reference for a larger-memory host. The USB rows share the same smaller host allocation, compute time and modeled local bandwidth. Their external bandwidth is mostly constrained by USB. The `--host-mib` setting affects only the USB rows. If the full model fits in host RAM, the USB path transfers zero weight bytes per token.

The model omits prompt processing, startup and weight uploads, host-side copy costs, contention, cache reuse, accelerator transfers and overlap between host compute and reads. KV-cache size and growth are represented only by the fixed runtime allowance. Sparse models or runtimes that reuse some weights across tokens may move fewer bytes. Long prompts may exceed the assumed runtime allowance. To represent a specific workload, set the size of its stored weights, its runtime budget and its compute time independently.
