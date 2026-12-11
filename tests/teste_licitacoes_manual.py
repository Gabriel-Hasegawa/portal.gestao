# Pedidos de 04/12/2026: cadastro manual de licitações no painel com os documentos de cada fase, escolha por modalidade
# das fontes publicadas (manual, PNCP ou sistema terceiro), página abrindo nas em aberto (demais pelo filtro), página de
# cada licitação e ano real / prazo de propostas do sistema de compras. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app import db, legis_arquivos as LA, licitacoes as L
from app.coletores import pncp, fiorilli
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n' + b'x' * 2000
PDF2 = PDF + b'homologacao'
db.exe(PM, 'DELETE FROM licitacoes')
db.set_cfg(PM, L.CHAVE, {g: list(L.FONTES) for g in L.GRUPOS})  # 10/12/2026: sem escolha vale o padrão; aqui, todas as fontes
agora = datetime.now()
ins = "INSERT INTO licitacoes (chave, fonte, ano, numero, modalidade, objeto, situacao, data, valor, encerramento, link) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
db.exe(PM, ins, ('pncp:1', 'pncp', 2026, 'P-ABERTA', 'Pregão - Eletrônico', 'Objeto PNCP aberto', 'Divulgada no PNCP', agora.date(), 1000, agora + timedelta(days=5), 'https://pncp.gov.br/app/editais/1'))
db.exe(PM, ins, ('pncp:2', 'pncp', 2026, 'P-VENCIDA', 'Pregão - Eletrônico', 'Objeto PNCP vencido', 'Divulgada no PNCP', agora.date(), 2000, agora - timedelta(days=5), ''))
db.exe(PM, ins, ('fio:1', 'fiorilli', 2026, '000407/25', 'Pregão Eletrônico', 'Objeto sistema em andamento', 'Em Andamento', None, 100000000, None, 'https://sistema.exemplo.test/transparencia/InformacoesLicitacoes.aspx'))
db.exe(PM, ins, ('fio:2', 'fiorilli', 2026, '000010/26', 'Dispensa', 'Objeto sistema homologado', 'Homologada', '2026-02-01', 500, None, ''))

t = pm.get('/admin/licitacoes').text
checa('Cadastrar licitação' in t and 'href="/admin/licitacoes"' in pm.get('/admin/').text, 'tela e item do menu')
t = pm.get('/admin/licitacoes/fontes').text  # 11/12/2026: aba própria
checa('De onde a página busca as licitações' in t and 'aria-current="page">De onde vêm os dados' in t and 'name="f_pregao_eletronico_pncp"' in t and 'name="f_dispensa_fiorilli"' in t and 'Sistema terceiro (Fiorilli)' in t, 'quadro de fontes por modalidade')
N = '/admin/licitacoes/nova'
fim = (agora + timedelta(days=10)).strftime('%Y-%m-%dT%H:%M')
checa('name="novo_arquivo_1"' in pm.get(N).text and 'Extrato do contrato' in pm.get(N).text, 'formulário com documentos por fase')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Pregão Eletrônico', 'numero': '012/2026', 'ano': '2026', 'situacao': 'Aberta',
            'objeto': 'Aquisição de merenda escolar', 'data': agora.date().isoformat(), 'encerramento': fim, 'valor': '125.000,50',
            'novo_tipo_1': 'Edital', 'novo_data_1': agora.date().isoformat(), 'novo_tipo_2': 'Retificação / errata', 'novo_link_2': 'https://compras.exemplo.test/ret1', 'novo_titulo_2': 'Retificação nº 1'},
            files={'novo_arquivo_1': ('edital.pdf', PDF, 'application/pdf')}, follow_redirects=True)
x = db.um(PM, "SELECT * FROM licitacoes WHERE fonte='manual' AND numero='012/2026'")
checa(x and 'Licitação cadastrada' in r.text and '2 documento(s)' in r.text and str(x['valor']) == '125000.50' and x['encerramento'], 'cadastro manual com documentos')
docs = L.anexos(PM, x['id']) if x else []
checa([d['tipo'] for d in docs] == ['Edital', 'Retificação / errata'] and LA.local(docs[0]['url']) and docs[0]['tamanho'] == len(PDF), 'documentos gravados')
edital = docs[0]['url'] if docs else '/x'
f = anon.get(edital)
checa(f.status_code == 200 and f.content == PDF and 'Edital' in f.headers.get('content-disposition', ''), 'edital servido pelo portal')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Concorrência Eletrônica', 'numero': '003/2025', 'ano': '2025', 'situacao': 'Homologada',
            'objeto': 'Construção da creche', 'valor': '5204460,34', 'novo_tipo_1': 'Edital', 'novo_link_1': 'https://compras.exemplo.test/edital/3'}, follow_redirects=True)
checa('Licitação cadastrada' in r.text, 'cadastro manual encerrado com link')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Pregão Eletrônico', 'numero': '012/2026', 'ano': '2026', 'situacao': 'Aberta', 'objeto': 'Outra coisa'}, follow_redirects=True)
checa('já está cadastrada' in r.text, 'duplicado recusado')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Dispensa', 'numero': '9/2026', 'ano': '2026', 'situacao': 'Aberta', 'objeto': 'Objeto qualquer', 'valor': 'abc'}, follow_redirects=True)
checa('valor estimado inválido' in r.text, 'valor inválido recusado')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Dispensa', 'numero': '9/2026', 'ano': '2026', 'situacao': 'Aberta', 'objeto': 'Objeto qualquer', 'novo_tipo_1': 'Edital', 'novo_link_1': 'javascript:alert(1)'}, follow_redirects=True)
checa('link do documento' in r.text, 'link perigoso recusado')
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, N), 'modalidade': 'Dispensa', 'numero': '9/2026', 'ano': '2026', 'situacao': 'Aberta', 'objeto': 'Objeto qualquer', 'novo_link_1': 'https://x.exemplo.test/a'}, follow_redirects=True)
checa('escolha o tipo' in r.text and not db.um(PM, "SELECT 1 x FROM licitacoes WHERE numero='9/2026'"), 'documento sem tipo recusado')

# sem escolha: todas as fontes, abrindo nas em aberto
p = anon.get('/transparencia/licitacoes?situacao=abertas').text
checa('Aquisição de merenda escolar' in p and 'Objeto PNCP aberto' in p and 'Objeto sistema em andamento' in p, 'em aberto das três fontes')
checa('Objeto PNCP vencido' not in p and 'Objeto sistema homologado' not in p and 'Construção da creche' not in p, 'encerradas fora da abertura')
checa('licitação(ões) em aberto' in p and 'name="situacao"' in p and f'href="/licitacao/{x["id"]}">Documentos' in p and 'PNCP ↗' in p and 'Sistema ↗' in p, 'contagem, filtro e links de cada linha')
p = anon.get('/transparencia/licitacoes?situacao=todas').text
checa('Construção da creche' in p and 'Objeto PNCP vencido' in p and 'Objeto sistema homologado' in p, 'todas pelo filtro')
p = anon.get('/transparencia/licitacoes?situacao=encerradas').text
checa('Construção da creche' in p and 'Aquisição de merenda escolar' not in p, 'encerradas pelo filtro')
p = anon.get('/transparencia/licitacoes?situacao=todas&ano=2025').text
checa('Objeto sistema em andamento' in p and 'Construção da creche' in p and 'Objeto sistema homologado' not in p, 'ano do processo pelo número')
# página da licitação
d = anon.get(f"/licitacao/{x['id']}").text
checa('Pregão Eletrônico nº 012/2026' in d and 'Retificação nº 1' in d and edital in d and 'Em aberto' in d and d[d.index('h-docs'):].index('Edital') < d[d.index('h-docs'):].index('Retificação'), 'página da licitação com documentos')  # 11/12/2026: ordem das fases no quadro de documentos (a linha do tempo vem antes)
fio = db.um(PM, "SELECT id FROM licitacoes WHERE chave='fio:1'")['id']
d = anon.get(f'/licitacao/{fio}').text
checa('Edital e documentos' in d and '2025' in d, 'processo do sistema com link e ano')

# fontes por modalidade: pregão do PNCP e do cadastro; dispensa do sistema; concorrência só do cadastro
U0 = '/admin/licitacoes/fontes'
r = pm.post('/admin/licitacoes/publicar', data={'csrf': tok(pm, U0), 'f_pregao_eletronico_manual': '1', 'f_pregao_eletronico_pncp': '1', 'f_dispensa_fiorilli': '1', 'f_concorrencia_eletronica_manual': '1'}, follow_redirects=True)
pub = L.publicadas(PM)
checa('Escolha salva' in r.text and pub['pregao_eletronico'] == ['manual', 'pncp'] and pub['dispensa'] == ['fiorilli'] and pub['inexigibilidade'] == [], 'escolha por modalidade salva')
p = anon.get('/transparencia/licitacoes?situacao=todas').text
checa('Objeto sistema em andamento' not in p and 'Objeto sistema homologado' in p and 'Objeto PNCP vencido' in p and 'Construção da creche' in p, 'cada modalidade da sua fonte')
checa('5.332.960,84' in p, 'total sem dupla contagem')
checa(anon.get(f'/licitacao/{fio}').status_code == 404, 'processo de fonte não publicada: 404')
p = anon.get('/transparencia/licitacoes?situacao=todas&fonte=pncp').text
checa('Objeto PNCP aberto' in p and 'Construção da creche' not in p, 'filtro por fonte')
c = anon.get('/transparencia/licitacoes.csv?situacao=abertas').text
checa('Aquisição de merenda escolar' in c and 'Construção da creche' not in c and 'Objeto sistema' not in c, 'CSV segue o padrão (em aberto)')
j = anon.get('/dados/licitacoes.json?situacao=todas').json()
checa(j['total_registros'] == 5 and j['filtros'].get('situacao') == 'todas', 'JSON com o filtro')
checa('2 em aberto' in anon.get('/').text, 'página inicial: em aberto')
r = pm.post('/admin/licitacoes/publicar', data={'csrf': tok(pm, U0)}, follow_redirects=True)
checa('ao menos uma fonte' in r.text, 'escolha vazia recusada')
db.set_cfg(PM, L.CHAVE, ['manual', 'pncp'])  # escolha antiga (lista) continua valendo para todas as modalidades
checa(L.publicadas(PM)['dispensa'] == ['manual', 'pncp'], 'escolha antiga aceita')

# edição: mantém documentos, inclui homologação, remove a retificação
pm.post('/admin/licitacoes/publicar', data={'csrf': tok(pm, U0), **{f'f_{g}_manual': '1' for g in L.GRUPOS}})
U = f"/admin/licitacoes/{x['id']}"
ret = docs[1]['id']
r = pm.post('/admin/licitacoes/salvar', data={'csrf': tok(pm, U), 'id': x['id'], 'modalidade': 'Pregão Eletrônico', 'numero': '012/2026', 'ano': '2026', 'situacao': 'Homologada',
            'objeto': 'Aquisição de merenda escolar', 'encerramento': fim, 'valor': '125000,50', 'novo_tipo_1': 'Homologação', f'remover_anexo_{ret}': '1'},
            files={'novo_arquivo_1': ('homol.pdf', PDF2, 'application/pdf')}, follow_redirects=True)
docs = L.anexos(PM, x['id'])
checa('Licitação salva' in r.text and [d['tipo'] for d in docs] == ['Edital', 'Homologação'], 'edição: inclui e remove documentos')
p = anon.get('/transparencia/licitacoes?situacao=abertas').text
checa('Nenhuma licitação em aberto no momento' in p and 'situacao=todas' in p, 'aviso sem licitação em aberto')
checa('Nenhuma em aberto' in anon.get('/').text, 'página inicial sem licitação em aberto')
arqs = [d['url'] for d in docs if LA.local(d['url'])]
r = pm.post('/admin/licitacoes/apagar', data={'csrf': tok(pm, U), 'id': x['id']}, follow_redirects=True)
checa('apagada' in r.text and len(arqs) == 2 and all(anon.get(a).status_code == 404 for a in arqs) and not db.um(PM, 'SELECT 1 x FROM licitacao_anexos WHERE licitacao_id=%s', (x['id'],)), 'apagar tira os documentos')
checa(pm.get(f"/admin/licitacoes/{fio}", follow_redirects=True).text.count('não se editam aqui') == 1, 'sistema terceiro não se edita no painel')
# coletores: prazo de propostas (PNCP e Fiorilli) e link da consulta do sistema
checa(pncp._quando('2026-10-30T09:00') == datetime(2026, 10, 30, 9, 0) and pncp._quando('') is None and pncp._quando('x') is None, 'prazo de propostas do PNCP')
ab, en = fiorilli.prazo_licitacao({'DTENV': '07/04/2026 00:00:00', 'HORENV': '09:00', 'DTPROPOSTAFIM': '07/04/2026 00:00:00'})
ab2, en2 = fiorilli.prazo_licitacao({'DTENV': '', 'HORENV': '', 'DTPROPOSTAFIM': '10/04/2026 00:00:00'})
checa(ab == en == datetime(2026, 4, 7, 9, 0) and ab2 is None and en2 == datetime(2026, 4, 10, 23, 59), 'prazo de propostas do sistema')
checa(fiorilli.consulta_licitacoes({'base': 'https://x.dcfiorilli.com.br:879/transparencia/VersaoJson/'}) == 'https://x.dcfiorilli.com.br:879/transparencia/InformacoesLicitacoes.aspx', 'link da consulta do sistema')
checa(L.grupo('PREGÃO ELETRÔNICO') == 'pregao_eletronico' and L.grupo('Pregão') == 'pregao_presencial' and L.grupo('Concorrência - Eletrônica') == 'concorrencia_eletronica' and L.grupo('Dispensa Eletrônica') == 'dispensa_eletronica' and L.grupo('') == 'outras', 'grupos de modalidade')
db.exe(PM, 'DELETE FROM licitacoes'); db.exe(PM, 'DELETE FROM config WHERE chave=%s', (L.CHAVE,))
print('ERROS:', erros if erros else 'nenhum')
