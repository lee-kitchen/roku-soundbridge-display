# Roku Radio replacement service: standard library only, no packages to install.
FROM python:3.12-slim
WORKDIR /app
COPY bin/py/roku_radio.py /app/roku_radio.py
VOLUME /data
EXPOSE 8080
# /data/presetbanks.json = the stations to offer; /data holds each unit's favourites and presets (per MAC)
CMD ["python", "-u", "roku_radio.py", "--host", "0.0.0.0", "--port", "8080", "--data", "/data", "--presets", "/data/presetbanks.json", "--typemap", "1=Language,2=Genre,3=Country"]
