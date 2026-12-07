#!/usr/bin/env bash
# Everyday commands for the kit's app, from the kit folder (README.txt):
#   bash app.sh status                     the containers and their health
#   bash app.sh logs [nginx]               follow the app's log (or nginx's); Ctrl+C to stop
#   bash app.sh restart | stop | start     (after changing app.env, ldap.env or kit.conf: bash install.sh instead)
#   bash app.sh check                      the database matches this version ("Schema OK")
#   bash app.sh check-ldap <username>      test ldap.env: server, CA certificate, service account, that user
#   bash app.sh flask <command> ...        any app command, e.g.
#        bash app.sh flask setup-database --admin <username>       (a new database: the first system administrator)
#        bash app.sh flask set-break-glass-password
#        bash app.sh flask settings-recover --as <admin> --sign-in local
#        bash app.sh flask take-snapshot | run-schedules | purge-sessions      (the daily jobs, README.txt section 6)
#   bash app.sh backup                     the data volume (built-in database, documents, reports) -> backups/
#   bash app.sh restore <backup file>      put a backup back (stops the app; a backup of the current state first)
#   bash app.sh new-key                    print a new SETTINGS_KEY for app.env (works before the first install)
#   bash app.sh self-signed <address>      a TEST certificate in nginx/certs/ until IT's arrives (browsers warn)
set -euo pipefail
cd "$(dirname "$0")"

APP=cpc
PROXY=cpc-nginx
VOLUME=cpc-data
APP_IMAGE=cpc:local
BASE_IMAGE=python:3.12.10-slim-bookworm
BASE_TAR=python-3.12.10-slim-bookworm.tar
KEEP_BACKUPS_DAYS="${KEEP_BACKUPS_DAYS:-14}"

action="${1:-status}"
shift || true
tty=""; [ -t 0 ] && tty="-it" || tty="-i"    # typed at a terminal, or piped in (a script, cron)

has() { docker inspect "$1" >/dev/null 2>&1; }
wait_healthy() {
  for _ in $(seq 1 90); do
    if [ "$(docker inspect --format '{{.State.Health.Status}}' "$APP" 2>/dev/null)" = healthy ]; then
      echo "The app is up."; return 0
    fi
    sleep 2
  done
  echo "The app did not become healthy in 3 minutes. Its log:" >&2
  docker logs --tail 60 "$APP" >&2
  return 1
}

# The backup and the restore run in a throwaway container of the app image with the volume mounted: they work whether
# the app runs or not, and the host needs no Python. Every SQLite database is copied with SQLite's own backup (a
# consistent copy even while the app writes); the other files (documents, reports, the demo's settings key) as they are.
BACKUP_PY='
import os, sqlite3, sys, tarfile, tempfile
root = "/app/data"
with tarfile.open(fileobj=sys.stdout.buffer, mode="w|gz") as out:
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not (folder == root and d == ".restore"))
        for name in sorted(files):
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, root)
            if name.endswith((".db-wal", ".db-shm", ".db-journal")):
                continue
            if name.endswith(".db"):
                fd, copy = tempfile.mkstemp(suffix=".db")
                os.close(fd)
                src, dst = sqlite3.connect(path), sqlite3.connect(copy)
                try:
                    src.backup(dst)
                finally:
                    dst.close()
                    src.close()
                out.add(copy, arcname=rel)
                os.remove(copy)
            else:
                out.add(path, arcname=rel)
'
# Unpacked beside the data first; only a complete, safe archive (tarfile filter "data") replaces what is there.
RESTORE_PY='
import os, shutil, sys, tarfile
root = "/app/data"
stage = os.path.join(root, ".restore")
shutil.rmtree(stage, ignore_errors=True)
os.makedirs(stage)
with tarfile.open(fileobj=sys.stdin.buffer, mode="r|gz") as archive:
    archive.extractall(stage, filter="data")
if not os.listdir(stage):
    os.rmdir(stage)
    sys.exit("The backup is empty: nothing was changed.")
for entry in os.scandir(root):
    if entry.name != ".restore":
        if entry.is_dir(follow_symlinks=False):
            shutil.rmtree(entry.path)
        else:
            os.remove(entry.path)
for entry in os.scandir(stage):
    os.replace(entry.path, os.path.join(root, entry.name))
os.rmdir(stage)
'
data_container() {   # data_container <-i or nothing> <python code>: run the code with the volume as /app/data
  docker run --rm ${1:+"$1"} --network none --user 10001:10001 --read-only --tmpfs /tmp --cap-drop ALL \
    --security-opt no-new-privileges:true -v "$VOLUME":/app/data --entrypoint python "$APP_IMAGE" -c "$2"
}
need_data() {
  docker image inspect "$APP_IMAGE" >/dev/null 2>&1 || { echo "Run bash install.sh once first (it builds the image)." >&2; exit 1; }
  docker volume inspect "$VOLUME" >/dev/null 2>&1 || { echo "There is no data volume $VOLUME yet: run bash install.sh first." >&2; exit 1; }
}
backup() {   # backup <name prefix>: prints the file written
  need_data
  mkdir -p backups && chmod 700 backups
  local out
  out="backups/$1-$(date +%Y%m%d-%H%M%S).tar.gz"
  umask 077
  if ! data_container "" "$BACKUP_PY" > "$out.partial"; then
    rm -f "$out.partial"; echo "The backup failed (above): nothing was written." >&2; exit 1
  fi
  mv "$out.partial" "$out"
  umask 022
  echo "$out"
}

case "$action" in
  status)
    docker ps -a --filter "name=^${APP}\$" --filter "name=^${PROXY}\$" \
      --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
    ;;
  logs)
    if [ "${1-}" = nginx ]; then docker logs --tail 200 -f "$PROXY"; else docker logs --tail 200 -f "$APP"; fi
    ;;
  restart)
    docker restart "$APP" >/dev/null
    wait_healthy
    # nginx looks the app up when it starts: restart it after the app.
    if has "$PROXY"; then docker restart "$PROXY" >/dev/null; echo "nginx restarted."; fi
    ;;
  stop)
    if has "$PROXY"; then docker stop "$PROXY" >/dev/null; fi
    docker stop "$APP" >/dev/null
    echo "Stopped (the data stays)."
    ;;
  start)
    docker start "$APP" >/dev/null
    wait_healthy
    if has "$PROXY"; then docker start "$PROXY" >/dev/null; echo "nginx started."; fi
    ;;
  check)
    docker exec "$APP" flask check-schema
    ;;
  check-ldap)
    [ -n "${1-}" ] || { echo "Give a real Windows username:  bash app.sh check-ldap U12345" >&2; exit 2; }
    docker exec $tty "$APP" flask check-ldap --username "$1"
    ;;
  flask)
    [ $# -gt 0 ] || { echo "Give a command:  bash app.sh flask --help" >&2; exit 2; }
    docker exec $tty "$APP" flask "$@"
    ;;
  backup)
    out="$(backup cpc-data)"
    find backups -maxdepth 1 -name 'cpc-data-*.tar.gz' -mtime "+$KEEP_BACKUPS_DAYS" -delete 2>/dev/null || true
    echo "Written $out (the built-in database, documents, reports; kept $KEEP_BACKUPS_DAYS days)."
    echo "Copy it off the VM. With Oracle the records are in Oracle: the DBA backs them up. app.env (SETTINGS_KEY) is not"
    echo "in it: keep that with IT."
    ;;
  restore)
    file="${1-}"
    [ -n "$file" ] && [ -f "$file" ] || { echo "Give a backup file:  bash app.sh restore backups/cpc-data-<date>.tar.gz" >&2; exit 2; }
    gzip -t "$file" 2>/dev/null || { echo "$file is not a complete .tar.gz file: nothing was changed." >&2; exit 1; }
    need_data
    echo "Stopping the app, then a backup of the current data first."
    if has "$PROXY"; then docker stop "$PROXY" >/dev/null; fi
    if has "$APP"; then docker stop "$APP" >/dev/null; fi
    before="$(backup before-restore)"
    echo "Current data saved in $before"
    data_container -i "$RESTORE_PY" < "$file"
    echo "Restored $file."
    if has "$APP"; then
      docker start "$APP" >/dev/null
      wait_healthy
      if has "$PROXY"; then docker start "$PROXY" >/dev/null; echo "nginx started."; fi
    fi
    ;;
  new-key)
    docker image inspect "$BASE_IMAGE" >/dev/null 2>&1 || docker load -i "$BASE_TAR" >/dev/null
    docker run --rm --network none "$BASE_IMAGE" python -c \
      "import base64, secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
    ;;
  self-signed)
    name="${1-}"
    [ -n "$name" ] || { echo "Give the address people type:  bash app.sh self-signed cpc.company.local" >&2; exit 2; }
    if [ -e nginx/certs/server.key ]; then
      echo "nginx/certs/server.key exists already (IT's?). Move it away first if you really want a test certificate." >&2
      exit 1
    fi
    docker image inspect "$APP_IMAGE" >/dev/null 2>&1 || { echo "Run bash install.sh once first (it builds the image)." >&2; exit 1; }
    # Made with the app image's own Python 'cryptography' (no openssl needed on the server). Key first, then the
    # certificate, split into the two files here. umask 077 first: the temporary file holds the key.
    umask 077
    docker run --rm --network none -e NAME="$name" "$APP_IMAGE" python -c '
import datetime, ipaddress, os
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
name = os.environ["NAME"]
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
try:
    alt = x509.IPAddress(ipaddress.ip_address(name))
except ValueError:
    alt = x509.DNSName(name)
now = datetime.datetime.now(datetime.timezone.utc)
subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName([alt]), critical=False)
        .sign(key, hashes.SHA256()))
print(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                        serialization.NoEncryption()).decode(), end="")
print(cert.public_bytes(serialization.Encoding.PEM).decode(), end="")
' > nginx/certs/.selfsigned.pem
    sed -n '/BEGIN PRIVATE KEY/,/END PRIVATE KEY/p' nginx/certs/.selfsigned.pem > nginx/certs/server.key
    umask 022
    sed -n '/BEGIN CERTIFICATE/,/END CERTIFICATE/p' nginx/certs/.selfsigned.pem > nginx/certs/server.crt
    rm -f nginx/certs/.selfsigned.pem
    echo "Test certificate for $name in nginx/certs/ (valid 1 year; browsers will warn). Then: MODE=https bash install.sh"
    ;;
  *)
    sed -n '2,16p' "$0"
    exit 2
    ;;
esac
