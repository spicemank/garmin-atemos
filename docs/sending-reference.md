# Reading a handheld–collar exchange

The sending research traces both ends of a conversation. On the handheld a UI choice reaches an encoder. On the collar a receive handler can change a setting, queue a reply, or do nothing. A separate radio callback reports whether the collar finished sending. Only ordinary collar position/status has independent RF corroboration in this research. The following examples model firmware behavior with invented inputs.

## Inspect both sides

Run these commands from the repository root with stock Python. The first body represents a request by an invented handheld to select a 10-second reporting interval. The second is the example collar position with that effective interval. The third decodes the reference collection.

```sh
python3 -m atemos handheld 4203daa6
python3 -m atemos decode 4291a2c5678da001ef
python3 -m examples.read_exchanges
```

The handheld reader returns `update_interval` and `requested_seconds=10`. It reports the short checksum as unchecked because its initializer belongs to the saved registration context. The collar body independently yields `interval_s=10` after passing the position checksum. These invented bytes illustrate what one could compare in a paired trace. They carry no proof that a particular collar applied a request. For a large-window example, `python3 -m atemos handheld 0403020100000000008c` reads a type-zero request for a large report and verifies its CRC.

The reader expects a body from a window already identified as a handheld command. A four-byte pairing service frame has its own interpretation. The large reader can verify envelope integrity without knowing whether the collar was listening in the appropriate state. The I/Q listener remains specific to ordinary position reports. [Synthetic bodies with expected field values](../examples/exchange-bodies.json)

## Identification, one transmission at a time

The pending-state table below comes from collar dispatch at `0xb0089774` and local completion at `0xb0096650`. Time zero denotes the first successful device-ID transmission. The example assumes synchronization, available own-slot windows, successful preparation and an uninterrupted sequence.

| Relative time | Pending state | Collar sends | Successful continuation |
|---:|---:|---|---|
| 0 s | 7 | Extended 2, device ID | Set 6 |
| 2.5 s | 6 | Extended 1, capabilities | Set 10 |
| 5 s | 10 | Extended 5, software version | Set 11 |
| 7.5 s | 11 | Extended 6, product | Set 8 |
| 10 s | 8 | Extended 3, rescue/light | Set 31 if repeat latch is clear |
| 12.5 s | 31 | Ordinary position | Continue ordinary schedule when latch is clear |

Run `python3 -m examples.completion` to print the nominal timeline. The companion tests exercise failed sends, stale snapshots, the repeat latch, the enable gate and the internal reset.

The synthetic extended ID body is `42 02 04 03 02 01 00 63 d5`. The ID is the invented little-endian word 0x01020304. The last two bytes are computed under different CRC rules. A five-byte empty payload is a separate subtype-zero reply. Pending states 5 and 9 both construct it and normally advance to 31. State 9 has a constructor and continuation but no identified incoming transition in the traced graph.

**Why the sequence can stop or repeat.** The firmware keeps one pending state. Preparation snapshots it. The packet-sent interrupt eventually delivers the successful own-window event. The completion routine acts only when the snapshot is the wildcard 0xFF or matches the current state. If a new request replaces state 7 with 8 before the old completion arrives, the old ID completion leaves state 8 intact. A failed or cancelled window supplies no successful continuation. A successful send establishes what happened at the local radio. Acknowledgement from the handheld would require separate evidence.

**Why the gaps can differ from the selected interval.** A normal pending-state transition marks the next eligible own-slot for early service. It can therefore send identification replies every 2.5 seconds while ordinary positions are set to 30 seconds. When state 8 completes with the repeat latch set, it clears the latch and stays in 8 without forcing a fresh window. The repeated status can wait for an ordinary scheduled opportunity. A later successful status with the latch clear advances to 31.

**Enable and reset behavior.** The common setter gates states 5–11 on an extended-reply setting. The identification path enables it without an immediate persistence call. A subsequent general save can retain it. A separate internal value 0x12 resets the pending sequence to the ordinary path during preparation or completion. Its source is unresolved. The value in that RAM field is insufficient evidence of an on-air cancel operation.

## Ordinary and large command dispatch

The ordinary receiver classifies a one-byte operation. The original static enumeration covered 256 values, 24 special classifier entries and 33 receiver-table targets. Five compiled classes (22, 23, 29, 30 and 31) had no route from the classifier. E0, E1 and E3 are no-ops in the ordinary handler. E4 and several default values request the empty extended response, subject to the enable gate. Ordinary ID changes use a five-channel by twenty-slot address space. Out-of-range assignments are rejected. The displayed first ID component is the zero-based channel plus one. The second component is the slot index.

Dog-type selection feeds automatic, pointing, treeing and pet behavior profiles. The rate selector has eight encodings, D8–DF, of which the first five correspond directly to documented rates. The handheld reader returns the raw enum and null seconds for the three unmapped values. The saved-settings loader and a registration wrapper normalize enum 0 to 1, although the scheduler has a 2.5-second entry for enum 0.

A large command uses a 32-bit device ID, type and 32-bit little-endian value. The interpreted command type is zero. For an addressed request, value zero requests an 18-byte response. Values 355–359 select the five rate enums. The decision tree also covers direct light selection, rescue on/off, dog type, training, tone/vibration and peer-cache maintenance. In the cache path, 98 clears cached fields, while 99–354 can lower a cached value or refresh expired peer state. The user-facing meaning of that cached number is unresolved. The gaps 79–87, 90–93, 360–362, 364 and 366 through UINT32_MAX have no action in this dispatch. Unknown types retain their raw value. A zero device ID can have acquisition semantics, so the reader leaves that case dependent on context.

The action labels refer to the ordinary command window. For a service window, consult the [pairing state transitions and advertisement decoder](pairing.md).

## Pairing, share codes and hardware effects

In the collar's main radio state machine, 0 is position receiver, 1 is training receiver, 2 and 3 are pairing master and reconfiguration master, 4 is pairing slave, and 5 is factory. The pairing worker has its own substate and listening timer. A master can advance from a short service message to an eight-byte advertisement window. The slave can snapshot its settings, send an advertisement, then return to a four-byte listening window. During reconfiguration it receives an advertisement, updates the permitted registration settings, queues a service response and exits on completion. The master has a bounded retry branch. The listening watchdog expires after more than 120 seconds while armed. Its timer differs from the 300 ms master and 500 ms other-role callback delays. The proximity test uses radio-driver RSSI units.

Both 3.30 handhelds have six-character entry and display paths. Their registration representations contain a role distinction, device/model and radio settings. The older numeric helper exists in the images, but the inspected Atemos UI selected the six-character workflow. Alpha 100 8.60 provides a comparison with reachable five-digit entry and a different channel bound. A successful text parse establishes neither the handheld's downstream import decision nor physical pairing.

The handheld UI and the collar tables agree on two electrical modes and the traditional low/medium/high groupings. Of 18 linear display levels, 3, 7, 11, 15, 17 and 18 reuse traditional encodings. Thus one observed command cannot always identify which UI layout produced it. Tone and vibration use separate driver paths. The pulse driver serializes access, counts down in an interrupt and shuts down the output. The original analysis measured neither electrical intensity nor duration on a physical collar. The handheld's published key timeout and a timer value inside the collar refer to different parts of the system.

## Larger reports and automatic settings

The byte table identifies the meaning of each of the 18 byte positions for every type 0–7, including padding. Type 0 has a separate queued constructor. Type 4 is parser-only in this image. A zero written by the constructor becomes a validation rule only if the corresponding receiver checks it. Unknown types remain opaque. [All 144 byte positions](../reference/large-report-bytes.csv)

| Sample | How to read it |
|---|---|
| Type 0, idle configuration | The six 5-bit groups start at byte 7 in a little-endian word. The low 2 bits of each group select a light pattern and the high 3 bits are a secondary value. The sample's first three light selections are 1, 2 and 3. Its idle nested selector makes the example inert. |
| Type 1, position and status | Byte 13 is 0x59, giving behavior 1, GNSS quality 3 and rate enum 2. Byte 15 is 0xC3, giving a low-seven-bit level of 67 and a high flag of 1. Its high flag has no established retail label. |
| Type 2, beacon | Byte 13 is 0x26, giving light 2, rescue report 1 and automatic-light state 2. |
| Type 3, bark count | Bytes 15–16 are 34 12, giving 4,660 recognized events. The original recognition counter resets above 0x7FFF. |
| Type 4, compatibility | The parser consumes two low bits, five middle bits and one high bit of byte 13 and three low rate bits of byte 14. The example illustrates parsing only. |
| Type 5, capabilities | The capability word starts at byte 5. Byte 9 is a separate auxiliary value. |
| Type 6, missing values | Signed byte 0x80 and signed LE16 0x8000 mean −128 and −32768. The firmware getters emit these fixed sentinels. |
| Type 7, product | LE16 version 710, product character B, LE16 product 2895 and suffix zero. |

The automatic-light evaluator considers astronomical time, then the active behavior rule, then the bark-rate override. The time predicate checks its input and neighboring times offset by 1,800 seconds. Behavior rules cover parked, moving/default, on-point and treed. A nonzero bark threshold permits the final rule when the rolling rate reaches it. Later eligible rules win. Manual override inhibits automatic selection. The secondary value 7 normalizes to zero, and this build's secondary output setter returns immediately. The bark rate is computed over four bins spanning 16 seconds and scaled to one minute. It differs from the cumulative event total.

Rescue has both a persistent enable flag and a runtime state. Disabled, armed, suppressed and active are runtime states 0, 1, 2 and 3. Armed can enter active when reported battery is **strictly below 25**. Active forces rate enum 4. A subsequent battery increase alone does not clear active. Choosing a shorter user interval while active suppresses automatic re-entry until rearmed. On the wire the rescue getter reports disabled as 0, enabled as 1, and active as 2. A 120-second interval by itself does not identify rescue.

## Radio scheduling and measured limits

Preparation targets a future slot, writes its body and expected length to a queue descriptor, and a later window consumer delivers the bytes to the modem. Relative to the cycle phase, the start of ordinary telemetry's nominal window is `(125 × slot + 50) mod 2500` ms. The time-derived path uses a week/seconds representation with a 4 ms offset and millisecond rounding. Another path uses a local counter and a saved offset. The absolute epoch, fallback behavior in every state, and physical antenna-on timing remain unverified.

Profile 1 needs 25.6, 38.4 or 41.6 ms for an entire 4-, 8- or 9-byte burst before ramp effects. Profile 2 needs 32 or 48 ms for 10 or 18 bytes. Profiles 1 and 2 have five symbol periods of programmed ramp delay. The apparent six-symbol tail in the original observations remains unexplained. Requested channels 0–6 select the ordinary profile, 9–14 select the alternate and 7–8 fail channel validation. Two ordinary indices and one alternate index map near 153 MHz. Compiled channel support alone establishes no retail deployment. [Derived frequencies, airtimes and modem settings](../reference/radio-profiles.json)
