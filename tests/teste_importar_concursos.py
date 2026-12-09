# Concursos por planilha (Dados antigos → Planilha, modelo concursos.csv), 09/12/2026. Dados FICTÍCIOS. Só contra banco de TESTE:
#   PYTHONPATH=. python tests/teste_importar_concursos.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, provision, pntp_auto, concursos as CC, legis_arquivos as LA, importar
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'"); B = PM['banco']
provision.aplicar(B, provision.MIG_ORGAO)
db.exe(B, 'DELETE FROM concursos')
ANO = config.hoje().year
adm = TestClient(app, base_url='http://pmbora.localhost'); entrar(adm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
PDF = b'%PDF-1.4\n' + b'1' * 200
LA.TRANSPORTE = httpx.MockTransport(lambda req: httpx.Response(200, content=PDF, headers={'content-type': 'application/pdf'}) if req.url.path.endswith('.pdf') else httpx.Response(404))
LA.PUBLICO = lambda h: True; CC.PAUSA = 0
L = '/admin/importar'
checa('concursos.csv' in adm.get(L).text, 'modelo concursos na tela da Prefeitura')
CAB = 'tipo;numero;ano;titulo;situacao;ato_tipo;ato_titulo;ato_data;link;texto\n'
BOM = f'''Concurso público;1;{ANO - 1};;Homologado;Edital de abertura;Edital normativo de abertura;10/01/{ANO - 1};https://site.exemplo.gov.br/editais/abertura%20n%C2%BA%201.pdf;
Concurso público;1;{ANO - 1};;;;Edital de classificação final;10/03/{ANO - 1} 14:30;https://site.exemplo.gov.br/editais/classif.pdf;
Concurso público;1;{ANO - 1};;;Convocação e nomeação;Convocação da candidata (exemplo);20/03/{ANO - 1};;A Prefeitura convoca a candidata aprovada (exemplo).
Processo seletivo;2;{ANO};;;;Edital do processo seletivo;05/02/{ANO};https://site.exemplo.gov.br/editais/ps.pdf;
Outra seleção pública;;{ANO - 2};Classificação de docentes {ANO - 2};Encerrado;Resultado e classificação;Listagem classificatória;;https://site.exemplo.gov.br/editais/doc.pdf;
'''
def enviar(txt, acao, nome='concursos.csv'):
    return adm.post(L, data={'csrf': tok(adm, L), 'modelo': 'concursos', 'acao': acao}, files={'arquivo': (nome, (CAB + txt).encode('utf-8'), 'text/csv')}, follow_redirects=True)
r = enviar(BOM, 'simular')
checa('5 válidas' in r.text and 'simulação: nada gravado' in r.text and not db.um(B, 'SELECT 1 x FROM concursos'), f'simulação não grava')
RUIM = BOM + f'''Concurso público;1;{ANO - 1};;;;Ato sem nada;01/04/{ANO - 1};;
Processo seletivo;x;{ANO};;;;Edital;;https://site.exemplo.gov.br/a.pdf;
Concurso público;1;{ANO - 1};;Aberto demais;;Edital;;https://site.exemplo.gov.br/b.pdf;
Concurso público;1;{ANO - 1};;;;Edital;31/02/{ANO - 1};http://site.exemplo.gov.br/c.pdf;
Concurso público;1;{ANO - 1};;;;Lista com 123.456.789-09;;https://site.exemplo.gov.br/d.pdf;
;1;{ANO};;;;Sem tipo;;https://site.exemplo.gov.br/e.pdf;
'''
r = enviar(RUIM, 'gravar')
checa('0 gravadas' in r.text and r.text.count('<tr><td>') >= 6 and not db.um(B, 'SELECT 1 x FROM concursos'), 'com erro nada é gravado; erros por linha')
for m in ('link do documento ou o texto', 'numero deve ser', 'situacao desconhecida', 'ato_data inválida', 'CPF', 'tipo vazio'):
    checa(m in r.text, f'erro explicado: {m}')
r = enviar(BOM, 'gravar')
checa('5 gravadas' in r.text and 'baixado(s) para o portal' in r.text and 'Concursos e seleções</a>' in r.text, 'gravado e documentos baixados')
xs = {x['titulo']: x for x in CC.lista(B)}
checa(set(xs) == {f'Concurso Público nº 01/{ANO - 1}', f'Processo Seletivo nº 02/{ANO}', f'Classificação de docentes {ANO - 2}'}, f'3 concursos: {list(xs)}')
cp = CC.um(B, xs[f'Concurso Público nº 01/{ANO - 1}']['id'])
checa(cp['situacao'] == 'Homologado' and len(cp['atos']) == 3, 'concurso com 3 atos e situação')
checa(sorted(a['tipo'] for a in cp['atos']) == ['Convocação e nomeação', 'Edital de abertura', 'Resultado e classificação'], 'tipo do ato deduzido do título quando vazio')
checa(all(a['url'].startswith(LA.PREFIXO) for a in cp['atos'] if not a['texto']) and not db.um(B, 'SELECT 1 x FROM concurso_atos WHERE baixar'), 'documentos no repositório do portal')
checa(any(a['data'] and a['data'].hour == 14 for a in cp['atos']), 'data com hora')
med = pntp_auto.medir(PM, config.hoje())
checa(med['6.6']['itens']['disponibilidade'] and med['6.7']['itens']['disponibilidade'], 'PNTP 6.6 e 6.7 pela planilha')
r = enviar(BOM, 'gravar')
checa(db.um(B, 'SELECT count(*) n FROM concurso_atos')['n'] == 5 and len(CC.lista(B)) == 3, 'importar de novo não duplica')
checa('concursos.csv' in TestClient(app, base_url='http://cmbora.localhost').get('/').text or 'concursos' in importar.modelos_do('legislativo'), 'Câmara também tem o modelo')
db.exe(B, 'DELETE FROM concursos')
LA.TRANSPORTE = None; LA.PUBLICO = None
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
