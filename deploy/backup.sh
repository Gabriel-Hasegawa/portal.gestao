#!/usr/bin/env bash
# Backup diario dos bancos, dados persistentes e configuracoes.
# Retencao: 14 dias.

set -euo pipefail
umask 077

cd "$(dirname "$0")/.."

set -a
. ./.env
set +a

DEST="$PWD/backups"
DATA=$(date +%Y%m%d-%H%M%S)

mkdir -p "$DEST"
chmod 700 "$DEST"

# Impede execucoes simultaneas
exec 9>"$DEST/.backup.lock"
flock -n 9 || {
    echo "$(date -Is) Backup ja em execucao"
    exit 1
}

TEMP=$(mktemp -d "$DEST/.tmp-XXXXXX")
FINAL="$DEST/diario-$DATA"

trap 'rm -rf -- "$TEMP"' EXIT
trap 'echo "$(date -Is) ERRO: falha no backup"' ERR

echo "$(date -Is) INICIO DO BACKUP"

# Identifica todos os bancos do projeto
BANCOS=$(docker compose exec -T db \
    psql -U "$PG_USER" -d postgres -Atc \
    "SELECT datname FROM pg_database WHERE NOT datistemplate AND datname <> 'postgres' ORDER BY 1")

[ -n "$BANCOS" ] || {
    echo "ERRO: nenhum banco encontrado"
    exit 1
}

# Backup dos bancos
while IFS= read -r BANCO; do

    docker compose exec -T db \
        pg_dump -U "$PG_USER" -Fc "$BANCO" \
        > "$TEMP/$BANCO.dump"

    test -s "$TEMP/$BANCO.dump"

    docker compose exec -T db pg_restore -l \
        < "$TEMP/$BANCO.dump" > /dev/null

    echo "$(date -Is) Banco $BANCO: OK"

done <<< "$BANCOS"

# Localiza o volume persistente da aplicacao
APP_ID=$(docker compose ps -q app)
test -n "$APP_ID"

DADOS=$(docker inspect "$APP_ID" \
    --format '{{range .Mounts}}{{if eq .Destination "/srv/dados"}}{{.Source}}{{end}}{{end}}')

test -n "$DADOS"
test -d "$DADOS"

# Backup dos dados persistentes
tar -czf "$TEMP/dados.tgz" \
    -C "$DADOS" .

tar -tzf "$TEMP/dados.tgz" > /dev/null

echo "$(date -Is) Dados persistentes: OK"

# Backup das configuracoes
install -m 600 .env "$TEMP/env.backup"

test -s "$TEMP/env.backup"

echo "$(date -Is) Configuracoes: OK"

# Verificacao de integridade
(
    cd "$TEMP"
    sha256sum -- *.dump dados.tgz env.backup > SHA256SUMS
    sha256sum -c SHA256SUMS
)

# Publica o conjunto completo de forma atomica
test ! -e "$FINAL"
mv -T -- "$TEMP" "$FINAL"

echo "$(date -Is) Backup publicado: $FINAL"

# Retencao dos novos backups
find "$DEST" -maxdepth 1 -type d \
    -name 'diario-*' -mtime +14 \
    -exec rm -rf -- {} +

echo "$(date -Is) BACKUP CONCLUIDO COM SUCESSO"
