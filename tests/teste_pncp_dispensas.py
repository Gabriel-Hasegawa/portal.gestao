# Pedido de 16/12/2026: dispensas do PNCP mesmo nos anos substituídos pela planilha, com documentos. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from app import db, licitacoes as L
erros = []
def checa(c, n):
    if not c: erros.append(n)
B = 'bd_pm_bora'
ant = db.cfg(B, L.CHAVE_ANOS_PLANILHA, []); antp = db.cfg(B, L.CHAVE)
db.set_cfg(B, L.CHAVE_ANOS_PLANILHA, [2024, 2025]); db.set_cfg(B, L.CHAVE, None)
lin = [dict(ano=2025, modalidade='Dispensa', numero='a'), dict(ano=2025, modalidade='Dispensa Eletrônica', numero='b'),
       dict(ano=2025, modalidade='Pregão - Eletrônico', numero='c'), dict(ano=2023, modalidade='Pregão - Eletrônico', numero='d')]
f = {x['numero'] for x in L.fora_da_planilha(B, lin)}
checa(f == {'a', 'b', 'd'}, f'dispensas ficam, pregão do ano da planilha sai ({f})')
# o worker inclui os registros que vieram do PNCP
db.exe(B, "DELETE FROM licitacoes WHERE chave='teste-pncp-disp'")
lid = db.exe(B, "INSERT INTO licitacoes (chave, fonte, ano, numero, modalidade, objeto) VALUES ('teste-pncp-disp','pncp',2025,'44544906000142-1-000544/2025','Dispensa','Teste') RETURNING id")['id']
vistos = []
_orig = L.pncp_sincronizar
L.pncp_sincronizar = lambda b, i: vistos.append(i)
from app import orgaos
_tod = orgaos.todos
orgaos.todos = lambda *a, **k: [o for o in _tod() if o['banco'] == B]
try:
    L.pncp_tick(limite=500)
finally:
    L.pncp_sincronizar = _orig; orgaos.todos = _tod
checa(lid in vistos, 'worker sincroniza registro do PNCP')
checa(L.pncp_partes(db.um(B, 'SELECT numero FROM licitacoes WHERE id=%s', (lid,))['numero']) == ('44544906000142', 2025, 544), 'número de controle vira identificador')
db.exe(B, 'DELETE FROM licitacoes WHERE id=%s', (lid,))
db.set_cfg(B, L.CHAVE_ANOS_PLANILHA, ant); db.set_cfg(B, L.CHAVE, antp)
print('ERROS:', len(erros) or 'nenhum')
for e in erros: print(' -', e)
