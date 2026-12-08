# Pedido de 08/12/2026 (PNTP 4.1 a 4.3): empenhos com subfunção, código da natureza, funcional programática e objeto,
# lidos da API do Fiorilli; busca por esses campos e medição da autoavaliação. Dados FICTÍCIOS. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto
from app.coletores import fiorilli as F
from app.coletores.comum import gravar

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
hoje = config.hoje()
bruto = {'PKEMP': '990001', 'CODIGO': '9901', 'TPEM': 'OR', 'DATAE': hoje.strftime('%d/%m/%Y 00:00:00'), 'NOMEFOR': 'FORNECEDOR TESTE CLASSIFICACAO LTDA',
         'CPFFORMATADO': '11.222.333/0001-81', 'NOMELOCAL': 'SECRETARIA', 'FUNCAONOME': 'Administração', 'PROGRAMANOME': 'Gestão', 'PROJETO_ATIVIDADE_NOME': 'Manutenção',
         'NATUREZA': 'OUTROS SERVIÇOS DE TERCEIROS - PESSOA JURÍDICA', 'FONGRUPODESC': 'TESOURO', 'SUBFUNCAO': '122', 'SUBFUNCAONOME': 'Administração Geral',
         'CATEC': '3.3.90.39.01', 'CFPRO': '04.122.1005.2060.0000', 'PRODU': 'Ref. anuidade de teste da associação fictícia.', 'EMPENHADO': '4290', 'LIQUIDADO': '3861', 'PAGO': '3861'}
L = F.linha_empenho(bruto, hoje.year)
checa(L['subfuncao'] == '122 - Administração Geral', f"subfunção: {L['subfuncao']}")
checa(L['natureza_codigo'] == '3.3.90.39.01' and L['funcional'] == '04.122.1005.2060.0000', 'código da natureza e funcional')
checa(L['objeto'] == 'Ref. anuidade de teste da associação fictícia.', 'objeto do empenho')
checa(F.linha_empenho({'PKEMP': '1', 'CODIGO': '1'}, hoje.year)['subfuncao'] == '', 'sem subfunção na fonte: vazio')
db.exe(B, "DELETE FROM empenhos WHERE chave LIKE 'emp|%%|990001%%' OR credor='FORNECEDOR TESTE CLASSIFICACAO LTDA'")
gravar(B, 'empenhos', [L])
pt = TestClient(app, base_url='http://pmbora.localhost')
t = pt.get('/transparencia/empenhos', params={'q': 'anuidade de teste'}).text
checa('FORNECEDOR TESTE CLASSIFICACAO LTDA' in t and '122 - Administração Geral' in t and '3.3.90.39.01' in t, 'portal: objeto, subfunção e natureza na lista e na busca')
checa('FORNECEDOR TESTE CLASSIFICACAO LTDA' in pt.get('/transparencia/empenhos', params={'q': '04.122.1005'}).text, 'busca pela funcional programática')
o = db.um('plataforma', "SELECT * FROM orgaos WHERE banco=%s", (B,))
R = pntp_auto.medir(o, hoje, rotas={'/_p/busca'})
checa(R['4.2']['itens']['disponibilidade'] and 'falta' not in R['4.2']['det'], f"4.2 com subfunção e natureza: {R['4.2']['det']}")
checa(R['4.3']['itens']['disponibilidade'] and R['4.3']['itens']['filtro'], f"4.3 com objeto e busca por CNPJ: {R['4.3']['det']}")
checa(R['4.1']['itens']['filtro'] and R['4.1']['link'] == '/transparencia/empenhos', '4.1 pelos empenhos, com filtro por mês')
db.exe(B, "DELETE FROM empenhos WHERE credor='FORNECEDOR TESTE CLASSIFICACAO LTDA'")
print('ERROS', erros or 'nenhum')
