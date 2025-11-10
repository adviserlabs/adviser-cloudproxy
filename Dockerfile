FROM python:3.10-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:0.8.17 /uv /bin/

# Install aws, make, curl, git, go, ps, and rsync
RUN apt-get update && apt-get install -y \
    awscli \
    build-essential \
    curl \
    git \
    golang \
    procps \
    rsync

WORKDIR /app
ADD . .

COPY .aws/credentials /root/.aws/credentials
COPY .aws/config /root/.aws/config

RUN uv sync
RUN cd adviser_runner && make linux

EXPOSE 8000

CMD ["uv", "run", "gunicorn", "-c", "gunicorn_config.py", "adviser_cloud_proxy.wsgi:application"]
