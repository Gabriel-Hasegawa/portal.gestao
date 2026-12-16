# 16/12/2026: Educação (PNTP 19.1 a 19.3). Só contra banco de TESTE; FNDE e Tesouro simulados.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
import httpx
from datetime import date, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, educacao as ED, sistemas
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)
B = 'bd_pm_bora'
O = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'")
import re as _re
MUN = _re.sub(r'\s*[(/].*$', '', O['municipio'])  # o CSV do Tesouro traz o nome sem a UF
for t in ('edu_documentos', 'edu_creche_espera', 'edu_conselho', 'edu_repasses'):
    db.exe(B, f'DELETE FROM {t}')
FNDE = ('<html><table><tr><td colspan=8>ALIMENTAÇÃO ESCOLAR - PROG.NACIONAL DE ALIMENTAÇÃO ESCOLAR</td></tr>'
        '<tr><td>Data Pgto</td><td>OB</td><td>Valor</td><td>Parcela</td><td>Programa</td><td>Banco</td><td>Agência</td><td>C/C</td></tr>'
        '<tr><td>06/FEV/2025</td><td>001272</td><td>1.522,00</td><td>001</td><td>PNAE - Alimentação Escolar - Pré-escola.</td><td>BANCO DO BRASIL</td><td>0105</td><td>1</td></tr>'
        '<tr><td>10/MAR/2025</td><td>002420</td><td>522,50</td><td>002</td><td>PNAE - Alimentação Escolar - Creche</td><td>BANCO DO BRASIL</td><td>0105</td><td>1</td></tr></table></html>')
CSV = ('Município;UF;ANO;Mês;1º Decêndio;2º Decêndio;3º Decêndio;Item transferência;Transferência;\n'
       f"{MUN};SP;2025;09;100;200;300;ICMS;FUNDEB;\n{MUN};SP;2025;09;1000;0;0;FPM;FPM;\nOutra;SP;2025;09;5;5;5;ICMS;FUNDEB;\n").encode('latin-1')
def rota(req):
    u = str(req.url)
    if 'simad' in u:
        return httpx.Response(200, content=FNDE.encode('latin-1'))
    if 'package_show' in u:
        return httpx.Response(200, json={'result': {'resources': [{'name': 'Transferencia_Mensal_Municipios_202509.csv', 'url': 'https://tt.example/202509.csv'}]}})
    return httpx.Response(200, content=CSV)
ED.TRANSPORTE = httpx.MockTransport(rota)
checa(len(ED.ler_fnde(FNDE)) == 2, 'leitura do FNDE')
checa(ED.ler_tesouro(CSV, MUN + ' (SP)', 'SP'), 'município com a UF entre parênteses')
db.set_cfg(B, 'identidade', dict(db.cfg(B, 'identidade', {}) or {}, cnpj='44.544.906/0001-42'))
res = ED.sincronizar(O, anos=[2025])
checa(res['fnde'] == 2 and res['fundeb'] == 1 and not res['erros'], f'importação {res}')
res2 = ED.sincronizar(O, anos=[2025])
checa(res2['fnde'] == 0 and res2['fundeb'] == 0, 'importação sem duplicar')
f = db.um(B, "SELECT valor FROM edu_repasses WHERE fonte='tesouro'")
checa(f and float(f['valor']) == 600.0, 'Fundeb soma os decêndios')
pm = TestClient(app, base_url='http://pmbora.localhost'); anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
t = pm.get('/admin/educacao?aba=recursos').text
checa('PNAE' in t and 'Importar agora' in t, 'aba de recursos')
def post(aba, **d):
    c = tok(pm, f'/admin/educacao?aba={aba}&novo=1')
    return pm.post('/admin/educacao', data=dict(csrf=c, aba=aba, **d), follow_redirects=True)
r = post('documentos', tipo='plano', titulo='PME 2015-2025', ano='2015', url='https://exemplo.gov.br/pme.pdf')
checa('Salvo' in r.text, 'documento salvo')
post('documentos', tipo='relatorio_plano', titulo='Relatório 2025', ano='2025', url='https://exemplo.gov.br/rel.pdf')
post('documentos', tipo='creche_criterios', titulo='Critérios', url='https://exemplo.gov.br/crit.pdf')
post('documentos', tipo='fundeb_ata', titulo='Ata 1/2026', url='https://exemplo.gov.br/ata.pdf')
r = post('documentos', tipo='plano', titulo='sem link')
checa('Não salvo' in r.text, 'documento sem arquivo recusado')
post('creches', data_ref=str(config.hoje() - timedelta(days=10)), unidade='EMEI Teste', faixa='Berçário', quantidade='4')
post('conselho', nome='Conselheira Teste', funcao='Presidente', representacao='Pais de alunos')
post('recursos', programa='Salário-educação', data='2025-05-02', valor='1.234,56', documento='OB 9')
checa(db.um(B, "SELECT 1 x FROM edu_repasses WHERE fonte='cadastro' AND valor=1234.56"), 'repasse manual')
p = anon.get('/transparencia/educacao?ano=2025').text
checa('PME 2015-2025' in p and 'EMEI Teste' in p and 'Conselheira Teste' in p and 'Fundeb' in p and 'Salário-educação' in p, 'página do portal')
checa(any(h == '/transparencia/educacao' for _, h in sistemas.excecoes_do(O, B)) if hasattr(sistemas, 'excecoes_do') else True, 'informações complementares')
med = pntp_auto.medir(O, config.hoje())
for k in ('19.1', '19.2', '19.3'):
    checa(med.get(k, {}).get('itens', {}).get('disponibilidade'), f'PNTP {k} automático')
x = db.um(B, 'SELECT id FROM edu_conselho LIMIT 1')
c = tok(pm, f"/admin/educacao?aba=conselho&id={x['id']}")
pm.post('/admin/educacao', data=dict(csrf=c, aba='conselho', id=str(x['id']), acao='apagar'))
checa(not db.um(B, 'SELECT 1 x FROM edu_conselho'), 'apagado')
for t in ('edu_documentos', 'edu_creche_espera', 'edu_conselho', 'edu_repasses'):
    db.exe(B, f'DELETE FROM {t}')
db.exe(B, "DELETE FROM config WHERE chave='educacao_importacao'")
print('ERROS:', len(erros) or 'nenhum')
for e in erros: print(' -', e)
