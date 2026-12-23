# Built from the repo root: the relay, radio service and DNS modules are shared with the Roku UI app
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY radiosite/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bin/py/proxy.py bin/py/roku_radio.py bin/py/fwdns.py bin/py/shortlinks.py bin/py/util.py bin/py/rcpclient.py bin/py/discover.py bin/py/presetbanks.py ./
COPY bin/version.json radiosite/*.py ./
COPY radiosite/templates ./templates
COPY radiosite/static ./static
ENV RADIO_DATA=/data PYTHONUNBUFFERED=1
EXPOSE 8095 8096 8080 53/udp
CMD ["python", "serve.py"]
