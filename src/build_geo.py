"""Assign fiscal years to LSEG geographic segment data.

The segment download returns no dates. Rows come in blocks, one per fiscal
year, each ending with a 'Consolidated Total' row. The year of each block is
found by matching its consolidated total to the firm's total revenue
(raw_revenue.csv); blocks without a match within 1% are dropped.
Output: data/processed/geo_revenue.csv (ric, fyear, segment, value)
"""
import numpy as np, pandas as pd

RAW, OUT = "data/raw/lseg", "data/processed"


def fyear_of(dates):
    d = pd.to_datetime(dates, errors="coerce")
    return d.dt.year - (d.dt.month <= 5).astype(int)


def assign_years(seg, rev):
    out = []
    for ric, g in seg.groupby("ric", sort=False):
        r = rev[rev.ric == ric]
        if r.empty:
            continue
        block, rows = 0, []
        for row in g.itertuples():
            rows.append((block, row.segment, row.value))
            if row.segment == "Consolidated Total":
                block += 1
        df = pd.DataFrame(rows, columns=["block", "segment", "value"])
        tot = df[df.segment == "Consolidated Total"].set_index("block").value
        for b, v in tot.items():
            if pd.isna(v) or v == 0:
                continue
            rel = (r.revenue - v).abs() / abs(v)
            if rel.min() < 0.01:
                fy = r.loc[rel.idxmin(), "fyear"]
                part = df[(df.block == b) & ~df.segment.isin(["Consolidated Total", "Segment Total"])]
                out.append(part.assign(ric=ric, fyear=fy)[["ric", "fyear", "segment", "value"]])
    return pd.concat(out).drop_duplicates(["ric", "fyear", "segment"])


if __name__ == "__main__":
    rev = pd.read_csv(f"{RAW}/raw_revenue.csv")
    rev["fyear"] = fyear_of(rev.date)
    rev = rev.rename(columns={"value": "revenue"}).dropna(subset=["revenue", "fyear"])
    seg = pd.read_csv(f"{RAW}/raw_geo_geo_revenue.csv")
    seg = seg[seg.segment.notna()]
    res = assign_years(seg, rev)
    res.to_csv(f"{OUT}/geo_revenue.csv", index=False)
    print(f"firms {res.ric.nunique()}, firm-years {res[['ric','fyear']].drop_duplicates().shape[0]}")
