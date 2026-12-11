import unittest

from atemos.bands import (BANDS, DC_AVOID_HZ, GUARD_HZ, MURS_CHANNELS, PHYS, describe_band,
                         in_passband, murs_channel_for_collar_id, plan_captures, resolve_band,
                         resolve_phy, suggest_center_hz)


def covered(plan, sample_rate):
    """Every planned capture must reach its channels and keep them off DC."""
    for group in plan:
        offsets = [abs(c - group["center_hz"]) for c in group["channels"]]
        if not offsets or max(offsets) + GUARD_HZ >= sample_rate / 2 or min(offsets) < DC_AVOID_HZ:
            return False
    return True


class BandTable(unittest.TestCase):
    def test_tables_are_consistent(self):
        for name, band in BANDS.items():
            self.assertEqual(name, band.name)
            self.assertEqual(len(band.channels), len(band.channel_bandwidth_hz))
            self.assertEqual(sorted(set(band.channels)), list(band.channels))
            self.assertIn(band.phy, PHYS)
            offsets = [abs(c - band.default_center_hz) for c in band.channels]
            self.assertGreaterEqual(min(offsets), DC_AVOID_HZ, name)

    def test_murs_channels_match_the_fcc_plan(self):
        self.assertEqual(MURS_CHANNELS,
                         (151820000, 151880000, 151940000, 154570000, 154600000))
        self.assertEqual(BANDS["us-murs-low"].channels + BANDS["us-murs-high"].channels,
                         MURS_CHANNELS)

    def test_unknown_names(self):
        with self.assertRaisesRegex(ValueError, "Unknown band"):
            resolve_band("us-frs")
        with self.assertRaisesRegex(ValueError, "Unknown PHY"):
            resolve_phy("lora")

    def test_phy_frame_geometry(self):
        ordinary = resolve_phy("ordinary")
        self.assertEqual(ordinary.preamble_sync_bits, "10" * 12 + "10100101")
        self.assertEqual((ordinary.header_bits, ordinary.frame_bits), (32, 110))
        self.assertEqual(resolve_phy("alternate").frame_bits, 126)


class CapturePlanning(unittest.TestCase):
    def test_european_plan_fits_one_capture(self):
        plan = plan_captures("eu-169", 250000)
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["center_hz"], 169400000)
        self.assertEqual(plan[0]["channels"], list(BANDS["eu-169"].channels))
        self.assertTrue(covered(plan, 250000))

    def test_murs_needs_two_captures_at_250k(self):
        plan = plan_captures("us-murs", 250000)
        self.assertEqual(len(plan), 2)
        self.assertEqual([c for group in plan for c in group["channels"]], list(MURS_CHANNELS))
        self.assertTrue(covered(plan, 250000))
        self.assertIn("rtl_sdr -f", plan[0]["rtl_sdr"])

    def test_murs_fits_one_wide_capture(self):
        plan = plan_captures("us-murs", 3200000)
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["channels"], list(MURS_CHANNELS))
        self.assertTrue(covered(plan, 3200000))

    def test_explicit_center_keeps_only_reachable_channels(self):
        plan = plan_captures("us-murs", 250000, center_hz=151867500)
        self.assertEqual(plan[0]["channels"], list(MURS_CHANNELS[:3]))

    def test_suggested_center_avoids_dc_and_edges(self):
        self.assertIsNone(suggest_center_hz(MURS_CHANNELS, 250000))
        center = suggest_center_hz(MURS_CHANNELS[:3], 250000)
        inside, outside = in_passband(MURS_CHANNELS[:3], center, 250000)
        self.assertEqual((len(inside), outside), (3, ()))
        self.assertGreaterEqual(min(abs(c - center) for c in MURS_CHANNELS[:3]), DC_AVOID_HZ)


class CollarIds(unittest.TestCase):
    def test_garmin_id_blocks(self):
        self.assertEqual(murs_channel_for_collar_id(0), 151820000)
        self.assertEqual(murs_channel_for_collar_id(29), 151940000)
        self.assertEqual(murs_channel_for_collar_id(49), 154600000)
        with self.assertRaisesRegex(ValueError, "0-49"):
            murs_channel_for_collar_id(50)

    def test_description_reports_verification_status(self):
        self.assertIn("unverified", describe_band("us-murs")["status"])
        self.assertNotIn("unverified", describe_band("eu-169")["status"])
