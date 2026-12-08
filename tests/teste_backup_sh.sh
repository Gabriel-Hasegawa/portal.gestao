#!/usr/bin/env bash
# Teste do deploy/backup.sh (08/12/2026) numa pasta temporária, com um "docker" falso: completo, incremental, ciclo novo
# depois de N dias, retenção de M completos, restauração (completo + incremental) e backup avulso. Não toca em nada real.
set -uo pipefail
AQUI=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/p/deploy" "$T/bin" "$T/dados/sub"
cp "$AQUI/deploy/backup.sh" "$T/p/deploy/backup.sh"
printf 'PAPEL=no\nPG_USER=portal\n' > "$T/p/.env"
cat > "$T/bin/docker" <<'D'
#!/usr/bin/env bash
a="$*"
case "$a" in
  *backup_politica*) cat "$FAKE/pol" 2>/dev/null ;;
  *pg_database*) echo bd_um; echo no_local ;;
  *pg_dump*) echo "DUMP $(date +%s%N)" ;;
  *pg_restore*) cat > /dev/null ;;
  "compose ps -q app") echo abc ;;
  inspect*) echo "$FAKE/dados" ;;
  *) echo "docker falso: $a" >&2; exit 1 ;;
esac
D
chmod +x "$T/bin/docker"
export PATH="$T/bin:$PATH" FAKE="$T"
E=0; checa() { if eval "$1"; then :; else echo "FALHOU: $2"; E=$((E+1)); fi; }
roda() { bash "$T/p/deploy/backup.sh" > "$T/saida" 2>&1; }
B="$T/p/backups"
echo um > "$T/dados/a.txt"; echo dois > "$T/dados/sub/b.pdf"
roda; checa 'grep -q "INICIO DO BACKUP (completo" "$T/saida"' 'primeiro backup é completo'
checa '[ $(ls -d $B/ciclo-* | wc -l) -eq 1 ] && [ -f $B/ciclo-*/completo/SHA256SUMS ] && [ -f $B/ciclo-*/dados.snar ]' 'ciclo com completo e retrato'
checa 'grep -q "politica: completo a cada 30 dias, guarda 3" "$T/saida"' 'sem política no banco: padrão 30/3'
sleep 1; echo tres > "$T/dados/c.txt"; rm "$T/dados/a.txt"
roda; checa 'grep -q "INICIO DO BACKUP (incremental" "$T/saida" && grep -q "BACKUP CONCLUIDO" "$T/saida"' 'segundo é incremental'
INC=$(ls -d $B/ciclo-*/incremental-* | tail -1)
checa 'tar -tzf "$INC/dados.tgz" | grep -q "c.txt" && ! tar -tzf "$INC/dados.tgz" | grep -q "b.pdf$"' 'incremental só com o que mudou'
checa '[ -f "$INC/bd_um.dump" ] && [ -f "$INC/no_local.dump" ] && (cd "$INC" && sha256sum -c --quiet SHA256SUMS)' 'incremental com os bancos e conferido'
R="$T/restaurado"; mkdir "$R"
tar -xzf $B/ciclo-*/completo/dados.tgz -g /dev/null -C "$R" && tar -xzf "$INC/dados.tgz" -g /dev/null -C "$R"
checa 'diff -r "$T/dados" "$R" >/dev/null' 'restauração: completo + incremental = estado do dia (inclusive arquivo apagado)'
sleep 1; echo quatro > "$T/dados/d.txt"
roda; INC2=$(ls -d $B/ciclo-*/incremental-* | tail -1)
checa 'tar -tzf "$INC2/dados.tgz" | grep -q "c.txt" && tar -tzf "$INC2/dados.tgz" | grep -q "d.txt"' 'incremental sempre contra o completo'
# vencido o prazo: ciclo novo; com 3 guardados, o 4º apaga o mais antigo
for i in 1 2 3; do touch -d '31 days ago' $(ls -d $B/ciclo-* | tail -1)/completo/SHA256SUMS; sleep 1; roda; done
checa 'grep -q "INICIO DO BACKUP (completo" "$T/saida"' 'depois de 30 dias, completo'
checa '[ $(ls -d $B/ciclo-* | wc -l) -eq 3 ] && grep -q "Ciclo antigo apagado" "$T/saida"' 'guarda 3 completos: o 4º apaga o mais antigo'
echo "7 2" > "$T/pol"; touch -d '8 days ago' $(ls -d $B/ciclo-* | tail -1)/completo/SHA256SUMS; sleep 1; roda
checa 'grep -q "INICIO DO BACKUP (completo; politica: completo a cada 7 dias, guarda 2" "$T/saida" && [ $(ls -d $B/ciclo-* | wc -l) -eq 2 ]' 'política do banco vale (7 dias, 2 completos)'
mkdir -p "$B/diario-20260101-000000"; touch -d '20 days ago' "$B/diario-20260101-000000"; sleep 1; roda
checa '[ ! -e "$B/diario-20260101-000000" ]' 'formato antigo sai depois de 14 dias'
S="$T/final"; BACKUP_SAIDA="$S" bash "$T/p/deploy/backup.sh" > "$T/saida" 2>&1
checa '[ -f "$S/dados.tgz" ] && [ -f "$S/bd_um.dump" ] && [ -f "$S/env.backup" ] && [ $(ls -d $B/ciclo-* | wc -l) -eq 2 ]' 'avulso (backup final) fora dos ciclos'
checa '[ -z "$(ls -A $B | grep "^\.tmp-")" ]' 'sem sobras temporárias'
echo "ERROS ${E}"
