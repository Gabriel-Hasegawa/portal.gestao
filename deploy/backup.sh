#!/usr/bin/env bash
# Backup dos bancos, dados persistentes e configurações (gestão e nós).
#
# Política (08/12/2026, configurável no console da gestão → Backup; os nós recebem junto com as licenças):
#   - um backup COMPLETO a cada N dias (padrão 30);
#   - um backup INCREMENTAL por dia (cron) e a cada atualização do nó: os bancos inteiros (são pequenos) e, dos arquivos,
#     só o que mudou desde o completo do ciclo;
#   - guarda os M últimos completos (padrão 3), cada um com os seus incrementais: ao criar o (M+1)º, o mais antigo é apagado;
#   - em cada ciclo, só os 3 incrementais mais novos (BACKUP_INCREMENTAIS) — 16/12/2026.
# Pastas:
#   backups/ciclo-AAAAMMDD-HHMMSS/completo/                  bancos (.dump), dados.tgz (tudo), env.backup, SHA256SUMS
#   backups/ciclo-AAAAMMDD-HHMMSS/incremental-AAAAMMDD-HHMMSS/ bancos (.dump), dados.tgz (só o que mudou), env.backup, SHA256SUMS
#   backups/ciclo-…/dados.snar                                retrato dos arquivos no completo (base dos incrementais)
# Restaurar um dia: os bancos com pg_restore do .dump daquela pasta; os arquivos com o completo e depois o incremental do dia
# (cada incremental já traz tudo o que mudou desde o completo):
#   tar -xzf ciclo-X/completo/dados.tgz -g /dev/null -C DESTINO && tar -xzf ciclo-X/incremental-Y/dados.tgz -g /dev/null -C DESTINO
# Variáveis: BACKUP_COMPLETO=1 força um completo novo; BACKUP_SAIDA=/pasta faz um completo avulso nessa pasta, fora dos
# ciclos (backup final do desinstalar). As pastas diario-* do formato anterior saem sozinhas depois de 14 dias.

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

exec 9>"$DEST/.backup.lock"
flock -n 9 || {
    echo "$(date -Is) Backup ja em execucao"
    exit 1
}

TEMP=$(mktemp -d "$DEST/.tmp-XXXXXX")

trap 'rm -rf -- "$TEMP"' EXIT
trap 'echo "$(date -Is) ERRO: falha no backup"' ERR

sql() { docker compose exec -T db psql -U "$PG_USER" -d "$1" -Atc "$2"; }

# ---- política: do banco local (nó) ou da plataforma (gestão); sem tabela ainda, o padrão ----
if [ "${PAPEL:-}" = no ]; then BCFG="${NO_BANCO:-no_local}"; else BCFG=plataforma; fi
POL=$(sql "$BCFG" "SELECT dias_completo || ' ' || completos FROM backup_politica WHERE id=1" 2>/dev/null || true)
read -r DIAS COMPLETOS _ <<< "${POL:-30 3}"
[[ "${DIAS:-}" =~ ^[0-9]+$ ]] && [ "$DIAS" -ge 1 ] || DIAS=30
[[ "${COMPLETOS:-}" =~ ^[0-9]+$ ]] && [ "$COMPLETOS" -ge 1 ] || COMPLETOS=3

# ---- completo ou incremental ----
ULT=$(ls -1d "$DEST"/ciclo-* 2>/dev/null | sort | tail -1 || true)
if [ -n "${BACKUP_SAIDA:-}" ]; then
    MODO=avulso
elif [ -n "${BACKUP_COMPLETO:-}" ] || [ -z "$ULT" ] || [ ! -f "$ULT/completo/SHA256SUMS" ] || [ ! -f "$ULT/dados.snar" ]; then
    MODO=completo
elif [ $(( ($(date +%s) - $(stat -c %Y "$ULT/completo/SHA256SUMS")) / 86400 )) -ge "$DIAS" ]; then
    MODO=completo
else
    MODO=incremental
fi

echo "$(date -Is) INICIO DO BACKUP ($MODO; politica: completo a cada $DIAS dias, guarda $COMPLETOS completos)"

BANCOS=$(sql postgres "SELECT datname FROM pg_database WHERE NOT datistemplate AND datname <> 'postgres' ORDER BY 1")

[ -n "$BANCOS" ] || {
    echo "ERRO: nenhum banco encontrado"
    exit 1
}

while IFS= read -r BANCO; do

    docker compose exec -T db \
        pg_dump -U "$PG_USER" -Fc "$BANCO" \
        > "$TEMP/$BANCO.dump"

    test -s "$TEMP/$BANCO.dump"

    docker compose exec -T db pg_restore -l \
        < "$TEMP/$BANCO.dump" > /dev/null

    echo "$(date -Is) Banco $BANCO: OK"

done <<< "$BANCOS"

APP_ID=$(docker compose ps -q app)
test -n "$APP_ID"

DADOS=$(docker inspect "$APP_ID" \
    --format '{{range .Mounts}}{{if eq .Destination "/srv/dados"}}{{.Source}}{{end}}{{end}}')

test -n "$DADOS"
test -d "$DADOS"

if [ "$MODO" = incremental ]; then
    cp -- "$ULT/dados.snar" "$TEMP/.snar"            # cópia: o retrato do completo não muda (incremental sempre contra o completo)
else
    rm -f -- "$TEMP/.snar"
fi
tar -czf "$TEMP/dados.tgz" -g "$TEMP/.snar" -C "$DADOS" .

tar -tzf "$TEMP/dados.tgz" > /dev/null

echo "$(date -Is) Dados persistentes ($MODO): OK"

install -m 600 .env "$TEMP/env.backup"

test -s "$TEMP/env.backup"

echo "$(date -Is) Configuracoes: OK"

(
    cd "$TEMP"
    sha256sum -- *.dump dados.tgz env.backup > SHA256SUMS
    sha256sum -c --quiet SHA256SUMS
)

case "$MODO" in
    avulso)
        mkdir -p -- "$BACKUP_SAIDA"
        rm -f -- "$TEMP/.snar"
        cp -p -- "$TEMP"/* "$BACKUP_SAIDA/"
        (cd "$BACKUP_SAIDA" && sha256sum -c --quiet SHA256SUMS)
        FINAL="$BACKUP_SAIDA"
        ;;
    completo)
        CICLO="$DEST/ciclo-$DATA"
        test ! -e "$CICLO"
        mkdir -- "$CICLO"
        mv -- "$TEMP/.snar" "$CICLO/dados.snar"
        mv -T -- "$TEMP" "$CICLO/completo"
        FINAL="$CICLO/completo"
        ;;
    incremental)
        rm -f -- "$TEMP/.snar"
        FINAL="$ULT/incremental-$DATA"
        test ! -e "$FINAL"
        mv -T -- "$TEMP" "$FINAL"
        ;;
esac

echo "$(date -Is) Backup publicado: $FINAL"

# ---- retenção: os $COMPLETOS ciclos mais novos (completo + incrementais); o formato antigo (diario-*) por 14 dias ----
if [ "$MODO" = completo ]; then
    ls -1d "$DEST"/ciclo-* | sort | head -n -"$COMPLETOS" | while IFS= read -r VELHO; do
        rm -rf -- "$VELHO"
        echo "$(date -Is) Ciclo antigo apagado: $VELHO"
    done
fi

# 16/12/2026: cada incremental já traz tudo desde o completo (~1 GB cada); guarda só os $INCREMENTAIS mais novos de cada ciclo
# (padrão 3; BACKUP_INCREMENTAIS no .env muda). Restaurar um dia antigo usa o completo + o incremental daquele dia.
INCREMENTAIS=${BACKUP_INCREMENTAIS:-3}
[[ "$INCREMENTAIS" =~ ^[0-9]+$ ]] && [ "$INCREMENTAIS" -ge 1 ] || INCREMENTAIS=3
for CI in "$DEST"/ciclo-*; do
    [ -d "$CI" ] || continue
    ls -1d "$CI"/incremental-* 2>/dev/null | sort | head -n -"$INCREMENTAIS" | while IFS= read -r VELHO; do
        rm -rf -- "$VELHO"
        echo "$(date -Is) Incremental antigo apagado: $VELHO"
    done
done

find "$DEST" -maxdepth 1 -type d \
    -name 'diario-*' -mtime +14 \
    -exec rm -rf -- {} +

echo "$(date -Is) BACKUP CONCLUIDO COM SUCESSO"
