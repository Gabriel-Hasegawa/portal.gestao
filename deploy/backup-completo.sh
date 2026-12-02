#!/usr/bin/env bash
set -euo pipefail
umask 077

ORIGEM=$(cd "$(dirname "$0")/.." && pwd)
DESTINO="$ORIGEM/backups/completos"
DATA=$(date +%Y%m%d-%H%M%S)
NOME="portal-completo-$DATA"

mkdir -p "$DESTINO"
chmod 700 "$DESTINO"

# Bloqueia execucoes simultaneas
exec 9>"$ORIGEM/backups/.backup.lock"
flock -n 9 || {
    echo "Outro backup esta em execucao"
    exit 1
}

TEMP=$(mktemp -d "$DESTINO/.tmp-XXXXXX")
PUBLICACAO=$(mktemp -d "$DESTINO/.publicacao-XXXXXX")

trap 'rm -rf -- "$TEMP" "$PUBLICACAO"' EXIT

mkdir -p "$TEMP/bancos" "$TEMP/inventario"

cd "$ORIGEM"

set -a
. ./.env
set +a

echo "=== BACKUP COMPLETO: $DATA ==="

echo "1/7 - Bancos PostgreSQL"

BANCOS=$(docker compose exec -T db \
    psql -U "$PG_USER" -d postgres -Atc \
    "SELECT datname FROM pg_database WHERE NOT datistemplate AND datname <> 'postgres' ORDER BY 1")

test -n "$BANCOS"

while IFS= read -r BANCO; do

    docker compose exec -T db \
        pg_dump -U "$PG_USER" -Fc "$BANCO" \
        > "$TEMP/bancos/$BANCO.dump"

    test -s "$TEMP/bancos/$BANCO.dump"

    docker compose exec -T db pg_restore -l \
        < "$TEMP/bancos/$BANCO.dump" > /dev/null

    echo "Banco $BANCO: OK"

done <<< "$BANCOS"

echo "2/7 - Aplicacao e historico Git"

tar -czf "$TEMP/aplicacao.tar.gz" \
    --exclude='./backups' \
    --exclude='./logs' \
    -C "$ORIGEM" .

echo "3/7 - Volumes persistentes"

tar -czf "$TEMP/volumes.tar.gz" \
    -C /var/lib/docker/volumes \
    portal_web_dados/_data \
    portal-proxy_certs/_data \
    portal-proxy_webroot/_data

echo "4/7 - Configuracoes da infraestrutura"

CONFIGS=(
    etc/ssh/sshd_config
    etc/ssh/sshd_config.d
    root/.ssh/authorized_keys
    etc/fail2ban
    etc/ufw
    etc/fstab
    etc/sysctl.d
    etc/systemd/system/portal-ativador.service
    etc/systemd/system/portal-ativador.timer
    etc/systemd/system/portal-ativador.service.d
    etc/docker/daemon.json
)

EXISTENTES=()

for CONFIG in "${CONFIGS[@]}"; do
    if [ -e "/$CONFIG" ]; then
        EXISTENTES+=("$CONFIG")
    fi
done

tar -czf "$TEMP/infraestrutura.tar.gz" \
    -C / "${EXISTENTES[@]}"

echo "5/7 - Inventario da VPS"

hostname > "$TEMP/inventario/hostname.txt"
uname -a > "$TEMP/inventario/kernel.txt"
cp /etc/os-release "$TEMP/inventario/"

crontab -l > "$TEMP/inventario/crontab.txt"
docker version > "$TEMP/inventario/docker.txt"
docker compose version > "$TEMP/inventario/compose.txt"
docker ps -a > "$TEMP/inventario/containers.txt"
docker images > "$TEMP/inventario/imagens.txt"
docker volume ls > "$TEMP/inventario/volumes.txt"
docker network ls > "$TEMP/inventario/redes.txt"

ufw status > "$TEMP/inventario/firewall.txt"
free -h > "$TEMP/inventario/memoria.txt"
swapon --show > "$TEMP/inventario/swap.txt"
dpkg-query -W > "$TEMP/inventario/pacotes.txt"

git rev-parse HEAD > "$TEMP/inventario/git-commit.txt"
git status --short > "$TEMP/inventario/git-status.txt"

echo "6/7 - Compactacao"

tar -czf "$PUBLICACAO/$NOME.tar.gz" \
    -C "$TEMP" .

echo "7/7 - Validacao de integridade"

tar -tzf "$PUBLICACAO/$NOME.tar.gz" > /dev/null

(
    cd "$PUBLICACAO"
    sha256sum "$NOME.tar.gz" > SHA256SUMS
    sha256sum -c SHA256SUMS
)

FINAL="$DESTINO/$NOME"

test ! -e "$FINAL"
mv -T -- "$PUBLICACAO" "$FINAL"

echo "=== BACKUP COMPLETO CONCLUIDO ==="
ls -lh "$FINAL/"
