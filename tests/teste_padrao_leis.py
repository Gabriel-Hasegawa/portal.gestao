# Pedido de 16/12/2026: padrão remuneratório pela lei (cargos e referências + leis de alteração salarial). Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pessoal as PS
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
db.exe(B, 'DELETE FROM cargos_referencias')
db.exe(B, "DELETE FROM legislacao WHERE ementa LIKE 'Teste padrão%%'")
l1 = db.exe(B, "INSERT INTO legislacao (origem, tipo, numero, ano, data, ementa) VALUES ('cadastro','Lei','9901',2026,'2026-01-27','Teste padrão: revisão geral anual') RETURNING id")['id']
l0 = db.exe(B, "INSERT INTO legislacao (origem, tipo, numero, ano, data, ementa) VALUES ('diario','Lei','9900',2025,'2025-01-22','Teste padrão: reajuste salarial') RETURNING id")['id']
l2 = db.exe(B, "INSERT INTO legislacao (origem, tipo, numero, ano, data, ementa) VALUES ('cadastro','Lei Complementar','9925',2015,'2015-10-20','Teste padrão: referências') RETURNING id")['id']

t = pm.get('/admin/pessoal/cargos').text
checa('Cargos e referências' in t and 'name="cargos"' in t, 'tela do painel')
c = tok(pm, '/admin/pessoal/cargos')
r = pm.post('/admin/pessoal/cargos', data={'csrf': c, 'acao': 'salvar', 'cargos': 'Motorista; 32; efetivo; LC 9925/2015\nDiretor de Departamento; 49; comissão\nPrefeito; Subsídio; político; Lei 9901/2026\nPintor\t25\t\t'}, follow_redirects=True)
checa('4 cargo(s) salvo(s)' in r.text, 'salva 4')
m = db.um(B, "SELECT * FROM cargos_referencias WHERE cargo='Motorista'")
checa(m and m['referencia'] == '32' and m['legislacao_id'] == l2, 'LC vira Lei Complementar e liga a lei')
checa(db.um(B, "SELECT vinculo FROM cargos_referencias WHERE cargo='Diretor de Departamento'")['vinculo'] == 'comissao', 'vínculo comissão')
c = tok(pm, '/admin/pessoal/cargos')
r = pm.post('/admin/pessoal/cargos', data={'csrf': c, 'acao': 'salvar', 'cargos': 'Motorista; 32; xyz'}, follow_redirects=True)
checa('Não salvo' in r.text and db.um(B, 'SELECT count(*) n FROM cargos_referencias')['n'] == 4, 'vínculo inválido não apaga')
# PNTP sem lei marcada
p = PS.pntp_63(B, config.hoje())
checa(p and not p['itens']['disponibilidade'], 'sem lei marcada: pendente')
# marca pela tela do padrão e pela tela do ato (ato do Diário também)
c = tok(pm, '/admin/pessoal/cargos')
r = pm.post('/admin/pessoal/cargos', data={'csrf': c, 'acao': 'lei', 'lei': 'Lei 9901/2026'}, follow_redirects=True)
checa('marcada' in r.text and db.um(B, 'SELECT alteracao_salarial s FROM legislacao WHERE id=%s', (l1,))['s'], 'marca pelo padrão')
t = pm.get(f'/admin/legislacao/{l0}').text
checa('name="salarial"' in t, 'checkbox no ato')
c = tok(pm, f'/admin/legislacao/{l0}')
pm.post('/admin/legislacao/salarial', data={'csrf': c, 'id': l0, 'salarial': '1'})
checa(db.um(B, 'SELECT alteracao_salarial s FROM legislacao WHERE id=%s', (l0,))['s'], 'marca ato do Diário')
p = PS.pntp_63(B, config.hoje())
checa(p['itens']['disponibilidade'] and 'Lei 9901/2026' in p['det'], f"PNTP pela lei ({p['det']})")
# portal
t = anon.get('/transparencia/padrao-remuneratorio').text
checa('Cargos e referências salariais' in t and 'Motorista' in t and 'Subsídio' in t, 'tabela no portal')
checa(t.index('Lei nº 9901/2026') < t.index('Lei nº 9900/2025'), 'leis da mais recente')
checa('A folha de pagamento ainda não foi coletada' not in t, 'sem aviso da folha')
cs = anon.get('/transparencia/padrao-remuneratorio.csv?fonte=lei')
checa(cs.status_code == 200 and 'Motorista' in cs.text and 'Lei 9901/2026' in cs.text, 'CSV pela lei')
# transparência só externa: salvar os cargos mantém a página no portal
sis0 = db.cfg(B, 'sistemas_terceiros', {})
pm.post('/admin/sistemas-terceiros', data={'csrf': tok(pm, '/admin/sistemas-terceiros'), 'url_transparencia': 'https://transp.exemplo.test/pm/', 'aba_transparencia': 'nova', 'so_transp': '1'})
checa(anon.get('/transparencia/padrao-remuneratorio', follow_redirects=False).status_code == 302, 'externa: redireciona antes')
c = tok(pm, '/admin/pessoal/cargos')
_r = pm.post('/admin/pessoal/cargos', data={'csrf': c, 'acao': 'salvar', 'cargos': 'Motorista; 32; efetivo; LC 9925/2015'}, follow_redirects=True)
rr = anon.get('/transparencia/padrao-remuneratorio', follow_redirects=False)
checa(rr.status_code == 200 and 'Motorista' in rr.text, f'externa: página fica no portal ({rr.status_code})')
checa('padrao' in db.cfg(B, 'sistemas_terceiros')['transparencia'].get('manter', []), 'exceção gravada')
db.set_cfg(B, 'sistemas_terceiros', sis0)
# desmarca
c = tok(pm, '/admin/pessoal/cargos')
pm.post('/admin/pessoal/cargos', data={'csrf': c, 'acao': 'desmarcar', 'id': l0})
checa(not db.um(B, 'SELECT alteracao_salarial s FROM legislacao WHERE id=%s', (l0,))['s'], 'desmarca')
db.exe(B, 'DELETE FROM cargos_referencias')
db.exe(B, "DELETE FROM legislacao WHERE ementa LIKE 'Teste padrão%%'")
print('ERROS:', len(erros) or 'nenhum')
for e in erros:
    print(' -', e)
