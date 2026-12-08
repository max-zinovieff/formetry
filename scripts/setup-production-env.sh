#!/usr/bin/env bash
set +x
set -euo pipefail
umask 077
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ -e .env || -L .env ]]; then
  echo 'A .env already exists. Edit it directly to preserve your existing settings and secrets.' >&2
  exit 1
fi

if [[ ! -t 0 ]]; then
  echo 'Run this script in an interactive terminal.' >&2
  exit 1
fi

read -r -p 'Publisher name [Formetry]: ' publisher
read -r -p 'Public contact email: ' contact
read -r -p 'Local HTTP port [8080]: ' port
port=${port:-8080}
if [[ ! "$port" =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 )); then
  echo 'Enter a port between 1 and 65535.' >&2
  exit 1
fi
if [[ ! "$contact" =~ ^[^[:space:]@]+@[^[:space:]@]+$ ]]; then
  echo 'Enter a valid contact email.' >&2
  exit 1
fi

read -r -s -p 'Database password (32+ hex characters, Enter to generate): ' db_password
printf '\n'
read -r -s -p 'Flask secret key (64+ hex characters, Enter to generate): ' secret_key
printf '\n'
db_password=${db_password:-$(openssl rand -hex 32)}
secret_key=${secret_key:-$(openssl rand -hex 32)}
if [[ ! "$db_password" =~ ^[[:xdigit:]]{32,}$ || ! "$secret_key" =~ ^[[:xdigit:]]{64,}$ ]]; then
  echo 'Use hexadecimal secrets of the requested lengths, or press Enter to generate them.' >&2
  exit 1
fi

write_value() {
  local value=$2
  value=${value//\\/\\\\}
  value=${value//\'/\\\'}
  printf "%s='%s'\n" "$1" "$value"
}

temp_env=$(mktemp .env.XXXXXX)
trap 'rm -f -- "$temp_env"' EXIT
{
  write_value DB_PASSWORD "$db_password"
  write_value SECRET_KEY "$secret_key"
  write_value SITE_URL 'https://formetry.zinovieff.org'
  write_value TRUSTED_HOSTS 'formetry.zinovieff.org'
  write_value FORMETRY_PORT "$port"
  write_value COOKIE_SECURE 1
  write_value PROXY_HTTPS 1
  write_value SITE_INDEXABLE 0
  write_value OAI_SEARCH 1
  write_value AI_TRAINING 0
  write_value PUBLISHER "${publisher:-Formetry}"
  write_value CONTACT_EMAIL "$contact"
  write_value SEARCH_VERIFICATION ''
  write_value ANALYTICS_SCRIPT_URL ''
  write_value ANALYTICS_EVENT_ORIGIN ''
  write_value ANALYTICS_DOMAIN ''
} > "$temp_env"
if ! ln -T -- "$temp_env" .env; then
  echo 'Could not create .env. Any existing .env was preserved.' >&2
  exit 1
fi
echo 'Created the production .env with permissions 600.'
