# Konteiners "lietotne": Python 3.12 + Gunicorn + WhiteNoise (PPA 2.3.1.)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/srv/lietotne

WORKDIR /srv/lietotne

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY config ./config
COPY skati ./skati
COPY public ./public
COPY uzdevumi ./uzdevumi
COPY testi ./testi

RUN useradd --system --uid 10001 --no-create-home lietotne \
 && mkdir -p storage/preces \
 && chown -R lietotne storage \
 && chmod +x uzdevumi/ieeja.sh
USER lietotne

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/veseliba', timeout=4).status == 200 else 1)"

ENTRYPOINT ["./uzdevumi/ieeja.sh"]
