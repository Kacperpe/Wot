# Wot

Model pancerza czołgu z World of Tanks jako OBJ z grubościami płyt.
Potrzebny tylko Python 3 i internet (gra nie jest potrzebna).

```
python wot_armor.py list is-7
python wot_armor.py export R45_IS-7
```

Wynik w `out/<kod>/`:

- `.obj` + `.mtl`: każda płyta to osobny obiekt, np. `Hull_armor_1_150mm`.
  Kolor: zielony (cienka) → czerwony (gruba), szary = brak wartości,
  `_ekran` (półprzezroczyste) = pancerz przestrzenny.
- `.csv`: tabela płyt i grubości.

Opcje: `--turret`, `--gun`, `--branch WG_CT` (Common Test), `--out`.
Domyślnie brane są wieża i działo o najwyższym numerze.

Dla części pojazdów źródło nie ma wszystkich siatek (np. kadłuba Tiger II).
Skrypt wypisuje wtedy `UWAGA`.

Dane: [unicum-gg/wot.models](https://github.com/unicum-gg/wot.models) i
[unicum-gg/wot.src](https://github.com/unicum-gg/wot.src).
Zasoby gry należą do Wargaming. Nie publikuj wyeksportowanych modeli.

## Pozycje czołgów z powtórki

```
pip install -r requirements.txt
python wot_replay.py "C:\Games\World_of_Tanks_EU\replays\bitwa.wotreplay"
```

Powtórki leżą w podfolderze `replays` katalogu gry. Skrypt czyta zapisany plik
po bitwie i zapisuje w `out/replay/`:

- `.csv`: czas, gracz, czołg, drużyna, pozycja, kierunek kadłuba (domyślnie co 1 s),
- `.svg`: trasy widziane z góry (niebieski: drużyna 1, czerwony: drużyna 2).

Nicki są zastępowane przez `P01`, `P02`... (`--names` je zostawia).
Wrogowie są w powtórce tylko wtedy, gdy klient ich widział.

Test na sztucznych danych: `python test_wot_replay.py`.
Na prawdziwej powtórce skrypt nie był jeszcze sprawdzony.

## Monitor CPU / RAM / GPU

```
pip install -r requirements.txt
python wot_perf.py
```

Uruchom przed grą. Czeka na `WorldOfTanks.exe`, co sekundę zapisuje pomiar do
`out/perf/*.csv`, a po zamknięciu gry (albo Ctrl+C) tworzy raport `.html`
z wykresami. Inna gra: `--process nazwa.exe`.

GPU: NVIDIA przez `nvidia-smi` (z temperaturą i poborem mocy), inne karty przez
liczniki Windows (obciążenie i VRAM). Temperatury CPU i FPS nie są mierzone.
