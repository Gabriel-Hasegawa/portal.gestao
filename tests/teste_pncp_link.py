# 16/12/2026: link público do PNCP (editais, não compras). Sem banco.
from app.coletores import pncp as P
erros = []
a = P._link({'numero_controle_pncp': '44544906000142-1-000534/2026', 'item_url': '/compras/44544906000142/2026/534'})
if a != 'https://pncp.gov.br/app/editais/44544906000142/2026/534': erros.append(a)
b = P._link({'item_url': '/compras/1/2026/5'})
if b != 'https://pncp.gov.br/app/editais/1/2026/5': erros.append(b)
if P._link({}) != '': erros.append('vazio')
print('ERROS:', len(erros) or 'nenhum')
for e in erros: print(' -', e)
