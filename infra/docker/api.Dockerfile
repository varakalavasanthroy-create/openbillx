FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/services/api DOCUMENT_DIR=/app/data/documents
COPY requirements.lock ./
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get -y upgrade && apt-get install -y --no-install-recommends poppler-utils util-linux tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-tel tesseract-ocr-tam fonts-noto-core fonts-dejavu-core libcairo2 \
    && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir -r requirements.lock \
    && python -m pip uninstall -y pip_audit pip_api pip \
    && useradd --uid 10001 --create-home grove && install -d -m 0700 -o grove -g grove /app/data/documents
COPY alembic.ini ./
COPY services/api ./services/api
USER grove
EXPOSE 8004
CMD ["uvicorn", "grove.main:app", "--host", "0.0.0.0", "--port", "8004", "--no-access-log", "--no-proxy-headers"]
