# Alloy Chart — Compositional Control in Melting & Casting

A charge (burden) calculator. You enter the base metal and its purity, the alloy composition you need, and the master alloys you will add. The program gives the weight of each master alloy and of the base metal **for a 1 kg (1000 g) melt**, and also for your own casting weight.

- **Front end:** a web page that opens in your browser (`static/`)
- **Back end:** Python. It runs the server and does all the calculations (`app.py`, `engine/`)
- Works **completely offline**. You only need **Python 3.8 or newer**; there are no packages to install.

## How to run

**Windows:** double-click `Start Alloy Chart.bat`
**Mac / Linux:** run `python3 app.py` in this folder (or `./start.sh`)

Your browser opens at **http://127.0.0.1:8765**. Keep the black console window open while you use the program, and close it to stop.
(If Python is not installed, get it from python.org and tick "Add Python to PATH" during setup.)

## The four steps

1. **Base metal**: choose Al, Cu, Mg, Zn, Ni, Sn, Pb or any other element, and enter its purity (e.g. 99.99 %). You can also enter impurities from the certificate (e.g. Fe 0.15 %). These are taken into account.
2. **Target composition**: type the alloy directly (e.g. `Al90Si5Mg5`, `Al-7Si-0.35Mg`, `Cu70Zn30`) and press **Apply**, enter wt% for each element, or start from a preset (A356, 6061, 2024, 7075, AZ91, brasses, Zamak…).
3. **Master alloys**: pick them from the library, or press **Suggest master alloys** and the program chooses them for you, with a reason for each choice. You can edit any composition to match your supplier's certificate, create your own master alloys, and set an addition as **Fixed** (e.g. Al-5Ti-1B grain refiner at 0.2 %).
4. **Melt weight**: the default is 1000 g. Enter your casting weight (g or kg), an optional allowance % for gating and risers, the weighing resolution, and (advanced) the element recovery % if you expect melt losses.

The **charge sheet** shows:
- the weights for a 1000 g melt and for your charge
- a composition check, re-calculated from the *rounded* weights you will actually weigh out
- the full mass balance for each element
- a printable sheet and CSV export

## How the calculation works

For a charge of mass M, with base-metal weight x_b and master-alloy weights x_i:

```
x_b + Σ x_i = M                                   (total charge)
x_b·c_bj + Σ x_i·c_ij = t_j·M      for every alloying element j
```

c_ij is the fraction of element j in material i, and t_j is the target fraction. The program builds this system for all elements together. It handles master alloys that contain more than one element (e.g. Al-5Ti-1B, or Al-10Mn in a Mg alloy, where the Al counts towards the Al target), as well as base-metal impurities, fixed additions and melt losses. It solves the system exactly and gives non-negative results. It tells you clearly when a composition is impossible: a master alloy is missing, the master alloys are too dilute, or the base metal already carries too much of an element.

Example (A356, base Al 99.7 %, Al-50Si + pure Mg 99.9 %):
Al-50Si = 70 g ÷ 0.50 = **140 g**; Mg = 3.5 g ÷ 0.999 = **3.50 g**; Al = 1000 − 143.50 = **856.50 g**.

## Tests

`python -m unittest discover tests` runs 18 tests. Each one compares the program with an independent hand calculation.

## Note
The master alloy compositions in the library are **nominal**. For the best accuracy, edit them to match the certificate of analysis of the lot you are using.

## Folder layout

```
alloy-chart/
├─ app.py                 server (run this)
├─ Start Alloy Chart.bat  Windows launcher
├─ start.sh               Mac / Linux launcher
├─ engine/                calculation engine (calculator, solver, suggest, library)
├─ static/                web front end (index.html, style.css, app.js)
├─ data/                  your saved custom master alloys
└─ tests/                 hand-calculation tests
```

## Quick example (Al90Si5Mg5, 99.7 % Al base, 1 kg melt)

Al-50Si = 50 g ÷ 0.50 = **100.00 g**; pure Mg (99.9 %) = 50 g ÷ 0.999 = **50.05 g**; base Al = **849.95 g**.
