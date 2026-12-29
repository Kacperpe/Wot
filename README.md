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
