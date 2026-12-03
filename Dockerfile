# syntax=docker/dockerfile:1

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=studybud.settings

WORKDIR /app

# psycopg ships binary wheels; only curl-less tooling is needed for healthchecks.
RUN groupadd --system app && useradd --system --gid app --create-home app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .
RUN chmod +x /app/entrypoint.sh && \
    mkdir -p /app/staticfiles && \
    chown -R app:app /app

USER app

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
# Render (and most PaaS providers) inject PORT; Compose leaves it unset, so the
# container still listens on 8000 locally. Threads keep AI requests responsive
# when eager Celery runs the Groq call inside the request.
CMD ["sh", "-c", "exec gunicorn studybud.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --threads ${WEB_THREADS:-2} --timeout 60 --access-logfile -"]
