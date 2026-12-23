# Built from the repo root: rcpclient.py is shared with the Radio Guide
FROM python:3.12-slim
WORKDIR /app
COPY remote/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bin/py/rcpclient.py remote/app.py bin/fontglyphs.json ./
COPY remote/templates ./templates
COPY remote/static ./static
ENV PYTHONUNBUFFERED=1
USER nobody
EXPOSE 8094
CMD ["python", "app.py"]
