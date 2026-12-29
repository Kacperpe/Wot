#!/usr/bin/env python3
"""Zapisuje zużycie CPU, RAM i GPU podczas gry i robi z tego raport.

Czyta tylko liczniki systemu operacyjnego, nie dotyka procesu gry.

    pip install psutil
    python wot_perf.py                 # nagrywa do Ctrl+C
    python wot_perf.py --report out/perf/<plik>.csv
"""
import argparse
import csv
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

FIELDS = ["czas_s", "cpu_proc", "cpu_najbardziej_obciazony_rdzen", "cpu_mhz", "ram_proc", "ram_uzyte_gb",
          "gra_cpu_proc", "gra_ram_gb", "gpu_proc", "vram_uzyte_mb", "gpu_temp_c", "gpu_w"]

# Liczniki GPU przez WMI: nazwy klas nie zależą od języka Windowsa, działa dla AMD i Intela
POWERSHELL = r"""
while ($true) {
  $e = Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine |
       Where-Object Name -like '*engtype_3D*' |
       Group-Object { $_.Name -replace '^pid_\d+_', '' } |
       ForEach-Object { ($_.Group | Measure-Object UtilizationPercentage -Sum).Sum }
  $u = ($e | Measure-Object -Maximum).Maximum
  $m = (Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory |
        Measure-Object DedicatedUsage -Maximum).Maximum
  [Console]::Out.WriteLine("$([int]$u), $([int]($m / 1MB)), , ")
  Start-Sleep -Milliseconds 500
}
"""


class Gpu:
    """Czyta w tle ostatnią linię z nvidia-smi albo z PowerShella."""

    def __init__(self, interval):
        self.latest = ["", "", "", ""]
        self.process, self.source = None, "brak"
        if shutil.which("nvidia-smi"):
            self.source = "nvidia-smi"
            command = ["nvidia-smi", "--id=0", f"--loop-ms={int(interval * 1000)}",
                       "--query-gpu=utilization.gpu,memory.used,temperature.gpu,power.draw",
                       "--format=csv,noheader,nounits"]
        elif sys.platform == "win32":
            self.source = "liczniki Windows"
            command = ["powershell", "-NoProfile", "-Command", POWERSHELL]
        else:
            return
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.process.stdout:
            values = parse_gpu(line)
            if values:
                self.latest = values

    def close(self):
        if self.process:
            self.process.terminate()


def parse_gpu(line):
    """'37, 2048, 61, 120.5' -> lista 4 wartości; nieznane pola są puste."""
    parts = [p.strip() for p in line.split(",")]
    if len(parts) != 4:
        return None
    return [p if p.replace(".", "", 1).isdigit() else "" for p in parts]


def find_game(psutil, name):
    for process in psutil.process_iter(["name"]):
        if (process.info["name"] or "").lower() == name.lower():
            return process
    return None


def record(path, process_name, interval):
    try:
        import psutil
    except ImportError:
        sys.exit("Brak biblioteki: pip install psutil")
    gpu = Gpu(interval)
    print(f"GPU: {gpu.source}. Czekam na {process_name}, Ctrl+C kończy.")
    path.parent.mkdir(parents=True, exist_ok=True)
    cores = psutil.cpu_count() or 1
    game, start = None, None
    psutil.cpu_percent(percpu=True)
    try:
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(FIELDS)
            while True:
                time.sleep(interval)
                if game is None or not game.is_running():
                    if start is not None:
                        print("Gra zamknięta.")
                        break
                    game = find_game(psutil, process_name)
                    if game is None:
                        continue
                    game.cpu_percent()
                    psutil.cpu_percent(percpu=True)
                    start = time.monotonic()
                    print("Gra wykryta, nagrywam.")
                    continue
                per_core = psutil.cpu_percent(percpu=True)
                memory = psutil.virtual_memory()
                frequency = psutil.cpu_freq()
                try:
                    game_cpu = round(game.cpu_percent() / cores, 1)
                    game_ram = round(game.memory_info().rss / 1024**3, 2)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    game_cpu = game_ram = ""
                writer.writerow([round(time.monotonic() - start, 1),
                                 round(sum(per_core) / len(per_core), 1), max(per_core),
                                 round(frequency.current) if frequency else "",
                                 memory.percent, round((memory.total - memory.available) / 1024**3, 2),
                                 game_cpu, game_ram, *gpu.latest])
                handle.flush()
    except KeyboardInterrupt:
        pass
    finally:
        gpu.close()
    return start is not None


def chart(title, times, values, width=900, height=160):
    top = max(max(v for v in values if v is not None), 1)
    end = times[-1] or 1
    points = " ".join(f"{t / end * width:.1f},{height - v / top * height:.1f}"
                      for t, v in zip(times, values) if v is not None)
    known = [v for v in values if v is not None]
    return (f"<h3>{title}: średnio {sum(known) / len(known):.1f}, maks. {max(known):.1f}</h3>"
            f'<svg viewBox="0 0 {width} {height}" width="100%" style="border:1px solid #ccc">'
            f'<polyline points="{points}" fill="none" stroke="#1565c0" stroke-width="1.5"/></svg>')


def hints(columns):
    """Proste wskazówki, co mogło ograniczać wydajność."""
    def share(name, limit):
        known = [v for v in columns[name] if v is not None]
        return sum(v >= limit for v in known) / len(known) if known else 0

    found = []
    if share("gpu_proc", 95) > 0.5:
        found.append("GPU jest na pełnym obciążeniu przez ponad połowę czasu: prawdopodobnie ogranicza karta.")
    elif share("cpu_najbardziej_obciazony_rdzen", 90) > 0.5:
        found.append("Jeden z rdzeni CPU jest często pełny, a GPU nie: prawdopodobnie ogranicza procesor.")
    if share("ram_proc", 90) > 0.1:
        found.append("RAM często powyżej 90%: zamknij programy w tle.")
    return found or ["Brak wyraźnego wąskiego gardła w tych danych."]


def report(path):
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        sys.exit("Plik nie zawiera pomiarów.")
    columns = {name: [float(r[name]) if r[name] else None for r in rows] for name in FIELDS}
    times = columns["czas_s"]
    body = [f"<h1>{path.stem}</h1>"] + [f"<p><b>{h}</b></p>" for h in hints(columns)]
    body += [chart(name, times, columns[name]) for name in FIELDS[1:]
             if any(v is not None for v in columns[name])]
    target = path.with_suffix(".html")
    target.write_text('<!doctype html><meta charset="utf-8"><body style="font-family:sans-serif">'
                      + "".join(body), encoding="utf-8")
    print(f"Raport: {target}")


def main():
    parser = argparse.ArgumentParser(description="Monitor CPU/RAM/GPU podczas gry")
    parser.add_argument("--process", default="WorldOfTanks.exe", help="nazwa procesu gry")
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--report", type=Path, help="zrób raport z istniejącego CSV")
    args = parser.parse_args()
    if args.report:
        report(args.report)
        return
    path = Path("out/perf") / f"{datetime.now():%Y-%m-%d_%H-%M-%S}.csv"
    if record(path, args.process, args.interval):
        report(path)
    else:
        path.unlink(missing_ok=True)
        print("Gra nie została wykryta, nic nie zapisano.")


if __name__ == "__main__":
    main()
