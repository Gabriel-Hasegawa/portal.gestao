# Legislação: busca, filtros e páginas; Câmara lê a Prefeitura certa (10/12/2026). Dados FICTÍCIOS. Só contra banco de TESTE:
#   PYTHONPATH=. python tests/teste_legislacao_busca.py
import os, sys, re
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, fase8 as F, portal_fase8 as P8, orgaos, integracao

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)

# ---- Prefeitura do município: a hospedada em nó, com domínio próprio, vence a de demonstração ----
orig_df = integracao.de_fora
integracao.de_fora = lambda: [{'id': 1, 'slug': 'pm-demo', 'tipo': 'executivo', 'ibge': '3599991', 'hospedagem': 'gestao', 'dominio': 'pmdemo.fggtech.cloud', 'parceiro': True},
                              {'id': 2, 'slug': 'pm-real', 'tipo': 'executivo', 'ibge': '3599991', 'hospedagem': '1.portal-real', 'dominio': 'pm.real.test', 'parceiro': True}]
try:
    e = orgaos.executivo_do('3599991')
    checa(e and e['slug'] == 'pm-real', f'executivo_do escolhe a Prefeitura real: {e and e["slug"]}')
finally:
    integracao.de_fora = orig_df

# ---- busca sem acento e por várias palavras ----
ts = F.termos_busca('Saúde  1.005/2024')
checa(ts == ['saude', '1005/2024'], f'termos da busca: {ts}')
x = {'tipo': 'Lei', 'numero': '1005', 'ano': 2024, 'ementa': 'Dispõe sobre a SAÚDE bucal', 'texto': ''}
checa(F.casa_busca(x, ts) and F.casa_busca(x, F.termos_busca('saude bucal')) and not F.casa_busca(x, F.termos_busca('saude escolar')), 'busca: todas as palavras, sem acento, com número/ano')

# ---- Câmara: base da Prefeitura com muitos atos ----
CMo = orgaos.por_slug('cm-bora'); CM = CMo['banco']
cfg0 = db.cfg(CM, F.CHAVE_PREF, None)
db.set_cfg(CM, F.CHAVE_PREF, {'tipos': ['Lei', 'Lei Complementar']})
FAKE = [{'id': 1000 + i, 'tipo': 'Lei' if i % 4 else 'Lei Complementar', 'numero': str(500 + i), 'ano': 2015 + i % 10, 'data': f'{2015 + i % 10}-03-{1 + i % 28:02d}',
         'ementa': ('Dispõe sobre a saúde municipal' if i % 10 == 0 else 'Autoriza o Executivo a firmar convênio') + f' (exemplo {i})', 'situacao': 'vigente', 'edicao': '', 'pagina': None, 'pdf': ''} for i in range(120)]
orig = P8._leg_prefeitura
P8._leg_prefeitura = lambda o: (FAKE, {'nome': 'Prefeitura de Exemplo', 'dominio': 'pm.exemplo.test'})
pub = TestClient(app, base_url='http://cmbora.localhost')
try:
    t = pub.get('/legislacao').text
    checa('<strong>120</strong> ato(s)' in t or re.search(r'<strong>1[2-9]\d</strong> ato', t), 'conta todos os atos')
    checa('Página 1 de' in t and t.count('Portal Prefeitura</td>') == 50, 'mostra 50 por página')
    checa(t.count('target="_blank" rel="noopener" title="Abre no portal da Prefeitura') == 50, 'normas da Prefeitura abrem em outra página')
    checa('<a href="/legislacao/' not in t or t.count('target="_blank"') == 50, 'normas próprias abrem na mesma página')
    checa('name="origem"' in t and 'name="ordem"' in t and 'acentos não importam' in t, 'filtros de origem e ordem, e dica da busca')
    t3 = pub.get('/legislacao?origem=prefeitura&pagina=3').text
    checa('Página 3 de 3' in t3 and t3.count('Portal Prefeitura</td>') == 20, 'terceira página com os 20 restantes')
    tb = pub.get('/legislacao?q=saude').text
    checa('<strong>12</strong> ato(s)' in tb and 'convênio' not in tb.split('<tbody>')[-1], 'busca sem acento acha só os de saúde')
    tm = pub.get('/legislacao?q=saude+municipal+exemplo+30').text
    checa('<strong>1</strong> ato(s)' in tm, 'várias palavras: todas precisam estar no ato')
    tn = pub.get('/legislacao?q=510/2015').text
    checa('nº 510/2015' in tn and '<strong>1</strong> ato(s)' in tn, 'busca por número/ano')
    tc = pub.get('/legislacao?origem=camara').text
    checa('Portal Prefeitura</td>' not in tc, 'origem: só da Câmara')
    ta = pub.get('/legislacao?ano=2016').text
    checa(re.search(r'<option\s*>2024</option>', ta) and re.search(r'<option\s*selected\s*>2016</option>', ta), 'lista de anos continua completa com um ano escolhido')
    to = pub.get('/legislacao?origem=prefeitura&ordem=antigos').text
    primeiro = re.search(r'nº (\d+)/(\d{4})', to.split('<tbody>')[-1])
    checa(primeiro and primeiro.group(2) == '2015', f'ordem: mais antigos primeiro ({primeiro and primeiro.group(0)})')
    tq = pub.get('/legislacao?q=saude&pagina=2').text
    checa('<strong>12</strong> ato(s)' in tq and 'exemplo 0)' in tq, 'página fora do limite volta para a última válida')
finally:
    P8._leg_prefeitura = orig
    db.set_cfg(CM, F.CHAVE_PREF, cfg0)

# ---- Prefeitura: a mesma busca na base própria ----
PM = orgaos.por_slug('pm-bora')['banco']
db.exe(PM, "DELETE FROM legislacao WHERE ementa LIKE '%%(exemplo busca)%%'")
for n, em in (('9101', 'Institui o programa de saúde da família (exemplo busca)'), ('9102', 'Altera a planta de valores do IPTU (exemplo busca)')):
    db.exe(PM, "INSERT INTO legislacao (origem, tipo, numero, ano, data, ementa) VALUES ('cadastro','Lei',%s,2026,'2026-05-01',%s)", (n, em))
pp = TestClient(app, base_url='http://pmbora.localhost')
t = pp.get('/legislacao?q=SAUDE+familia').text
checa('Lei nº 9101/2026' in t and 'Lei nº 9102/2026' not in t, 'Prefeitura: busca sem acento e por várias palavras')
checa('name="ordem"' in t and 'name="origem"' not in t, 'Prefeitura: ordem sim, origem só na Câmara')
db.exe(PM, "DELETE FROM legislacao WHERE ementa LIKE '%%(exemplo busca)%%'")
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
