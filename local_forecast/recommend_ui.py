"""Streamlit UI for the local product discovery workflow."""
from pathlib import Path

import streamlit as st

from local_forecast.recommend import (
    RecommendationInputError, load_purchase_csv, recommend_products, recommendation_csv,
)

COPY = {
    "forecast": ("Sales forecast", "Прогноз продаж", "Prognoza prodaje"),
    "recs": ("Email product recommendations", "Товары для рассылки", "Preporuke za email kampanju"),
    "tool": ("Use case", "Задача", "Namena"),
    "intro": ("What products should you feature for each customer? Turn purchase history into a ranked shortlist.",
              "Какие товары показать каждому клиенту? Загрузите историю покупок и получите список товаров по приоритету.",
              "Koje proizvode istaći za svakog kupca? Učitajte istoriju kupovine i dobićete rangiranu listu."),
    "privacy": ("Runs locally. Use customer IDs, not emails or names. Nothing is sent.",
                "Расчёт локальный. Нужны ID клиентов, а не адреса или имена. Ничего не отправляется.",
                "Obrada je lokalna. Koristite ID kupca, ne email adrese ili imena. Ništa se ne šalje."),
    "source": ("Purchase history", "История покупок", "Istorija kupovine"),
    "sample": ("Try sample", "Попробовать пример", "Isprobaj primer"),
    "own": ("Upload your CSV", "Загрузить свой CSV", "Učitaj svoj CSV"),
    "input": ("Download sample CSV", "Скачать пример CSV", "Preuzmi primer CSV-a"),
    "sample_note": ("Sample source and preparation are documented in the repository.",
                    "Источник примера и способ подготовки описаны в репозитории.",
                    "Izvor i priprema primera opisani su u repozitorijumu."),
    "schema": ("Which columns do I need?", "Какие столбцы нужны?", "Koje kolone su potrebne?"),
    "columns_help": ("Required: customer_id, sku. Optional: product_name, quantity, order_id. Use one product per row; blank IDs, non-positive quantities and C-number cancellations are skipped.",
                     "Обязательные: customer_id, sku. Необязательные: product_name, quantity, order_id. Один товар на строку; строки без ID, с неположительным количеством и отмены с номером на C пропускаются.",
                     "Obavezno: customer_id, sku. Opciono: product_name, quantity, order_id. Jedan proizvod po redu; preskaču se prazni ID-jevi, nepozitivne količine i otkazivanja sa brojem na C."),
    "count": ("Products per customer", "Товаров на клиента", "Proizvoda po kupcu"),
    "run": ("Generate recommendations", "Подобрать товары", "Napravi preporuke"),
    "running": ("Finding affinities between products…", "Ищем связи между товарами…", "Tražimo povezanost proizvoda…"),
    "size": ("Use a CSV up to 96 MiB and 600,000 rows.", "Максимум 96 МиБ и 600 000 строк.", "CSV može imati najviše 96 MiB i 600.000 redova."),
    "result_size": ("Too many recommendation rows. Try a lower product count or a smaller customer export.",
                    "Слишком много строк результата. Уменьшите число товаров или размер выгрузки.",
                    "Previše redova rezultata. Smanjite broj proizvoda ili obim izvoza kupaca."),
    "complexity": ("This history has too many item pairs. Try a shorter period or a single market.",
                   "Слишком много сочетаний товаров. Попробуйте более короткий период или один рынок.",
                   "Previše kombinacija proizvoda. Probajte kraći period ili jedno tržište."),
    "invalid": ("Could not read the CSV. Check encoding and delimiter.", "Не удалось прочитать CSV. Проверьте кодировку и разделитель.", "CSV nije čitljiv. Proverite kodiranje i separator."),
    "columns": ("Choose one column per field; customer_id and sku are required.",
                "Оставьте один столбец на поле; нужны customer_id и sku.",
                "Ostavite jednu kolonu po polju; customer_id i sku su obavezni."),
    "quantity": ("Quantities must be plain numbers with a decimal point, without thousands separators.",
                 "Количество должно быть числом с точкой, без разделителей тысяч.",
                 "Količine moraju biti brojevi sa decimalnom tačkom, bez separatora hiljada."),
    "empty": ("No valid purchases remained after filtering.", "После фильтрации не осталось покупок.", "Posle filtriranja nema validnih kupovina."),
    "catalog": ("At least two distinct products are required.", "Нужны хотя бы два разных товара.", "Potrebna su najmanje dva različita proizvoda."),
    "no_results": ("No unseen products in this export. Try a wider catalog.", "Все товары в этой выгрузке уже куплены. Попробуйте более широкий ассортимент.", "Nema neviđenih proizvoda u ovoj datoteci. Probajte širi asortiman."),
    "customers": ("Customers with suggestions", "Клиенты с рекомендациями", "Kupci sa preporukama"),
    "fallback": ("Suggestions from popularity", "Рекомендации по популярности", "Preporuke na osnovu popularnosti"),
    "ignored": ("Input rows skipped", "Пропущено строк", "Preskočeni redovi"),
    "similar_purchases": ("Bought by similar shoppers", "Покупали клиенты с похожей историей", "Kupovali kupci sa sličnom istorijom"),
    "popular": ("Popular in this export", "Популярно в этой выгрузке", "Popularno u ovom izvozu"),
    "customer_id": ("Customer ID", "ID клиента", "ID kupca"),
    "rank": ("Rank", "Место", "Rang"),
    "sku": ("SKU", "Артикул", "Šifra artikla"),
    "product_name": ("Product", "Товар", "Proizvod"),
    "reason": ("Reason", "Почему", "Razlog"),
    "based_on_sku": ("Based on SKU", "На основе артикула", "Na osnovu artikla"),
    "download": ("Download recommendations CSV", "Скачать рекомендации CSV", "Preuzmi preporuke kao CSV"),
    "preview": ("Preview (up to 100 rows). The CSV contains all results.",
                "Первые 100 строк. CSV содержит все результаты.",
                "Prikaz do 100 redova. CSV sadrži sve rezultate."),
    "limits": ("Previously purchased items are excluded. Verify stock and campaign eligibility in your email tool before sending. Recommendations are not proof of incremental sales.",
               "Купленные ранее товары исключены. Перед отправкой проверьте наличие и право на рассылку в своём инструменте. Рекомендации не доказывают прирост продаж.",
               "Ranije kupljeni artikli su isključeni. Pre slanja proverite zalihe i podobnost kupaca u svom alatu. Preporuke nisu dokaz rasta prodaje."),
}


def render_recommendations(locale: int):
    def t(key):
        return COPY[key][locale]

    st.title(t("recs"))
    st.write(t("intro"))
    st.caption(t("privacy"))
    source = st.radio(t("source"), ["sample", "own"], format_func=t, horizontal=True, key="rec_source")
    if source == "sample":
        raw = (Path(__file__).resolve().parent.parent / "examples" / "sample_campaign.csv").read_bytes()
        st.download_button(t("input"), raw, "sample_campaign.csv", "text/csv")
        st.caption(t("sample_note"))
    else:
        upload = st.file_uploader(t("own"), type=["csv"], key="rec_input", max_upload_size=96)
        raw = upload.getvalue() if upload else None
    with st.expander(t("schema")):
        st.write(t("columns_help"))
        st.code("customer_id,sku,product_name,quantity\n001,MUG-01,Travel mug,1\n001,TEA-02,Black tea,2", language="text")

    top_k = st.slider(t("count"), 1, 10, 3, key="rec_top_k")
    # Locale changes should not invalidate a result; input and setting changes should.
    signature = (source, raw, top_k)
    if st.button(t("run"), type="primary", disabled=raw is None, key="rec_run"):
        st.session_state.pop("rec_result", None)
        try:
            data = load_purchase_csv(raw)
            with st.spinner(t("running")):
                results = recommend_products(data, top_k)
            st.session_state["rec_result"] = (signature, results, data.customer_id.nunique(), data.attrs["ignored"])
        except RecommendationInputError as error:
            st.error(t(str(error)))

    state = st.session_state.get("rec_result")
    if state and state[0] == signature:
        _, results, n_customers, ignored = state
        a, b, c = st.columns(3)
        a.metric(t("customers"), f"{results.customer_id.nunique()} / {n_customers}")
        b.metric(t("fallback"), int(results.reason.eq("popular").sum()))
        c.metric(t("ignored"), ignored)
        if results.empty:
            st.warning(t("no_results"))
        else:
            shown = results.head(100).copy()
            shown["reason"] = shown.reason.map(t)
            st.dataframe(shown.rename(columns=t), hide_index=True)
            st.caption(t("preview"))
            st.download_button(t("download"), recommendation_csv(results), "campaign_recommendations.csv", "text/csv")
        st.info(t("limits"))
