FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py myradio.py ./
COPY templates ./templates
COPY static ./static
USER nobody
EXPOSE 8095
# One worker, so the cache and the rate limit are shared by all threads
CMD ["gunicorn", "--bind", "0.0.0.0:8095", "--workers", "1", "--threads", "16", "app:app"]
