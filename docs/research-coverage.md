# Coverage of the original sending research

This index compares the public reference with the research on K5/KT15 7.10 and Atemos 100/50 3.30. “Static” means a firmware path or constant was recovered. “Synthetic” means host software exercised invented data. The ordinary position report is the only VHF family corroborated by the source RF observations.

| Research area | Evidence available in this repository | Coverage limit |
|---|---|---|
| Ordinary handheld dispatch | All 256 operation bytes classified by operation family, with request fixtures, registration range checks, raw rate and dog-type enums, no-op and default-response behavior | Physical output and camera operations have family-level labels. |
| Large handheld dispatch | Type-zero operation intervals, default gaps, CRC, acquisition ambiguity, light, rescue and peer-cache semantics | Physical output operations have a family-level label. |
| Nine-byte collar TX | Every extended subtype, both empty-reply states, fallback position, sequence, local success, preemption, repeat and failure behavior | No RF-confirmed extended exchange |
| Large collar TX | All 144 byte positions for types 0–7, seven emitted types, parser-only type 4, and synthetic bodies for every type | Geographic aliases and numeric flags require context. |
| Light, rescue and training effects | Rule packing, bark threshold, rule ordering, rescue transitions, handheld UI mappings and shared linear/traditional encodings | Electrical output was never measured. Raw stimulation tables and actuator-driving instructions are outside this release. |
| Pairing and handheld codes | Owner workflow, master/slave transitions, passive F1/F2 advertisement inspection, model and rate fields, parser edge cases, timeouts, share roles and legacy UI distinctions | Registration credential derivation and raw pairing/control senders are outside this release. |
| Radio and timing | Three profiles, requested channel mapping, computed frequencies, theoretical airtimes, queue/window behavior, phase and ramp observations | Full register dumps, manufacturing radio-control scripts and disassembly are outside this release. |
| Regional channel plans | The firmware's European 169 MHz channels and its 153.000 MHz entries, plus the published US MURS plan and Garmin's collar-ID-to-channel mapping, all selectable by the receiver | Only the European plan has been observed on air. Outside it, the frequencies are documented but the packet format is unverified. |
| Software integrity | All 256 entries of each of four firmware CRC tables can be verified locally. The verification tool checks the synthetic exchange-body CRCs against the vendor tables. | An envelope check cannot establish a physical effect. |
| ANT and camera | Three roles, direction-specific page catalogue, bundle, status and synthetic page examples | Shared network material and raw accessory-control senders are outside this release. |
| Host and factory | Host selector scope, response namespaces, internal/USB header distinction, BER reference locations, counter arithmetic and examples | Raw service-tunnel and register-write tooling is outside this release. |
| Cross-model evidence | Pinned collar and handheld image hashes, hardware family scope and legacy Alpha comparison | No cross-model hardware interoperability result |

Start with the paired-handheld experiment, then inspect the request, reply and callback details. [Pairing guide](pairing.md) · [Exchange guide](exchanges.md) · [Sending reference](sending-reference.md) · [ANT, host and factory reference](adjacent-interfaces.md) · [Firmware sources and verification](sources.md) · [US MURS channels](us-murs.md)
