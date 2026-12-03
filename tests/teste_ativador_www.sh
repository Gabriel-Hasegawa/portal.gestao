#!/bin/bash
# Testa o ativador (www) com docker/app/curl simulados. Uso: bash teste_ativador_www.sh /caminho/ativador.sh
AT=$1; W=$(mktemp -d); erros=0
falha() { echo "FALHOU: $*"; erros=$((erros+1)); }
mkdir -p "$W/conf" "$W/certs/live" "$W/estado" "$W/proj/deploy/nginx"
echo 'location / { proxy_pass http://portal-web-app:8000; }' > "$W/proj/deploy/nginx/portal-comum.inc"
cat > "$W/app.sh" <<'EOF'
#!/bin/bash
echo "app $*" >> "$W/chamadas"
case "$1" in
  pendentes) printf '7\tativar\tpmw.exemplo.com\n' ;;
  validar) echo ok ;;
  www) [ "${WWW_DNS:-1}" = 1 ] && { echo ok; exit 0; } || { echo não; exit 1; } ;;
  vhost) echo "# GERADO pelo ativador"; echo "ARGS $*" ;;
esac
exit 0
EOF
cat > "$W/docker.sh" <<'EOF'
#!/bin/bash
echo "docker $*" >> "$W/chamadas"
if [ "$1 $2 $3" = "exec certbot certbot" ]; then
  doms=(); a=("$@"); for ((i=0;i<${#a[@]};i++)); do [ "${a[$i]}" = -d ] && doms+=("${a[$((i+1))]}"); done
  [[ " ${doms[*]} " == *" www."* && "${LE_WWW_FALHA:-0}" = 1 ]] && exit 1
  d=${doms[0]}; mkdir -p "$W/certs/live/$d"; san=$(printf 'DNS:%s,' "${doms[@]}")
  openssl req -x509 -newkey rsa:2048 -nodes -keyout "$W/certs/live/$d/privkey.pem" -out "$W/certs/live/$d/fullchain.pem" -days 1 \
    -subj "/CN=$d" -addext "subjectAltName=${san%,}" 2>/dev/null
fi
exit 0
EOF
cat > "$W/curl.sh" <<'EOF'
#!/bin/bash
echo "curl $*" >> "$W/chamadas"
for x in "$@"; do case "$x" in https://www.*) echo -n 301; exit 0 ;; https://*) echo -n 200; exit 0 ;; esac; done
EOF
sed -i "s#\$W#$W#g" "$W/app.sh" "$W/docker.sh" "$W/curl.sh"; chmod +x "$W"/*.sh
roda() { rm -f "$W/chamadas" "$W/log"; env PROJ="$W/proj" CONF_DIR="$W/conf" CERTS_DIR="$W/certs" ESTADO="$W/estado" LOG="$W/log" PROXY_MODO=proprio \
  APP_CMD="$W/app.sh" DOCKER="$W/docker.sh" CURL="$W/curl.sh" TAREFAS_CMD=true "$@" bash "$AT" >/dev/null 2>&1; }

# 1) DNS do www na VPS: certificado com os dois, vhost com --www pmw..., conclusão cita o www
roda WWW_DNS=1
grep -q 'certbot certonly .*-d pmw.exemplo.com -d www.pmw.exemplo.com --cert-name pmw.exemplo.com' "$W/chamadas" || falha "certificado com www"
grep -q 'ARGS vhost --www pmw.exemplo.com --incluir 7' "$W/conf/portal-orgaos.conf" || falha "vhost recebe --www com o domínio ($(grep ARGS "$W/conf/portal-orgaos.conf"))"
grep -q 'app concluir 7 no_ar .*https://www.pmw.exemplo.com também abre' "$W/chamadas" || falha "conclusão cita o www"

# 2) Let's Encrypt recusa o www: tenta só o domínio e publica sem www
rm -rf "$W/certs/live/"*
roda WWW_DNS=1 LE_WWW_FALHA=1
[ "$(grep -c 'certbot certonly' "$W/chamadas")" = 2 ] && grep -q 'certbot certonly .*-d pmw.exemplo.com --cert-name' "$W/chamadas" || falha "volta para só o domínio"
grep -q 'ARGS vhost --www  --incluir 7' "$W/conf/portal-orgaos.conf" || falha "sem certificado do www, nenhum www no vhost ($(grep ARGS "$W/conf/portal-orgaos.conf"))"
grep -q 'app concluir 7 no_ar .*www.pmw.exemplo.com ficou de fora' "$W/chamadas" || falha "conclusão avisa que o www ficou de fora"
grep -q 'certificado com www.pmw.exemplo.com falhou' "$W/log" || falha "log da falha do www"

# 3) DNS do www fora: nem tenta o www
rm -rf "$W/certs/live/"*
roda WWW_DNS=0
grep -q 'www.pmw' <(grep certbot "$W/chamadas") && falha "não devia pedir o www sem DNS"
grep -q 'app concluir 7 no_ar' "$W/chamadas" || falha "publica sem www"

# 4) www usado por outro site da VPS: não pede o www
rm -rf "$W/certs/live/"*
printf 'server {\n  server_name www.pmw.exemplo.com;\n}\n' > "$W/conf/outro.conf"
roda WWW_DNS=1
grep -q 'www.pmw' <(grep certbot "$W/chamadas") && falha "não devia pedir www já usado por outro site"
rm -f "$W/conf/outro.conf"

rm -rf "$W"
[ $erros = 0 ] && echo "ativador www: tudo ok" || { echo "ERROS: $erros"; exit 1; }
