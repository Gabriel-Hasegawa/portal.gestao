# Domínio da Prefeitura informado no painel da Câmara (10/12/2026). Dados FICTÍCIOS. Só contra banco de TESTE:
#   PYTHONPATH=. python tests/teste_dominio_prefeitura.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, integracao, portal_fase8 as P8
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
checa(orgaos.dominio_limpo('https://Bora.SP.gov.br/legislacao') == 'bora.sp.gov.br', 'limpa o domínio')
checa(orgaos.dominio_limpo('10.0.0.1') == '' and orgaos.dominio_limpo('localhost') == '' and orgaos.dominio_limpo('x.localhost') == '', 'recusa IP e endereço interno')
CMo = orgaos.por_slug('cm-bora'); CM = CMo['banco']
d0 = db.cfg(CM, orgaos.CHAVE_DOM_PREF, '')
adm = TestClient(app, base_url='http://cmbora.localhost'); entrar(adm, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
orig_df = integracao.de_fora
integracao.de_fora = lambda: [{'id': 7, 'slug': 'pm-real', 'nome': 'Prefeitura Real', 'tipo': 'executivo', 'ibge': '9999999', 'hospedagem': 'x', 'dominio': 'pm.real.test', 'parceiro': True}]
try:
    t = adm.get('/admin/legislacao').text
    checa('name="pref_dominio"' in t, 'campo do domínio no painel da Câmara')
    r = adm.post('/admin/legislacao/prefeitura', data={'csrf': tok(adm, '/admin/legislacao'), 'pref_dominio': '192.168.0.9', 'pref_Lei': '1'}, follow_redirects=True)
    checa('inválido' in r.text, 'domínio inválido recusado')
    adm.post('/admin/legislacao/prefeitura', data={'csrf': tok(adm, '/admin/legislacao'), 'pref_dominio': 'https://PM.real.test/', 'pref_Lei': '1'})
    checa(db.cfg(CM, orgaos.CHAVE_DOM_PREF, '') == 'pm.real.test', 'domínio salvo limpo')
    p = orgaos.prefeitura_da_camara(CMo)
    checa(p and p['slug'] == 'pm-real', f'usa a Prefeitura do diretório com esse domínio: {p}')
    checa('Lendo agora de: <strong>pm.real.test</strong>' in adm.get('/admin/legislacao').text, 'painel mostra de onde lê')
    adm.post('/admin/legislacao/prefeitura', data={'csrf': tok(adm, '/admin/legislacao'), 'pref_dominio': 'bora.exemplo.test', 'pref_Lei': '1'})
    p = orgaos.prefeitura_da_camara(CMo)
    checa(p and p['dominio'] == 'bora.exemplo.test' and p['parceiro'], 'domínio fora do diretório: lido pela API pública em HTTPS')
    chamadas = []
    orig_pub = integracao.publico
    integracao.publico = lambda d, c: chamadas.append((d['dominio'], c)) or {'registros': []}
    P8._CACHE_PREF.clear()
    try:
        adm.get('/legislacao')
        TestClient(app, base_url='http://cmbora.localhost').get('/legislacao')
    finally:
        integracao.publico = orig_pub
    checa(('bora.exemplo.test', '/legislacao.json') in chamadas, f'legislação lida do domínio informado: {chamadas}')
    adm.post('/admin/legislacao/prefeitura', data={'csrf': tok(adm, '/admin/legislacao'), 'pref_dominio': '', 'pref_Lei': '1'})
    checa(db.cfg(CM, orgaos.CHAVE_DOM_PREF, '') == '' and orgaos.prefeitura_da_camara(CMo) is None, 'em branco: nenhuma Prefeitura (sem busca automática)')
    checa('Informe o domínio do portal da Prefeitura' in adm.get('/admin/legislacao').text, 'painel pede o domínio')
finally:
    integracao.de_fora = orig_df
    db.set_cfg(CM, orgaos.CHAVE_DOM_PREF, d0)
    P8._CACHE_PREF.clear()
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
