# ANT, host responses and factory diagnostics

The collar firmware also sends data to an accessory controller and to the attached host. Each interface has its own message IDs, direction and framing. For example, 0x4E is an ANT controller broadcast message. Its application payload contains a separate page number. A VHF trace reader cannot directly consume either one.

## Accessory pages

| Collar role | Channel | RF and cadence | Application |
|---|---|---|---|
| Secondary, device type 0x10 | Reuse a matching channel or allocate one of eight | 2457 MHz, 8192 ticks at 32768 Hz, 4 Hz | Peer information and camera controls |
| Master, device type 0xDE, first role | 6 | 2469 MHz, 8192 ticks, 4 Hz | Configuration, identity, status and transfer |
| Master, device type 0xDE, second role | 7 | 2468 MHz, 2048 ticks, 16 Hz | Related transfer/session role |

The MCU wraps ANT messages for the CC2567 using vendor HCI command 0xFDD1. ANT data messages 0x4E, 0x4F and 0x50 respectively carry broadcast, acknowledged and burst data. An application page is eight bytes once the channel and controller framing are removed. A controller ACK belongs to that link.

**Master transmit pages.** Page numbers below are decimal.

| Page | Transmitted information |
|---:|---|
| 1 | Collar registration configuration. The ordinary advertisement alternates this page with page 17. |
| 2 | LE32 unit identifier in bytes 4–7 |
| 3, 4 | Two seven-byte pieces of a stored peer identity |
| 5, 8, 9 | Numeric peer or session value in byte 1 |
| 6 | Eight seven-bit version-related values packed into bytes 1–7 |
| 7 | LE32 capabilities in bytes 4–7 |
| 17 | Configured rate in byte 1 bits 0–2 and large-window flag in bit 3 |
| 18 | GNSS quality, rescue and rate in byte 1, LED and numeric peer status in byte 2, reported battery in byte 3 and a session word in bytes 4–7 |
| 19 | Numeric activity in byte 1 bits 0–2, bit 3 set, and a session word in bytes 4–7 |
| 20 | Rolling recognized barks per minute in byte 1 and LE16 recognized-event total in bytes 2–3 |
| 23 | Seven 0xFF data bytes |

**Synthetic example.** Read `12 27 02 4b 04 03 02 01` as a master-transmitted page. The first byte 0x12 means decimal page 18. Byte 1 gives GNSS quality 3, rescue report 1 and configured rate 2. Byte 2 gives LED pattern 2. Byte 3 is a reported battery value of 75. The session word is the invented 0x01020304. For page 20, `14 0f 34 12 00 00 00 00` represents 15 recognized barks/minute and 4,660 total.

The master receive path recognizes pages 2, 10, 11, 12, 14, 15, 16, 21 and 22. These cover numeric or peer identity, imported settings, session requests, and packed state. Pages 14 and 15 copy an extra byte of adjacent internal storage in the padded callback record. The air page still has eight bytes. The two master receive callbacks accept broadcast or acknowledged application data and ignore burst messages on this path.

**Secondary direction matters.** A received page 2 has no page-specific effect in the traced handler. Received page 7 supplies a numeric byte at offset 1, two LE16 fields at offsets 2 and 4, an opaque byte at 6 and a peer state at 7. The source matches state 7 to recording. The same page number on a master transmit channel represents capabilities. A secondary-transmitted acknowledged page 16 carries a session identifier, a wrapping counter and a command. SDK enums identify stop, record and still-image operations. Interpreting a state-dependent operation requires available peer status.

**Bundled transfers.** An eight-byte header starts with 0x37. Bytes 4–7 hold the little-endian count of following page bytes. The count must be divisible by eight and match the actual remaining length. Requested pages append in order 2, 3, 4, 5, 6, 23, 7. For example, `37 00 00 00 08 00 00 00 17 ff ff ff ff ff ff ff` declares eight data bytes and contains one decimal page 23. The transport fragments bundles into eight-byte chunks. Its sequence begins at zero, cycles through 1, 2, 3 and marks the last fragment. Burst transfer alone supplies no ANT-FS session evidence.

## Host dispatch and reporting

The original host analysis bounded 27 active collar-settings packet IDs and 17 selector partitions. Each partition classified all 65,536 selector values. The scope was the first reachable case, return or call boundary. An active case may invoke a generic library callback that returns immediately. The settings partition, for example, has 65,509 selectors ending at a return and 27 taking other paths. [Counts and firmware entry points for all 17 partitions](../reference/host-selector-coverage.csv)

| Namespace | Recovered behavior |
|---|---|
| Outer packet | Dispatches collar settings, diagnostics and generic services. The same outer ID can reach several listeners. |
| Command data | Outer ID 10 carries a separate command selector. The generic software covers transfer aborts and almanac, route, track and waypoint transfers. Some commands forward to an indirect GNSS driver. |
| ACK and continuation | Outer 6 routes acknowledgements by the ID being acknowledged. FA and FB route transfer continuation. File and system transfers track their own completion. |
| Local settings reports | BDF is a five-byte registration report. 1CB7 is a nine-byte settings report. Both can carry registration data and are poor choices for sharing a real-device sample. |
| Host product exchange | A product response acknowledged as FF can trigger extended product data F8, followed by protocol array FD when F8 is acknowledged. |
| Generic transfers | A transfer can end with Transfer Complete 0C. Navigation/file records and clock responses use their own schemas. Some cases dispatch to inactive local actions. |

The factory radio tunnel is a distinct 32-byte family. It wraps an internal eight-byte service header, a bounded data/padding region and a trailing software integrity byte. The public USB transfer header is twelve bytes. Factory mode, submode and expected length matter before dispatch. Much of the original host inventory deals with local hardware settings or bulk file/track transfers, outside the ordinary handheld-to-collar exchange. The downstream GNSS-chip protocol, all private payload meanings and hardware register effects remain unresolved.

## Interpreting factory error reports

The two reference patterns have lengths 8 and 64. The short reference is `01 23 45 67 89 ab cd ef`. In the hash-pinned collar image they start at file offsets 0xA7F26 and 0xA7F66. The 8-byte load initializes only the first eight bytes of the working buffer.

For a received pattern of matching length, the diagnostic routine counts the set bits in the XOR with the selected reference. There are two separate results. Every differing bit contributes to the total (0–64 or 0–512). The failure counter increments once for a packet with any difference in the **first three bytes**. The report retains the total in a five-entry history, and one event field carries only its low eight bits.

| Synthetic received short pattern | Differing bits | Failure-counter increment |
|---|---:|---:|
| 01 23 45 67 89 AB CD EF | 0 | 0 |
| 00 23 45 67 89 AB CD EF | 1 | 1 |
| 01 23 45 67 89 AB CD EE | 1 | 0 |

For a 64-byte reference and its bitwise complement, the full mismatch count is 512, the low event byte is zero and the counter increments. The 0x1FD diagnostic response goes to the local host. The short comparison path builds a 76-byte host report. The 64-byte path has its own reporting behavior. Neither supplies evidence that a remote handheld acknowledged an ordinary command.
