"""Alloy Chart - new desktop look (pure Python / Tkinter). Run: python desktop_app.py"""
import csv, json, os, re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from engine import calculate, suggest, InputError
from engine.library import ALL_ADDITIONS, BASE_METALS, PRESETS, ELEMENTS

BG, PANEL, FIELD, TEXT, MUTED, HOT = "#17202e", "#222e42", "#f4f7fb", "#eef3fa", "#9fb0c9", "#ff9f1c"
BARS = ["#7d8ca6", "#ff9f1c", "#2ec4b6", "#e0527a", "#8e7dff", "#ffd23f", "#4cb5f5"]
FONT = "Segoe UI"

def library():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "custom_master_alloys.json")
    try:
        with open(path, encoding="utf-8") as f:
            return ALL_ADDITIONS + json.load(f)
    except (OSError, ValueError):
        return list(ALL_ADDITIONS)

def pairs(text):
    """'Si 7, Mg 0.35' or 'Si=7 Mg=0.35' -> {'Si': 7.0, 'Mg': 0.35}"""
    found = re.findall(r"([A-Za-z]{1,2})\s*[=:]?\s*(\d*\.?\d+)", text)
    if text.strip() and (not found or re.sub(r"([A-Za-z]{1,2})\s*[=:]?\s*(\d*\.?\d+)|[\s,;%]", "", text)):
        raise InputError("Write it like this: Si 7, Mg 0.35")
    return {e.capitalize(): float(v) for e, v in found}

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Alloy Chart")
        self.geometry("1180x720")
        self.minsize(1000, 660)
        self.configure(bg=BG)
        self.lib = {a["name"]: a for a in library()}
        self.chosen, self.result = {}, None   # name -> fixed % (None = calculated)

        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                    rowheight=28, font=(FONT, 10), borderwidth=0)
        s.configure("Treeview.Heading", background=BG, foreground=MUTED, font=(FONT, 10, "bold"), relief="flat")

        left = tk.Frame(self, bg=PANEL, padx=18, pady=12)
        left.pack(side="left", fill="y")
        right = tk.Frame(self, bg=BG, padx=22, pady=16)
        right.pack(side="left", fill="both", expand=True)

        self.label(left, "Alloy Chart", 20, HOT)
        self.label(left, "Base metal")
        self.base = self.combo(left, [b["element"] for b in BASE_METALS], "Al")
        self.label(left, "Purity %")
        self.purity = self.entry(left, "99.7")
        self.label(left, "Base impurities (optional, e.g. Fe 0.15)")
        self.imp = self.entry(left, "")
        self.label(left, "Preset alloy")
        self.preset = self.combo(left, [p["name"] for p in PRESETS], PRESETS[0]["name"])
        self.preset.bind("<<ComboboxSelected>>", self.use_preset)
        self.label(left, "Target wt%")
        self.target = self.entry(left, "Si 7, Mg 0.35")
        self.button(left, "Suggest master alloys", self.auto)
        self.label(left, "Master alloy")
        self.add_box = self.combo(left, list(self.lib), "Al-50Si")
        self.label(left, "Fixed % (leave empty to calculate)")
        self.fixed = self.entry(left, "")
        self.button(left, "Add alloy", self.add)
        self.listbox = tk.Listbox(left, height=4, bg=BG, fg=TEXT, bd=0, highlightthickness=0, font=(FONT, 10))
        self.listbox.pack(fill="x", pady=4)
        self.listbox.bind("<Double-Button-1>", self.remove)
        tk.Label(left, text="Double-click an alloy to remove it", bg=PANEL, fg=MUTED).pack(anchor="w")

        top = tk.Frame(right, bg=BG)
        top.pack(fill="x")
        self.opts = {}
        for key, title, val in [("w", "Casting weight (g)", "1000"), ("a", "Allowance %", "0"),
                                ("p", "Resolution (g)", "0.01"), ("r", "Recovery % (e.g. Mg 95)", "")]:
            box = tk.Frame(top, bg=BG)
            box.pack(side="left", padx=(0, 12))
            tk.Label(box, text=title, bg=BG, fg=MUTED).pack(anchor="w")
            self.opts[key] = self.entry(box, val, 16)
        tk.Button(top, text="Calculate", command=self.run, bg=HOT, fg=BG, bd=0, padx=26, pady=8,
                  font=(FONT, 12, "bold"), cursor="hand2").pack(side="right")

        self.bar = tk.Canvas(right, height=64, bg=BG, highlightthickness=0)
        self.bar.pack(fill="x", pady=14)
        self.bar.bind("<Configure>", lambda e: self.draw())
        self.charge = self.table(right, ["Material", "Per 1 kg (g)", "Your charge (g)", "% of charge"], 7)
        self.check = self.table(right, ["Element", "Target %", "Result %", "Status"], 6)
        self.msg = tk.Label(right, bg=BG, fg=HOT, justify="left", anchor="w", wraplength=720)
        self.msg.pack(fill="x", pady=6)
        tk.Button(right, text="Save as CSV", command=self.export, bg=PANEL, fg=TEXT, bd=0,
                  padx=14, pady=6).pack(anchor="e")
        self.bind("<Return>", lambda e: self.run())
        self.auto()

    # ---- small widget helpers
    def label(self, p, text, size=10, color=MUTED):
        tk.Label(p, text=text, bg=PANEL, fg=color, font=(FONT, size, "bold")).pack(anchor="w", pady=(4, 1))

    def entry(self, p, value, width=34):
        e = tk.Entry(p, width=width, bg=FIELD, fg=BG, bd=0, font=(FONT, 10))
        e.insert(0, value)
        e.pack(fill="x", ipady=3)
        return e

    def combo(self, p, values, value):
        c = ttk.Combobox(p, values=values, state="readonly", font=(FONT, 10))
        c.set(value)
        c.pack(fill="x")
        return c

    def button(self, p, text, cmd):
        tk.Button(p, text=text, command=cmd, bg=BG, fg=HOT, bd=0, pady=4, cursor="hand2",
                  font=(FONT, 10, "bold")).pack(fill="x", pady=(6, 0))

    def table(self, p, cols, height):
        t = ttk.Treeview(p, columns=cols, show="headings", height=height)
        for i, c in enumerate(cols):
            t.heading(c, text=c, anchor="w" if i == 0 else "e")
            t.column(c, width=260 if i == 0 else 130, anchor="w" if i == 0 else "e")
        t.pack(fill="x", pady=(0, 10))
        return t

    # ---- actions
    def base_data(self):
        return {"element": self.base.get(), "purity": self.purity.get(), "impurities": pairs(self.imp.get())}

    def refresh(self):
        self.listbox.delete(0, "end")
        for n, f in self.chosen.items():
            self.listbox.insert("end", n if f is None else f"{n}  (fixed {f}%)")
        self.clear()

    def clear(self):
        self.result = None
        for t in (self.charge, self.check):
            t.delete(*t.get_children())
        self.bar.delete("all")
        self.msg.config(text="")

    def use_preset(self, _=None):
        p = PRESETS[self.preset.current()]
        self.base.set(p["base"])
        self.purity.delete(0, "end")
        self.purity.insert(0, next(b["default"] for b in BASE_METALS if b["element"] == p["base"]))
        self.imp.delete(0, "end")
        self.target.delete(0, "end")
        self.target.insert(0, ", ".join(f"{e} {v:g}" for e, v in p["target"].items()))
        self.auto()

    def auto(self):
        try:
            res = suggest(self.base.get(), pairs(self.target.get()), list(self.lib.values()),
                          self.base_data(), {"recovery": pairs(self.opts["r"].get())})
        except (InputError, ValueError) as e:
            return messagebox.showerror("Check your input", str(e))
        self.chosen = {a["name"]: None for a in self.lib.values() if a["id"] in res["selected"]}
        self.refresh()
        self.run()

    def add(self):
        self.chosen[self.add_box.get()] = self.fixed.get().strip() or None
        self.refresh()

    def remove(self, _=None):
        for i in self.listbox.curselection():
            del self.chosen[list(self.chosen)[i]]
        self.refresh()

    def run(self):
        self.clear()
        try:
            adds = [{**self.lib[n], "mode": "calc" if f is None else "fixed", "fixed_pct": f}
                    for n, f in self.chosen.items()]
            res = calculate({"base": self.base_data(), "target": pairs(self.target.get()), "additions": adds,
                             "recovery": pairs(self.opts["r"].get()), "casting_weight_g": self.opts["w"].get(),
                             "allowance_pct": self.opts["a"].get(), "precision": self.opts["p"].get()})
        except InputError as e:
            return self.msg.config(text=str(e))
        if not res["ok"]:
            return self.msg.config(text=res["message"])
        self.result = res
        for r in res["rows"]:
            self.charge.insert("", "end", values=(r["name"], f"{r['per_kg']:g}", f"{r['actual']:g}",
                                                  f"{r['pct_of_charge']:.2f}"))
        for c in res["composition"]:
            target = "-" if c.get("target") is None else f"{c['target']:g}"
            status = {"ok": "OK", "not_met": "Not met"}.get(c["status"], c["status"])
            self.check.insert("", "end", values=(c["name"], target, f"{c['final_pct']:.4f}", status))
        self.msg.config(text="\n".join(res["warnings"] + res["notes"]))
        self.draw()

    def draw(self):
        """The crucible bar: how the charge is split between materials."""
        self.bar.delete("all")
        if not self.result:
            return
        width, x, lx = self.bar.winfo_width(), 0, 0
        for i, r in enumerate(self.result["rows"]):
            color = BARS[i % len(BARS)]
            end = x + width * r["pct_of_charge"] / 100
            self.bar.create_rectangle(x, 0, end, 30, fill=color, width=0)
            x = end
            self.bar.create_rectangle(lx, 44, lx + 10, 54, fill=color, width=0)
            name = r["name"].replace(" base metal", " base")
            item = self.bar.create_text(lx + 16, 49, text=name, anchor="w", fill=TEXT, font=(FONT, 9))
            lx = self.bar.bbox(item)[2] + 18

    def export(self):
        if not self.result:
            return messagebox.showinfo("Nothing to save", "Press Calculate first.")
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            for t in (self.charge, self.check):
                w.writerow(t["columns"])
                w.writerows(t.item(i, "values") for i in t.get_children())
                w.writerow([])

if __name__ == "__main__":
    App().mainloop()
