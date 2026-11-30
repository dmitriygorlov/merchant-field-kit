FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 merchantkit
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY forecast_app.py .
COPY local_forecast/ local_forecast/
COPY examples/sample_campaign.csv examples/uci_online_retail_daily.csv examples/
COPY .streamlit/config.toml .streamlit/config.toml
USER merchantkit
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=3s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8501/_stcore/health',timeout=2).close()"]
CMD ["streamlit", "run", "forecast_app.py", "--server.address=0.0.0.0"]
