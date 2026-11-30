from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from local_forecast.recommend import (
    RecommendationInputError,
    load_purchase_csv,
    recommend_products,
    recommendation_csv,
)


def test_input_preserves_ids_and_filters_nonpurchase_lines():
    raw = ("CustomerID;StockCode;Description;Quantity;InvoiceNo\n"
           "001;0003;Tasse;2;1000\n001;004;Jam;1;1001\n"
           "001;ret;Return;-1;1001\n001;cn;Cancel;1;C1002\n"
           ";missing;Anonymous;1;1003").encode()
    table = load_purchase_csv(raw)
    assert list(table.customer_id) == ["001", "001"]
    assert list(table.sku) == ["0003", "004"]
    assert table.attrs["ignored"] == 3


@pytest.mark.parametrize("raw,error", [
    (b"bad", "invalid"),
    (b"customer_id,foo\n1,1", "columns"),
    (b"customer_id,sku,quantity\n1,A,one", "quantity"),
    (b"customer_id,sku,quantity\n1,A,-1\n2,B,0", "empty"),
    (b"customer_id,sku\n1,A\n2,A", "catalog"),
])
def test_bad_input(raw, error):
    with pytest.raises(RecommendationInputError, match=error):
        load_purchase_csv(raw)


def test_affinity_wins_over_popularity_and_excludes_purchases():
    data = load_purchase_csv(
        b"customer_id,sku\n01,A\n02,A\n02,B\n03,A\n03,B\n04,Z\n05,Z\n06,Z\n07,Z"
    )
    out = recommend_products(data, 2)
    assert out.query("customer_id == '01'").sku.tolist() == ["B", "Z"]
    assert out.query("customer_id == '01'").reason.tolist() == ["similar_purchases", "popular"]
    assert set(out.query("customer_id == '02'").sku) == {"Z"}
    assert recommend_products(data, 2, personalized=False).query("customer_id == '01'").sku.tolist() == ["Z", "B"]
    permanent = set(zip(data.customer_id, data.sku))
    assert not permanent & set(zip(out.customer_id, out.sku))
    extra = pd.concat([data, data, data])
    pd.testing.assert_frame_equal(out, recommend_products(extra, 2))


def test_export_neutralizes_formula_markers():
    output = pd.DataFrame([{"customer_id": "001", "sku": "=SKU", "product_name": "  +formula",
                            "based_on_sku": "A"}])
    safe = recommendation_csv(output).decode()
    assert "'=SKU" in safe and "'  +formula" in safe and "001" in safe
    assert output.loc[0, "sku"] == "=SKU"


def test_streamlit_entrypoint_recs_and_locale():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "forecast_app.py"), default_timeout=30).run()
    assert not app.exception
    app.radio(key="tool").set_value("recs").run()
    assert not app.exception
    app.button(key="rec_run").click().run()
    assert not app.exception and not app.error
    assert app.dataframe[0].value.shape[0] > 0
    assert len(app.get("download_button")) == 2
    for lang in ("ru", "sr"):
        app.selectbox(key="language").set_value(lang).run()
        assert not app.exception and app.dataframe[0].value.shape[0] > 0
    app.radio(key="tool").set_value("forecast").run()
    assert not app.exception and app.radio(key="target").value == "revenue"


def test_chronological_holdout_excludes_nonrankable_targets():
    from local_forecast.recommend_eval import evaluate

    data = load_purchase_csv(
        b"customer_id,sku,date\n"
        b"01,A,2025-01-01\n02,A,2025-01-01\n02,B,2025-01-01\n"
        b"03,A,2025-01-01\n03,B,2025-01-01\n04,Z,2025-01-01\n05,Z,2025-01-01\n06,Z,2025-01-01\n"
        b"01,B,2025-02-01\n01,S,2025-02-01\n01,A,2025-02-01\n07,Z,2025-02-01"
    )
    result = evaluate(data, "2025-02-01", 1)
    assert result["eligible_buyers"] == 1
    assert result["new_buyers"] == 1
    assert result["new_item_pairs_not_rankable"] == 1
    assert result["results"]["item_affinity"]["hit_rate"] == 1
    assert result["results"]["popularity"]["hit_rate"] == 0


def test_accepts_legacy_windows_encoding_when_header_is_ascii():
    table = load_purchase_csv("Customer ID,StockCode,Description\n001,A,Café\n002,B,Tasse".encode("cp1252"))
    assert list(table.product_name) == ["Café", "Tasse"]


def test_streamlit_upload_and_forecast_real_sample():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "forecast_app.py"), default_timeout=45).run()
    app.radio(key="tool").set_value("recs").run()
    app.radio(key="rec_source").set_value("own").run()
    assert app.button(key="rec_run").disabled
    raw = b"customer_id,sku\n001,A\n001,B\n002,B\n002,C\n003,B\n003,C"
    app.get("file_uploader")[0].upload("my.csv", raw, "text/csv").run()
    app.button(key="rec_run").click().run()
    assert not app.exception and not app.error
    assert app.dataframe[0].value.iloc[0]["Customer ID"] == "001"
    assert app.get("download_button")[0].label == "Download recommendations CSV"
    app.slider(key="rec_top_k").set_value(2).run()
    assert not app.dataframe
    app.radio(key="tool").set_value("forecast").run()
    app.radio(key="mode").set_value("retail").run()
    app.button(key="run").click().run()
    assert not app.exception and not app.error
    assert app.metric[0].value.endswith(" GBP")
    assert app.get("download_button")[1].label == "Download forecast CSV"


def test_rejects_misaligned_columns():
    with pytest.raises(RecommendationInputError, match="invalid"):
        load_purchase_csv(b"customer_id,sku\n1,A,extra\n2,B,extra")
