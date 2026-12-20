# Novagro — Ukrainian grain export network optimisation

**Question:** how should a grain exporter route 3.0 Mt of wheat, corn and sunflower from its elevators to five export markets, and what does it cost when Black Sea ports lose capacity?

Novagro is a fictional company; the network (elevators, sea and Danube ports, rail border crossings, markets) is modelled on real Ukrainian geography with illustrative costs. One marketing year, Jul 2025 – Jun 2026.

The problem is solved twice, independently:

1. **Python linear programme** (`novagro_network_lp.py`, scipy / HiGHS) on the full network: 9 elevators → 7 export gateways → 5 markets, rail vs truck mode choice, gateway capacities, $500/t penalty for unmet demand.
2. **anyLogistix PLE 3.4.4** Network Optimization experiment on the same network, with the 9 elevators aggregated into 3 regional hubs (the free edition allows at most 3 factories).

On the 3-hub network the two models agree **to the dollar** — that is the validation.

## Results — anyLogistix vs Python LP (3-hub network)

| Scenario | anyLogistix total cost | Python LP | Shipped | Unmet |
|---|---|---|---|---|
| Base | $163,240,360 | $163.24M (logistics $56.29/t) | 2.90 Mt | 0 |
| Sea ports at 50% | $288,128,730 | $163.13M logistics + $125M penalty | 2.65 Mt | 0.25 Mt |
| Sea ports closed | $888,657,525 | $88.66M logistics + $800M penalty | 1.30 Mt | 1.60 Mt |

![anyLogistix result, base scenario](anylogistix_base_result.jpg)

## Results — full network, Python LP (9 elevators, 5 scenarios)

| Scenario | Shipped, kt | Unmet, kt | Logistics cost, $M | Cost per t, $ | Rail share |
|---|---|---|---|---|---|
| Base | 2,900 | 0 | 160.82 | 55.45 | 100% |
| Sea ports at 50% | 2,650 | 250 | 160.69 | 60.64 | 100% |
| Wagon shortage | 2,900 | 0 | 171.49 | 59.13 | 52% |
| Sea ports closed | 1,300 | 1,600 | 85.84 | 66.03 | 100% |
| Sea closed + wagon shortage | 1,300 | 1,600 | 85.84 | 66.03 | 100% |

## Takeaways

- **Sea ports are the bottleneck, not cost.** Halving sea capacity barely changes logistics cost but leaves 250 kt unsold; closing them strands 1.6 Mt, because Danube ports and rail crossings run at 100% utilisation.
- **A wagon shortage is a cost problem, not a volume problem:** trucks cover the gap, rail share drops to 52% and cost rises by ~$3.7/t (+$10.7M).
- **When the sea closes, wagons stop mattering:** the alternative gateways are already full, so the wagon-shortage scenario costs the same.

## Files

| File | What it is |
|---|---|
| `novagro_network_lp.py` | Reference LP: data, costs, 5 scenarios. Run `python novagro_network_lp.py` |
| `Novagro_ALX_Base.xlsx`, `Novagro_ALX_Sea50.xlsx`, `Novagro_ALX_SeaClosed.xlsx` | anyLogistix scenarios, ready to import (File → Import) and run the NO experiment |
| `build_alx.py`, `inject.py` | Build the three scenarios from an exported anyLogistix example (`python build_alx.py template.xlsx`) |
| `README_anyLogistix.md` | Modelling notes for the anyLogistix version |
| `anylogistix_base_result.jpg` | Screenshot of the base-scenario result |

```
python -m pip install -r requirements.txt
python novagro_network_lp.py
```

Author: Mykhailo Revunov · https://revunov-data.github.io
