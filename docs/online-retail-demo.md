# Real retail demo datasets

Both CSV files are adaptations of **Chen, D. (2015). Online Retail [Dataset]. UCI Machine Learning Repository.** [DOI: 10.24432/C5BW33](https://doi.org/10.24432/C5BW33) · [Dataset page](https://archive.ics.uci.edu/dataset/352/online+retail) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

These are historical transactions from a UK online gift retailer; the source includes wholesale customers, so this is not a representative retail benchmark. No email addresses are included.

- `uci_online_retail_daily.csv`: daily units and gross product sales in **GBP**, across markets, for the available complete dates (2010-12-01 through 2011-12-08). Only numeric invoice numbers, product-like stock codes (five digits with up to three trailing letters) and positive quantities and prices are included. This excludes cancellations, returns and many administrative charges, rather than calculating net receipts. Transactions without customer IDs are included. A date with no qualifying order line has zero **recorded qualifying** sales.
- `sample_campaign.csv`: France market, June–December 2011, only qualifying product rows under the same filter and with a known customer ID. Whole qualifying customer histories were selected in deterministic hash order within a size cap; rows were not sampled individually. Customer and invoice IDs were relabeled, dates reduced to day precision, and product descriptions trimmed. This is an illustrative subset, not a population estimate or evidence of campaign uplift.
- Original archive: [UCI ZIP](https://archive.ics.uci.edu/static/public/352/online+retail.zip), SHA-256 `f5385cbb54bbebf7196389109c6b0621faab0c304e3702548165e71c84aede8b`. Keep this data attribution separate from the code license.

## Small temporal check (not campaign impact)

```sh
python -m local_forecast.recommend_eval examples/sample_campaign.csv 2011-11-01 --top-k 3
```

The model trains on purchases before November 1; real later purchases are held out. We compare against the same catalog ranked by number of distinct training customers. Both approaches exclude already-purchased products. Of 24 later buyers, 19 bought an item that was new to them and present in the training catalog. Four later buyers were unseen during training; 146 later buyer–item pairs for known buyers could not be ranked because the SKU was absent from training. Metrics use the 19 eligible buyers.

| Method | Buyers with ≥1 hit in top 3 | Mean recall at 3 |
|---|---:|---:|
| Item affinity | 4/19 (21.1%) | 1.78% |
| Popularity | 2/19 (10.5%) | 0.76% |

This single, small split shows that the pipeline learns a signal. It cannot establish how the two methods generalize or whether they change sales. Measure incremental margin or revenue in a controlled campaign before relying on automated choices.
