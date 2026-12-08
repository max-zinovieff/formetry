FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system --gid 10001 formetry \
    && useradd --system --uid 10001 --gid 10001 --no-create-home formetry \
    && mkdir -p /app/instance /data/media \
    && chown -R formetry:formetry /app/instance /data/media
COPY formetry formetry
COPY migrations migrations
COPY tests tests
COPY examples examples
COPY pyproject.toml .
USER formetry
EXPOSE 8000
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-", "formetry:create_app()"]
