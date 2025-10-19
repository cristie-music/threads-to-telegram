#FROM python:3.11-slim

FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy



WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN playwright install-deps
RUN playwright install chromium
COPY . .

RUN mkdir -p data/images

CMD ["python", "main.py"]
