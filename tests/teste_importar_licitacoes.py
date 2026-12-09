# Licitações por planilha (Dados antigos → Planilha, modelo licitacoes.csv), 09/12/2026: os anos da planilha substituem o que
# estava armazenado, as coletas deixam de gravar nesses anos e os documentos vão para o portal. Dados FICTÍCIOS. Só contra banco de TESTE:
#   PYTHONPATH=. python tests/teste_importar_licitacoes.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, provision, legis_arquivos as LA, concursos as CC, licitacoes as LIC
from app.coletores import fiorilli as F
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'"); B = PM['banco']
provision.aplicar(B, provision.MIG_ORGAO)
A0 = config.hoje().year - 3   # ano "antigo" da planilha
A1 = config.hoje().year - 1   # ano que não está na planilha: fica intacto
antes = db.cfg(B, LIC.CHAVE_ANOS_PLANILHA, [])
db.set_cfg(B, LIC.CHAVE_ANOS_PLANILHA, [])
db.exe(B, 'DELETE FROM licitacoes WHERE ano = ANY(%s)', ([A0, A1],))
db.exe(B, "INSERT INTO licitacoes (chave, fonte, ano, numero, modalidade, objeto) VALUES ('t-pncp-a0','pncp',%s,'1/X','Pregão Eletrônico','Antiga do PNCP (exemplo)')", (A0,))
mid = db.um(B, "INSERT INTO licitacoes (chave, fonte, ano, numero, modalidade, objeto, criado_por) VALUES ('t-man-a0','manual',%s,'2/X','Dispensa','Cadastrada à mão (exemplo)','x') RETURNING id", (A0,))['id']
db.exe(B, "INSERT INTO licitacao_anexos (licitacao_id, tipo, url) VALUES (%s,'Edital','https://site.exemplo.gov.br/velho.pdf')", (mid,))
db.exe(B, "INSERT INTO licitacoes (chave, fonte, ano, numero, modalidade, objeto) VALUES ('t-fio-a1','fiorilli',%s,'3/X','Pregão','Do sistema, outro ano (exemplo)')", (A1,))
adm = TestClient(app, base_url='http://pmbora.localhost'); entrar(adm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
PDF = b'%PDF-1.4\n' + b'2' * 300
LA.TRANSPORTE = httpx.MockTransport(lambda req: httpx.Response(200, content=PDF, headers={'content-type': 'application/pdf'}) if req.url.path.endswith('.pdf') else httpx.Response(404))
LA.PUBLICO = lambda h: True; CC.PAUSA = 0
L = '/admin/importar'
checa('licitacoes.csv' in adm.get(L).text, 'modelo licitações na tela')
CAB = 'ano;numero;modalidade;objeto;situacao;data;valor;documento_tipo;documento_titulo;documento_data;link\n'
BOM = f'''{A0};766/{A0};Pregão Eletrônico;Materiais de enfermagem (exemplo);Concluído;05/12/{A0};1.234,56;Edital;EDITAL;19/12/{A0};https://site.exemplo.gov.br/lic/edital.pdf
{A0};766/{A0};Pregão Eletrônico;;;;;Homologação;HOMOLOGAÇÃO;20/12/{A0};https://site.exemplo.gov.br/lic/homolog.pdf
{A0};789/{A0};Pregão;Materiais de limpeza (exemplo);Concluído;02/12/{A0};;;;;
'''
def enviar(txt, acao):
    return adm.post(L, data={'csrf': tok(adm, L), 'modelo': 'licitacoes', 'acao': acao}, files={'arquivo': ('licitacoes.csv', (CAB + txt).encode('utf-8'), 'text/csv')}, follow_redirects=True)
r = enviar(BOM, 'simular')
checa('3 válidas' in r.text and 'Ao gravar, serão descartadas' in r.text and '<strong>2</strong>' in r.text, 'simulação avisa o descarte')
checa(db.um(B, 'SELECT count(*) n FROM licitacoes WHERE ano=%s', (A0,))['n'] == 2, 'simulação não descarta nada')
RUIM = BOM + f'''{A0};1/{A0};Concurso Público;Concurso (exemplo);;;;;;;
{A0};9/{A0};Pregão;Algo (exemplo);;;12,345;;;;
{A0};9/{A0};Pregão;Algo (exemplo);;;;Parecer;x;;https://site.exemplo.gov.br/a.pdf
{A0};;Pregão;Sem número (exemplo);;;;;;;
{A0};10/{A0};Pregão;;;;;;;;
'''
r = enviar(RUIM, 'gravar')
checa('0 gravadas' in r.text and db.um(B, 'SELECT count(*) n FROM licitacoes WHERE ano=%s', (A0,))['n'] == 2, 'com erro nada é gravado nem descartado')
for m in ('modelo concursos', 'valor inválido', 'documento_tipo desconhecido', 'numero e modalidade', 'objeto vazio'):
    checa(m in r.text, f'erro explicado: {m}')
r = enviar(BOM, 'gravar')
checa('3 gravadas' in r.text and 'Descartadas' in r.text and 'baixado(s) para o portal' in r.text, 'gravado, descartado e documentos baixados')
xs = db.todos(B, 'SELECT * FROM licitacoes WHERE ano=%s ORDER BY numero', (A0,))
checa([x['numero'] for x in xs] == [f'766/{A0}', f'789/{A0}'] and all(x['fonte'] == 'manual' and x['criado_por'] == 'planilha' for x in xs), f'só as da planilha no ano: {[x["numero"] for x in xs]}')
checa(float(xs[0]['valor']) == 1234.56 and xs[0]['situacao'] == 'Concluído', 'valor e situação')
an = LIC.anexos(B, xs[0]['id'])
checa([a['tipo'] for a in an] == ['Edital', 'Homologação'] and all(a['url'].startswith(LA.PREFIXO) and a['origem_url'] for a in an), 'documentos no portal, na ordem das fases')
checa(db.um(B, 'SELECT count(*) n FROM licitacoes WHERE ano=%s', (A1,))['n'] == 1, 'outro ano intacto')
checa(LIC.anos_planilha(B) == {A0}, 'ano marcado como substituído pela planilha')
checa(F.licitacoes(B, {'empresa': '1', 'base': 'https://x.exemplo.test/versaoJson'}, A0, config.hoje()) == 0, 'sistema de compras não grava no ano da planilha')
pub = TestClient(app, base_url='http://pmbora.localhost')
db.set_cfg(B, LIC.CHAVE, {g: ['pncp'] for g in LIC.GRUPOS})
r = enviar(BOM, 'gravar')
checa('Cadastro no painel' in r.text and all('manual' in v for v in LIC.publicadas(B).values()), 'importação publica o cadastro do painel')
xs = db.todos(B, 'SELECT * FROM licitacoes WHERE ano=%s ORDER BY numero', (A0,)); an = LIC.anexos(B, xs[0]['id'])
R8 = LIC.pntp(B, config.hoje())
checa(R8['8.2']['itens']['disponibilidade'] and R8['8.2']['itens']['serie'] and R8['8.3']['itens']['disponibilidade'], f"PNTP 8.2 e 8.3 pelos documentos: {R8['8.2']['det']}")
checa(not R8['8.5']['itens']['disponibilidade'], '8.5 sem ata de registro de preços')
db.set_cfg(B, LIC.CHAVE, {g: ['pncp'] for g in LIC.GRUPOS})
R8 = LIC.pntp(B, config.hoje())
checa(not R8['8.2']['itens']['disponibilidade'] and 'Cadastro no painel' in R8['8.2']['det'], 'avisa documentos não publicados')
db.set_cfg(B, LIC.CHAVE, None)
checa(pub.get(f"/licitacao/{xs[0]['id']}").status_code == 200 and pub.get(an[0]['url']).status_code == 200, 'licitação e documento no portal')
r = enviar(BOM, 'gravar')
checa(db.um(B, 'SELECT count(*) n FROM licitacoes WHERE ano=%s', (A0,))['n'] == 2 and db.um(B, 'SELECT count(*) n FROM licitacao_anexos a JOIN licitacoes l ON l.id=a.licitacao_id WHERE l.ano=%s', (A0,))['n'] == 2, 'importar de novo não duplica')
db.exe(B, 'DELETE FROM licitacoes WHERE ano = ANY(%s)', ([A0, A1],))
db.set_cfg(B, LIC.CHAVE_ANOS_PLANILHA, antes)
LA.TRANSPORTE = None; LA.PUBLICO = None
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
