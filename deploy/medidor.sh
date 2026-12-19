#!/bin/bash
# Medidor da VPS (19/12/2026, uni195). Roda como root a cada minuto (portal-medidor.timer) e só LÊ: memória, disco, carga,
# containers do portal e hora do último backup. Não envia nome de pessoa, dado de portal nem segredo.
#   no nó:      manda para a gestão (POST /api/no/metricas, com o token do nó)
#   na gestão:  grava medidas/host.json, que o serviço "monitor" lê
# Uso:  medidor.sh               mede e entrega
#       medidor.sh --ver         mede e mostra
#       medidor.sh --instalar    cria e liga o timer desta pasta        medidor.sh --remover   desliga e apaga
set -uo pipefail
export LC_ALL=C
PROJ=${PROJ:-$(cd "$(dirname "$0")/.." && pwd)}
DOCKER=${DOCKER:-docker}; CURL=${CURL:-curl}; UNIDADES=${UNIDADES:-/etc/systemd/system}
BASE=$(basename "$PROJ"); INST=${BASE#portal_web}; INST=${INST#-}
[[ "$INST" =~ ^[a-z0-9]{0,20}$ ]] || { echo "pasta inesperada: $PROJ"; exit 1; }
NOME=portal-medidor${INST:+-$INST}

case "${1:-}" in
  --instalar)
    printf '[Unit]\nDescription=Medidor da VPS dos Portais%s: memoria, disco, carga e containers\nAfter=docker.service\n\n[Service]\nType=oneshot\nExecStart=%s/deploy/medidor.sh\nNice=10\nTimeoutStartSec=50\n' "${INST:+ ($INST)}" "$PROJ" > "$UNIDADES/$NOME.service"
    printf '[Unit]\nDescription=Roda o medidor da VPS dos Portais a cada minuto\n\n[Timer]\nOnBootSec=1min\nOnUnitActiveSec=1min\nAccuracySec=5s\n\n[Install]\nWantedBy=timers.target\n' > "$UNIDADES/$NOME.timer"
    chmod 644 "$UNIDADES/$NOME.service" "$UNIDADES/$NOME.timer"; chmod +x "$PROJ/deploy/medidor.sh"
    systemctl daemon-reload && systemctl enable "$NOME.timer" >/dev/null 2>&1 && systemctl restart "$NOME.timer" && echo "medidor ligado ($NOME)"
    exit $? ;;
  --remover)
    systemctl disable --now "$NOME.timer" >/dev/null 2>&1; rm -f "$UNIDADES/$NOME.service" "$UNIDADES/$NOME.timer"; systemctl daemon-reload; exit 0 ;;
esac

env_val() { grep -E "^$1=" "$PROJ/.env" 2>/dev/null | tail -1 | cut -d= -f2- | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'$/\1/"; }
so() { tr -cd 'A-Za-z0-9_.:+-' <<< "${1:-}"; }                       # texto curto seguro para o JSON
num() { [[ "${1:-}" =~ ^[0-9]+([.][0-9]+)?$ ]] && echo "$1" || echo 0; }

# identidade da VPS: duas instâncias do portal na mesma máquina mandam a mesma, e a gestão junta
IPL=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1)
ID=$(printf '%s|%s|%s' "$(cat /etc/machine-id 2>/dev/null)" "$(hostname)" "$IPL" | sha256sum | cut -c1-16)

cpu() { awk '/^cpu /{t=0; for(i=2;i<=9;i++) t+=$i; print t, $5+$6}' /proc/stat; }
read -r T1 I1 <<< "$(cpu)"
STATS=$(timeout 25 $DOCKER stats --no-stream --format '{{.Name}}|{{.MemPerc}}|{{.CPUPerc}}' 2>/dev/null)
read -r T2 I2 <<< "$(cpu)"
[ "$T1" = "$T2" ] && { sleep 1; read -r T2 I2 <<< "$(cpu)"; }
CPU=$(awk -v t=$((T2 - T1)) -v i=$((I2 - I1)) 'BEGIN{printf "%.1f", (t > 0 ? 100 * (t - i) / t : 0)}')

mem() { awk -v k="$1:" '$1 == k {print int($2 / 1024)}' /proc/meminfo; }
read -r C1 C5 C15 _ < /proc/loadavg
read -r DT DU DL <<< "$(df -Pm / | awk 'NR==2{print $2, $3, $4}')"
INO=$(df -Pi / | awk 'NR==2{gsub("%","",$5); print $5}')
BOOT=$(awk '/^btime/{print $2}' /proc/stat)
BKP=$(tail -n 300 "$PROJ/backups/backup.log" 2>/dev/null | grep 'CONCLUIDO COM SUCESSO' | tail -1 | cut -d' ' -f1)

# containers do portal: os criados nas pastas /opt/portal_web* e os portal-* (nginx, certbot); execuções avulsas ficam de fora
CONT=""
if DOCKER_OK=$($DOCKER ps -aq 2>/dev/null); then
  while IFS='|' read -r n pasta avulso est saude rein limite; do
    n=${n#/}; [ "$avulso" = True ] && continue
    [[ "$pasta" == /opt/portal_web* || "$n" == portal_web-* || "$n" == portal-nginx || "$n" == portal-certbot ]] || continue
    L=$(grep -F "$n|" <<< "$STATS" | grep -m1 "^$n|"); M=$(cut -d'|' -f2 <<< "$L" | tr -d '%'); P=$(cut -d'|' -f3 <<< "$L" | tr -d '%')
    CONT+="${CONT:+,}{\"nome\":\"$(so "$n")\",\"estado\":\"$(so "$est")\",\"saude\":\"$(so "$saude")\",\"reinicios\":$(num "$rein"),\"limite_mb\":$(($(num "$limite") / 1048576)),\"mem_pct\":$(num "$M"),\"cpu_pct\":$(num "$P")}"
  done < <(xargs -r $DOCKER inspect -f '{{.Name}}|{{index .Config.Labels "com.docker.compose.project.working_dir"}}|{{index .Config.Labels "com.docker.compose.oneoff"}}|{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}|{{.RestartCount}}|{{.HostConfig.Memory}}' <<< "$DOCKER_OK" 2>/dev/null)
  DOK=true
else DOK=false; fi

JSON="{\"v\":1,\"vps\":\"$ID\",\"host\":\"$(so "$(hostname)")\",\"ip\":\"$(so "$(env_val VPS_IP)")\",\"pasta\":\"$(so "$BASE")\",\"em\":$(date +%s),\"boot\":$(num "$BOOT"),\"nucleos\":$(nproc),\"cpu_pct\":$CPU,\
\"carga\":[$(num "$C1"),$(num "$C5"),$(num "$C15")],\"mem_total_mb\":$(num "$(mem MemTotal)"),\"mem_livre_mb\":$(num "$(mem MemAvailable)"),\"swap_total_mb\":$(num "$(mem SwapTotal)"),\"swap_livre_mb\":$(num "$(mem SwapFree)"),\
\"disco_total_mb\":$(num "$DT"),\"disco_usado_mb\":$(num "$DU"),\"disco_livre_mb\":$(num "$DL"),\"inodes_pct\":$(num "$INO"),\"backup_em\":\"$(so "$BKP")\",\"docker\":$DOK,\"containers\":[$CONT]}"

[ "${1:-}" = --ver ] && { echo "$JSON"; exit 0; }
if [ "$(env_val PAPEL)" = no ]; then
  URL=$(env_val GESTAO_URL); TOKEN=$(env_val NO_TOKEN)
  [ -n "$URL" ] && [ -n "$TOKEN" ] || { echo "faltam GESTAO_URL ou NO_TOKEN no .env"; exit 1; }
  # o token vai por arquivo de configuração na entrada padrão: não aparece na lista de processos
  R=$(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | $CURL -sS -K - -m 15 -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' --data-binary "$JSON" "${URL%/}/api/no/metricas" 2>&1)
  [ "$R" = 200 ] || { echo "gestao respondeu: ${R:0:120}"; exit 1; }
else
  mkdir -p "$PROJ/medidas"; chmod 755 "$PROJ/medidas"
  printf '%s\n' "$JSON" > "$PROJ/medidas/.host.json" && chmod 644 "$PROJ/medidas/.host.json" && mv -f "$PROJ/medidas/.host.json" "$PROJ/medidas/host.json"
fi
