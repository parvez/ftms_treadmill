"""Checks for the parts that don't need Home Assistant: packets, totals, routes."""
import pathlib
import sys
import unittest

sys.path.insert(
    0, str(pathlib.Path(__file__).parents[1] / "custom_components" / "ftms_treadmill")
)

import codec  # noqa: E402
import gpx  # noqa: E402


def packet(flags: int, *fields: tuple[int, int]) -> bytes:
    """Flags, then (value, size) pairs, little-endian as the standard says."""
    out = flags.to_bytes(2, "little")
    for value, size in fields:
        out += value.to_bytes(size, "little", signed=value < 0)
    return out


class Advertisement(unittest.TestCase):
    def test_treadmill_with_swapped_type_bytes(self):
        self.assertIs(codec.is_treadmill(bytes.fromhex("010001")), True)

    def test_treadmill_as_the_standard_says(self):
        self.assertIs(codec.is_treadmill(bytes.fromhex("010100")), True)

    def test_indoor_bike_is_not_a_treadmill(self):
        self.assertIs(codec.is_treadmill(bytes.fromhex("012000")), False)

    def test_unknown(self):
        for data in (None, b"", b"\x01", bytes.fromhex("010000")):
            self.assertIsNone(codec.is_treadmill(data))


class Packets(unittest.TestCase):
    def test_typical(self):
        # speed 5.00 km/h, 1234 m, 1.5 % incline, 87 kcal, 110 bpm, 890 s
        data = packet(
            0b0000_0101_1000_1100,
            (500, 2), (1234, 3), (15, 2), (9, 2), (87, 2), (350, 2), (6, 1), (110, 1), (890, 2),
        )
        self.assertEqual(
            codec.parse(data),
            {"speed": 5.0, "distance": 1.234, "incline": 1.5, "calories": 87,
             "heart_rate": 110, "elapsed": 890},
        )

    def test_speed_only(self):
        self.assertEqual(codec.parse(packet(0, (0, 2))), {"speed": 0.0})

    def test_more_data_packet_has_no_speed(self):
        self.assertEqual(codec.parse(packet(0b101, (50, 3))), {"distance": 0.05})

    def test_downhill(self):
        self.assertEqual(codec.parse(packet(0b1000, (300, 2), (-20, 2), (0, 2)))["incline"], -2.0)

    def test_values_marked_not_available_are_left_out(self):
        data = packet(0b1_1000_1000, (300, 2), (0x7FFF, 2), (0x7FFF, 2),
                      (0xFFFF, 2), (0xFFFF, 2), (0xFF, 1), (0, 1))
        self.assertEqual(codec.parse(data), {"speed": 3.0})

    def test_one_and_two_byte_pace(self):
        for size in (1, 2):
            data = packet(0b100_0010_0000, (600, 2), (10, size), (77, 2))
            self.assertEqual(codec.parse(data), {"speed": 6.0, "elapsed": 77})

    def test_every_field_lines_up(self):
        data = packet(0x1FFE, (800, 2), (750, 2), (2000, 3), (10, 2), (5, 2), (123, 2), (0, 2),
                      (7, 1), (7, 1), (200, 2), (500, 2), (8, 1), (140, 1), (80, 1),
                      (1200, 2), (600, 2), (-5, 2), (90, 2))
        self.assertEqual(len(data), codec._length(0x1FFE, 1))
        self.assertEqual(
            codec.parse(data),
            {"speed": 8.0, "average_speed": 7.5, "distance": 2.0, "incline": 1.0,
             "elevation_gain": 12.3, "calories": 200, "heart_rate": 140, "elapsed": 1200},
        )

    def test_cut_short(self):
        self.assertIsNone(codec.parse(b""))
        self.assertIsNone(codec.parse(b"\x00\x00\x01"))
        self.assertEqual(codec.parse(packet(0b100, (500, 2), (1, 1))), {"speed": 5.0})


class Sessions(unittest.TestCase):
    def test_sent_values_win(self):
        session = codec.Session()
        for second in range(20):
            session.apply({"speed": 6.0, "distance": 1.0, "elapsed": 60}, second)
        self.assertEqual(session.data, {"speed": 6.0, "distance": 1.0, "elapsed": 60})

    def test_missing_distance_and_time_are_worked_out(self):
        session = codec.Session()
        for second in range(3606):
            session.apply({"speed": 6.0}, second)
        self.assertAlmostEqual(session.data["distance"], 6.0, delta=0.02)
        self.assertAlmostEqual(session.data["elapsed"], 3600, delta=5)

    def test_a_dropout_adds_nothing(self):
        session = codec.Session()
        for second in (0, 1, 2, 3, 4, 5, 6, 600):
            session.apply({"speed": 6.0}, second)
        self.assertLess(session.data["elapsed"], 5)

    def test_quiet_sets_speed_to_zero_once(self):
        session = codec.Session()
        session.apply({"speed": 3.0, "distance": 0.5}, 0)
        self.assertTrue(session.quiet())
        self.assertFalse(session.quiet())
        self.assertEqual(session.data, {"speed": 0.0, "distance": 0.5})


class Odometer(unittest.TestCase):
    def test_steps(self):
        self.assertEqual(codec.odometer_step(None, 2.0), 0.0)
        self.assertEqual(codec.odometer_step(1.0, 1.5), 0.5)
        self.assertEqual(codec.odometer_step(1.5, 0.0), 0.0)
        self.assertEqual(codec.odometer_step(1.5, 0.2), 0.2)


class Routes(unittest.TestCase):
    def test_there_and_back(self):
        points, cumulative = gpx.build_route([(0.0, 0.0), (0.0, 1.0)])
        self.assertTrue(gpx.is_out_and_back(points))
        lat, lon = gpx.position_at(points, cumulative, cumulative[-1] * 1.25, True)
        self.assertAlmostEqual(lon, 0.75)


if __name__ == "__main__":
    unittest.main()
