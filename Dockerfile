FROM python:3.10-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:0.8.17 /uv /bin/

# Install make, curl, git, go, ps, and rsync
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    git \
    golang \
    procps \
    rsync

WORKDIR /app
ADD . .

ENV PATH="/app/.venv/bin:$PATH"
ENV DJANGO_SETTINGS_MODULE=adviser_cloud_proxy.settings

RUN uv sync
RUN cd adviser_runner && make linux

EXPOSE 8000

CMD ["gunicorn", "-c", "gunicorn_config.py", "adviser_cloud_proxy.wsgi:application"]
