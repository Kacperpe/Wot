#!/usr/bin/env python3
"""Pobiera model pancerza czołgu z World of Tanks i zapisuje go jako OBJ z grubościami.

Źródło geometrii i grubości: https://github.com/unicum-gg/wot.models (gałąź WG).
Lista pojazdów: https://github.com/unicum-gg/wot.src (gałąź EU).
Tylko biblioteka standardowa.

    python wot_armor.py list is-7
    python wot_armor.py export R45_IS-7
"""
import argparse
import csv
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

MODELS = "https://raw.githubusercontent.com/unicum-gg/wot.models/{branch}/vehicles/{nation}/{code}/collision.json"
LIST = "https://raw.githubusercontent.com/unicum-gg/wot.src/EU/sources/res/scripts/item_defs/vehicles/{nation}/list.xml"

# nazwa nacji w skryptach gry -> nazwa folderu z modelami
NATIONS = {
    "ussr": "russian", "germany": "german", "usa": "american", "france": "french",
    "uk": "british", "china": "chinese", "japan": "japan", "czech": "czech",
    "poland": "poland", "sweden": "sweden", "italy": "italy",
}


def fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            return response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def vehicles():
    """Zwraca (kod, nacja, tier) dla każdego pojazdu."""
    for nation in NATIONS:
        xml = fetch(LIST.format(nation=nation))
        if xml is None:
            print(f"uwaga: brak listy dla {nation}", file=sys.stderr)
            continue
        for code, body in re.findall(r"<([A-Za-z]+\d+_[^\s>/]+)>(.*?)</\1>", xml, re.S):
            level = re.search(r"<level>\s*(\d+)", body)
            yield code, nation, int(level.group(1)) if level else 0


def find_vehicle(code):
    for found, nation, _ in vehicles():
        if found.lower() == code.lower():
            return found, nation
    sys.exit(f"Nie ma pojazdu '{code}'. Poszukaj kodu: python wot_armor.py list <fragment>")


def natural(name):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", name)]


def pick(parts, prefix, wanted):
    """Wybiera wieżę/działo: wskazane albo to o najwyższym numerze."""
    available = sorted((p for p in parts if p.startswith(prefix)), key=natural)
    if wanted:
        if wanted not in available:
            sys.exit(f"Brak '{wanted}'. Dostępne: {', '.join(available) or 'nic'}")
        return wanted
    return available[-1] if available else None


def add(*vectors):
    return [sum(axis) for axis in zip(*vectors)]


def assemble(data, turret=None, gun=None):
    """Zwraca listę (nazwa części, przesunięcie) w układzie całego czołgu."""
    parts = data["parts"]
    mounts = data.get("mounts") or {}
    hull = data.get("hullPosition") or [0, 0, 0]
    turret = pick(parts, "Turret", turret)
    gun = pick(parts, "Gun", gun)
    zero = [0, 0, 0]
    placed = [("Chassis", zero), ("Hull", hull)]
    turret_at = add(hull, mounts.get("turret") or zero)
    if turret:
        placed.append((turret, turret_at))
    if gun:
        joint = (mounts.get("guns") or {}).get(turret) or zero
        placed.append((gun, add(turret_at, joint)))
    return [(name, offset) for name, offset in placed if name in parts]


def color(mm, maximum):
    """Zielony (cienki) -> żółty -> czerwony (gruby); szary = bez wartości."""
    if mm is None:
        return (0.5, 0.5, 0.5)
    t = min(mm / maximum, 1.0) if maximum else 0.0
    return (min(2 * t, 1.0), min(2 * (1 - t), 1.0), 0.0)


def export(data, name, out_dir, turret=None, gun=None):
    placed = assemble(data, turret, gun)
    armor = data.get("armor") or {}
    spaced = data.get("spaced") or {}
    values = [mm for part, _ in placed for mm in armor.get(part, {}).values()]
    maximum = max(values, default=0)

    obj = [f"mtllib {name}.mtl"]
    mtl, rows = [], []
    base = 1  # OBJ numeruje wierzchołki od 1, wspólnie dla całego pliku
    for part, offset in placed:
        mesh = data["parts"][part]
        positions, indices = mesh["positions"], mesh["indices"]
        for i in range(0, len(positions), 3):
            x, y, z = add(positions[i:i + 3], offset)
            obj.append(f"v {x:.6f} {y:.6f} {z:.6f}")
        for group in mesh["groups"]:
            plate, start, count = group["name"], group["start"], group["count"]
            mm = armor.get(part, {}).get(plate)
            is_spaced = plate in spaced.get(part, [])
            label = f"{part}_{plate}_" + ("brak" if mm is None else f"{mm}mm")
            if is_spaced:
                label += "_ekran"
            obj += [f"o {label}", f"usemtl {label}"]
            for i in range(start, start + count, 3):
                a, b, c = (base + indices[i + k] for k in range(3))
                obj.append(f"f {a} {b} {c}")
            r, g, b = color(mm, maximum)
            mtl += [f"newmtl {label}", f"Kd {r:.3f} {g:.3f} {b:.3f}",
                    f"d {0.5 if is_spaced else 1.0}", ""]
            rows.append([part, plate, "" if mm is None else mm,
                         "tak" if is_spaced else "nie", count // 3])
        base += len(positions) // 3

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.obj").write_text("\n".join(obj) + "\n", encoding="utf-8")
    (out_dir / f"{name}.mtl").write_text("\n".join(mtl), encoding="utf-8")
    with open(out_dir / f"{name}.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["czesc", "plyta", "grubosc_mm", "ekran", "trojkaty"])
        writer.writerows(rows)
    return [part for part, _ in placed]


def main():
    parser = argparse.ArgumentParser(description="Modele pancerza WoT -> OBJ z grubościami")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="szukaj kodu pojazdu")
    listing.add_argument("query", nargs="?", default="")
    exporting = commands.add_parser("export", help="zapisz OBJ, MTL i CSV")
    exporting.add_argument("code", help="np. R45_IS-7")
    exporting.add_argument("--turret", help="np. Turret_01 (domyślnie ostatnia)")
    exporting.add_argument("--gun", help="np. Gun_01 (domyślnie ostatnie)")
    exporting.add_argument("--branch", default="WG", choices=["WG", "WG_CT"], help="WG_CT = Common Test")
    exporting.add_argument("--out", default="out", type=Path)
    args = parser.parse_args()

    if args.command == "list":
        for code, nation, tier in vehicles():
            if args.query.lower() in code.lower():
                print(f"{code:40} {nation:8} tier {tier}")
        return

    code, nation = find_vehicle(args.code)
    text = fetch(MODELS.format(branch=args.branch, nation=NATIONS[nation], code=code))
    if text is None:
        sys.exit(f"Brak modelu pancerza dla {code} na gałęzi {args.branch}.")
    data = json.loads(text)
    used = export(data, code, args.out / code, args.turret, args.gun)
    print(f"Zapisano {args.out / code}  (części: {', '.join(used)})")
    missing = sorted((p for p in data.get("armor", {}) if p not in data["parts"]), key=natural)
    if missing:
        print(f"UWAGA: źródło nie ma siatki dla: {', '.join(missing)}. Model jest niepełny.",
              file=sys.stderr)
    others = sorted((p for p in data["parts"] if p.startswith(("Turret", "Gun"))), key=natural)
    print(f"Dostępne wieże i działa: {', '.join(others)}")


if __name__ == "__main__":
    main()
