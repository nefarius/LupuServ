#!/usr/bin/env bash
set -euo pipefail

suffix="lupuserv-smoke-$$"
network="$suffix"
db="$suffix-db"
app="$suffix-app"
cleanup() {
    docker rm -f "$app" "$db" >/dev/null 2>&1 || true
    docker network rm "$network" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker network create "$network" >/dev/null
docker run -d --name "$db" --network "$network" \
    -e POSTGRES_PASSWORD=local-ci-only postgres:18-alpine >/dev/null
for ((i = 0; i < 30; i++)); do
    if docker exec "$db" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then
        break
    fi
    sleep 1
done
docker exec "$db" pg_isready -h 127.0.0.1 -U postgres

docker run -d --name "$app" --network "$network" --platform "${2:-linux/arm/v7}" -p 127.0.0.1::2025 \
    -e "ConnectionStrings__Events=Host=$db;Username=postgres;Password=local-ci-only;Database=postgres" \
    -e Service__CentralStation__Address=http://127.0.0.1:1 \
    -e Service__CentralStation__Username=smoke \
    -e Service__CentralStation__Password=local-ci-only "$1" >/dev/null

endpoint=$(docker port "$app" 2025/tcp)
if ! python3 - "${endpoint##*:}" <<'PY'
import socket
import sys
import time

for _ in range(30):
    try:
        with socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=2) as smtp, smtp.makefile("rb") as stream:
            if stream.readline().startswith((b"220 ", b"220-")):
                smtp.sendall(b"EHLO localhost\r\n")
                if stream.readline().startswith((b"250 ", b"250-")):
                    break
    except OSError:
        pass
    time.sleep(1)
else:
    raise SystemExit("LupuServ container did not start SMTP")
PY
then
    docker logs "$app"
    exit 1
fi
docker exec "$db" psql -U postgres -Atqc "SELECT to_regclass('public.events')" | grep -Fx events
