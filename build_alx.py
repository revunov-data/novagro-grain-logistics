"""Build anyLogistix (PLE 3.4.4) NO scenarios for Novagro from the exported example template."""
import sys, datetime as dt, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "/home/claude/novagro")
import numpy as np, openpyxl
import novagro_network_lp as model
from novagro_network_lp import GATE, MARKET, OUT, CROPS, haversine, RAIL_FIXED, RAIL_PER_TKM, RAIL_FACTOR

# PLE edition allows max 3 factories -> aggregate 9 elevators into 3 regional hubs (supply-weighted centroids)
HUBS = {"East hub": ["Poltava", "Dnipro", "Kharkiv"],
        "Central hub": ["Kropyvnytskyi", "Cherkasy", "Voznesensk"],
        "West hub": ["Vinnytsia", "Khmelnytskyi", "Ternopil"]}
def make_hubs(E):
    rows = []
    for h, members in HUBS.items():
        d = E[E.name.isin(members)]; w = d.kt
        row = dict(name=h, lat=(d.lat * w).sum() / w.sum(), lon=(d.lon * w).sum() / w.sum(), kt=w.sum())
        for c in CROPS: row[c] = (d[c] * w).sum() / w.sum()
        rows.append(row)
    import pandas as pd
    return pd.DataFrame(rows)
ELEV = make_hubs(model.ELEV)
# Export any example scenario from anyLogistix PLE (File > Export) and save it as template.xlsx
TPL = sys.argv[1] if len(sys.argv) > 1 else "template.xlsx"
PERIOD = "MY 2025-26"
PEN = 500.0

def clear(ws):
    if ws.max_row > 1:
        ws.delete_rows(2, ws.max_row - 1)

def put(ws, rows):
    clear(ws)
    for r in rows:
        ws.append(list(r))

def build(scenario, fname):
    wb = openpyxl.load_workbook(TPL)
    gate = GATE.copy()
    if scenario == "Sea ports at 50%":
        gate.loc[gate.type.eq("Sea port"), "cap_kt"] *= 0.5
    closed = scenario == "Sea ports closed"

    put(wb["Scenario settings"], [
        ("Creation date", dt.datetime(2026, 12, 19)),
        ("Description", f"Novagro grain export network (fictional). Scenario: {scenario}. 9 elevators aggregated into 3 hubs (PLE limit). 1 t costed as 1 m3."),
        ("Name", f"Novagro - {scenario}"),
        ("Scenario Version", "3.4.4"), ("Type", "NO")])
    for n in ["Assets Constraints", "Facility Expenses", "CO2 from Facilities", "Site States Changes"]:
        clear(wb[n])
    # units & products
    put(wb["Units"], [("t", "t")])
    put(wb["Products"], [(c, c, "t", 0.0, 0.0, "USD") for c in CROPS])
    put(wb["Unit Conversions"], [r for i, c in enumerate(CROPS) for r in [
        (f"Conversion Rule {2*i+1}", c, 1.0, 1000.0, "kg"), (f"Conversion Rule {2*i+2}", c, 1.0, 1.0, "m³")]])
    put(wb["BOM"], [(f"{c} BOM", f"{c} BOM", c, 1.0) for c in CROPS])
    put(wb["Periods"], [(PERIOD, PERIOD, dt.datetime(2025, 7, 1), dt.datetime(2026, 6, 30), 1.0)])
    # locations
    loc = []
    for _, e in ELEV.iterrows(): loc.append((f"{e['name']} location", "", f"{e['name']} location", e["name"], "", "Ukraine", None, e.lat, e.lon, False))
    for _, g in gate.iterrows(): loc.append((f"{g['name']} location", "", f"{g['name']} location", g["name"], "", "", None, g.lat, g.lon, False))
    for _, m in MARKET.iterrows(): loc.append((f"{m['name']} location", "", f"{m['name']} location", m["name"], "", "", None, m.lat, m.lon, False))
    put(wb["Locations"], loc)
    put(wb["Factories"], [(f"Factory {i+1}", e['name'], "Factory", f"{e['name']} location", True, "Include", 115.0) for i, (_, e) in enumerate(ELEV.iterrows())])
    put(wb["Distribution Centers"], [(f"Distribution Center {i+1}", g["name"], "DC", f"{g['name']} location", True,
        "Exclude" if (closed and g.type == "Sea port") else "Include", 119.0 if g.type == "Sea port" else 114.0) for i, (_, g) in enumerate(gate.iterrows())])
    put(wb["Customers"], [(f"Customer {i+1}", m["name"], "Customer", f"{m['name']} location", "Include", 116.0) for i, (_, m) in enumerate(MARKET.iterrows())])
    # groups
    put(wb["Groups"], [("Elevators", "Elevators", None), ("Gateways", "Gateways", None), ("Markets", "Markets", None)])
    put(wb["Groups Sites"], [("Elevators", n) for n in ELEV.name] + [("Gateways", n) for n in gate.name])
    put(wb["Groups Customers"], [("Markets", n) for n in MARKET.name])
    # production = elevator supply per crop
    prod, k = [], 1
    for _, e in ELEV.iterrows():
        for c in CROPS:
            prod.append((f"Production {k}", None, e['name'], c, f"{c} BOM", 0.0, "USD", 0.0, round(e.kt * 1000 * e[c], 1), False, 0.0, 0.0, 0.0, 0.0, "(All periods)", "Include")); k += 1
    put(wb["Production"], prod)
    # demand
    dem, hist, k = [], [], 1
    for _, m in MARKET.iterrows():
        for c in CROPS:
            did = f"Demand {k}"; k += 1
            dem.append((did, m["name"], c, "HistoricDemand", "(All periods)", 0.0, PEN, 0.0, "USD", "Include"))
            hist.append((did, dt.datetime(2025, 7, 15, 12), round(m.kt * 1000 * m[c], 1)))
    put(wb["Demand"], dem); put(wb["Historic Demand"], hist)
    # paths: cost per m3 per km chosen so that cost = LP lane cost at straight-line distance
    paths, k = [], 1
    def path(frm, to, cost_t, d):
        nonlocal k
        paths.append((f"Path {k}", frm, to, "TransportationCostCalculatorVolumeDistance", "CO2 per unit", 0.0, "Cost per unit", round(cost_t / d, 6),
                      "Amount unit", "m³", "USD", round(d, 1), "km", "Value", "Value", 0.0, "day", True, "Vehicle type", "LTL", 0.0, "(All periods)", "Include")); k += 1
    lanes = []
    for _, e in ELEV.iterrows():
        for _, g in gate.iterrows():
            d = haversine((e.lat, e.lon), (g.lat, g.lon))
            path(f"{e['name']} location", f"{g['name']} location", RAIL_FIXED + RAIL_PER_TKM * d * RAIL_FACTOR, d)
    for _, g in gate.iterrows():
        for _, m in MARKET.iterrows():
            f = OUT.loc[g["name"], m["name"]]
            if np.isnan(f): continue
            d = haversine((g.lat, g.lon), (m.lat, m.lon))
            path(f"{g['name']} location", f"{m['name']} location", g.handling + f, d)
            lanes.append((g["name"], m["name"]))
    put(wb["Paths"], paths)
    # product flows: allowed lanes + gateway capacity
    pf, k = [], 1
    def flow(src, es, dst, ed, mx):
        nonlocal k
        pf.append((f"Constraint {k}", None, src, es, dst, ed, "(All products)", False if mx else True, 0.0, mx, False, 0.0, None, 0.0, 0.0, "USD", 0.0, "km", 0.0, "day", "(All periods)", False if mx else True, "Include")); k += 1
    flow("Elevators", True, "Gateways", True, 0.0)
    for g, m in lanes: flow(g, True, m, True, 0.0)
    for _, g in gate.iterrows(): flow(g["name"], False, "Markets", False, float(g.cap_kt * 1000))
    put(wb["Product Flows"], pf)
    put(wb["Product Storages"], [("Constraint 1", None, "(All sites)", True, "(All products)", True, 0.0, 0.0, 0.0, 0.0, False, 0.0, 0.0, 0.0, 0.0, "USD", None, "(All periods)", True, "Include")])
    # experiments: point to the new period / dates, 1 best solution
    ws = wb["Experiments"]
    for r in ws.iter_rows(min_row=2):
        p = r[1].value
        if p == "startPeriod" and r[2].value: r[2].value = PERIOD
        if r[0].value == "NO" and p == "nBest": r[2].value = 1.0
        if r[0].value == "NO" and p == "startDate": r[2].value = dt.datetime(2025, 7, 1)
        if r[0].value == "NO" and p == "stopDate": r[2].value = dt.datetime(2026, 6, 30)
    tmp = fname + ".openpyxl.xlsx"; wb.save(tmp)
    import inject as _inj; _inj.TPL = TPL
    from inject import inject
    changed = ["Scenario settings","Assets Constraints","Facility Expenses","CO2 from Facilities","Site States Changes","Units","Products","Unit Conversions","BOM","Periods","Locations","Factories","Distribution Centers","Customers","Groups","Groups Sites","Groups Customers","Production","Demand","Historic Demand","Paths","Product Flows","Product Storages","Experiments"]
    inject(tmp, fname, changed)
    import os; os.remove(tmp)
    print("saved", fname, len(paths), "paths", len(pf), "flows")

for s, f in [("Base", "Novagro_ALX_Base.xlsx"), ("Sea ports at 50%", "Novagro_ALX_Sea50.xlsx"), ("Sea ports closed", "Novagro_ALX_SeaClosed.xlsx")]:
    build(s, "/home/claude/novagro/alx/out/" + f)
