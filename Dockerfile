FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg mkvtoolnix mesa-va-drivers intel-media-va-driver i965-va-driver vainfo && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
WORKDIR /app
COPY app.py config_service.py normalization.py .
COPY assets ./assets
COPY web ./web
EXPOSE 8099
CMD ["python", "app.py"]
