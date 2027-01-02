FROM python:3.12.14-alpine@sha256:4c47124a8391cb7a9f571164147d154777cf012a4ece5f86097130d7a4478111 AS packages
WORKDIR /build
COPY requirements.lock ./
# Resolve only the runtime closure, constrained to the reviewed lock.
RUN apk add --no-cache build-base libffi-dev && python -m pip install --no-cache-dir --ignore-installed --prefix=/install -c requirements.lock \
    fastapi uvicorn SQLAlchemy psycopg psycopg-binary pwdlib argon2-cffi pydantic-settings \
    pyvips pyvips-binary cairocffi pyotp cryptography segno python-multipart httpx alembic

FROM python:3.12.14-alpine@sha256:4c47124a8391cb7a9f571164147d154777cf012a4ece5f86097130d7a4478111
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/services/api DOCUMENT_DIR=/app/data/documents
WORKDIR /app
RUN apk --no-cache upgrade && apk add --no-cache tzdata libstdc++ libffi cairo font-dejavu \
    font-noto-devanagari font-noto-telugu font-noto-tamil poppler-utils util-linux-misc \
    && python -m pip uninstall -y pip \
    && adduser -D -u 10001 grove && mkdir -p /app/data/documents \
    && chown grove:grove /app/data/documents && chmod 0700 /app/data/documents
COPY --from=packages /install/ /usr/local/
COPY services/api ./services/api
USER grove
RUN python -c "import argon2, psycopg, pyvips, cairocffi; from zoneinfo import ZoneInfo; ZoneInfo('Asia/Kolkata')"
COPY alembic.ini ./
RUN test -x /usr/bin/prlimit && test -x /usr/bin/pdfinfo && test -x /usr/bin/pdftoppm && ! command -v tesseract
EXPOSE 8004
CMD ["uvicorn", "grove.main:app", "--host", "0.0.0.0", "--port", "8004", "--no-access-log", "--no-proxy-headers"]
