"""Evaluate discovery recommendations chronologically against popularity."""
from collections import defaultdict
from pathlib import Path
import argparse
import json

import pandas as pd

from local_forecast.recommend import load_purchase_csv, recommend_products


def evaluate(purchases: pd.DataFrame, cut_date: str, top_k: int) -> dict:
    if "date" not in purchases:
        raise ValueError("Evaluation needs an ISO date column")
    dates = pd.to_datetime(purchases["date"], format="%Y-%m-%d", errors="raise")
    if dates.isna().any():
        raise ValueError("Evaluation needs a date on every purchase")
    cutoff = pd.Timestamp(cut_date)
    train, test = purchases.loc[dates < cutoff], purchases.loc[dates >= cutoff]
    if train.empty or test.empty:
        raise ValueError("Cutoff must leave purchases in both periods")
    known = set(train.sku)
    history = defaultdict(set)
    truth_all = defaultdict(set)
    for row in train.itertuples(index=False):
        history[row.customer_id].add(row.sku)
    for row in test.itertuples(index=False):
        if row.customer_id in history and row.sku not in history[row.customer_id]:
            truth_all[row.customer_id].add(row.sku)
    truth = {c: target & known for c, target in truth_all.items() if target & known}
    if not truth:
        raise ValueError("No repeat buyers acquired new, training-known SKUs after the cutoff")
    metrics = {}
    for name, personalized in (("item_affinity", True), ("popularity", False)):
        predictions = recommend_products(train, top_k=top_k, personalized=personalized)
        by_customer = predictions.groupby("customer_id").sku.agg(set).to_dict()
        counts = [(len(target & by_customer.get(c, set())), len(target)) for c, target in truth.items()]
        metrics[name] = {"hit_rate": sum(hits > 0 for hits, _ in counts) / len(counts),
                         "mean_recall": sum(hits / count for hits, count in counts) / len(counts)}
    return {"cutoff": cut_date, "top_k": top_k, "eligible_buyers": len(truth),
            "later_buyers": int(test.customer_id.nunique()),
            "new_buyers": len(set(test.customer_id) - set(history)),
            "new_item_pairs_not_rankable": sum(len(target - known) for target in truth_all.values()),
            "results": metrics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("cutoff", help="First day of the evaluation period (YYYY-MM-DD)")
    parser.add_argument("--top-k", type=int, default=3)
    args = parser.parse_args()
    result = evaluate(load_purchase_csv(args.csv.read_bytes()), args.cutoff, args.top_k)
    print(json.dumps(result, indent=2))
