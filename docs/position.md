# From nine bytes to a position

Take the synthetic body `42 91 a2 c5 67 8d a0 01 ef`. Index the bytes from zero, beginning immediately after the sync byte. The radio sends each byte most significant bit first.

| Body bits | Interpretation | Example |
|---|---|---|
| b0 | Saved one-byte address field, called auth by the firmware | 0x42, invented |
| b1, b2, b3[7] | 17 low latitude bits, most significant first | 0x12345 |
| b3[6:0], b4, b5[7:4] | 19 low longitude bits | 0x45678 |
| b5[3:2], b5[1:0] | GNSS quality enum, behavior enum | 3, 1 |
| b6[7:3] | Six times the battery bucket plus the effective interval enum | 20 = 6 × 3 + 2 |
| b6[2:1] | Secondary accessory association state | 0 |
| b6[0], b7[7:5] | Four stored settings bits | 0 |
| b7[4:2] | Cleared by the ordinary constructor | 0 |
| b7[1:0], b8 | Stored 10-bit check | 0x1ef |

## 1. Check the body

Initialize an 11-bit register to `0x5fa`. Feed b0 through b6, then one **whole byte** containing `b7 >> 2`. For each byte, XOR it into the register. Shift right eight times, XORing `0x712` after a shift when the outgoing bit was one. Take the low ten bits. The result here is `0x1ef`, equal to `((b7 & 3) << 8) | b8`. The position checksum routine and the reserved-bit check both matter because the radio has several fixed-length layouts. The decoder also checks the independent extended-reply CRCs and rejects a double match.

## 2. Unpack the low bits

```python
b = bytes.fromhex("42 91 a2 c5 67 8d a0 01 ef")
lat = (b[1] << 9) | (b[2] << 1) | (b[3] >> 7)
lon = ((b[3] & 127) << 12) | (b[4] << 4) | (b[5] >> 4)
```

The firmware shifts its 32-bit semicircle coordinates right by eight before retaining the low bits. The resulting angular unit is `360 / 2**24` degrees. Multiply each integer by this unit to get residues of **1.599991322°** and **6.099987030°**.

## 3. Supply the missing high bits

Valid latitudes equal the latitude residue plus an integer multiple of **2.8125°**. Longitudes repeat every **11.25°**. For this example, subtract two periods from each residue. The result lies about 2.8 km from the invented reference (−4°, −16.4°). By default, the decoder selects the candidate with the shortest great-circle distance to the reference and reports `nearest_to_reference`. Other references can select different positions from exactly the same bytes.

With an explicit `--radius-km`, the decoder counts the distinct candidates inside or on the boundary. Exactly one yields `unique_in_region`. With zero (`outside_region`) or multiple (`ambiguous_region`), it leaves the coordinates empty. For the reference above, 10 km admits one candidate and 320 km admits three.

## 4. Read the status alongside the fix

Battery bucket 3 means 51–75%. Interval enum 2 means 10 seconds. The five intervals are 2.5, 5, 10, 30 and 120 seconds. Behavior values 0–3 mean parked, moving or unavailable, on-point and treed. Value 1 also covers the classifier fallback. Quality 3 means the firmware had a fix enum above one and more than five used satellites above its internal quality threshold. The body carries no fix timestamp. Cached coordinates, a fallback battery estimate and repeated addresses are possible.

The approximate north–south quantization is 2.39 m. This describes the coordinate grid. GNSS accuracy and confidence that the selected branch is correct are separate questions.
