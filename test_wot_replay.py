"""Test na sztucznej powtórce zbudowanej według znanego formatu."""
import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from Cryptodome.Cipher import Blowfish

import wot_replay as w


def encrypt(data):
    data += b"\0" * (-len(data) % 8)
    previous, mixed = 0, bytearray()
    for i in range(0, len(data), 8):
        block = int.from_bytes(data[i:i + 8], "little")
        mixed += (block ^ previous).to_bytes(8, "little")
        previous = block
    return Blowfish.new(w.KEY, Blowfish.MODE_ECB).encrypt(bytes(mixed))


def position(clock, entity, x, y, z):
    payload = struct.pack("<ii9fb", entity, 0, x, y, z, 0, 0, 0, 1.5, 0, 0, 0)
    return struct.pack("<IIf", len(payload), w.POSITION, clock) + payload


class ReplayTest(unittest.TestCase):
    def test_reads_positions(self):
        header = json.dumps({"vehicles": {"7": {"name": "a", "team": 2,
                                                "vehicleType": "ussr:R45_IS-7"}}}).encode()
        stream = position(1, 7, 10, 2, -30) + position(1.5, 7, 11, 2, -30) \
            + position(3, 7, 12, 2, -31) + position(3, 99, 0, 0, 0)
        packed = zlib.compress(stream)
        raw = w.MAGIC + struct.pack("<II", 1, len(header)) + header \
            + struct.pack("<II", len(stream), len(packed)) + encrypt(packed)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "t.wotreplay"
            path.write_bytes(raw)
            blocks, decoded = w.read_replay(path)
        self.assertEqual(decoded, stream)
        rows, _ = w.positions(decoded, w.vehicles(blocks), 1.0)
        self.assertEqual([(r[0], r[2], r[4]) for r in rows], [(1, 10, -30), (3, 12, -31)])

    def test_rejects_other_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x"
            path.write_bytes(b"nope")
            self.assertRaises(w.ReplayError, w.read_replay, path)


if __name__ == "__main__":
    unittest.main()
