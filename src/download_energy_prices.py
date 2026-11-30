"""Download industrial energy prices by country from Eurostat (public data).

Used to test the energy price channel: the EU carbon price is the same in all
EU countries, but gas and electricity prices for industry rose by different
amounts across countries in 2021-2022.

    nrg_pc_203  natural gas prices, non-household consumers, half-yearly
    nrg_pc_205  electricity prices, non-household consumers, half-yearly

Run from the repository root:
    python src/download_energy_prices.py
Output: data/raw/eurostat/raw_nrg_pc_203.csv, raw_nrg_pc_205.csv
"""
from pathlib import Path
import eurostat

OUT = Path("data/raw/eurostat"); OUT.mkdir(parents=True, exist_ok=True)

for code in ["nrg_pc_203", "nrg_pc_205"]:
    df = eurostat.get_data_df(code)
    cols = [c for c in df.columns if not str(c)[:4].isdigit() or str(c)[:4] >= "2015"]
    df = df[cols]
    df.to_csv(OUT / f"raw_{code}.csv", index=False)
    print(f"{code}: {len(df)} rows, columns: {list(df.columns)[:8]} ...")
print("Done.")
