# Garmin Atemos pairing and handheld control

An Atemos handheld can learn about a collar by pairing nearby or by entering a track or control code supplied by the owner. The first is a VHF exchange between two devices. The second begins with a text parser and a dog record on the handheld. These paths meet at registration settings, but they produce different evidence when observing a device.

## Pair an owner-held collar

On the Atemos 100, start with the collar off. Hold the collar's power button until the two beep sequences, then release it. Rapid green flashes indicate that the collar is ready. Open **Dog List → Add Dog** on the handheld and follow the nearby-device prompt. For an owner-shared registration, use **Add Dog**, select the remote/code option and enter the code provided. A track code grants tracking. A control code grants tracking and training on supported devices. Regional and model differences affect what the UI offers. [Garmin Atemos 100 with KT15 owner’s manual, “Dog Collar Device Setup”](https://www8.garmin.com/manuals/webhelp/atemos100withkt15/EN-US/Atemos_100_with_KT15_OM_EN-US.pdf)

## Pairing and control field layouts

Offsets start at the first byte after radio sync. Within a byte, bit 0 is the least significant bit. The receive window determines the expected length. A four-byte service body observed during pairing and a four-byte command observed during tracking have different interpretations.

| Window and body | Field layout in transmission order | Synthetic example |
|---|---|---|
| Pairing service, 4 bytes | Bytes 0–1 are the service envelope, byte 2 selects the pairing event, byte 3 is the integrity byte. The event's effect depends on peer role and local pairing substate. | In the advertisement trace below, the master's service event requests an advertisement. |
| Pairing advertisement, 8 bytes | Byte 0 carries a registration field. Byte 1 packs channel and rate. Byte 2 packs slot and part of the model. Byte 3 contains registration bits and the report flag. Byte 4 continues the model. Byte 5 is cleared by this constructor. Byte 6 is the marker and byte 7 is the CRC. | `00 52 23 10 00 00 F2 3C` advertises channel index 2, slot 3 and a 10-second interval. |
| Ordinary control, 4 bytes | Byte 0 is the saved address field, byte 1 the slot, byte 2 the operation and byte 3 the integrity byte over bytes 0–2 using saved context. | `42 03 DA A6` requests a 10-second interval for slot 3. The standalone reader identifies the operation and reports integrity as unchecked. |
| Large control, 10 bytes | Bytes 0–3 are the little-endian device ID, byte 4 the message type, bytes 5–8 a little-endian value and byte 9 the CRC over bytes 0–8. Type zero is interpreted in the applicable command or acquisition context. | `04 03 02 01 00 00 00 00 00 8C` is a report request for the invented ID 0x01020304. |

The collar's reply has its own layout. A nine-byte body can carry ordinary position or an extended response. An 18-byte report starts with a little-endian device ID and a type, followed by twelve data bytes and a CRC. [Extended reply fields](exchanges.md#extended-replies) · [All 18-byte report fields](../reference/large-report-bytes.csv)

## Read an eight-byte advertisement

```sh
python3 -m atemos pairing 005223100000f23c
```

The input is synthetic. The decoder checks length, the advertisement marker and the software CRC, then reports public settings. Offsets below start at the first body byte after sync.

| Field | Where to read it | Value in the example |
|---|---|---|
| Channel index | Byte 1, bits 2–0 | 2, the third channel in the K profile |
| Rate enum | Byte 1, bits 5–3 | 2, or 10 seconds |
| Slot | Byte 2, bits 4–0 | 3 |
| Model discriminator | Byte 2 bits 7–5 form its low three bits. Byte 4 bits 3–0 form the upper four. | 1, translated to internal model byte 0x0F |
| Report flag | Byte 3, bits 5–4 | 1 |
| Marker | Byte 6 | 0xF2 |
| Integrity | Byte 7 | CRC matches the preceding seven bytes |

The 7.10 constructor clears byte 5, emits marker F2, and writes a boolean flag. The parser accepts F1 or F2 and reads two flag bits. Model codes 0, 1 and 2 translate to internal bytes 0x0E, 0x0F and 0xFE. Other codes leave the caller's prior model value alone. The standalone reader has no prior device state and reports null in that case. These numeric values alone are insufficient to assign a retail model.

Try `python3 -m atemos pairing 004503200100f11b`. This artificial parser case has marker F1, flag 2 and model code 8. Its channel index is 5, outside the five ordinary registration channels. The matching CRC and recognized marker illustrate the difference between parsing an envelope and accepting a registration. The synthetic rows use invented filler in device-specific fields. The inspector does not output registration secrets.

## Who sends what during pairing?

The top-level radio mode and the pairing worker's local substate are separate variables. For example, top-level **4** means pairing slave, while local **4** is a point in the exchange that either peer can reach. Firmware entry points for the following table are the pairing receive callback at 0xb008f2cc and the post-transmit continuation at 0xb008f48c.

| Peer role | Local state before | Event | Local state or window afterward |
|---|---:|---|---|
| Pairing master | 0 | Local short service TX completes | 5, listen for 8 bytes |
| Reconfiguration master | 0 | Local short service TX completes | 4, listen for 4 bytes |
| Slave | 4 | Advertisement request accepted | 1, queue 8-byte advertisement |
| Slave | 1 | Local advertisement TX completes | 6, listen for 4 bytes |
| Slave | 4 | Reconfiguration request accepted | 2, queue short service response |
| Slave | 2 | Local short response TX completes | 5, listen for 8 bytes |
| Slave | 5 | Configuration advertisement accepted | 3, update slot/channel/rate and queue short completion response |
| Slave | 3 | Local completion response TX completes | Exit pairing |
| Master | 5 | Advertisement reaches the slave reconfiguration callback | Return to caller. A separate master path handles processing. |
| Master | 3 | Completion/retry branch | Increment retry count. Resend only if the flag is set and the updated count is below five, otherwise exit. |
| Slave | 6 | Listening-timer event | Arm or refresh watchdog. A separate idle counter restores listening after six idle callbacks. |

**Synthetic advertisement trace.** Read the first, third and fourth rows together. The master finishes a short service transmission and opens its eight-byte window. On receipt of the request, the slave snapshots its settings and goes from 4 to 1. Its reply is `00 52 23 10 00 00 F2 3C`. When its own radio finishes sending, the slave goes from 1 to 6. At that point a listener can report the advertised settings. Whether the master received the reply and whether its UI added the collar are separate observations.

**Synthetic reconfiguration trace.** Start instead with the reconfiguration master in 0 and slave in 4. The master's next window expects four bytes. The slave goes from 4 to 2, sends a short response, then goes from 2 to 5 to receive eight bytes. Only after accepting the advertisement does the slave enter 3 and queue its completion response. These state numbers are local to each peer. The two traces illustrate the recovered branches without assigning invented times or a hardware-confirmed outcome.

The pairing worker checks receive strength in driver units, integrity, local state and expected message length. Its callback delay is 300 ms for the master roles and 500 ms for the other role path. The listening watchdog expires after strictly more than 120,000 ms while armed. These numbers refer to different timers. The 7.10 research established neither a wall-clock duration for the whole exchange nor over-the-air evidence of successful pairing.

## Track and control credentials

A share code is the handheld's printable representation of registration data. The six characters belong to the handheld UI. On VHF, the ordinary control message carries an address, slot, operation and integrity byte. The collar never has to read six text characters to handle that message.

| Layer | What the firmware shows |
|---|---|
| Share-code display | Atemos 100 and 50 software 3.30 can represent the same collar registration for tracking or for control. The underlying record carries channel, slot, model, registration material and a role indicator. |
| Text entry | The normal Atemos 100 parser expects exactly six characters from its uppercase alphabet. It accepts some spellings the display routine would never emit. The recovered text format has no independent signature or checksum. |
| Handheld registration | Parsing produces a candidate registration and role. Later UI and dog-record handling determine which target is active and which actions the handheld offers. The analysis did not trace the role through every import and activation path. |
| Collar receiver | A request is evaluated in the current radio window against local registration and device state. Address matching and CRC are separate from the handheld's decision to offer a control action. |

The track and control representations are related encodings. Ordinary telemetry also exposes part of the registration context. That matters when publishing examples: removing a dog name and coordinates from a real capture can still leave device-specific control material. The examples here start from invented fields.

Both Atemos images also contain a legacy numeric helper. Reachable five-digit entry was found in the Alpha 100 8.60 comparison. The inspected Atemos UI selected the six-character workflow. [Firmware versions and provenance](sources.md)

## From a handheld selection to a collar action

| Stage | What happens |
|---|---|
| Select | The handheld resolves the dog record and preset. Momentary, Continuous, Tone and Vibration are distinct UI selections. On the electrical path, the preset also carries a linear level or traditional intensity group and level. |
| Send | The ordinary four-byte body consists of the registration address, slot, operation byte and software CRC. In a large window the ten-byte body instead carries a 32-bit device ID, message type, 32-bit value and CRC. A capture needs its window context because four-byte pairing service bodies have a different meaning. |
| Dispatch | The collar interprets the operation in the active receive state. A recognized operation can still have no physical effect if the target hardware lacks the corresponding capability. |
| Finish | A local radio completion records that a body was sent. The output driver has a separate completion path. An ordinary position report conveys effective settings and behavior. It carries no per-command receipt or measurement of actuator output. |

**Worked example.** Suppose a paired handheld selects a 10-second interval for an invented collar. In the example collection the four-byte request decodes to 10 seconds. Independently, the returning position format encodes the interval together with the battery bucket. A combined value of 20 gives battery bucket 3 and rate enum 2 because `20 = 6 × 3 + 2`. That collar report is consistent with the requested interval. If the collar was already on 10 seconds, the report alone cannot establish that the request changed anything. [Synthetic exchange bodies](../examples/exchange-bodies.json)

**Training behavior.** The handheld offers eighteen linear levels or three traditional groups of six. Some wire selections are shared by both UI layouts. Momentary skips the repeat flag. Continuous can remain pending while the handheld's key or scheduling conditions hold, subject to a finite cutoff. The collar serializes each accepted electrical action, counts it down locally, and shuts down the output. Releasing a key ends the handheld's repeat behavior. The traced path supplies no evidence of a separate over-the-air training STOP message. Physical pulse duration, voltage and current were never measured in this research. [Control and reply reference](sending-reference.md)

### Control reply state transitions

An identification request produces a useful trace because several different replies follow one request. These are **collar pending states** in the ordinary nine-byte transmit path. The table assumes extended replies are enabled and the internal reset is inactive. Pairing uses a separate state variable.

| Current pending state | Body prepared | Event | Next pending state |
|---:|---|---|---:|
| 7 | Extended subtype 2, device ID | Matching successful local TX | 6 |
| 6 | Extended subtype 1, capabilities | Matching successful local TX | 10 |
| 10 | Extended subtype 5, software version | Matching successful local TX | 11 |
| 11 | Extended subtype 6, product | Matching successful local TX | 8 |
| 8 | Extended subtype 3, rescue/light | Successful local TX, repeat latch clear | 31 (ordinary position) |
| 8 | Extended subtype 3, rescue/light | Successful local TX, repeat latch set | 8 again, clear latch |
| 5 or 9 | Extended subtype 0, empty | Matching successful local TX | 31 |
| Any pending reply | Previously prepared body | Failed TX or stale completion snapshot | Keep current state |

**Synthetic success.** With pending state 7, the example ID body is `42 02 04 03 02 01 00 63 D5`. On successful local transmission the collar advances to 6. The example capabilities body is then `42 01 04 00 00 00 00 2B F4`. Its successful transmission advances to 10. The next payload carries the software version. The firmware schedules one eligible own-slot opportunity at a time.

**Synthetic interruption.** Suppose the ID body was prepared in state 7, but a new status request changes the current pending state to 8. When the old completion arrives with snapshot 7, the collar preserves state 8. The next prepared reply follows the status path. A listener should allow for such interrupted sequences when interpreting a trace. [Enable gate, wildcard snapshot, unreachable state and timing details](sending-reference.md#identification-one-transmission-at-a-time)

## Compare a request with the returning telemetry

```sh
python3 -m atemos handheld 4203d264
python3 -m atemos handheld 04030201004d0000009b
python3 -m atemos decode 04030201022381110000000000260000006c
```

The short request contains dog type 2. The known dog-type settings are 0 automatic, 1 pointer, 2 treeing and 3 pet. The large request asks for light pattern 2. The separately generated type-2 report also carries light pattern 2, along with rescue state 1 and automatic-light state 2. These invented request and reply bodies agree on a value. They are examples of how to compare a trace, rather than a recorded transaction.

The offline handheld reader classifies the entire one-byte ordinary operation space and the type-zero large-operation ranges. It reports high-level hardware-output and camera families, distinguishes ordinary no-ops from default empty-reply requests, and preserves raw dog-type and rate enums that lack a documented interpretation. An acquisition window, pairing service window or factory window needs its own context. [Synthetic request and reply bodies](../examples/exchange-bodies.json)
