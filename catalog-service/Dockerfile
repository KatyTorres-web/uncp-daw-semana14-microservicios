# =============================================================================
# catalog-service | Etapa 1: builder -> compila las dependencias como wheels
# =============================================================================
FROM python:3.11-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

# =============================================================================
# Etapa 2: runtime -> imagen final liviana, usuario sin privilegios
# =============================================================================
FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# UID numérico fijo: Kubernetes puede verificar runAsNonRoot
RUN groupadd --system --gid 10001 app && \
    useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app

COPY --from=builder /wheels /wheels
COPY requirements.txt .
RUN pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.txt && rm -rf /wheels

COPY --chown=app:app . .
RUN python manage.py collectstatic --noinput && chown -R app:app /app

USER 10001:10001
EXPOSE 8000

# Liveness para Docker (en K8s lo reemplazan las probes del Deployment)
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health/live/', timeout=4).status == 200 else 1)"

# gunicorn (nunca runserver). graceful-timeout: termina las peticiones en curso al recibir SIGTERM
CMD ["gunicorn", "catalog_service.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", \
     "--timeout", "30", "--graceful-timeout", "20", "--access-logfile", "-", "--error-logfile", "-"]
