# 16/12/2026: Obras (PNTP 10.1 a 10.4). Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
import re
from datetime import date, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, obras as OB, sistemas
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
B = 'bd_pm_bora'
for t in ('obra_declaracoes', 'obras'):
    db.exe(B, f'DELETE FROM {t}')
checa(('Obras', '/transparencia/obras') in sistemas.excecoes_do({}, B), 'Obras nas complementares mesmo sem obra (Prefeitura)')
# coordenadas
checa(OB.coordenadas('-22.123456, -49.654321') == (-22.123456, -49.654321), 'coordenadas simples')
checa(OB.coordenadas('-22,1234; -49,5678') == (-22.1234, -49.5678), 'coordenadas com vírgula decimal')
checa(OB.coordenadas('https://www.google.com/maps/place/X/@-22.5001,-49.7002,17z/data=!3d-22.5003!4d-49.7004') == (-22.5003, -49.7004), 'link do Google Maps (!3d!4d)')
checa(OB.coordenadas('https://maps.google.com/?q=-22.5,-49.7') == (-22.5, -49.7), 'link do Google Maps (q=)')
checa(OB.coordenadas('rua tal') is None and OB.coordenadas('95, 10') is None, 'coordenada inválida')
# planilha
pl = OB.ler_planilha('item;descrição;unidade;quantidade;preço unitário;total\n1.1;Locação;m²;250,00;12,35;\n2.1;Concreto;m³;10;600,00;6000,00\n'.encode('utf-8'))
checa(len(pl) == 2 and float(pl[0]['total']) == 3087.5, f'leitura da planilha {pl}')
pm = TestClient(app, base_url='http://pmbora.localhost'); anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
checa('Nova obra' in pm.get('/admin/obras').text, 'tela de obras')
checa('declaração' in pm.get('/admin/obras?aba=paralisadas').text.lower(), 'aba paralisadas')
def post(url_tok, **d):
    return pm.post('/admin/obras', data=dict(csrf=tok(pm, url_tok), **d), follow_redirects=True)
r = post('/admin/obras?novo=1', titulo='Centro de Convenções', objeto='Construção do centro', tipo='Construção', coord='https://www.google.com/maps/@-22.55,-49.71,17z',
         empresa='Construtora X', empresa_cnpj='11.222.333/0001-81', valor='1.275.999,99', inicio='2026-04-10', previsao='2028-03-19', situacao='andamento', percentual='12,5', publicado='1')
o = db.um(B, "SELECT * FROM obras WHERE titulo='Centro de Convenções'")
checa(o and o['lat'] == -22.55 and float(o['valor']) == 1275999.99 and float(o['percentual']) == 12.5, f'obra salva {o}')
r = post('/admin/obras?novo=1', titulo='Muro', situacao='paralisada', publicado='1')
checa('Não salvo' in r.text and 'motivo' in r.text, 'paralisada exige motivo, responsável e reinício')
oid = o['id']
csv = 'item;descrição;unidade;quantidade;preço unitário\n1.1;Locação;m²;250;12,35\n2.1;Concreto;m³;10;600\n'.encode('utf-8')
c = tok(pm, f'/admin/obras?id={oid}&parte=planilha')
r = pm.post('/admin/obras', data=dict(csrf=c, id=str(oid), acao='planilha'), files={'arquivo': ('p.csv', csv, 'text/csv')}, follow_redirects=True)
checa('2 item' in r.text, 'importação da planilha')
it = db.todos(B, 'SELECT * FROM obra_itens WHERE obra_id=%s ORDER BY ordem', (oid,))
c = tok(pm, f'/admin/obras?id={oid}&parte=medicoes')
r = pm.post('/admin/obras', data={'csrf': c, 'id': str(oid), 'acao': 'medicao', 'numero': '1', 'data': '2026-06-10', 'valor_pago': '3.000,00', 'percentual': '20',
                                  f"qe_{it[0]['id']}": '100', f"qe_{it[1]['id']}": '2'}, follow_redirects=True)
m = db.um(B, 'SELECT * FROM obra_medicoes WHERE obra_id=%s', (oid,))
checa(m and float(m['valor_medido']) == 2435.0 and float(m['valor_pago']) == 3000.0, f'medição soma os itens {m}')
checa(float(db.um(B, 'SELECT percentual FROM obras WHERE id=%s', (oid,))['percentual']) == 20, 'percentual da obra vem da medição')
# portal
t = anon.get('/transparencia/obras').text
checa('Centro de Convenções' in t and 'dados-obras' in t and '-22.55' in t, 'portal: lista e mapa')
t = anon.get(f'/transparencia/obras/{oid}').text
checa('Construtora X' in t and 'Planilha contratada' in t and '2.435,00' in t and 'data-mapa-ponto' in t, 'portal: ficha da obra')
checa('Centro de Convenções' in anon.get('/transparencia/obras?formato=csv').text, 'portal: CSV')
checa('Centro' not in anon.get('/transparencia/obras?situacao=concluida').text.split('id="lista"')[1].split('id="paralisadas"')[0], 'filtro por situação')
# PNTP 10.1 a 10.3; 10.4 sem declaração
p = OB.pntp(B)
checa('10.1' in p and '10.2' in p and '10.3' in p and '10.4' not in p, f'pntp sem registro {list(p)}')
# exercícios sem obra paralisada (17/12/2026: tabela por exercício, sem PDF)
H = config.hoje().year
for a in (H - 2, H - 1, H):
    c = tok(pm, '/admin/obras?aba=paralisadas')
    pm.post('/admin/obras', data=dict(csrf=c, acao='sem_paralisadas', ano=str(a)), follow_redirects=True)
regs = OB.exercicios_sem_paralisadas(B)
checa(set(regs) == {H - 2, H - 1, H} and all(r['criado_por'] for r in regs.values()), f'registros por exercício {list(regs)}')
checa(db.um(B, "SELECT 1 x FROM auditoria WHERE acao ILIKE %s", ('%não houve obra paralisada%',)) is not None, 'registro de ações')
t = anon.get('/transparencia/obras').text.split('id="paralisadas"')[1]
checa(t.count('Não houve obra paralisada no exercício') == 3 and str(H - 2) in t and '.pdf' not in t, 'portal: tabela por exercício')
p = OB.pntp(B)
checa(p.get('10.4', {}).get('itens', {}).get('serie'), f'pntp 10.4 com o exercício corrente e o anterior {p.get("10.4")}')
# obra paralisada derruba o exercício corrente
post(f'/admin/obras?id={oid}', id=str(oid), titulo='Centro de Convenções', situacao='paralisada', par_motivo='Chuvas', par_responsavel='Empresa',
     par_reinicio='2027-02-01', par_desde=f'{H}-03-01', publicado='1', inicio='2026-04-10', previsao='2028-03-19', empresa='Construtora X', objeto='Construção do centro')
checa(OB.declaracao_vigente(B) is None, 'paralisada: exercício corrente não vale')
t = anon.get('/transparencia/obras').text
checa('Chuvas' in t, 'portal: relação das paralisadas')
p = OB.pntp(B)
checa(p.get('10.4', {}).get('itens', {}).get('disponibilidade'), 'pntp 10.4 com paralisada completa')
db.exe(B, 'DELETE FROM obra_declaracoes WHERE ano=%s', (H,))
c = tok(pm, '/admin/obras?aba=paralisadas')
r = pm.post('/admin/obras', data=dict(csrf=c, acao='sem_paralisadas', ano=str(H)), follow_redirects=True)
checa('Não salvo' in r.text and H not in OB.exercicios_sem_paralisadas(B), 'registro recusado com obra paralisada no exercício')
checa(('Obras', '/transparencia/obras') in sistemas.excecoes_do({}, B), 'Obras nas informações complementares')
# sugestões a partir de contratos
db.exe(B, "DELETE FROM contratos WHERE chave='teste:obra1'")
db.exe(B, "INSERT INTO contratos (chave, fonte, ano, numero, fornecedor, objeto, inicio, fim, valor) VALUES ('teste:obra1','pncp',2026,'99/26','Pavimenta SA','Pavimentação asfáltica da Rua A', '2026-01-01', '2027-12-31', 500000)")
cid = db.um(B, "SELECT id FROM contratos WHERE chave='teste:obra1'")['id']
checa(any(s['id'] == cid for s in OB.sugestoes(B)), 'sugestão do contrato')
c = tok(pm, '/admin/obras?aba=sugestoes')
pm.post('/admin/obras', data=dict(csrf=c, acao='de_contrato', contrato=str(cid)), follow_redirects=True)
n = db.um(B, 'SELECT * FROM obras WHERE contrato_id=%s', (cid,))
checa(n and not n['publicado'] and n['empresa'] == 'Pavimenta SA' and n['tipo'] == 'Pavimentação', f'obra criada do contrato {n}')
checa(not any(s['id'] == cid for s in OB.sugestoes(B)), 'contrato some das sugestões')
db.exe(B, "DELETE FROM contratos WHERE chave='teste:obra1'")
for t in ('obra_declaracoes', 'obras'):
    db.exe(B, f'DELETE FROM {t}')
print('ERROS', erros)
