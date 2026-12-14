#!/usr/bin/env bash
# Day-to-day management of Sheldon on the EC2 instance. Run from anywhere, as root:
#
#   sudo deploy/ec2/sheldon.sh status            # what's running + the URL
#   sudo deploy/ec2/sheldon.sh logs [web|caddy]  # follow logs
#   sudo deploy/ec2/sheldon.sh update            # git pull + rebuild + restart
#   sudo deploy/ec2/sheldon.sh restart | stop | start
#   sudo deploy/ec2/sheldon.sh password          # set / change the shared team password
#   sudo deploy/ec2/sheldon.sh password off      # remove the team password (not recommended)
#   sudo deploy/ec2/sheldon.sh qualys            # change the Qualys account the app uses
#   sudo deploy/ec2/sheldon.sh mcp on|off        # expose / hide the MCP server at /mcp
#   sudo deploy/ec2/sheldon.sh cert              # new self-signed cert (e.g. after the IP changed)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
SITE_D="deploy/ec2/site.d"
COMPOSE=(docker compose -f docker-compose.yml -f deploy/ec2/docker-compose.ec2.yml)

need_root() { [[ $EUID -eq 0 ]] || { echo "Run with sudo."; exit 1; }; }

# --- .env helpers (KEY=VALUE lines; file is root-only because it holds secrets) ---
# Install OS packages on Ubuntu/Debian (apt) or Amazon Linux/RHEL (dnf/yum).
# Usage: pkg_install <apt names> -- <dnf names>
pkg_install() {
  local apt_pkgs=() rpm_pkgs=() side=apt
  for a in "$@"; do [[ "$a" == "--" ]] && { side=rpm; continue; }; [[ $side == apt ]] && apt_pkgs+=("$a") || rpm_pkgs+=("$a"); done
  if command -v apt-get >/dev/null; then
    DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${apt_pkgs[@]}"
  elif command -v dnf >/dev/null; then dnf install -y -q "${rpm_pkgs[@]}"
  elif command -v yum >/dev/null; then yum install -y -q "${rpm_pkgs[@]}"
  else echo "No apt/dnf/yum found - install ${apt_pkgs[*]} manually."; exit 1; fi
}

env_get() {
  [[ -f .env ]] || return 0
  local v; v="$(grep -E "^$1=" .env | tail -1 | cut -d= -f2- || true)"
  v="${v#\'}"; v="${v%\'}"; printf '%s' "$v"
}
env_set() {
  local key="$1" val="$2"
  touch .env; chmod 600 .env
  if grep -qE "^$key=" .env; then
    local tmp; tmp="$(mktemp)"; grep -vE "^$key=" .env > "$tmp"; cat "$tmp" > .env; rm -f "$tmp"
  fi
  # Single quotes stop Docker Compose from expanding $ in passwords/tokens.
  [[ "$val" != *"'"* ]] || { echo "Values can't contain a single quote (')."; exit 1; }
  printf "%s='%s'\n" "$key" "$val" >> .env
}
env_del() {
  [[ -f .env ]] || return 0
  local tmp; tmp="$(mktemp)"; grep -vE "^$1=" .env > "$tmp" || true; cat "$tmp" > .env; rm -f "$tmp"
}

ensure_site_d() {
  mkdir -p "$SITE_D"
  [[ -f "$SITE_D/auth.caddy" ]] || echo "# no team password set" > "$SITE_D/auth.caddy"
  [[ -f "$SITE_D/mcp.caddy" ]]  || echo "# MCP not exposed (sheldon.sh mcp on)" > "$SITE_D/mcp.caddy"
}

url() {
  local u; u="$(env_get PUBLIC_URL)"; [[ -n "$u" ]] && { echo "$u"; return; }
  local site; site="$(env_get SITE_ADDRESS)"
  [[ "$site" == https://* ]] && echo "$site" || echo "https://$site"
}

cmd_password() {
  need_root; ensure_site_d
  if [[ "${1:-}" == "off" ]]; then
    echo "# no team password set" > "$SITE_D/auth.caddy"
    echo "Team password removed. Anyone who can reach the URL can use the app."
  else
    command -v htpasswd >/dev/null || pkg_install apache2-utils -- httpd-tools
    local user pw pw2
    read -rp "Team username [team]: " user; user="${user:-team}"
    read -rsp "Team password (min 12 chars): " pw; echo
    read -rsp "Repeat password: " pw2; echo
    [[ "$pw" == "$pw2" ]] || { echo "Passwords don't match."; exit 1; }
    [[ ${#pw} -ge 12 ]] || { echo "Use at least 12 characters."; exit 1; }
    # bcrypt hash; the password is read from stdin, never put on a command line
    local hash; hash="$(printf '%s' "$pw" | htpasswd -niB -C 12 "$user" | cut -d: -f2 | sed 's/^\$2y\$/$2a$/')"
    printf 'basic_auth {\n\t%s %s\n}\n' "$user" "$hash" > "$SITE_D/auth.caddy"
    echo "Team password set for user '$user'. Share it with your team privately (not in a public channel)."
  fi
  chmod 644 "$SITE_D/auth.caddy"
  [[ -n "${NO_RESTART:-}" ]] || "${COMPOSE[@]}" restart caddy >/dev/null 2>&1 || true
}

# Self-signed certificate for IP access (no DOMAIN). Browsers send no hostname (SNI)
# when you open https://<ip>, so Caddy serves this one certificate for every
# connection. It covers the public and private IPs of the instance.
cmd_cert() {
  need_root
  local tok pub priv san
  tok=$(curl -fsS -X PUT http://169.254.169.254/latest/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 60" 2>/dev/null || true)
  pub=$(curl -fsS -H "X-aws-ec2-metadata-token: $tok" http://169.254.169.254/latest/meta-data/public-ipv4 2>/dev/null || true)
  priv=$(curl -fsS -H "X-aws-ec2-metadata-token: $tok" http://169.254.169.254/latest/meta-data/local-ipv4 2>/dev/null || true)
  [[ -n "$priv" ]] || priv="$(hostname -I 2>/dev/null | awk '{print $1}')"
  san="IP:127.0.0.1"; [[ -n "$pub" ]] && san="$san,IP:$pub"; [[ -n "$priv" ]] && san="$san,IP:$priv"
  [[ -n "${EXTRA_SAN:-}" ]] && san="$san,$EXTRA_SAN"
  mkdir -p deploy/ec2/certs
  openssl req -x509 -newkey rsa:2048 -nodes -days 825 -sha256 \
    -keyout deploy/ec2/certs/key.pem -out deploy/ec2/certs/cert.pem \
    -subj "/CN=${pub:-${priv:-sheldon}}" -addext "subjectAltName=$san" >/dev/null 2>&1
  chmod 644 deploy/ec2/certs/cert.pem; chmod 640 deploy/ec2/certs/key.pem
  env_set SITE_ADDRESS ":443"
  env_set PUBLIC_URL "https://${pub:-$priv}"
  env_set TLS_DIRECTIVE "tls /etc/caddy/certs/cert.pem /etc/caddy/certs/key.pem"
  echo "Self-signed certificate for: $san"
  [[ -n "${NO_RESTART:-}" ]] || "${COMPOSE[@]}" up -d --force-recreate caddy >/dev/null
}

cmd_qualys() {
  need_root
  echo "Qualys account the app will use for everyone (stored only in $ROOT/.env, root-only)."
  local url user pw token
  read -rp "Qualys API gateway URL [$(env_get QUALYS_URL)]: " url; url="${url:-$(env_get QUALYS_URL)}"
  [[ "$url" == https://* ]] || { echo "Enter the https:// gateway URL, e.g. https://gateway.qg2.apps.qualys.com"; exit 1; }
  echo "Recommended: a username + password (the app renews its token automatically)."
  echo "An API token also works but stops working when it expires."
  read -rp "Qualys username (leave blank to use an API token instead): " user
  if [[ -n "$user" ]]; then
    read -rsp "Qualys password: " pw; echo
    env_set QUALYS_USERNAME "$user"; env_set QUALYS_PASSWORD "$pw"; env_del QUALYS_TOKEN
  else
    read -rsp "Qualys API token: " token; echo
    env_set QUALYS_TOKEN "$token"; env_del QUALYS_USERNAME; env_del QUALYS_PASSWORD
  fi
  env_set QUALYS_URL "$url"
  env_set QUALYS_AUTH_MODE service
  echo "Saved."
  [[ -n "${NO_RESTART:-}" ]] || { echo "Restarting the web app..."; "${COMPOSE[@]}" up -d web >/dev/null; }
}

cmd_mcp() {
  need_root; ensure_site_d
  case "${1:-}" in
    on)
      env_set COMPOSE_PROFILES mcp
      cat > "$SITE_D/mcp.caddy" <<'CADDY'
# MCP server: each caller sends their own X-Qualys-Url + X-Qualys-Token headers
handle /mcp* {
	reverse_proxy mcp:8080 {
		flush_interval -1
	}
}
CADDY
      "${COMPOSE[@]}" up -d --build mcp caddy >/dev/null
      "${COMPOSE[@]}" restart caddy >/dev/null
      echo "MCP is live at $(url)/mcp (callers use their OWN Qualys credentials in headers)."
      ;;
    off)
      env_del COMPOSE_PROFILES
      echo "# MCP not exposed (sheldon.sh mcp on)" > "$SITE_D/mcp.caddy"
      "${COMPOSE[@]}" --profile mcp stop mcp >/dev/null 2>&1 || true
      "${COMPOSE[@]}" --profile mcp rm -f mcp >/dev/null 2>&1 || true
      "${COMPOSE[@]}" restart caddy >/dev/null
      echo "MCP switched off."
      ;;
    *) echo "usage: sheldon.sh mcp on|off"; exit 1 ;;
  esac
}

cmd_status() {
  "${COMPOSE[@]}" ps
  echo
  echo "URL:            $(url)"
  echo "Qualys account: $(env_get QUALYS_AUTH_MODE) mode, $(env_get QUALYS_URL) $( [[ -n "$(env_get QUALYS_USERNAME)" ]] && echo "(user $(env_get QUALYS_USERNAME))" || echo "(API token)")"
  echo "AI billing:     $(env_get LLM_BILLING) ($(env_get BEDROCK_MODEL_ID), $(env_get AWS_REGION))"
  grep -q basic_auth "$SITE_D/auth.caddy" 2>/dev/null && echo "Team password:  on" || echo "Team password:  OFF"
  [[ "$(env_get COMPOSE_PROFILES)" == *mcp* ]] && echo "MCP:            on at $(url)/mcp" || echo "MCP:            off"
}

case "${1:-status}" in
  status)   cmd_status ;;
  logs)     "${COMPOSE[@]}" logs -f --tail 200 "${2:-web}" ;;
  update)   need_root; git pull --ff-only; ensure_site_d; "${COMPOSE[@]}" up -d --build; cmd_status ;;
  restart)  need_root; "${COMPOSE[@]}" restart ;;
  stop)     need_root; "${COMPOSE[@]}" --profile mcp down ;;
  start)    need_root; ensure_site_d; "${COMPOSE[@]}" up -d ;;
  password) cmd_password "${2:-}" ;;
  qualys)   cmd_qualys ;;
  mcp)      cmd_mcp "${2:-}" ;;
  cert)     cmd_cert ;;
  *) sed -n '2,14p' "$0"; exit 1 ;;
esac
