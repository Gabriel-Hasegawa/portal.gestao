#!/bin/bash
# Testa deploy/no/atualizar.sh com docker simulado (nada real é tocado). Uso: bash teste_atualizar_no.sh /caminho/atualizar.sh
SRC=$1; W=$(mktemp -d); erros=0
falha() { echo "FALHOU: $*"; erros=$((erros+1)); }
P="$W/portal_web-teste"; mkdir -p "$P/deploy/no" "$P/bin" "$P/app"
cp "$SRC" "$P/deploy/no/atualizar.sh"
printf '#!/bin/bash\necho backup >> %s/chamadas\n' "$W" > "$P/deploy/backup.sh"
cat > "$W/docker" <<EOF
#!/bin/bash
echo "docker \$*" >> $W/chamadas
case "\$*" in "compose version") exit 0 ;; "compose ps --status running --services") echo db ;; *"licenca puxar"*) echo "2 licença(s) aceitas" ;; *"relatorio enviar"*) echo "relatório entregue" ;; esac
[ "\$*" = "compose build app worker" ] && [ -f $W/falhar_build ] && exit 1
exit 0
EOF
chmod +x "$W/docker"
roda() { rm -f "$W/chamadas"; PATH="$W:$PATH" bash "$P/deploy/no/atualizar.sh" "$@" > "$W/saida" 2>&1; echo $? > "$W/rc"; }

# sem .env: recusa (nó não instalado)
roda; [ "$(cat $W/rc)" != 0 ] && grep -q "ainda não foi instalado" "$W/saida" || falha "sem .env devia recusar"
# gestão (PAPEL=tudo): recusa
echo "PAPEL=tudo" > "$P/.env"; roda; [ "$(cat $W/rc)" != 0 ] && grep -q "não é de um nó" "$W/saida" || falha "na gestão devia recusar"
# nó: fluxo completo, na ordem
printf 'PAPEL=no\nNO_NOME=no-teste\n' > "$P/.env"; roda
[ "$(cat $W/rc)" = 0 ] || falha "fluxo normal saiu com erro: $(tail -3 $W/saida)"
ordem=$(grep -n "backup\|build app worker\|up -d db\|up -d app\|provision atualizar\|up -d worker\|licenca puxar\|relatorio enviar" "$W/chamadas" | cut -d: -f2- | tr '\n' '|')
[[ "$ordem" == backup*"build app worker"*"up -d db"*"up -d app"*"provision atualizar"*"up -d worker"*"licenca puxar"*"relatorio enviar"* ]] || falha "ordem dos passos: $ordem"
grep -q "relatório entregue" "$W/saida" || falha "aviso à gestão"
# falha no build: para antes de mexer no banco
touch "$W/falhar_build"; roda
[ "$(cat $W/rc)" != 0 ] && ! grep -q "provision atualizar" "$W/chamadas" && grep -q "backup" "$W/chamadas" || falha "build falhou: devia parar antes das migrações"
rm -f "$W/falhar_build"
# com pacote: extrai na pasta e segue com o atualizador novo
mkdir -p "$W/pac/portal_web/deploy/no" "$W/pac/portal_web/app"; cp "$SRC" "$W/pac/portal_web/deploy/no/atualizar.sh"; echo "v-nova" > "$W/pac/portal_web/app/VERSAO"
tar -czf "$W/portal-codigo.tar.gz" -C "$W/pac" portal_web
roda "$W/portal-codigo.tar.gz"
[ "$(cat $W/rc)" = 0 ] && [ "$(cat $P/app/VERSAO)" = v-nova ] && grep -q "v-nova" "$W/saida" || falha "pacote não extraído/aplicado: $(tail -3 $W/saida)"
# arquivo que não é o pacote: recusa sem extrair
echo x > "$W/lixo.tar.gz"; roda "$W/lixo.tar.gz"; [ "$(cat $W/rc)" != 0 ] && grep -q "não parece o pacote" "$W/saida" || falha "pacote inválido devia recusar"
rm -rf "$W"
[ $erros = 0 ] && echo "atualizar.sh: tudo ok" || { echo "ERROS: $erros"; exit 1; }
