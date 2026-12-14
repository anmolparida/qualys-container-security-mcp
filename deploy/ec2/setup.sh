#!/usr/bin/env bash
# One-time setup of Sheldon on an EC2 instance (Ubuntu 22.04/24.04 or Amazon Linux 2023).
# Run on the instance (Session Manager or SSH), from the repo root:
#
#   sudo bash deploy/ec2/setup.sh
#
# It asks for:
#   1. the Qualys account the app uses for everyone (shared mode - nobody signs in to Qualys)
#   2. a shared team username + password that protects the site
#
# Optional environment variables:
#   DOMAIN            DNS name pointing at this instance -> trusted HTTPS certificate.
#                     Unset -> self-signed certificate on the instance IP (browser warning).
#   QUALYS_AUTH_MODE  service (default here): everyone uses your Qualys account.
#                     user: each person signs in with their own Qualys URL + token instead.
#   LLM_BILLING       host (default): this instance's IAM role pays for Bedrock.
#                     user: each person enters their own Anthropic/Bedrock API key.
#   AWS_REGION        Bedrock region (default: the instance's region).
#   BEDROCK_MODEL_ID  default global.anthropic.claude-haiku-5-5
#
# The MCP server stays OFF. Turn it on later with: sudo deploy/ec2/sheldon.sh mcp on
# Day-to-day commands: sudo deploy/ec2/sheldon.sh status|logs|update|password|qualys|mcp
set -euo pipefail

[[ $EUID -eq 0 ]] || { echo "Run with sudo: sudo bash deploy/ec2/setup.sh"; exit 1; }
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
HERE="deploy/ec2"
chmod +x "$HERE/sheldon.sh"

# Shared helpers from sheldon.sh (pkg_install, env_get/env_set/env_del)
# shellcheck source=/dev/null
source <(sed -n '/^# --- .env helpers/,/^ensure_site_d()/p' "$HERE/sheldon.sh" | sed '$d')

echo "==> Installing Docker (works on Ubuntu and Amazon Linux)"
command -v git >/dev/null || pkg_install git -- git
command -v curl >/dev/null || pkg_install curl -- curl
if ! command -v docker >/dev/null; then
  if command -v apt-get >/dev/null; then
    # Docker's official installer: docker-ce + compose plugin, current versions
    curl -fsSL https://get.docker.com | sh
  else
    pkg_install docker.io -- docker
  fi
  systemctl enable --now docker
fi
command -v htpasswd >/dev/null || pkg_install apache2-utils -- httpd-tools
# The EC2 compose file needs Docker Compose 2.24+ (uses "!reset")
compose_ok() {
  local v; v="$(docker compose version --short 2>/dev/null | sed 's/^v//')" || return 1
  [[ -n "$v" ]] && printf '2.24.0\n%s\n' "$v" | sort -V -C
}
if ! compose_ok; then
  echo "==> Installing Docker Compose plugin"
  mkdir -p /usr/local/lib/docker/cli-plugins
  curl -fsSL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m)" \
    -o /usr/local/lib/docker/cli-plugins/docker-compose
  chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
fi
docker compose version

# Instance metadata (IMDSv2) for region / IPs
TOKEN=$(curl -fsS -X PUT http://169.254.169.254/latest/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 300" || true)
md() { curl -fsS -H "X-aws-ec2-metadata-token: $TOKEN" "http://169.254.169.254/latest/meta-data/$1" 2>/dev/null || true; }
REGION="${AWS_REGION:-$(md placement/region)}"
PUBLIC_IP="$(md public-ipv4)"; PRIVATE_IP="$(md local-ipv4)"
[[ -n "$PUBLIC_IP$PRIVATE_IP" ]] || PRIVATE_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"


echo "==> Writing settings to .env (root-only)"
touch .env; chmod 600 .env
env_set QUALYS_AUTH_MODE "${QUALYS_AUTH_MODE:-service}"
env_set LLM_BILLING "${LLM_BILLING:-host}"
env_set AWS_REGION "${REGION:-us-east-1}"
env_set BEDROCK_MODEL_ID "${BEDROCK_MODEL_ID:-global.anthropic.claude-haiku-5-5}"
env_set CORS_ORIGINS ""
if [[ -n "${DOMAIN:-}" ]]; then
  env_set SITE_ADDRESS "$DOMAIN"; env_set TLS_DIRECTIVE ""; env_set PUBLIC_URL "https://$DOMAIN"
else
  command -v openssl >/dev/null || pkg_install openssl -- openssl
  NO_RESTART=1 "$HERE/sheldon.sh" cert
fi

mkdir -p "$HERE/site.d"
[[ -f "$HERE/site.d/mcp.caddy" ]] || echo "# MCP not exposed (sheldon.sh mcp on)" > "$HERE/site.d/mcp.caddy"

if [[ "$(env_get QUALYS_AUTH_MODE)" == "service" ]]; then
  if [[ -n "$(env_get QUALYS_URL)" && ( -n "$(env_get QUALYS_PASSWORD)" || -n "$(env_get QUALYS_TOKEN)" ) ]]; then
    echo "==> Keeping the Qualys account already in .env ($(env_get QUALYS_URL)). Change it with: sheldon.sh qualys"
  else
    echo "==> Qualys account"
    NO_RESTART=1 "$HERE/sheldon.sh" qualys
  fi
fi

if ! grep -q basic_auth "$HERE/site.d/auth.caddy" 2>/dev/null; then
  echo "==> Team password (protects the site - everyone who opens it sees your Qualys data)"
  NO_RESTART=1 "$HERE/sheldon.sh" password
fi

echo "==> Building and starting (first build takes a few minutes)"
docker compose -f docker-compose.yml -f "$HERE/docker-compose.ec2.yml" up -d --build

echo
"$HERE/sheldon.sh" status
[[ -z "${DOMAIN:-}" ]] && echo "(Self-signed certificate: teammates click 'Advanced > Proceed' once.)"
