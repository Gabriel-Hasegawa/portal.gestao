# Câmara: Publicações oficiais e Diário Oficial do Município na página inicial (10/12/2026). Dados FICTÍCIOS. Só contra banco de TESTE:
#   PYTHONPATH=. python tests/teste_camara_home_diario.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, provision, integracao, portal as PT

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
CMo = orgaos.por_slug('cm-bora'); CM = CMo['banco']; PMo = orgaos.por_slug('pm-bora')
antes = [x['chave'] for x in db.todos(CM, "SELECT chave FROM blocos WHERE pagina='home'")]
d0 = db.cfg(CM, orgaos.CHAVE_DOM_PREF, '')
provision.atualizar_layout(CM, 'legislativo')
ordem = [x['chave'] for x in db.todos(CM, "SELECT chave FROM blocos WHERE pagina='home' AND regiao='principal' ORDER BY ordem")]
checa('publicacoes' in ordem and 'diario' in ordem, f'blocos novos na Câmara: {ordem}')
checa('numeros' in ordem and ordem.index('numeros') + 1 == ordem.index('publicacoes'), f'Acompanhe a gestão antes das Publicações: {ordem}')
if 'emendas' in ordem and 'publicacoes' in ordem and 'diario' in ordem:
    checa(ordem.index('numeros') == ordem.index('emendas') + 1 and ordem.index('publicacoes') == ordem.index('numeros') + 1 and ordem.index('diario') == ordem.index('publicacoes') + 1, f'logo depois das emendas: {ordem}')
pm = TestClient(app, base_url='http://pmbora.localhost')
r = pm.get('/diario/ultimas.json')
checa(r.status_code == 200 and 'edicoes' in r.json() and r.headers.get('access-control-allow-origin') == '*', f'API das últimas edições: {r.status_code}')
FAKE = {'edicoes': [{'data': '2026-12-08', 'numero': '1234', 'extra': False, 'url': 'https://imprensa.exemplo.test/bora/1234', 'fonte': 'Imprensa Oficial (exemplo)'},
                    {'data': '2026-12-05', 'numero': '1233', 'extra': True, 'url': 'http://inseguro.exemplo.test/x', 'fonte': 'x'}]}
orig = integracao.publico
chamadas = []
integracao.publico = lambda d, c: (chamadas.append((d['dominio'], c)) or FAKE) if c == '/diario/ultimas.json' else orig(d, c)
PT._CACHE_DIARIO.clear()
try:
    db.set_cfg(CM, orgaos.CHAVE_DOM_PREF, PMo['dominio'])
    t = TestClient(app, base_url='http://cmbora.localhost').get('/').text
    checa('Diário Oficial do Município' in t and 'Atos oficiais e oportunidades' not in t, 'título do bloco na Câmara')
    checa('Edição nº 1234' in t and 'https://imprensa.exemplo.test/bora/1234' in t, 'edição da Prefeitura na Câmara, com link')
    checa('inseguro.exemplo.test' not in t, 'link sem HTTPS fica de fora')
    checa(f"https://{PMo['dominio']}/diario" in t and 'Verificar autenticidade' not in t, 'todas as edições no portal da Prefeitura')
    checa('Publicações oficiais' in t and 'Ver legislação' in t and 'Ver licitações' in t, 'cartões de Publicações oficiais na Câmara')
    from app import painel as PN
    if PN.destaques(CM):
        checa('Acompanhe a gestão' in t and 'Números oficiais da Câmara' in t, 'Acompanhe a gestão na Câmara')
    checa((PMo['dominio'], '/diario/ultimas.json') in chamadas, f'lê do domínio informado: {chamadas}')
    tp = TestClient(app, base_url='http://pmbora.localhost').get('/').text
    checa('Diário Oficial do Município' not in tp, 'Prefeitura mantém o próprio título')
finally:
    integracao.publico = orig
    PT._CACHE_DIARIO.clear()
    db.set_cfg(CM, orgaos.CHAVE_DOM_PREF, d0)
    novos = [k for k in ('numeros', 'publicacoes', 'diario') if k not in antes]
    if novos:
        db.exe(CM, "DELETE FROM blocos WHERE pagina='home' AND chave = ANY(%s)", (novos,))
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
