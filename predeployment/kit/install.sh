#!/usr/bin/env bash
# Installs, updates or re-applies Capability Portfolio Command on an offline Linux server with Docker (README.txt).
#   bash install.sh            (or: sudo bash install.sh, if Docker says "permission denied")
# Run it again after changing app.env, ldap.env, kit.conf, the certificates or the CA files: the data is kept (it is
# in Oracle, or in the Docker volume "cpc-data") and the rebuild reuses Docker's cache (seconds).
#
# How it runs is chosen in kit.conf (copy kit.conf.example), or with the same names on the command line, which win:
#   MODE=http        (default) plain http://<VM>:PORT, for a first test
#   MODE=https       HTTPS with the nginx container in this kit, on ports 443 and 80 (certificate in nginx/certs/)
#   MODE=nginx-host  HTTPS with nginx already installed on the VM (nginx/cpc.conf); the app listens on
#                    127.0.0.1:PORT only
#   PORT=9090 bash install.sh       MODE=https bash install.sh
# The kit was refreshed on the PC by scripts/update_kit.ps1; nothing here is downloaded.
set -euo pipefail
cd "$(dirname "$0")"
KIT="$(pwd)"

APP_IMAGE=cpc:local
BASE_IMAGE=python:3.12.10-slim-bookworm
BASE_TAR=python-3.12.10-slim-bookworm.tar
NGINX_IMAGE=nginx:1.27.3-alpine
NGINX_TAR=nginx-1.27.3-alpine.tar
APP=cpc
PROXY=cpc-nginx
NETWORK=cpc-net
VOLUME=cpc-data

say()  { printf '\n== %s\n' "$*"; }
warn() { printf 'WARNING: %s\n' "$*" >&2; }
fail() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

# ---- Options: the command line wins over kit.conf, kit.conf over the defaults ---------------------------------------
OPTIONS=(MODE PORT HTTPS_PORT HTTP_PORT ADD_HOSTS SKIP_CHECKSUMS)
for name in "${OPTIONS[@]}"; do printf -v "cli_$name" '%s' "${!name-}"; done
if [ -f kit.conf ]; then
  # shellcheck disable=SC1091
  . ./kit.conf
fi
for name in "${OPTIONS[@]}"; do
  given="cli_$name"
  if [ -n "${!given}" ]; then printf -v "$name" '%s' "${!given}"; fi
done
MODE="${MODE:-http}"
PORT="${PORT:-8082}"
HTTPS_PORT="${HTTPS_PORT:-443}"
HTTP_PORT="${HTTP_PORT:-80}"
ADD_HOSTS="${ADD_HOSTS-}"
case "$MODE" in
  http)       BIND=0.0.0.0 ;;
  nginx-host) BIND=127.0.0.1 ;;
  https)      BIND="" ;;
  *) fail "MODE must be http, https or nginx-host (got '$MODE')." ;;
esac
for value in "$PORT" "$HTTPS_PORT" "$HTTP_PORT"; do
  [[ "$value" =~ ^[0-9]+$ ]] || fail "PORT, HTTPS_PORT and HTTP_PORT must be numbers (got '$value')."
done

# Never prints a value from app.env or ldap.env: only the names of settings.
setting() { [ -f "$1" ] && grep -E "^$2=" "$1" | tail -n 1 | cut -d= -f2- || true; }
placeholders() { grep -E '^[A-Z0-9_]+=.*<[^>]*>' "$1" | cut -d= -f1 | tr '\n' ' ' || true; }

# ---- 1. Checks: everything that can be wrong is found before the running app is touched ----------------------------
say "1/6 Checking the server and the kit ($MODE)"
command -v docker >/dev/null || fail "Docker is not installed. IT installs Docker Engine from the distribution's packages."
if ! docker info >/dev/null 2>&1; then
  fail "Docker does not answer. Run with sudo (sudo bash install.sh), or ask IT to start Docker (systemctl start docker)."
fi
echo "Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null || echo '?')"

want_arch="$(cut -d/ -f2 platform.txt 2>/dev/null || echo amd64)"
case "$(uname -m)" in
  x86_64|amd64) arch=amd64 ;;
  aarch64|arm64) arch=arm64 ;;
  *) arch="$(uname -m)" ;;
esac
[ "$arch" = "$want_arch" ] || fail "This kit is for $want_arch CPUs; this server is $arch. Make the kit with
  scripts\\update_kit.ps1 -Platform linux/$arch  on the PC."

for f in "$BASE_TAR" app/Dockerfile app/requirements-linux.txt app/constraints.txt app/backend/serve.py; do
  [ -e "$f" ] || fail "$f is missing: copy the whole kit folder again."
done
[ "$MODE" != https ] || [ -e "$NGINX_TAR" ] || fail "$NGINX_TAR is missing: copy the whole kit folder again."

if [ "${SKIP_CHECKSUMS:-0}" != 1 ] && [ -f SHA256SUMS ] && command -v sha256sum >/dev/null; then
  if ! bad="$(sha256sum --quiet -c SHA256SUMS 2>/dev/null)"; then
    printf '%s\n' "$bad" | head -n 20 >&2
    fail "Files above are damaged or were changed after the kit was made: copy the kit folder again.
  (Only if you changed one of them on purpose: SKIP_CHECKSUMS=1 bash install.sh)"
  fi
  echo "Kit files: checksums OK"
fi

# app.env (the real database: built-in or Oracle) or none (the demo).
if [ -f app.env ]; then
  left="$(placeholders app.env)"
  [ -z "$left" ] || fail "app.env still has <...> placeholders for: $left"
  if grep -qE '^[A-Z0-9_]+=['"'"'"]' app.env; then
    fail "app.env: Docker reads values exactly as written, quotes included. Remove the quotes around values."
  fi
  [ "$(setting app.env APP_ENV)" = production ] || fail "app.env must say APP_ENV=production (app.env.example):
  without it the app would run as a local demo, with the published test accounts."
  case "$(setting app.env APP_PROFILE)" in
    demo|oracle) ;;
    *) fail "app.env: APP_PROFILE must be demo (the built-in database) or oracle (app.env.example)." ;;
  esac
  if [ "$(stat -c %a app.env 2>/dev/null || echo 600)" != 600 ]; then warn "app.env holds passwords: chmod 600 app.env"; fi
  if [ "$MODE" = http ]; then
    if [ "$(setting app.env SESSION_COOKIE_SECURE)" != false ]; then
      warn "MODE=http with app.env: browsers drop the https-only sign-in cookie over http, so nobody stays signed in.
  Use MODE=https (or nginx-host), or set SESSION_COOKIE_SECURE=false in app.env for a short test."
    fi
  else
    [ "$(setting app.env TRUSTED_PROXY_COUNT)" = 1 ] || warn "Behind nginx app.env needs TRUSTED_PROXY_COUNT=1."
  fi
fi

# ldap.env: only when IT sets the directory in a file rather than in the app's Settings (README.txt, section 5).
if [ -f ldap.env ]; then
  if grep -qE '^[A-Z_]+=['"'"'"]' ldap.env; then
    fail "ldap.env: Docker reads values exactly as written, quotes included. Remove the quotes around values."
  fi
  if [ "$(setting ldap.env AUTH_MODE)" = ldap ]; then
    left="$(placeholders ldap.env)"
    [ -z "$left" ] || fail "ldap.env still has <...> placeholders for: $left"
    ca="$(setting ldap.env LDAP_CA_FILE)"
    case "$ca" in
      /app/ca/*) [ -f "ca/${ca#/app/ca/}" ] || fail "ldap.env: LDAP_CA_FILE is $ca but ca/${ca#/app/ca/} is not in the kit folder." ;;
      *) fail "ldap.env: LDAP_CA_FILE must be /app/ca/<file name>, with the file in the kit's ca/ folder." ;;
    esac
  fi
fi

# The certificate for the nginx container.
if [ "$MODE" = https ]; then
  [ -s nginx/certs/server.crt ] && [ -s nginx/certs/server.key ] || fail "MODE=https needs nginx/certs/server.crt and
  nginx/certs/server.key (from IT; nginx/certs/README.txt). For a first try only: bash app.sh self-signed <address>"
  grep -q 'BEGIN CERTIFICATE' nginx/certs/server.crt || fail "nginx/certs/server.crt is not a PEM certificate (nginx/certs/README.txt)."
  grep -q 'PRIVATE KEY' nginx/certs/server.key || fail "nginx/certs/server.key is not a PEM private key (nginx/certs/README.txt)."
  grep -q 'ENCRYPTED' nginx/certs/server.key && fail "nginx/certs/server.key has a password: ask IT for it without one."
fi

# The ports: free, or already ours (an update).
ours="$(docker ps --filter "name=^${APP}\$" --filter "name=^${PROXY}\$" --format '{{.Ports}}' 2>/dev/null || true)"
port_check() {
  # A container of an older install (not made by this kit, so another name) holding the port: named, with the way out.
  local other
  other="$(docker ps --filter "publish=$1" --format '{{.Names}}' 2>/dev/null | grep -vxE "$APP|$PROXY" | head -n 1 || true)"
  if [ -n "$other" ]; then
    fail "Port $1 is used by the container '$other' (an older install of this app?).
  Retire it first, keeping it for going back (its data stays; README.txt section 7, 'An older install'):
       docker update --restart=no $other && docker stop $other
  then bash install.sh again."
  fi
  if ! command -v ss >/dev/null; then return 0; fi
  if ss -ltnH "( sport = :$1 )" 2>/dev/null | grep -q . && ! printf '%s' "$ours" | grep -q ":$1->"; then
    fail "Port $1 is already used by another program on this server ($2).
  $3"
  fi
}
case "$MODE" in
  http)       port_check "$PORT" "the app" "Choose another: PORT=9090 bash install.sh (or PORT= in kit.conf)." ;;
  nginx-host) port_check "$PORT" "the app" "Choose another PORT (and change it in /etc/nginx/conf.d/cpc.conf)." ;;
  https)
    hint="Probably the VM's own nginx: use MODE=nginx-host instead, or other ports (HTTPS_PORT=8443 HTTP_PORT=8088)."
    port_check "$HTTPS_PORT" "HTTPS" "$hint"
    port_check "$HTTP_PORT" "HTTP" "$hint" ;;
esac

host_args=()
for entry in $ADD_HOSTS; do
  case "$entry" in *:*) host_args+=(--add-host "$entry") ;; *) fail "ADD_HOSTS: write name:IP pairs, e.g. dc01.company.local:10.0.0.10" ;; esac
done

# ---- 2. Images -------------------------------------------------------------------------------------------------------
say "2/6 Loading the images (offline)"
if docker image inspect "$BASE_IMAGE" >/dev/null 2>&1; then echo "$BASE_IMAGE: already loaded"
else docker load -i "$BASE_TAR"; fi
if [ "$MODE" = https ]; then
  if docker image inspect "$NGINX_IMAGE" >/dev/null 2>&1; then echo "$NGINX_IMAGE: already loaded"
  else docker load -i "$NGINX_TAR"; fi
fi

say "3/6 Building the app image (offline; about 1 minute the first time)"
docker build --pull=false -t "$APP_IMAGE" app

# ---- 3. The app ------------------------------------------------------------------------------------------------------
say "4/6 Starting the app"
settings=()
if [ -f app.env ]; then
  echo "Settings: app.env (database: $([ "$(setting app.env APP_PROFILE)" = oracle ] && echo Oracle || echo built-in))"
  settings+=(--env-file app.env)
else
  echo "Settings: none (the demo: fictional records and test accounts; README.txt)"
  settings+=(-e APP_PROFILE=demo -e APP_ENV=local)
  # Behind nginx every request comes from nginx: trust its X-Forwarded-* headers for the real client address
  # (otherwise everyone shares one address and the sign-in limit locks everyone out together).
  if [ "$MODE" != http ]; then settings+=(-e TRUSTED_PROXY_COUNT=1); fi
fi
mounts=()
if [ -f ldap.env ]; then
  echo "Directory: ldap.env (AUTH_MODE=$(setting ldap.env AUTH_MODE))"
  settings+=(--env-file ldap.env)      # after app.env: a setting in ldap.env wins
fi
if compgen -G "ca/*.crt" >/dev/null || compgen -G "ca/*.cer" >/dev/null || compgen -G "ca/*.pem" >/dev/null; then
  chmod a+r ca/*.crt ca/*.cer ca/*.pem 2>/dev/null || true   # public CA certificates; the app runs as uid 10001
  mounts+=(-v "$KIT/ca:/app/ca:ro,z")
fi
publish=()
[ -z "$BIND" ] || publish+=(-p "$BIND:$PORT:8080")

docker network inspect "$NETWORK" >/dev/null 2>&1 || docker network create "$NETWORK" >/dev/null
docker volume create "$VOLUME" >/dev/null
docker rm -f "$PROXY" "$APP" >/dev/null 2>&1 || true
# Locked down: the code cannot be changed while it runs (only /app/data, the volume, and /tmp are writable), no Linux
# capabilities, no privilege gain, and a capped log.
# (The ${a[@]+...} form: an empty list is allowed even by the bash 4.2 of older servers, under set -u.)
docker run -d --name "$APP" --restart unless-stopped \
  --network "$NETWORK" --network-alias app \
  ${publish[@]+"${publish[@]}"} "${settings[@]}" ${mounts[@]+"${mounts[@]}"} ${host_args[@]+"${host_args[@]}"} \
  -v "$VOLUME":/app/data \
  --read-only --tmpfs /tmp \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --log-driver json-file --log-opt max-size=20m --log-opt max-file=10 \
  "$APP_IMAGE" >/dev/null

say "5/6 Waiting until the app is healthy (up to 3 minutes; the demo's first start fills its records)"
healthy=""
for _ in $(seq 1 90); do
  state="$(docker inspect --format '{{.State.Health.Status}}' "$APP" 2>/dev/null || true)"
  if [ "$state" = healthy ]; then healthy=1; break; fi
  if [ "$(docker inspect --format '{{.State.Running}}' "$APP" 2>/dev/null)" = false ]; then break; fi
  sleep 2
done
if [ -z "$healthy" ]; then
  echo "The app did not become healthy. Its log (a setting it names is the one to fix in app.env / ldap.env):" >&2
  docker logs --tail 60 "$APP" >&2
  exit 1
fi
echo "The app is healthy."

# ---- 4. HTTPS --------------------------------------------------------------------------------------------------------
say "6/6 HTTPS ($MODE)"
if [ "$MODE" = https ]; then
  nginx_mounts=(-v "$KIT/nginx/nginx-docker.conf:/etc/nginx/nginx.conf:ro,z" -v "$KIT/nginx/certs:/etc/nginx/certs:ro,z")
  if ! out="$(docker run --rm --network "$NETWORK" "${nginx_mounts[@]}" "$NGINX_IMAGE" nginx -t 2>&1)"; then
    printf '%s\n' "$out" >&2
    fail "nginx refused its configuration or the certificate (above). The app runs; HTTPS is not started."
  fi
  docker run -d --name "$PROXY" --restart unless-stopped \
    --network "$NETWORK" \
    -p "$HTTPS_PORT:443" -p "$HTTP_PORT:80" \
    "${nginx_mounts[@]}" \
    --security-opt no-new-privileges:true \
    --log-driver json-file --log-opt max-size=20m --log-opt max-file=10 \
    "$NGINX_IMAGE" >/dev/null
  ok=""
  for _ in $(seq 1 10); do
    if docker exec "$APP" python -c "import ssl,urllib.request,sys; sys.exit(0 if urllib.request.urlopen('https://$PROXY/api/v1/health', context=ssl._create_unverified_context(), timeout=4).status == 200 else 1)" >/dev/null 2>&1; then
      ok=1; break
    fi
    sleep 1
  done
  [ -n "$ok" ] || { docker logs --tail 30 "$PROXY" >&2; fail "nginx started but does not reach the app (log above)."; }
  echo "nginx answers over HTTPS and reaches the app."
elif [ "$MODE" = nginx-host ]; then
  echo "The app listens on 127.0.0.1:$PORT for the VM's nginx (nginx/cpc.conf; README.txt, 'HTTPS')."
else
  echo "None (MODE=http)."
fi

echo
ip="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
case "$MODE" in
  http)       echo "Open:  http://${ip:-<this server>}:$PORT" ;;
  *)          suffix=""; [ "$MODE" = https ] && [ "$HTTPS_PORT" != 443 ] && suffix=":$HTTPS_PORT"
              echo "Open:  https://<the address in the certificate>$suffix  (the name must point to ${ip:-this server})" ;;
esac
if [ -f app.env ]; then
  echo "Then:  bash app.sh check   (\"Schema OK\"); the first time also  bash app.sh flask setup-database --admin <you>"
  echo "       (README.txt, section 4)"
else
  echo "Sign in as mock.admin (password in README.txt)."
fi
