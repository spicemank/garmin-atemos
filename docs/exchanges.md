# What the handheld and collar send

For command-body examples, transmission completion, interruption cases and the larger-report byte table, see the [detailed sending reference](sending-reference.md). The [coverage index](research-coverage.md) records the scope of each research area.

## Try a round trip with your own handheld

Start the listener and place your paired collar where your handheld shows a fix. On an Atemos 100, open the dog in **Dog List → Show Info**, open its menu, and choose **Change Update Rate**. Record the current setting, select another supported interval, and watch several ordinary reports. Compare the decoded `interval_s` and the difference between successive `time_s` values on the same stream. A missed burst stretches the measured gap by a multiple of the interval. Restore your original setting afterward. This exercises the handheld sender, collar settings and independent receiver in one experiment. [Garmin owner’s manual, “Changing the Dog Collar Device Update Rate”](https://www8.garmin.com/manuals/webhelp/atemos100withkt15/EN-US/Atemos_100_with_KT15_OM_EN-US.pdf)

For a new collar, follow wireless pairing in the same manual. The collar's pairing indication and **Dog List → Add Dog** put the two devices in the corresponding setup workflow. A person sharing a collar can supply the appropriate track or control code through the handheld UI. Use the issued code for the intended role. A visible light change is another observable interaction on supported hardware. The paired handheld's **Adjust Collar Light** menu offers steady, slow blink and fast blink. [Garmin owner’s manual, “Dog Collar Device Setup” and “Turning On the Collar Light”](https://www8.garmin.com/manuals/webhelp/atemos100withkt15/EN-US/Atemos_100_with_KT15_OM_EN-US.pdf)

Decode an invented eight-byte advertisement and follow the two peers through their receive windows in the [Atemos pairing reference](pairing.md).

## Message families recovered from firmware

| Context | Body size | Direction and purpose | Evidence |
|---|---:|---|---|
| Ordinary control | 4 | Handheld to collar. Address, slot, command and software CRC. Settings and hardware capabilities govern the effect. | Handheld encoder and collar dispatch |
| Pairing service | 4 | Short service exchanges between pairing peers | Collar pairing state machine |
| Pairing advertisement | 8 | Exchange registration parameters, including slot, channel, rate and model | Collar constructor and parser |
| Ordinary telemetry | 9 | Collar position, behavior, battery and effective rate | Constructor and RF |
| Extended reply | 9 | Collar identification, capabilities, version and settings | Collar constructors and TX completion |
| Large command | 10 | Acquisition or addressed handheld request, with a 32-bit device ID and value | Collar dispatch |
| Large report/configuration | 18 | Device information, telemetry or queued settings exchange | Constructor and parser, type-dependent |
| Factory service | 32 | Service message carried inside a factory-mode radio body | Service-state dispatch |
| Factory diagnostics | 8 or 64 | Known patterns for counting receive bit errors | Diagnostic state machine |

Each side configures its receive length for the active window. The same length can serve different purposes. A successful local send, a received reply and a physical effect are three distinct observations.

### Ordinary handheld actions

| Recovered function | What establishes its meaning |
|---|---|
| Identity and timing | Channel and slot form a five-by-twenty address space. The collar persists ID changes and selects the requested update interval from its scheduler table. |
| Dog behavior profile | Settings distinguish automatic, pointing, treeing and pet profiles. This setting feeds the behavior classifier. |
| Telemetry and identification | Handheld requests can schedule an ordinary position, an empty extended reply or a sequence of identification reports. Some extended states require an enable flag. |
| Rescue | A persistent enable flag and a runtime low-battery state are separate. A 120-second interval alone cannot identify how that rate was selected. |
| Lighting | Direct selection supports off, two flash patterns and steady light. Automatic light rules use a separate configuration record and allow manual override. |
| Tone and vibration | Separate driver paths select a tone pattern or a timed vibration on supported hardware. |
| Training | Handheld presets distinguish Momentary and Continuous. Traditional profiles expose low, medium and high ranges with six levels each. Linear selection exposes eighteen levels, six of which reuse traditional encodings. The exact electrical output was not measured. |
| Secondary accessory | Association start/refresh and stop, plus conditional camera record, stop and still-image operations, reach a separate ANT path. The ANT SDK enum names corroborate the camera actions. |

The large-command path repeats several of these operations and adds peer-cache maintenance. It covers response requests, tone/vibration, training, four light settings, rescue, dog type and rate. Some numeric values map to a default or an inactive handler. A UI label alone does not establish a VHF message. For example, handheld contacts and canned messages belong to the handheld feature set.

### Reading a trace from a paired handheld

For a passive trace of an ordinary four-byte message, the operation byte is at offset 2. A normal-position request has value 0xE2. The extended-status and identification requests are 0xE4 and 0xF7 respectively. The firmware's identification handler enables extended replies before queuing the first one. This explains why a lone status request can produce no extended report. Values 0xE1 and 0xE3 have no effect in ordinary receive context even though the pairing state machine uses related service values.

An interval selection is especially easy to compare with the next position report. In the 7.10 ordinary handler, values 0xD8 through 0xDC correspond to the five rate enums 0 through 4. In a trace from the update-rate experiment, a selection of 10 seconds should therefore give operation byte 0xDA, followed by ordinary telemetry reporting rate enum 2. In the larger command family the same five selections occupy operation values 355–359. These values come from static dispatch. The supplied I/Q listener extracts the returning ordinary position. It does not extract the four-byte request.

### Pairing and registration

The firmware distinguishes pairing master, reconfiguration master and slave. A service exchange opens a listening window, an advertisement carries temporary settings, and only the appropriate substate consumes them. Signal-strength gating, reply scheduling, retries and a listening timeout also apply. The measured quantity used by the RSSI gate is in driver units. The handheld's six-character share text is a representation of a registration record. Both 3.30 images contain parsers and encoders, and a separate legacy numeric helper exists. Text parsing, UI permission and acceptance by the collar have different evidence.

### Extended replies

Bytes 0 and 1 carry the address and subtype. Bytes 2–6 carry up to five data bytes. Byte 7 contains an MSB-first CRC-8 over bytes 0–6 (polynomial 0x97, initial 0xAF). Byte 8 covers bytes 0–7 with a reflected CRC-8 (polynomial 0x8C, initial 0xD5). Neither checksum has a final XOR.

| Subtype | Data in the 7.10 constructor |
|---:|---|
| 0 | Five zero bytes. Its meaning depends on the pending state. |
| 1 | Little-endian 32-bit capabilities at bytes 2–5 |
| 2 | Little-endian 32-bit device ID at bytes 2–5 |
| 3 | Rescue state in byte 2 bits 3–2 and light pattern in bits 1–0 |
| 5 | Little-endian software version at bytes 2–3, 710 for version 7.10 |
| 6 | Product character in byte 2, LE16 product number at bytes 3–4 and suffix in byte 5 |

On an uninterrupted identification exchange, the collar schedules **ID → capabilities → software version → product → rescue/light → ordinary position**. Local successful TX completion advances each step. The scheduler requests the next own-slot opportunity, nominally one cycle later. It guards against an intervening request replacing the prepared state. A repeat latch can add a second status reply. Subtype 4 has no constructor in this dispatch.

### Larger collar reports

A large report starts with a little-endian 32-bit ID and one-byte type. Twelve data bytes follow. The final byte is CRC-8 over bytes 0–16 (MSB first, polynomial 0x97, initial zero). The data below use zero-based offsets into the complete 18-byte body.

| Type | Meaning and layout |
|---:|---|
| 0 | Queued configuration. Selectors in bytes 5–6 govern no action, peer caching or applying settings. Six rule pairs occupy 30 bits in bytes 7–10, then a bark-rate threshold in byte 11. |
| 1 | Position, behavior/GNSS/rate in byte 13, bark-rate field in byte 14, and a level plus flag in byte 15. |
| 2 | Position and a light/rescue/automatic-light state byte at 13. |
| 3 | Position and a little-endian recognized bark-event count at 15–16. |
| 4 | Compatibility parser for position and packed status. No corresponding current constructor was found. |
| 5 | Little-endian 32-bit capabilities at 5–8 and an auxiliary byte at 9. |
| 6 | Position plus fixed missing-value sentinels, signed −128 and −32768. |
| 7 | Software version in bytes 5–6, product character at 7, product number in 8–9 and suffix at 10. |

For coordinate-bearing types, bytes 5–8 form a little-endian word. Its low 15 bits are latitude and its upper 17 bits longitude. The angular unit matches ordinary positions, but the alias periods shrink to 0.703125° and 2.8125°. The body decoder exposes those residues directly.

The six automatic light rules cover night/time conditions, parked, moving/default, on-point, treed and a bark-rate override. Later eligible rules can override earlier ones. The bark rate uses a rolling 16-second recognition window. The cumulative event count has a separate reset behavior.

### Factory, USB and ANT

Factory radio service carries an internal packet header with a 16-bit type, 16-bit reserved field and 32-bit length. The published USB transport uses a different, 12-byte header. Diagnostic receive modes count differing bits in an 8- or 64-byte reference pattern. A separate failure counter considers the first three bytes. The local host receives a diagnostic report. Accessory traffic uses ANT channels and the CC2567 controller transport. These paths require their own interface context. [Garmin Device Interface SDK](https://www8.garmin.com/support/commProtocol.html)

The command and pairing findings above come from static control flow. End-to-end physical behavior, absolute TDMA phase under all fallback conditions, import policy across handheld versions and other collar families remain unverified. The public examples exercise telemetry construction and parsing offline. Physical interactions in this guide use the paired Garmin handheld.
