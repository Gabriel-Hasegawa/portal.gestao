# Pedido de 04/12/2026: contratos na mesma política das licitações — aba Contratos na tela de Licitações, escolha por
# modalidade de onde a página busca (cadastro no painel, PNCP ou sistema terceiro), cadastro manual com documentos,
# página abrindo nos vigentes (demais pelo filtro), página de cada contrato e coleta dos contratos do PNCP.
# Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import date, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app import db, legis_arquivos as LA, licitacoes as L
from app.coletores import pncp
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
db.exe(PM, 'DELETE FROM contratos')
db.set_cfg(PM, L.CHAVE_CONTRATOS, {g: list(L.FONTES) for g in L.GRUPOS})  # 10/12/2026: sem escolha vale o padrão; aqui, todas as fontes
hoje = date.today()
ins = "INSERT INTO contratos (chave, fonte, ano, numero, fornecedor, objeto, modalidade, assinatura, inicio, fim, valor, link) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
db.exe(PM, ins, ('fio:c1', 'fiorilli', 2026, '010/2026', 'Fornecedor Sistema Ltda', 'Objeto sistema vigente', 'Pregão Eletrônico', hoje, hoje, hoje + timedelta(days=200), 1000, ''))
db.exe(PM, ins, ('fio:c2', 'fiorilli', 2025, '020/2025', 'Outro Fornecedor', 'Objeto sistema vencido', 'Dispensa', hoje - timedelta(days=400), hoje - timedelta(days=400), hoje - timedelta(days=30), 2000, ''))
db.exe(PM, ins, ('pncp:c1', 'pncp', 2026, '001/2026', 'Empresa PNCP SA', 'Objeto PNCP vigente', 'Pregão - Eletrônico', hoje, hoje, hoje + timedelta(days=100), 500, 'https://pncp.gov.br/app/contratos/1/2026/1'))

A = '/admin/licitacoes/contratos'
t = pm.get('/admin/licitacoes').text
checa(f'href="{A}"' in t and 'Licitações e contratos' in t, 'aba Contratos na tela de Licitações')
checa(pm.get('/admin/licitacoes/5000', follow_redirects=True).status_code == 200, 'rota da licitação continua')
t = pm.get(A).text
checa('De onde a página busca' not in t and 'aria-current="page">Contratos' in t, 'lista sem o quadro de fontes')
t = pm.get('/admin/licitacoes/fontes').text  # 11/12/2026: aba própria
checa('De onde a página busca os contratos' in t and 'name="f_pregao_eletronico_pncp"' in t and 'name="f_dispensa_fiorilli"' in t and 'id="contratos"' in t, 'quadro de fontes por modalidade')
checa('1 contrato(s), 1 vigente(s)' in t, 'contagem por fonte e modalidade')
N = A + '/novo'
checa('name="novo_arquivo_1"' in pm.get(N).text and 'Termo aditivo' in pm.get(N).text, 'formulário com documentos')
base = {'numero': '015/2026', 'ano': '2026', 'fornecedor': 'Construtora Exemplo Ltda', 'objeto': 'Reforma da escola municipal', 'modalidade': 'Concorrência Eletrônica',
        'situacao': 'Vigente', 'assinatura': hoje.isoformat(), 'inicio': hoje.isoformat(), 'fim': (hoje + timedelta(days=365)).isoformat(), 'valor': '250.000,00'}
r = pm.post(A + '/salvar', data={'csrf': tok(pm, N), **base, 'fornecedor': ''}, follow_redirects=True)
checa('informe o contratado' in r.text, 'contratado obrigatório')
r = pm.post(A + '/salvar', data={'csrf': tok(pm, N), **base, 'inicio': hoje.isoformat(), 'fim': (hoje - timedelta(days=1)).isoformat()}, follow_redirects=True)
checa('anterior ao início' in r.text, 'vigência invertida recusada')
r = pm.post(A + '/salvar', data={'csrf': tok(pm, N), **base, 'novo_tipo_1': 'Contrato', 'novo_tipo_2': 'Extrato do contrato', 'novo_link_2': 'https://diario.exemplo.test/extrato'},
            files={'novo_arquivo_1': ('contrato.pdf', PDF, 'application/pdf')}, follow_redirects=True)
x = db.um(PM, "SELECT * FROM contratos WHERE fonte='manual' AND numero='015/2026'")
checa(x and 'Contrato cadastrado' in r.text and '2 documento(s)' in r.text and str(x['valor']) == '250000.00', 'cadastro manual com documentos')
docs = L.anexos(PM, x['id'], 'contrato') if x else []
checa([d['tipo'] for d in docs] == ['Contrato', 'Extrato do contrato'] and LA.local(docs[0]['url']), 'documentos gravados na ordem')
arq = docs[0]['url'] if docs else '/x'
f = anon.get(arq)
checa(f.status_code == 200 and f.content == PDF and 'contrato' in f.headers.get('content-disposition', '').lower(), 'documento do contrato servido pelo portal')
r = pm.post(A + '/salvar', data={'csrf': tok(pm, N), **base}, follow_redirects=True)
checa('já está cadastrado' in r.text, 'duplicado recusado')
r = pm.post(A + '/salvar', data={'csrf': tok(pm, N), **base, 'numero': '016/2026', 'situacao': 'Rescindido', 'objeto': 'Contrato rescindido de limpeza'}, follow_redirects=True)
checa('Contrato cadastrado' in r.text, 'cadastro rescindido')

# sem escolha: todas as fontes, abrindo nos vigentes
p = anon.get('/transparencia/contratos').text
checa('Reforma da escola municipal' in p and 'Objeto sistema vigente' in p and 'Objeto PNCP vigente' in p, 'vigentes das três fontes')
checa('Objeto sistema vencido' not in p and 'Contrato rescindido de limpeza' not in p, 'encerrados fora da abertura')
checa('contrato(s) vigente(s)' in p and f'href="/contrato/{x["id"]}">Documentos' in p and 'PNCP ↗' in p and 'name="situacao"' in p, 'contagem, filtro e links')
p = anon.get('/transparencia/contratos?situacao=todas').text
checa('Objeto sistema vencido' in p and 'Contrato rescindido de limpeza' in p, 'todos pelo filtro')
p = anon.get('/transparencia/contratos?situacao=encerrados').text
checa('Objeto sistema vencido' in p and 'Reforma da escola municipal' not in p, 'encerrados pelo filtro')
d = anon.get(f"/contrato/{x['id']}").text
checa('Contrato nº 015/2026' in d and 'Construtora Exemplo Ltda' in d and arq in d and 'Vigente' in d and 'Extrato do contrato' in d, 'página do contrato com documentos')
pid = db.um(PM, "SELECT id FROM contratos WHERE chave='pncp:c1'")['id']
checa('Ver no PNCP' in anon.get(f'/contrato/{pid}').text, 'contrato do PNCP com link')

# fontes por modalidade: pregão só do PNCP; dispensa do sistema; concorrência do cadastro
r = pm.post(A + '/publicar', data={'csrf': tok(pm, A), 'f_pregao_eletronico_pncp': '1', 'f_dispensa_fiorilli': '1', 'f_concorrencia_eletronica_manual': '1'}, follow_redirects=True)
pub = L.publicadas(PM, L.CHAVE_CONTRATOS)
checa('Escolha salva' in r.text and pub['pregao_eletronico'] == ['pncp'] and pub['dispensa'] == ['fiorilli'], 'escolha por modalidade salva')
checa(L.publicadas(PM) != pub, 'escolha dos contratos separada da das licitações')
p = anon.get('/transparencia/contratos?situacao=todas').text
checa('Objeto PNCP vigente' in p and 'Objeto sistema vigente' not in p and 'Objeto sistema vencido' in p and 'Reforma da escola municipal' in p, 'cada modalidade da sua fonte')
fio = db.um(PM, "SELECT id FROM contratos WHERE chave='fio:c1'")['id']
checa(anon.get(f'/contrato/{fio}').status_code == 404, 'contrato de fonte não publicada: 404')
j = anon.get('/dados/contratos.json?situacao=todas').json()
checa(j['total_registros'] == 4 and 'link' in j['registros'][0], 'JSON segue a escolha')
r = pm.post(A + '/publicar', data={'csrf': tok(pm, A)}, follow_redirects=True)
checa('ao menos uma fonte' in r.text, 'escolha vazia recusada')
# aviso quando a modalidade não busca o cadastro
U = f"{A}/{x['id']}"
r = pm.post(A + '/salvar', data={'csrf': tok(pm, U), 'id': x['id'], **base, 'modalidade': 'Pregão Eletrônico', f"remover_anexo_{docs[1]['id']}": '1'}, follow_redirects=True)
checa('Contrato salvo' in r.text and 'não busca o cadastro' in r.text and len(L.anexos(PM, x['id'], 'contrato')) == 1, 'edição: aviso e remoção de documento')
r = pm.post(A + '/apagar', data={'csrf': tok(pm, U), 'id': x['id']}, follow_redirects=True)
checa('apagado' in r.text and anon.get(arq).status_code == 404, 'apagar tira os documentos')
checa('não se editam aqui' in pm.get(f'{A}/{fio}', follow_redirects=True).text, 'sistema terceiro não se edita no painel')
# licitações continuam com o filtro próprio
checa('licitação(ões) em aberto' in anon.get('/transparencia/licitacoes').text or 'Nenhuma licitação em aberto' in anon.get('/transparencia/licitacoes').text, 'licitações: filtro em aberto intacto')
# coletor do PNCP: linha de contrato
l = pncp.linha_contrato({'numero_controle_pncp': '44544906000142-2-000045/2026', 'ano': '2026', 'numero_contrato_empenho': '001/2026', 'fornecedor_nome': 'A & D EVENTOS LTDA',
                         'description': 'Serviços de personal trainer', 'modalidade_licitacao_nome': 'Pregão - Eletrônico', 'data_assinatura': '2026-01-23',
                         'data_inicio_vigencia': '2026-01-23', 'data_fim_vigencia': '2027-01-23', 'valor_global': 86400.0, 'cancelado': False, 'item_url': '/contratos/44544906000142/2026/45'})
checa(l['numero'] == '001/2026' and l['fornecedor'] == 'A & D EVENTOS LTDA' and l['fim'] == date(2027, 1, 23) and float(l['valor']) == 86400.0
      and l['link'] == 'https://pncp.gov.br/app/contratos/44544906000142/2026/45' and l['situacao'] == '', 'linha de contrato do PNCP')
db.exe(PM, 'DELETE FROM contratos'); db.exe(PM, 'DELETE FROM config WHERE chave=%s', (L.CHAVE_CONTRATOS,))
print('ERROS:', erros if erros else 'nenhum')
