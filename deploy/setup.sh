#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -e .env ]; then
  umask 077
  password=$(openssl rand -hex 24)
  secret=$(openssl rand -hex 40)
  printf 'DB_PASSWORD=%s\nJWT_SECRET=%s\n' "$password" "$secret" > .env
fi
resources=/Applications/Docker.app/Contents/Resources
if [ -x "$resources/bin/docker" ]; then
  export PATH="$resources/bin:$PATH"
  if ! docker compose version >/dev/null 2>&1 || ! docker buildx version >/dev/null 2>&1; then
    tmp=$(mktemp -d)
    trap 'rm -f "$tmp/cli-plugins"; rmdir "$tmp" 2>/dev/null || true' EXIT
    ln -s "$resources/cli-plugins" "$tmp/cli-plugins"
    export DOCKER_CONFIG="$tmp"
    if [ -z "${DOCKER_HOST:-}" ]; then
      export DOCKER_HOST="unix://$HOME/.docker/run/docker.sock"
    fi
  fi
fi
docker compose version
docker buildx version
docker compose config -q
if ! docker info >/dev/null 2>&1; then
  echo "Start Docker Desktop, finish first-time setup, wait for the engine to start, then rerun sh deploy/setup.sh."
  exit 1
fi
docker compose up --build -d --wait
docker compose exec -T web python -m db.seed
echo "Open http://localhost:8000"
