"""Portal — Plano de contratações anual e sancionados (09/12/2026, PNTP 8.6 e 8.7; Prefeitura e Câmara).

/transparencia/plano-de-contratacoes      PCA de cada ano: o publicado no PNCP (itens, valor, link e CSV) e o documento do órgão;
                                          ano sem plano: a declaração de não elaboração. ?formato=csv
/transparencia/sancoes?ano=AAAA           licitantes e contratados sancionados, com a decisão; ano sem sanção: a declaração. ?formato=csv
"""
import csv, io
from fastapi import APIRouter, Request
from fastapi.responses import Response
from . import contratacoes as CT, legis_arquivos as LA
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')
LEGAL_PCA = 'Lei 14.133/2021, art. 12, VII, e § 1º (o plano é divulgado no sítio oficial); PNTP 2026, critério 8.6.'
LEGAL_SAN = 'Lei 14.133/2021, arts. 156 e 161 (sanções e registro no CEIS/CNEP); LAI (Lei 12.527/2011), art. 8º; PNTP 2026, critério 8.7.'


def _csv(linhas, cab, nome):
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(cab)
    for l in linhas:
        w.writerow(['' if v is None else v for v in l])
    return Response('﻿' + buf.getvalue(), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': f'attachment; filename="{nome}.csv"'})


def _nome(ctx):
    o = ctx['orgao']
    return (ctx['ident'].get('nome') if ctx.get('ident') else None) or o['nome']


@r.get('/transparencia/plano-de-contratacoes')
def pca(request: Request, formato: str = ''):
    ctx = ctx_orgao(request); o = ctx['orgao']; b = o['banco']
    ps = CT.planos(b); dec = CT.declaracoes(b, 'pca')
    com = {p['ano'] for p in ps}
    decs = [(int(a), CT.texto_declaracao(_nome(ctx), 'pca', a, d), d) for a, d in sorted(dec.items(), reverse=True) if a.isdigit() and int(a) not in com]
    if formato == 'csv':
        ls = [[p['ano'], 'PNCP' if p['pncp_publicado'] else 'portal', p['pncp_itens'], p['pncp_valor'], p['pncp_publicado'], p['aprovado_em'],
               p['pncp'].get('app', ''), p['documento']] for p in ps] + [[a, 'declaracao_de_nao_elaboracao', '', '', '', '', '', ''] for a, _, _ in decs]
        return _csv(sorted(ls, key=lambda l: -l[0]), ['ano', 'onde', 'itens', 'valor_total', 'publicado_pncp', 'aprovado_em', 'link_pncp', 'documento'], f"{o['slug']}-plano-de-contratacoes")
    return templates.TemplateResponse(request, 'portal/pca.html', dict(ctx, ps=ps, decs=decs, CT=CT, local=LA.local, tam=LA.tamanho_txt, legal_txt=LEGAL_PCA, ano_atual=CT.hoje().year))


@r.get('/transparencia/sancoes')
def sancoes(request: Request, formato: str = ''):
    ctx = ctx_orgao(request); o = ctx['orgao']; b = o['banco']
    anos = CT.anos(b, 'sancoes')
    a = request.query_params.get('ano', '')
    ano = int(a) if a.isdigit() and int(a) in anos else (0 if a == 'todos' else anos[0])
    xs = CT.sancoes(b, ano or None)
    dec = CT.declaracoes(b, 'sancoes')
    if formato == 'csv':
        ls = [[x['ano'], x['nome'], x['doc'], x['papel'], x['sancao'], x['fundamento'], x['processo'], x['referencia'], x['valor'], x['aplicada_em'], x['inicio'], x['fim'], x['url']] for x in xs]
        ls += [[int(k), 'declaracao_de_inexistencia', '', '', '', '', '', '', '', '', '', '', ''] for k in dec if k.isdigit() and (not ano or int(k) == ano) and not CT.tem_no_ano(b, 'sancoes', int(k))]
        return _csv(ls, ['ano', 'sancionado', 'cnpj_cpf', 'condicao', 'sancao', 'fundamento', 'processo', 'licitacao_ou_contrato', 'valor_multa', 'aplicada_em', 'inicio', 'fim', 'decisao'],
                    f"{o['slug']}-sancoes-{ano or 'todos'}")
    d = dec.get(str(ano)) if ano and not xs else None
    return templates.TemplateResponse(request, 'portal/sancoes.html', dict(ctx, anos=anos, ano=ano, xs=xs, dec=d, CT=CT, local=LA.local,
        texto=CT.texto_declaracao(_nome(ctx), 'sancoes', ano, d) if d else '', legal_txt=LEGAL_SAN))
