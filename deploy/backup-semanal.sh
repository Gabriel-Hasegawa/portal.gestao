#!/usr/bin/env bash
set -euo pipefail
umask 077

ORIGEM=$(cd "$(dirname "$0")/.." && pwd)
DESTINO="$ORIGEM/backups/completos"

mkdir -p "$DESTINO"
chmod 700 "$DESTINO"

# Impede execucoes semanais simultaneas
exec 8>"$DESTINO/.semanal.lock"
flock -n 8 || {
    echo "Backup semanal ja em execucao"
    exit 1
}

echo "$(date -Is) INICIO DO BACKUP SEMANAL"

# Gera novo backup com prioridade reduzida
nice -n 10 "$ORIGEM/deploy/backup-completo.sh"

# Mantem os quatro backups validos mais recentes
shopt -s nullglob
PASTAS=("$DESTINO"/portal-completo-*)
CONTADOR=0

for ((i=${#PASTAS[@]}-1; i>=0; i--)); do

    PASTA="${PASTAS[i]}"

    [ -d "$PASTA" ] || continue

    if [ -f "$PASTA/SHA256SUMS" ] && \
       (cd "$PASTA" && sha256sum -c SHA256SUMS --status); then

        CONTADOR=$((CONTADOR + 1))

        if [ "$CONTADOR" -gt 4 ]; then
            rm -rf -- "$PASTA"
            echo "Backup antigo removido: $PASTA"
        fi

    else
        echo "AVISO: backup invalido preservado: $PASTA"
    fi

done

echo "$(date -Is) BACKUP SEMANAL CONCLUIDO"
