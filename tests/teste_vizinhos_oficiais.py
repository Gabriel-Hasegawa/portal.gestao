# Topo e rodapé: só o órgão oficial de cada poder (10/12/2026). Função pura, sem banco.
import sys
from app.web import parceiros_oficiais
erros = []
def checa(c, m):
    if not c: erros.append(m)
cm = {'id': 3, 'tipo': 'legislativo', 'ibge': '3507209'}
alfa = {'id': 9, 'tipo': 'executivo', 'ibge': '3507209', 'nome': 'Prefeitura Municipal de Alfa', 'dominio': 'pmalfa.fggtech.cloud', 'hospedagem': 'gestao'}
bora = {'id': 12, 'tipo': 'executivo', 'ibge': '3507209', 'nome': 'Prefeitura Municipal de Borá', 'dominio': 'pmbora.sp.gov.br', 'hospedagem': 'no'}
outra = {'id': 14, 'tipo': 'executivo', 'ibge': '1111111', 'nome': 'Outra', 'dominio': 'outra.sp.gov.br', 'hospedagem': 'no'}
r = parceiros_oficiais(cm, [], [alfa, bora, outra])
checa([x['nome'] for x in r] == ['Prefeitura Municipal de Borá'], f'Câmara deveria ver só a Prefeitura oficial: {r}')
pm = {'id': 12, 'tipo': 'executivo', 'ibge': '3507209'}
cam = {'id': 3, 'tipo': 'legislativo', 'ibge': '3507209', 'nome': 'Câmara Municipal de Borá', 'dominio': 'cmbora.sp.gov.br', 'hospedagem': 'no'}
r = parceiros_oficiais(pm, [], [alfa, cam])
checa([x['nome'] for x in r] == ['Câmara Municipal de Borá'], f'Prefeitura não deveria ver outra Prefeitura: {r}')
r = parceiros_oficiais(cm, [], [alfa])
checa(len(r) == 1, 'única Prefeitura conhecida (mesmo de demonstração) continua aparecendo')
print('=== teste_vizinhos_oficiais ERROS', erros or 'nenhum')
