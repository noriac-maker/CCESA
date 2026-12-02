FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8000 DB_PATH=/data/auditorias.db
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Reconocimiento de voz en el servidor (opcional; por defecto se hace en el navegador): docker build --build-arg ASR_SERVIDOR=1 .
ARG ASR_SERVIDOR=0
RUN if [ "$ASR_SERVIDOR" = "1" ]; then apt-get update && apt-get install -y --no-install-recommends ffmpeg && pip install --no-cache-dir faster-whisper; fi
RUN useradd -m app && mkdir -p /data && chown -R app /data /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/healthz')"
CMD ["python", "servidor.py"]
