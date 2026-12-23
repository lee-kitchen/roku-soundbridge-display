# Roku UI. Built from the repo root (see docker-compose.yml).
FROM python:3.12-slim
# ffmpeg converts streams the SoundBridge cannot play; DejaVu stands in for the fonts a PC would have
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY bin/py/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bin ./bin
# copied into /data the first time only, by start.py
COPY fonts ./starter/fonts
COPY sprites ./starter/sprites
COPY screens ./starter/screens
COPY docker/roku-ui/start.py ./
ENV ROKU_DATA=/data ROKU_PORT=8090 PYTHONUNBUFFERED=1
CMD ["python", "start.py"]
