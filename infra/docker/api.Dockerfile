FROM python:3.12.14-slim-bookworm
WORKDIR /app
COPY . ./
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-tel tesseract-ocr-tam fonts-noto-core fonts-dejavu-core libcairo2 && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir -r requirements.lock && useradd --uid 10001 --create-home grove && mkdir -p /app/data/documents && chown -R grove:grove /app
USER grove
ENV PYTHONPATH=/app/services/api DOCUMENT_DIR=/app/data/documents
EXPOSE 8004
CMD ["uvicorn", "grove.main:app", "--host", "0.0.0.0", "--port", "8004", "--no-access-log"]
