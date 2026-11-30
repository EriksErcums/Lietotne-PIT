FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/imitacija

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY imitacija.py .
RUN useradd --system --no-create-home imitacija
USER imitacija

EXPOSE 8001
CMD ["gunicorn", "imitacija:app", "--bind", "0.0.0.0:8001", "--workers", "1", "--access-logfile", "-"]
