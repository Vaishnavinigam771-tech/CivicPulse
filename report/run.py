"""python report/run.py path/to/TB_tickets_Nov25_Oct26.zip  -> report/results/*.csv and report/charts/*.png"""
import sys, zipfile
from pathlib import Path
import duckdb, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

H = Path(__file__).parent
z = zipfile.ZipFile(sys.argv[1])
frames = []
for name in sorted(z.namelist()):
    if "targets" in name:
        continue
    d = pd.read_csv(z.open(name), dtype=str, usecols=lambda c: c not in ("CUST_NAME", "PHONE"))
    d["src"], d["row_no"] = name, range(2, len(d) + 2)
    frames.append(d)
raw = pd.concat(frames, ignore_index=True)
con = duckdb.connect()
con.register("raw", raw)
res = {}
for f in sorted((H / "queries").glob("*.sql")):
    out = con.execute(f.read_text())
    if f.name[:2] not in ("00", "01"):
        res[f.stem[3:]] = out.df()
(H / "results").mkdir(exist_ok=True)
(H / "charts").mkdir(exist_ok=True)
for n, d in res.items():
    d.to_csv(H / "results" / f"{n}.csv", index=False)
    print("\n" + n + "\n" + d.to_string(index=False))


def chart(name, x, y, title, label, line=None, bar_h=True):
    plt.figure(figsize=(8, 5))
    if bar_h:
        bars = plt.barh(list(x)[::-1], list(y)[::-1])
        plt.bar_label(bars, fmt="%.1f" if label.startswith(("%", "Visits")) else "%.0f", padding=3)
        plt.xlabel(label)
    else:
        plt.bar(list(x), list(y))
        plt.xticks(rotation=45, ha="right")
        plt.ylabel(label)
    if line:
        plt.axvline(line, color="black", ls="--", label=f"average {line:.1f}")
        plt.legend()
    plt.title(title)
    plt.tight_layout()
    plt.savefig(H / "charts" / name, dpi=150)
    plt.close()


m, a, i, v, o = res["monthly"], res["area"], res["issue"], res["visits"], res["overall"].iloc[0]
big = a[(a.tickets >= 500) & (a.area != "UNALLOCATED")]
chart("1_monthly.png", m.month, 100 * m.rate, "Share of fault tickets that are repeats", "% repeats", bar_h=False)
chart("2_area.png", big.area, 100 * big.rate, "Repeat rate by area", "% repeats", line=100 * o.rate)
chart("3_issue.png", i.issue, i.repeats, "Repeat tickets by issue type", "Repeat tickets")
chart("4_visits.png", v.area, v.saved, "Visits saved a month if at the average", "Visits a month")
