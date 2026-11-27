# ---- Stage 1: Build ----
FROM python:3.11-slim AS builder

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---- Stage 2: Production ----
FROM python:3.11-slim

WORKDIR /app

# Copy installed packages from builder. Cài vào /usr/local (không dùng /root/.local:
# /root mode 700 nên appuser không đọc được package).
COPY --from=builder /install /usr/local

# Security: run as non-root user. UID cố định để K8s runAsNonRoot kiểm được.
RUN useradd -m -u 10001 appuser

# Copy application code
COPY . .

# Create data directory with correct ownership
RUN mkdir -p /app/data && chown -R appuser:appuser /app

USER 10001

# Commit của image (CI truyền --build-arg GIT_SHA, GIT_COMMIT_DATE; G4-18). Đặt sau COPY để không làm hỏng
# cache layer cài package.
ARG GIT_SHA=unknown
ARG GIT_COMMIT_DATE=
ENV GIT_SHA=$GIT_SHA GIT_COMMIT_DATE=$GIT_COMMIT_DATE

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
