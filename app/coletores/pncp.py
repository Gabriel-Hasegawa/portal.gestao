"""Coletor do PNCP (Portal Nacional de Contratações Públicas): editais e contratações do município.

Parâmetros (fonte='pncp'): ibge (código do município), cnpj (opcional: só publicações deste órgão), paginas_max.
Filtra por município porque o filtro por CNPJ do órgão não retorna resultados (FONTES-DADOS.md)."""
import re
from datetime import datetime
from .comum import buscar, num, data_br, txt, chave, gravar

FONTE = 'pncp'
API = 'https://pncp.gov.br/api/search/'

def _quando(v):
    """'2026-10-30T09:00' → datetime (horário de Brasília, como o PNCP informa)."""
    try:
        return datetime.fromisoformat(str(v)[:16]) if v else None
    except ValueError:
        return None

def _link(i):
    """16/12/2026: a busca devolve item_url '/compras/...', mas a página pública do PNCP é '/app/editais/...' (a outra dá 404)."""
    from .. import licitacoes as LIC
    lk = LIC.pncp_link(i.get('numero_controle_pncp'))
    if lk:
        return lk
    u = i.get('item_url') or ''
    return ('https://pncp.gov.br/app' + u.replace('/compras/', '/editais/', 1)) if u else ''


CONSULTA = 'https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao'
DIRETAS = {8: 'Dispensa', 9: 'Inexigibilidade'}


def diretas(cnpj, hoje=None, desde=2023):
    """16/12/2026: dispensas e inexigibilidades do órgão pela API de consulta do PNCP, ano a ano. A busca do site
    (tipos_documento=edital) só devolve parte delas: em Borá, 83 de cerca de 1.500 de 2024 a 2026."""
    from datetime import date
    hoje = hoje or date.today()
    L, erros = [], []
    for cod, nome in DIRETAS.items():
        for ano in range(desde, hoje.year + 1):
            pagina = 1
            while pagina <= 80:
                try:
                    d = buscar(FONTE, CONSULTA, {'dataInicial': f'{ano}0101', 'dataFinal': min(f'{ano}1231', hoje.strftime('%Y%m%d')),
                                                 'codigoModalidadeContratacao': cod, 'cnpj': cnpj, 'pagina': pagina, 'tamanhoPagina': 50}, tentativas=6)
                except Exception as e:
                    erros.append(f'{nome} {ano} p.{pagina}: {type(e).__name__}')
                    break
                itens = (d or {}).get('data') or [] if isinstance(d, dict) else []
                for i in itens:
                    nc = i.get('numeroControlePNCP') or ''
                    dt = data_br(i.get('dataPublicacaoPncp'))
                    uo = i.get('unidadeOrgao') or {}
                    L.append({'chave': chave('pncp', nc), 'fonte': FONTE, 'ano': int(i.get('anoCompra') or (dt.year if dt else 0)),
                              'numero': txt(nc, 60), 'modalidade': txt(i.get('modalidadeNome') or nome, 60),
                              'objeto': txt(i.get('objetoCompra'), 800), 'situacao': txt(i.get('situacaoCompraNome'), 60), 'data': dt,
                              'abertura': _quando(i.get('dataAberturaProposta')), 'encerramento': _quando(i.get('dataEncerramentoProposta')),
                              'valor': next((num(i.get(k)) for k in ('valorTotalHomologado', 'valorTotalEstimado') if i.get(k) is not None), None),
                              'unidade': txt(uo.get('nomeUnidade'), 200), 'link': _link({'numero_controle_pncp': nc})})
                if len(itens) < 50 or pagina >= int((d or {}).get('totalPaginas') or 1):
                    break
                pagina += 1
    return L, erros


def coletar(orgao, p, hoje=None):
    cnpj = re.sub(r'\D', '', p.get('cnpj', ''))
    L, pagina, total, erro = [], 1, None, None
    while pagina <= int(p.get('paginas_max', 60)):
        try:  # a API do PNCP derruba conexões com frequência: mais tentativas, e o que já chegou é aproveitado
            d = buscar(FONTE, API, {'tipos_documento': 'edital', 'municipios': p['ibge'], 'status': 'todos', 'ordenacao': '-data', 'pagina': pagina, 'tam_pagina': 50}, tentativas=6)
        except Exception as e:
            # 16/12/2026: a busca do site cai com frequência; as dispensas e inexigibilidades vêm da API de consulta mesmo assim
            erro = f'parcial: parou na página {pagina} ({type(e).__name__})'
            break
        itens = d.get('items', []) if isinstance(d, dict) else []
        total = d.get('total') if isinstance(d, dict) else total
        for i in itens:
            if cnpj and re.sub(r'\D', '', str(i.get('orgao_cnpj', ''))) != cnpj:
                continue
            dt = data_br(i.get('data_publicacao_pncp'))
            L.append({'chave': chave('pncp', i.get('numero_controle_pncp') or i.get('id')), 'fonte': FONTE, 'ano': int(i.get('ano') or (dt.year if dt else 0)),
                      'numero': txt(i.get('numero_controle_pncp'), 60), 'modalidade': txt(i.get('modalidade_licitacao_nome'), 60),
                      'objeto': txt(i.get('description') or i.get('title'), 800), 'situacao': txt('Cancelada' if i.get('cancelado') else i.get('situacao_nome'), 60), 'data': dt,
                      'abertura': _quando(i.get('data_inicio_vigencia')), 'encerramento': _quando(i.get('data_fim_vigencia')),
                      'valor': next((num(i.get(k)) for k in ('valor_global', 'valor_total_homologado', 'valor_total_estimado') if i.get(k) is not None), None),  # valor_global vem vazio na busca: usa o homologado ou o estimado
                      'unidade': txt(i.get('unidade_nome'), 200),
                      'link': _link(i)})
        if not itens or len(itens) < 50:
            break
        pagina += 1
    erro_d = None
    try:  # 16/12/2026: dispensas e inexigibilidades que a busca não traz
        from .. import contratacoes as _CT
        cd = cnpj or re.sub(r'\D', '', _CT.cnpj(orgao['banco']) or '')
        if cd:
            D, ed = diretas(cd, hoje)
            ja = {x['chave'] for x in L}
            L += [x for x in D if x['chave'] not in ja]
            erro_d = ('diretas: ' + '; '.join(ed[:3])) if ed else None
    except Exception as e:
        erro_d = f'diretas: {type(e).__name__}'
    if erro_d:
        erro = f'{erro} · {erro_d}' if erro else erro_d
    from .. import licitacoes as LIC
    L = LIC.fora_da_planilha(orgao['banco'], L)  # 09/12/2026: anos da planilha ficam fora, menos as modalidades buscadas do PNCP (16/12/2026)
    n = gravar(orgao['banco'], 'licitacoes', L)
    out = [('licitacoes_pncp', True, n, f'{n} publicações do órgão ({total} no município)' + (f' · {erro}' if erro else ''))]
    try:  # 04/12/2026: contratos do órgão no PNCP, para a página de contratos poder buscar deles (escolha no painel)
        nc, tc, ec = contratos(orgao, p, cnpj)
        out.append(('contratos_pncp', True, nc, f'{nc} contratos do órgão ({tc} no município)' + (f' · {ec}' if ec else '')))
    except Exception as e:
        out.append(('contratos_pncp', False, 0, f'{type(e).__name__}: {e}'[:300]))
    return out

def linha_contrato(i):
    """Item da busca do PNCP (tipos_documento=contrato) → linha da tabela contratos."""
    ass = data_br(i.get('data_assinatura'))
    return {'chave': chave('pncp-contrato', i.get('numero_controle_pncp') or i.get('id')), 'fonte': FONTE,
            'ano': int(i.get('ano') or (ass.year if ass else 0)), 'numero': txt(i.get('numero_contrato_empenho') or i.get('numero_controle_pncp'), 60),
            'fornecedor': txt(i.get('fornecedor_nome'), 200), 'objeto': txt(i.get('description') or i.get('title'), 800),
            'modalidade': txt(i.get('modalidade_licitacao_nome'), 60), 'processo': '', 'assinatura': ass,
            'inicio': data_br(i.get('data_inicio_vigencia')), 'fim': data_br(i.get('data_fim_vigencia')), 'unidade': txt(i.get('unidade_nome'), 200),
            'valor': num(i.get('valor_global')) if i.get('valor_global') is not None else None, 'situacao': 'Cancelado' if i.get('cancelado') else '',
            'link': ('https://pncp.gov.br/app' + i['item_url']) if i.get('item_url') else ''}

def contratos(orgao, p, cnpj):
    L, pagina, total, erro = [], 1, None, None
    while pagina <= int(p.get('paginas_max', 60)):
        try:
            d = buscar(FONTE, API, {'tipos_documento': 'contrato', 'municipios': p['ibge'], 'status': 'todos', 'ordenacao': '-data', 'pagina': pagina, 'tam_pagina': 50}, tentativas=6)
        except Exception as e:
            if pagina == 1:
                raise
            erro = f'parcial: parou na página {pagina} ({type(e).__name__})'
            break
        itens = d.get('items', []) if isinstance(d, dict) else []
        total = d.get('total') if isinstance(d, dict) else total
        L += [linha_contrato(i) for i in itens if not cnpj or re.sub(r'\D', '', str(i.get('orgao_cnpj', ''))) == cnpj]
        if not itens or len(itens) < 50:
            break
        pagina += 1
    return gravar(orgao['banco'], 'contratos', L), total, erro
