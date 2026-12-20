"""Novagro grain export network: min-cost flow LP (scipy HiGHS), 4 scenarios.

Season = 1 marketing year (Jul-Jun), tonnes. Fictional company, illustrative costs (USD).
Elevator -> export gateway (rail or truck) -> export market.
"""
import json
import numpy as np
import pandas as pd
from scipy.optimize import linprog

CROPS = ["Wheat", "Corn", "Sunflower"]

ELEV = pd.DataFrame([
    # name, lat, lon, total kt, wheat, corn, sunflower shares
    ("Poltava",        49.59, 34.55, 450, .40, .45, .15),
    ("Dnipro",         48.46, 35.04, 330, .45, .35, .20),
    ("Kropyvnytskyi",  48.51, 32.26, 420, .45, .40, .15),
    ("Cherkasy",       49.44, 32.06, 330, .40, .45, .15),
    ("Vinnytsia",      49.23, 28.47, 380, .35, .50, .15),
    ("Khmelnytskyi",   49.42, 26.99, 300, .40, .45, .15),
    ("Ternopil",       49.55, 25.59, 260, .45, .40, .15),
    ("Voznesensk",     47.57, 31.33, 280, .48, .30, .22),
    ("Kharkiv",        49.99, 36.23, 250, .45, .40, .15),
], columns=["name", "lat", "lon", "kt", "Wheat", "Corn", "Sunflower"])

GATE = pd.DataFrame([
    # name, type, lat, lon, capacity kt/season, handling $/t
    ("Odesa port",         "Sea port",      46.49, 30.74, 900, 12.0),
    ("Chornomorsk port",   "Sea port",      46.30, 30.66, 800, 11.0),
    ("Pivdennyi port",     "Sea port",      46.62, 31.01, 1000, 10.0),
    ("Izmail port",        "Danube port",   45.35, 28.84, 450, 17.0),
    ("Reni port",          "Danube port",   45.45, 28.29, 350, 18.0),
    ("Mostyska–Medyka",    "Rail border",   49.80, 23.15, 300, 24.0),
    ("Chop–Záhony",        "Rail border",   48.43, 22.20, 200, 26.0),
], columns=["name", "type", "lat", "lon", "cap_kt", "handling"])

MARKET = pd.DataFrame([
    # name, lat, lon, demand kt, wheat, corn, sunflower shares
    ("Egypt & MENA",        31.20, 29.92, 1050, .62, .25, .13),
    ("Spain & West Med",    41.12,  1.25,  650, .30, .55, .15),
    ("Turkey",              41.01, 28.97,  450, .45, .30, .25),
    ("EU inland (PL/DE)",   52.23, 21.01,  400, .40, .40, .20),
    ("China",               31.23, 121.47, 350, .05, .80, .15),
], columns=["name", "lat", "lon", "kt", "Wheat", "Corn", "Sunflower"])

# outbound freight gateway -> market, $/t (sea freight incl. Bosphorus; Danube via Sulina/Constanta;
# rail border: onward rail to EU inland, or rail + Gdansk + ship for sea markets)
OUT = pd.DataFrame({
    "Egypt & MENA":      [22, 22, 21, 30, 31, 95, 100],
    "Spain & West Med":  [28, 28, 27, 36, 37, 70, 72],
    "Turkey":            [14, 14, 13, 22, 23, 90, 95],
    "EU inland (PL/DE)": [np.nan, np.nan, np.nan, 48, 50, 22, 26],
    "China":             [55, 55, 54, 63, 64, np.nan, np.nan],
}, index=GATE["name"]).astype(float)

RAIL_PER_TKM, RAIL_FIXED = 0.030, 4.0     # $/t-km, loading $/t
TRUCK_PER_TKM, TRUCK_FIXED = 0.065, 2.0
RAIL_FACTOR, ROAD_FACTOR = 1.30, 1.25     # network / straight-line distance


def haversine(a, b):
    la1, lo1, la2, lo2 = map(np.radians, [a[0], a[1], b[0], b[1]])
    h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(h))


def inland_costs():
    rows = []
    for _, e in ELEV.iterrows():
        for _, g in GATE.iterrows():
            d = haversine((e.lat, e.lon), (g.lat, g.lon))
            rows.append(dict(elevator=e["name"], gateway=g["name"], km_rail=d * RAIL_FACTOR, km_road=d * ROAD_FACTOR,
                             rail=RAIL_FIXED + RAIL_PER_TKM * d * RAIL_FACTOR,
                             truck=TRUCK_FIXED + TRUCK_PER_TKM * d * ROAD_FACTOR))
    return pd.DataFrame(rows)


def solve(scenario="Base"):
    gate = GATE.copy()
    out = OUT.copy()
    rail_mult, rail_cap_kt = 1.0, np.inf
    if scenario == "Sea ports closed":
        gate.loc[gate["type"].eq("Sea port"), "cap_kt"] = 0
    elif scenario == "Sea ports at 50%":
        gate.loc[gate["type"].eq("Sea port"), "cap_kt"] *= 0.5
    elif scenario == "Wagon shortage":
        rail_cap_kt = 1500          # rail can move at most 1.5 Mt in the season
    elif scenario == "Sea closed + wagon shortage":
        gate.loc[gate["type"].eq("Sea port"), "cap_kt"] = 0
        rail_cap_kt = 1500

    ic = inland_costs()
    # variables: inland y[e,g,mode,crop], outbound z[g,m,crop], unmet u[m,crop] (penalty)
    var, cost = [], []
    for _, r in ic.iterrows():
        for mode in ("rail", "truck"):
            for c in CROPS:
                var.append(("y", r.elevator, r.gateway, mode, c)); cost.append(r[mode] * rail_mult if mode == "rail" else r[mode])
    for g in gate["name"]:
        h = gate.set_index("name").loc[g, "handling"]
        for m in MARKET["name"]:
            f = out.loc[g, m]
            if np.isnan(f):
                continue
            for c in CROPS:
                var.append(("z", g, m, None, c)); cost.append(h + f)
    PEN = 500.0
    for m in MARKET["name"]:
        for c in CROPS:
            var.append(("u", None, m, None, c)); cost.append(PEN)
    idx = {v: i for i, v in enumerate(var)}
    n = len(var)
    A_ub, b_ub, A_eq, b_eq = [], [], [], []

    def row():
        return np.zeros(n)

    # supply: sum over gateways/modes <= production
    for _, e in ELEV.iterrows():
        for c in CROPS:
            r = row()
            for v, i in idx.items():
                if v[0] == "y" and v[1] == e["name"] and v[4] == c:
                    r[i] = 1
            A_ub.append(r); b_ub.append(e["kt"] * 1000 * e[c])
    # demand: outbound + unmet = demand
    for _, mk in MARKET.iterrows():
        for c in CROPS:
            r = row()
            for v, i in idx.items():
                if (v[0] == "z" and v[2] == mk["name"] and v[4] == c) or (v[0] == "u" and v[2] == mk["name"] and v[4] == c):
                    r[i] = 1
            A_eq.append(r); b_eq.append(mk["kt"] * 1000 * mk[c])
    # gateway balance per crop: inflow = outflow ; capacity
    for _, g in gate.iterrows():
        for c in CROPS:
            r = row()
            for v, i in idx.items():
                if v[0] == "y" and v[2] == g["name"] and v[4] == c:
                    r[i] = 1
                if v[0] == "z" and v[1] == g["name"] and v[4] == c:
                    r[i] = -1
            A_eq.append(r); b_eq.append(0)
        r = row()
        for v, i in idx.items():
            if v[0] == "y" and v[2] == g["name"]:
                r[i] = 1
        A_ub.append(r); b_ub.append(g["cap_kt"] * 1000)
    if np.isfinite(rail_cap_kt):
        r = row()
        for v, i in idx.items():
            if v[0] == "y" and v[3] == "rail":
                r[i] = 1
        A_ub.append(r); b_ub.append(rail_cap_kt * 1000)

    res = linprog(cost, A_ub=np.array(A_ub), b_ub=b_ub, A_eq=np.array(A_eq), b_eq=b_eq, bounds=(0, None), method="highs")
    assert res.status == 0, res.message
    x = pd.DataFrame(var, columns=["kind", "a", "b", "mode", "crop"])
    x["t"] = res.x
    x["unit_cost"] = cost
    x = x[x["t"] > 1]
    inland = x[x.kind == "y"].rename(columns={"a": "elevator", "b": "gateway"})
    outb = x[x.kind == "z"].rename(columns={"a": "gateway", "b": "market"})
    unmet = x[x.kind == "u"].rename(columns={"b": "market"})
    shipped = outb["t"].sum()
    logistics_cost = (inland["t"] * inland["unit_cost"]).sum() + (outb["t"] * outb["unit_cost"]).sum()
    return dict(scenario=scenario, inland=inland, outbound=outb, unmet=unmet,
                shipped_t=shipped, unmet_t=unmet["t"].sum(), cost=logistics_cost, cost_per_t=logistics_cost / shipped,
                gate_use=inland.groupby("gateway")["t"].sum().reindex(gate["name"]).fillna(0) / (gate.set_index("name")["cap_kt"] * 1000).replace(0, np.nan),
                rail_share=inland.loc[inland["mode"] == "rail", "t"].sum() / inland["t"].sum())


SCENARIOS = ["Base", "Sea ports at 50%", "Wagon shortage", "Sea ports closed", "Sea closed + wagon shortage"]

if __name__ == "__main__":
    print("Supply kt:", ELEV.kt.sum(), " Demand kt:", MARKET.kt.sum(), " Gateway cap kt:", GATE.cap_kt.sum())
    rows = []
    for s in SCENARIOS:
        r = solve(s)
        rows.append(dict(scenario=s, shipped_kt=r["shipped_t"] / 1000, unmet_kt=r["unmet_t"] / 1000,
                         cost_musd=r["cost"] / 1e6, cost_per_t=r["cost_per_t"], rail_share=r["rail_share"]))
        print(f"\n== {s}")
        print((r["inland"].groupby(["gateway", "mode"])["t"].sum() / 1000).round(0).to_string())
        print("gateway utilisation:", r["gate_use"].round(2).to_dict())
        if r["unmet_t"] > 0:
            print("unmet kt by market:", (r["unmet"].groupby("market")["t"].sum() / 1000).round(0).to_dict())
    print()
    print(pd.DataFrame(rows).round(2).to_string(index=False))
