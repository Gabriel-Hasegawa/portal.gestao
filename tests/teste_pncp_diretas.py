# 16/12/2026: dispensas e inexigibilidades pela API de consulta do PNCP. Só contra banco de TESTE; PNCP simulado.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import date
from app import db
from app.coletores import pncp as P
erros = []
def checa(c, n):
    if not c: erros.append(n)
def falso(fonte, url, params=None, **k):
    if 'consulta' in url:
        if params['codigoModalidadeContratacao'] == 9 and params['dataInicial'].startswith('2025'):
            return {'data': [{'numeroControlePNCP': '44544906000142-1-000007/2025', 'anoCompra': 2025, 'modalidadeNome': 'Inexigibilidade',
                              'objetoCompra': 'Show musical', 'situacaoCompraNome': 'Divulgada no PNCP', 'dataPublicacaoPncp': '2025-03-10T10:00:00',
                              'valorTotalHomologado': 50000, 'unidadeOrgao': {'nomeUnidade': 'Prefeitura'}}], 'totalPaginas': 1}
        if params['codigoModalidadeContratacao'] == 8 and params['dataInicial'].startswith('2024'):
            return {'data': [{'numeroControlePNCP': f'44544906000142-1-{n:06d}/2024', 'anoCompra': 2024, 'modalidadeNome': 'Dispensa',
                              'objetoCompra': f'Compra {n}', 'dataPublicacaoPncp': '2024-05-02T09:00:00', 'valorTotalEstimado': 100 + n} for n in range(3)], 'totalPaginas': 1}
        return {'data': [], 'totalPaginas': 0}
    return {'items': [], 'total': 0}
P.buscar = falso
L, e = P.diretas('44544906000142', date(2026, 12, 16))
checa(len(L) == 4 and not e, f'diretas lidas ({len(L)}, {e})')
x = next((i for i in L if i['modalidade'] == 'Inexigibilidade'), None)
checa(x and x['valor'] == 50000 and x['ano'] == 2025 and 'pncp.gov.br' in x['link'], f'inexigibilidade mapeada {x}')
checa(len({i['chave'] for i in L}) == 4, 'chaves únicas')
print('ERROS:', len(erros) or 'nenhum')
for e in erros: print(' -', e)
