#!/usr/bin/env bash
# =====================================================================================================================
#  Atualizador de um NÓ de portais JÁ INSTALADO (04/12/2026)
# =====================================================================================================================
#  Só troca o código e reinicia o portal. NÃO pergunta nada e NÃO mexe em segredos, token, nome do nó, proxy,
#  certificados, firewall, Docker ou pacotes do sistema (para isso: bash deploy/no/instalar.sh).
#
#  Como usar (como root, na VPS do nó). O console da gestão (Nós e licenças → Instalação → "Atualizar este nó") mostra
#  a linha pronta, que baixa o código por um link de uso único, extrai na pasta do nó e roda este script:
#      bash deploy/no/atualizar.sh            # código já extraído na pasta: backup → imagem → banco → app → worker → ativador
#      bash deploy/no/atualizar.sh PACOTE     # extrai antes o pacote de código (portal-codigo*.tar.gz) na pasta do nó
#
#  Passos: 1 conferência  2 backup (bancos)  3 imagem nova  4 banco, app (migrações) e worker  5 ativador e trecho do
#  nginx do portal  6 aviso à gestão (licenças e relatório). Se algo falhar, para e diz onde; o backup do passo 2 fica
#  em backups/. Registro completo (sem segredos): logs/atualizar-no.log
# =====================================================================================================================
set -euo pipefail
umask 077
PROJ=$(cd "$(dirname "$0")/../.." && pwd)
PASTA_BASE=$(basename "$PROJ"); INST=""
if [[ "$PASTA_BASE" =~ ^portal_web-([a-z0-9]{1,20})$ ]]; then INST=${BASH_REMATCH[1]}
elif [ "$PASTA_BASE" != portal_web ]; then echo "A pasta do código deve ser /opt/portal_web ou /opt/portal_web-<instância>."; exit 1; fi
SUF=${INST:+-$INST}; APP_ALIAS=portal-web-app$SUF; ATIV=portal-ativador$SUF
mkdir -p "$PROJ/logs"; LOG="$PROJ/logs/atualizar-no.log"
INICIO=$SECONDS

ok()   { printf '  \033[32m✔\033[0m %s\n' "$*"; echo "$(date -Is) ok $*" >> "$LOG"; }
av()   { printf '  \033[33m!\033[0m %s\n' "$*"; echo "$(date -Is) aviso $*" >> "$LOG"; }
para() { printf '  \033[31m✘\033[0m %s\n' "$*"; echo "$(date -Is) ERRO $*" >> "$LOG"
         echo "  Atualização interrompida. O backup feito no passo 2 está em $PROJ/backups. Registro: $LOG"; exit 1; }
passo() { printf '\n\033[1m[%s/6] %s\033[0m\n' "$1" "$2"; echo "$(date -Is) passo $1 $2" >> "$LOG"; }
rodar() { local t=$1 ini=$SECONDS; shift; echo "  … $t"; echo "$(date -Is) início: $t" >> "$LOG"
          if "$@" >> "$LOG" 2>&1 < /dev/null; then ok "$t ($((SECONDS - ini))s)"; else return 1; fi; }
esperar() { local t=$1 max=$2 ini=$SECONDS; shift 2
            until "$@" >> "$LOG" 2>&1 < /dev/null; do [ $((SECONDS - ini)) -ge "$max" ] && return 1; sleep 3; done; ok "$t"; }
env_val() { grep -E "^$1=" "$PROJ/.env" 2>/dev/null | tail -1 | cut -d= -f2- || true; }

# ------------------------------------------------------------------------------------------------------------------
passo 1 "Conferência"
[ "$(id -u)" = 0 ] || para "rode como root"
[ -f "$PROJ/.env" ] || para "este nó ainda não foi instalado ($PROJ/.env não existe): use bash deploy/no/instalar.sh"
[ "$(env_val PAPEL)" = no ] || para "esta pasta não é de um nó (PAPEL=$(env_val PAPEL)): na VPS da gestão a atualização é outra"
command -v docker >/dev/null && docker compose version >/dev/null 2>&1 || para "Docker/compose não encontrado"
if [ -n "${1:-}" ]; then
  [ -f "$1" ] || para "pacote não encontrado: $1"
  tar -tzf "$1" 2>/dev/null | grep -q '/deploy/no/atualizar.sh$' || para "isto não parece o pacote de código do portal: $1"
  tar -xzf "$1" -C "$PROJ" --strip-components=1 || para "não consegui extrair $1"
  ok "código extraído em $PROJ"
  exec bash "$PROJ/deploy/no/atualizar.sh"   # segue com o atualizador que veio no pacote novo
fi
cd "$PROJ"
ok "nó $(env_val NO_NOME) · pasta $PROJ${INST:+ (instância $INST)} · versão do código: $(cat VERSAO 2>/dev/null || cat app/VERSAO 2>/dev/null || echo '?')"

# ------------------------------------------------------------------------------------------------------------------
passo 2 "Backup dos bancos (antes das migrações)"
if docker compose ps --status running --services 2>/dev/null | grep -qx db; then
  rodar "Backup" bash deploy/backup.sh || para "o backup falhou: nada foi atualizado no banco"
else av "banco parado: backup pulado (nada a perder agora)"; fi

# ------------------------------------------------------------------------------------------------------------------
passo 3 "Imagem nova do portal"
rodar "Gerando a imagem (app e worker)" docker compose build app worker || para "falha ao gerar a imagem"

# ------------------------------------------------------------------------------------------------------------------
passo 4 "Banco, app e worker"
app_responde() { docker compose exec -T app python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude', timeout=5)"; }
rodar "Banco" docker compose up -d db || para "o banco não subiu"
esperar "Banco pronto" 120 docker compose exec -T db pg_isready -q || para "o banco não ficou pronto em 2 minutos"
rodar "App com o código novo" docker compose up -d app || para "o app não subiu"
esperar "App respondendo" 120 app_responde || para "o app não respondeu em 2 minutos (veja: docker compose logs app)"
rodar "Migrações e ajustes do banco (provision atualizar)" docker compose exec -T app python -m app.provision atualizar || para "provision falhou"
rodar "Worker" docker compose up -d worker || para "o worker não subiu"

# ------------------------------------------------------------------------------------------------------------------
passo 5 "Ativador e trecho do nginx do portal"
if [ -f "/etc/systemd/system/$ATIV.service" ]; then
  for u in service timer; do   # mesmas unidades que o instalador grava (o drop-in com o proxy escolhido fica como está)
    sed -e "s#/opt/portal_web/deploy/ativador.sh#$PROJ/deploy/ativador.sh#" -e "s#Ativador dos Portais#Ativador dos Portais${INST:+ (instância $INST)}#;s#o ativador dos Portais#o ativador dos Portais${INST:+ (instância $INST)}#" \
        -e "s#^Unit=.*#Unit=$ATIV.service#" "deploy/systemd/portal-ativador.$u" > "/etc/systemd/system/$ATIV.$u.novo"
    chmod 644 "/etc/systemd/system/$ATIV.$u.novo"; mv -f "/etc/systemd/system/$ATIV.$u.novo" "/etc/systemd/system/$ATIV.$u"
  done
  systemctl daemon-reload && systemctl restart "$ATIV.timer" >> "$LOG" 2>&1 && ok "ativador atualizado ($ATIV)" || av "não consegui reiniciar o $ATIV.timer"
  DROP="/etc/systemd/system/$ATIV.service.d/no.conf"
  dv() { grep -E "^Environment=$1=" "$DROP" 2>/dev/null | tail -1 | cut -d= -f3- || true; }
  CONF_DIR=$(dv CONF_DIR); NGINX_C=$(dv NGINX_C); MODO=$(dv PROXY_MODO)
  INC="$CONF_DIR/portal-comum$SUF.inc"
  if [ "$MODO" != traefik ] && [ -n "$CONF_DIR" ] && [ -f "$INC" ] && [ -n "$NGINX_C" ]; then
    NOVO=$(mktemp); sed "s/portal-web-app:8000/$APP_ALIAS:8000/" deploy/nginx/portal-comum.inc > "$NOVO"
    if cmp -s "$NOVO" "$INC"; then ok "trecho do nginx do portal já em dia"
    else
      cp -p "$INC" "$INC.anterior"; install -m 644 "$NOVO" "$INC"
      if docker exec "$NGINX_C" nginx -t >> "$LOG" 2>&1 && docker exec "$NGINX_C" nginx -s reload >> "$LOG" 2>&1; then ok "trecho do nginx do portal atualizado"
      else mv -f "$INC.anterior" "$INC"; docker exec "$NGINX_C" nginx -t >> "$LOG" 2>&1 || true; av "o nginx recusou o trecho novo: mantive o anterior (veja $LOG)"; fi
    fi
    rm -f "$NOVO"
  fi
else av "ativador não instalado nesta VPS (rode bash deploy/no/instalar.sh para instalá-lo)"; fi
# medidor da VPS (19/12/2026): memória, disco, carga e containers para o Monitoramento da gestão. Falhar aqui não para a atualização.
R=$(bash deploy/medidor.sh --instalar 2>&1 < /dev/null | tail -1) && ok "${R:-medidor ligado}" || av "medidor não ligado: $R"

# ------------------------------------------------------------------------------------------------------------------
passo 6 "Aviso à gestão"
R=$(docker compose exec -T app python -m app.licenca puxar < /dev/null 2>&1 | tail -1) || true
[[ "$R" == *"aceitas"* ]] && ok "licenças: $R" || av "licenças: $R"
R=$(docker compose exec -T app python -m app.relatorio enviar < /dev/null 2>&1 | tail -1) || true
[[ "$R" == relatório\ entregue* ]] && ok "$R" || av "relatório: $R"
echo
echo "Atualizado em $((SECONDS - INICIO))s. No console da gestão (Nós e licenças), a versão nova do nó aparece com o relatório de agora."
