#!/usr/bin/env python3
"""Wyciąga pozycje czołgów z powtórki World of Tanks (.wotreplay) do CSV i SVG.

Działa na zapisanym pliku po bitwie, nie łączy się z grą.

    pip install pycryptodome
    python wot_replay.py "C:\\Games\\World_of_Tanks_EU\\replays\\bitwa.wotreplay"
"""
import argparse
import csv
import json
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

MAGIC = b"\x12\x32\x34\x11"
# Klucz formatu powtórek WoT, znany z otwartych parserów (np. Monstrofil/replays_unpack)
KEY = bytes.fromhex("de72bea0de04beb1defebeefdeadbeef")
POSITION = 0x0A
POSITION_SIZE = 45  # id, przestrzeń, xyz, błąd xyz, yaw/pitch/roll, flaga


class ReplayError(Exception):
    pass


def decrypt(data):
    """Blowfish ECB, a potem XOR każdego bloku z poprzednim odszyfrowanym."""
    try:
        from Cryptodome.Cipher import Blowfish
    except ImportError:
        try:
            from Crypto.Cipher import Blowfish
        except ImportError:
            raise ReplayError("Brak biblioteki: pip install pycryptodome")
    plain = Blowfish.new(KEY, Blowfish.MODE_ECB).decrypt(data[: len(data) // 8 * 8])
    out, previous = bytearray(), 0
    for i in range(0, len(plain), 8):
        previous ^= int.from_bytes(plain[i:i + 8], "little")
        out += previous.to_bytes(8, "little")
    return bytes(out)


def read_replay(path):
    """Zwraca (bloki JSON, rozpakowany strumień pakietów)."""
    raw = Path(path).read_bytes()
    if raw[:4] != MAGIC:
        raise ReplayError("To nie jest plik .wotreplay")
    try:
        count = struct.unpack_from("<I", raw, 4)[0]
        offset, blocks = 8, []
        for _ in range(count):
            size = struct.unpack_from("<I", raw, offset)[0]
            chunk = raw[offset + 4:offset + 4 + size]
            offset += 4 + size
            blocks.append(json.loads(chunk) if chunk else None)
        # 8 bajtów: rozmiar po rozpakowaniu i rozmiar skompresowany
        stream = zlib.decompressobj().decompress(decrypt(raw[offset + 8:]))
    except (struct.error, ValueError, zlib.error) as error:
        raise ReplayError(f"Uszkodzona powtórka albo nieznany format: {error}")
    return blocks, stream


def packets(stream):
    """Kolejne pakiety: (typ, czas, zawartość)."""
    offset = 0
    while offset + 12 <= len(stream):
        size, kind, clock = struct.unpack_from("<IIf", stream, offset)
        offset += 12
        if offset + size > len(stream):
            break
        yield kind, clock, stream[offset:offset + size]
        offset += size


def vehicles(blocks):
    info = blocks[0] if blocks and isinstance(blocks[0], dict) else {}
    return {int(key): value for key, value in info.get("vehicles", {}).items()}


def positions(stream, roster, step):
    """Pozycje czołgów z listy graczy, najwyżej jedna na `step` sekund na czołg."""
    last, rows, sizes = {}, [], Counter()
    for kind, clock, payload in packets(stream):
        if kind != POSITION:
            continue
        sizes[len(payload)] += 1
        if len(payload) != POSITION_SIZE:
            continue
        entity = struct.unpack_from("<i", payload)[0]
        if entity not in roster or clock - last.get(entity, -1e9) < step:
            continue
        last[entity] = clock
        x, y, z = struct.unpack_from("<fff", payload, 8)
        yaw = struct.unpack_from("<f", payload, 32)[0]
        rows.append((round(clock, 2), entity, round(x, 2), round(y, 2), round(z, 2), round(yaw, 3)))
    return rows, sizes


def svg(rows, labels, size=1000, margin=30):
    """Trasy widziane z góry: x w prawo, z w górę. Skala wg zakresu danych."""
    xs, zs = [r[2] for r in rows], [r[4] for r in rows]
    span = max(max(xs) - min(xs), max(zs) - min(zs)) or 1
    scale = (size - 2 * margin) / span
    tracks = {}
    for _, entity, x, _, z, _ in rows:
        point = (margin + (x - min(xs)) * scale, size - margin - (z - min(zs)) * scale)
        tracks.setdefault(entity, []).append(point)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}">',
           f'<rect width="{size}" height="{size}" fill="#fff"/>']
    for entity, points in tracks.items():
        label, team = labels[entity]
        color = {1: "#1565c0", 2: "#c62828"}.get(team, "#555")
        line = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
        px, py = points[-1]
        out.append(f'<g><title>{escape(label)}</title><polyline points="{line}" fill="none" '
                   f'stroke="{color}" stroke-width="2" opacity="0.6"/>'
                   f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{color}"/>'
                   f'<text x="{px + 6:.1f}" y="{py:.1f}" font-size="12">{escape(label)}</text></g>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description="Pozycje czołgów z powtórki WoT")
    parser.add_argument("replay", type=Path)
    parser.add_argument("--out", type=Path, default=Path("out/replay"))
    parser.add_argument("--step", type=float, default=1.0, help="odstęp próbek w sekundach")
    parser.add_argument("--names", action="store_true", help="zapisz nicki zamiast P01, P02...")
    args = parser.parse_args()

    try:
        blocks, stream = read_replay(args.replay)
    except (OSError, ReplayError) as error:
        sys.exit(str(error))
    roster = vehicles(blocks)
    if not roster:
        sys.exit("Brak listy czołgów w nagłówku powtórki.")
    rows, sizes = positions(stream, roster, args.step)
    if not rows:
        found = Counter(kind for kind, _, _ in packets(stream))
        sys.exit("Nie znaleziono pozycji. Format mógł się zmienić.\n"
                 f"Typy pakietów: {dict(found.most_common(10))}\n"
                 f"Długości pakietów 0x0A: {dict(sizes)}")

    players, labels = {}, {}
    for number, entity in enumerate(sorted(roster), 1):
        data = roster[entity]
        player = data.get("name", "?") if args.names else f"P{number:02}"
        tank = data.get("vehicleType", "?").split(":")[-1]
        players[entity] = (player, tank, data.get("team"))
        labels[entity] = (f"{player} {tank}", data.get("team"))

    args.out.mkdir(parents=True, exist_ok=True)
    name = args.replay.stem
    with open(args.out / f"{name}.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["czas_s", "gracz", "czolg", "druzyna", "x", "y_wysokosc", "z", "yaw_rad"])
        for clock, entity, x, y, z, yaw in rows:
            writer.writerow([clock, *players[entity], x, y, z, yaw])
    (args.out / f"{name}.svg").write_text(svg(rows, labels), encoding="utf-8")
    print(f"Zapisano {len(rows)} pozycji, {len({r[1] for r in rows})}/{len(roster)} czołgów w {args.out}")


if __name__ == "__main__":
    main()
