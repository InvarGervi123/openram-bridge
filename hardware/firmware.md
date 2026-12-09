<!-- SPDX-License-Identifier: CERN-OHL-S-2.0 -->
<!-- Copyright (c) 2026 OpenRAM Bridge contributors -->

# Proposed USB firmware protocol v0

Use one vendor-specific USB interface with one bulk OUT endpoint for requests and one bulk IN endpoint for responses. Endpoint addresses are read from descriptors. A future board needs an assigned or authorized VID/PID. The host sends one complete frame and waits for its response before starting another.

A frame is a fixed 24-byte header followed by an opcode-dependent payload. Parse the stream across USB transfers using these lengths. USB packet boundaries have no framing meaning. All multibyte integers are unsigned little-endian.

| Offset | Bytes | Field | Rules |
| ---: | ---: | --- | --- |
| 0 | 4 | Magic | ASCII `ORAM` |
| 4 | 1 | Version | `0` for this draft |
| 5 | 1 | Opcode | Echo the request opcode in the response |
| 6 | 2 | Status | Zero in requests, result code in responses |
| 8 | 4 | Tag | Nonzero host-chosen identifier, echoed in the response |
| 12 | 8 | Offset | Byte offset in the exposed region, echoed in the response |
| 20 | 4 | Length | Requested length in requests. Actual response payload length in responses. |

| Opcode | Request | Successful response |
| --- | --- | --- |
| `0x01 GET_INFO` | Offset and length zero. No payload. | 16 bytes. DDR generation (`u8`, value 2, 3 or 4), three zero bytes, maximum read/write payload bytes (`u32`), exposed capacity bytes (`u64`). |
| `0x02 READ` | Offset and requested length. No payload. | Exactly the requested bytes, buffered before the response header is sent. |
| `0x03 WRITE` | Offset, length and exactly that many payload bytes. | Header with zero payload bytes after controller completion. |

The maximum read/write payload is implementation-defined and must be between 4 KiB and 1 MiB inclusive. READ and WRITE require a positive length within that maximum and accept byte-granular offsets. Use `length <= capacity` and `offset <= capacity - length` before dispatch so address checks cannot wrap. Ranges use a zero-based offset and exclude the end byte.

Status codes are `0 OK`, `1 BAD_REQUEST`, `2 NOT_READY`, `3 OUT_OF_RANGE`, and `4 IO_ERROR`. All error responses have zero payload bytes. Requests with bad magic or version, unknown opcodes or WRITE lengths above the absolute 1 MiB protocol cap may leave framing ambiguous. Halt the interface and require USB reset and reconfiguration for these cases. Consume or discard the declared WRITE body before responding to other WRITE errors. After framing loss, a truncated transfer or a host timeout, the host resets and reconfigures the device and discards external allocations. Tags correlate responses and do not deduplicate writes.

On startup or after reset, report `NOT_READY` until DDR is initialized and the exposed region cleared. In a controller fault, report `IO_ERROR` and invalidate the session until the device is reset. A failed WRITE may have altered some bytes. The host rebuilds its external pool from local data after any session loss.

~~~mermaid
sequenceDiagram
    participant Host
    participant FW as USB firmware
    participant DDR as Controller and DIMM
    Host->>FW: GET_INFO
    FW-->>Host: Capacity and maximum request size
    Host->>FW: READ tag offset length
    FW->>FW: Validate header and bounds
    FW->>DDR: Read byte range into staging buffer
    DDR-->>FW: Complete with data or error
    FW-->>Host: Status and read payload on success
~~~

[Memory-controller interface](memory-controller.md)
