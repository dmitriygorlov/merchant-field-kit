"""Local item-item collaborative filtering for a product-discovery campaign."""
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
import csv
import math

import pandas as pd


MAX_ROWS = 600_000
MAX_UPLOAD_BYTES = 96 * 1024 * 1024
MAX_HISTORY = 100
MAX_PAIR_UPDATES = 1_500_000
MAX_NEIGHBORS = 50
MAX_RESULT_ROWS = 300_000
OUTPUT_COLUMNS = ["customer_id", "rank", "sku", "product_name", "reason", "based_on_sku"]


class RecommendationInputError(ValueError):
    """An input error with a stable key for localized messages."""


def load_purchase_csv(raw: bytes) -> pd.DataFrame:
    """Read UTF-8/Windows-1252 exports without converting identifiers to numbers."""
    if len(raw) > MAX_UPLOAD_BYTES:
        raise RecommendationInputError("size")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            header = raw.split(b"\n", 1)[0].decode(encoding)
            separator = csv.Sniffer().sniff(header, delimiters=",;\t").delimiter
            table = pd.read_csv(BytesIO(raw), sep=separator, encoding=encoding, dtype=str,
                                keep_default_na=False, nrows=MAX_ROWS + 1)
            break
        except UnicodeDecodeError:
            continue
        except (pd.errors.ParserError, pd.errors.EmptyDataError, csv.Error) as error:
            raise RecommendationInputError("invalid") from error
    else:
        raise RecommendationInputError("invalid")
    if not isinstance(table.index, pd.RangeIndex):
        raise RecommendationInputError("invalid")
    if len(table) > MAX_ROWS:
        raise RecommendationInputError("size")

    aliases = {
        "customer_id": ("customer_id", "customerid", "customer id", "client_id", "buyer_id"),
        "sku": ("sku", "stockcode", "product_id", "productid", "item_id"),
        "product_name": ("product_name", "description", "item_name"),
        "quantity": ("quantity", "units_ordered", "units", "qty"),
        "order_id": ("order_id", "invoiceno", "orderid", "invoice"),
        "date": ("date", "invoicedate", "order_date"),
    }
    columns = {}
    for col in table.columns:
        key = col.strip().casefold()
        if key in columns or (key.rsplit(".", 1)[-1].isdigit() and key.rsplit(".", 1)[0] in columns):
            raise RecommendationInputError("columns")
        columns[key] = col
    fields = {}
    for key, choices in aliases.items():
        matches = [columns[a] for a in choices if a in columns]
        if len(matches) > 1:
            raise RecommendationInputError("columns")
        if matches:
            fields[key] = table[matches[0]].str.strip()
    if not {"customer_id", "sku"} <= fields.keys():
        raise RecommendationInputError("columns")
    data = pd.DataFrame(fields)
    mask = data["customer_id"].ne("") & data["sku"].ne("")
    if "quantity" in data:
        units = pd.to_numeric(data["quantity"], errors="coerce")
        if (mask & data["quantity"].ne("") & (units.isna() | units.isin([float("inf"), -float("inf")]))).any():
            raise RecommendationInputError("quantity")
        mask &= units.gt(0)
    if "order_id" in data:
        # The UCI export identifies cancelled invoices with an initial C.
        mask &= ~data["order_id"].str.match(r"^[cC]\d+$")
    result = data.loc[mask].copy()
    if result.empty:
        raise RecommendationInputError("empty")
    if result["sku"].nunique() < 2:
        raise RecommendationInputError("catalog")
    result.attrs["ignored"] = int((~mask).sum())
    return result


def recommend_products(purchases: pd.DataFrame, top_k: int = 3, *, personalized: bool = True) -> pd.DataFrame:
    """Score unseen products; fall back to distinct-customer popularity.

    Deduplicate customer/SKU interactions. Learn cosine-normalized item affinities
    with a two-customer minimum and shrinkage for small co-occurrence counts.
    A deterministic hash sample bounds pair building for unusually large histories;
    every purchased SKU is excluded regardless of that bound.
    """
    if not 1 <= top_k <= 10:
        raise ValueError("top_k must be in 1..10")
    baskets = defaultdict(set)
    labels = {}
    for row in purchases.itertuples(index=False):
        baskets[row.customer_id].add(row.sku)
        label = getattr(row, "product_name", "")
        if label:
            labels.setdefault(row.sku, label)

    if len(baskets) * top_k > MAX_RESULT_ROWS:
        raise RecommendationInputError("result_size")
    popularity = Counter(sku for basket in baskets.values() for sku in basket)
    popular_items = sorted(popularity, key=lambda sku: (-popularity[sku], sku))
    pair_count = Counter()
    sampled_count = Counter()
    sampled = {}

    def signature(sku):
        return sha256(sku.encode("utf-8")).digest()

    pair_updates = 0
    for customer, basket in baskets.items():
        items = sorted(basket)
        if len(items) > MAX_HISTORY:
            items = sorted(sorted(items, key=signature)[:MAX_HISTORY])
        sampled[customer] = items
        if not personalized:
            continue
        pair_updates += len(items) * (len(items) - 1) // 2
        if pair_updates > MAX_PAIR_UPDATES:
            raise RecommendationInputError("complexity")
        sampled_count.update(items)
        for index, left in enumerate(items):
            for right in items[index + 1:]:
                pair_count[left, right] += 1
    affinities = defaultdict(list)
    for (left, right), count in pair_count.items():
        if count >= 2:
            cosine = count / math.sqrt(sampled_count[left] * sampled_count[right])
            score = cosine * count / (count + 3)
            affinities[left].append((right, score))
            affinities[right].append((left, score))
    neighbors = {sku: sorted(choices, key=lambda x: (-x[1], x[0]))[:MAX_NEIGHBORS]
                 for sku, choices in affinities.items()}
    output = []
    for customer in sorted(baskets):
        purchased = baskets[customer]
        scores = Counter()
        strongest = {}
        for seed in sampled[customer]:
            for sku, similarity in neighbors.get(seed, ()):
                if sku not in purchased:
                    scores[sku] += similarity
                    if sku not in strongest or similarity > strongest[sku][1]:
                        strongest[sku] = (seed, similarity)
        picked = sorted(scores, key=lambda sku: (-scores[sku], -popularity[sku], sku))[:top_k]
        seen = purchased | set(picked)
        if len(picked) < top_k:
            for sku in popular_items:
                if sku not in seen:
                    picked.append(sku)
                    if len(picked) == top_k:
                        break
        for rank, sku in enumerate(picked, 1):
            output.append((customer, rank, sku, labels.get(sku, ""),
                           "similar_purchases" if sku in strongest else "popular",
                           strongest[sku][0] if sku in strongest else ""))
    return pd.DataFrame.from_records(output, columns=OUTPUT_COLUMNS)


def recommendation_csv(output: pd.DataFrame) -> bytes:
    """Neutralize spreadsheet formula markers in user-supplied text cells."""
    safe = output.copy()
    for col in ("customer_id", "sku", "product_name", "based_on_sku"):
        safe[col] = safe[col].map(lambda x: "'" + x if x.lstrip().startswith(("=", "+", "-", "@")) else x)
    return safe.to_csv(index=False).encode("utf-8")
