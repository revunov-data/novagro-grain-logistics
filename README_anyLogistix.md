# Novagro — grain export network in anyLogistix (PLE 3.4.4)

Fictional company, illustrative costs. Network Optimization (NO) experiment, one marketing year (Jul 2025 – Jun 2026).

**Network**
- 3 regional elevator hubs: East, Central, West. The original 9 elevators are aggregated because the PLE edition allows at most 3 factories.
- 7 export gateways: 3 sea ports, 2 Danube ports, 2 rail border crossings.
- 5 export markets.
- 3 crops.
- Supply is 3.0 Mt and demand is 2.9 Mt.

**Costs**
- Inland lanes are by rail.
- Outbound cost per tonne = port handling + freight.
- Unmet demand is penalised at $500/t.
- 1 t is costed as 1 m³ in the freight calculator, so «Flows Amount» counts tonnes on both legs.

| Scenario | anyLogistix total cost | Python LP (same network) | Shipped | Unmet |
|---|---|---|---|---|
| Base | $163,240,360 | $163.24M (logistics $56.29/t) | 2.90 Mt | 0 |
| Sea ports at 50% | $288,128,730 | $163.13M logistics + $125M penalty | 2.65 Mt | 0.25 Mt |
| Sea ports closed | $888,657,525 | $88.66M logistics + $800M penalty | 1.30 Mt | 1.60 Mt |

The anyLogistix optimiser and the independent Python LP (scipy HiGHS) agree to the dollar.

**Files**
- `Novagro_ALX_*.xlsx`: scenarios ready to import.
- `build_alx.py` + `inject.py`: builds them from the exported example template.
- `novagro_network_lp.py`: the reference LP. It also covers the wagon-shortage scenarios, which need truck/rail mode choice.
