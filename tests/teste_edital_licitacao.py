# Pedido de 07/12/2026: na página da licitação, caminho para baixar o edital — o link da fonte (PNCP ou consulta de
# licitações do sistema de compras) e, sem ele, o portal de transparência da contratada cadastrado em Sistemas externos.
# Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import date
from fastapi.testclient import TestClient
from app.main import app
from app import db, sistemas as SIS, licitacoes as L
from app.coletores import fiorilli as F

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = 'bd_pm_bora'
anon = TestClient(app, base_url='http://pmbora.localhost')
# consulta de licitações: a base vem com /versaoJson minúsculo ou /VersaoJson
checa(F.consulta_licitacoes({'base': 'https://x.exemplo.test/transparencia/versaoJson/'}) == 'https://x.exemplo.test/transparencia/InformacoesLicitacoes.aspx', 'consulta: versaoJson minúsculo')
checa(F.consulta_licitacoes({'base': 'https://x.exemplo.test/transparencia/VersaoJson'}) == 'https://x.exemplo.test/transparencia/InformacoesLicitacoes.aspx', 'consulta: VersaoJson')
checa(F.consulta_licitacoes({'base': 'http://x.exemplo.test/transparencia/versaoJson/'}) == '', 'consulta: sem https, sem link')

db.exe(PM, 'DELETE FROM licitacoes')
db.set_cfg(PM, L.CHAVE, {g: list(L.FONTES) for g in L.GRUPOS})  # 11/12/2026: sem escolha o padrão já não mostra tudo; aqui, todas as fontes
ins = "INSERT INTO licitacoes (chave, fonte, ano, numero, modalidade, objeto, situacao, data, valor, link) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id"
hoje = date.today()
sem = db.um(PM, ins, ('fio:l1', 'fiorilli', hoje.year, '000539/26', 'Pregão Eletrônico', 'Objeto sem link', 'Homologada', hoje, 100, ''))['id']
com = db.um(PM, ins, ('fio:l2', 'fiorilli', hoje.year, '000540/26', 'Pregão Eletrônico', 'Objeto com link', 'Homologada', hoje, 100, 'https://x.exemplo.test/transparencia/InformacoesLicitacoes.aspx'))['id']
pn = db.um(PM, ins, ('pncp:l3', 'pncp', hoje.year, '1-000530/2026', 'Pregão Eletrônico', 'Objeto PNCP', 'Divulgada no PNCP', hoje, 100, 'https://pncp.gov.br/app/compras/1/2026/530'))['id']

db.set_cfg(PM, SIS.CHAVE, {})
t = anon.get(f'/licitacao/{sem}').text
checa('Nenhum documento publicado ainda' in t, 'sem link e sem sistema externo: aviso')
db.set_cfg(PM, SIS.CHAVE, {'transparencia': {'url': 'https://transp.exemplo.test/portal', 'empresa': 'Empresa Exemplo'}})
t = anon.get(f'/licitacao/{sem}').text
checa('href="https://transp.exemplo.test/portal"' in t and 'Edital e documentos' in t, 'sem link: leva ao portal da contratada')
checa('mantido por Empresa Exemplo' in t and '000539/26' in t, 'sem link: diz onde e o processo a procurar')
t = anon.get(f'/licitacao/{com}').text
checa('href="https://x.exemplo.test/transparencia/InformacoesLicitacoes.aspx"' in t and 'consulta de licitações do sistema de compras' in t, 'com link: consulta do sistema')
t = anon.get(f'/licitacao/{pn}').text
checa('Baixar edital no PNCP' in t and 'href="https://pncp.gov.br/app/compras/1/2026/530"' in t, 'PNCP: botão do edital')
# origem da informação (07/12/2026): lista e página dizem se veio do portal próprio, do PNCP ou da empresa terceirizada
man = db.um(PM, ins, ('man:l4', 'manual', hoje.year, '012/2026', 'Pregão Eletrônico', 'Objeto cadastrado', 'Em andamento', hoje, 100, ''))['id']
t = anon.get('/transparencia/licitacoes?situacao=todas').text
checa('fonte-propria" title="Cadastro da Prefeitura">Prefeitura</span>' in t and 'fonte-fiorilli' in t and '>Fiorilli</span>' in t and '>PNCP</span>' in t, 'lista: coluna fonte com a origem')
checa('Origem da informação' in anon.get(f'/licitacao/{man}').text and 'Prefeitura (cadastro no portal)' in anon.get(f'/licitacao/{man}').text, 'página: origem portal próprio')
checa('Fiorilli (empresa terceirizada)' in anon.get(f'/licitacao/{sem}').text, 'página: origem empresa terceirizada')
checa('PNCP (Portal Nacional' in anon.get(f'/licitacao/{pn}').text, 'página: origem PNCP')
# backfill: a coleta preenche o link dos registros antigos da Fiorilli
db.exe(PM, "UPDATE licitacoes SET link=%s WHERE fonte=%s AND coalesce(link, '')=''", ('https://x.exemplo.test/transparencia/InformacoesLicitacoes.aspx', 'fiorilli'))
checa(db.um(PM, "SELECT count(*) n FROM licitacoes WHERE fonte='fiorilli' AND coalesce(link,'')=''")['n'] == 0, 'backfill do link')
db.exe(PM, 'DELETE FROM licitacoes')
db.set_cfg(PM, SIS.CHAVE, {})
print('ERROS:', len(erros) or 'nenhum')
for e in erros:
    print(' -', e)
