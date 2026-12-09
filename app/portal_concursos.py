"""Portal — Concursos e seleções (09/12/2026, PNTP 6.6 e 6.7; Prefeitura e Câmara).

/transparencia/concursos?ano=&tipo=&situacao=&q=   lista, com filtros e CSV (?formato=csv)
/transparencia/concursos/<id>                      dados do concurso e todos os atos, com os documentos (?formato=csv)
"""
import csv, io
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response
from . import concursos as CC
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')
LEGAL = 'CF, art. 37, II; LAI (Lei 12.527/2011), art. 8º; PNTP 2026, critérios 6.6 e 6.7.'


def _csv(linhas, cab, nome):
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(cab)
    for l in linhas:
        w.writerow(['' if v is None else v for v in l])
    return Response('﻿' + buf.getvalue(), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': f'attachment; filename="{nome}.csv"'})


def _abs(request, url):
    return str(request.base_url).rstrip('/') + url if url.startswith('/') else url


@r.get('/transparencia/concursos')
def lista(request: Request, tipo: str = '', situacao: str = '', q: str = '', formato: str = ''):
    ctx = ctx_orgao(request); o = ctx['orgao']; b = o['banco']
    anos = CC.anos(b, publicos=True)
    a = request.query_params.get('ano', '')
    ano = int(a) if a.isdigit() and int(a) in anos else None
    q = q.strip()[:100]
    xs = CC.lista(b, ano, tipo or None, situacao if situacao in CC.SITUACOES else None, q or None, publicos=True)
    if formato == 'csv':
        return _csv([[x['ano'], CC.TIPOS[x['tipo']], x['numero'], x['titulo'], x['sit'], x['publicado_em'], x['inscricoes_inicio'], x['inscricoes_fim'],
                      x['n_atos'], _abs(request, f"/transparencia/concursos/{x['id']}")] for x in xs],
                    ['ano', 'tipo', 'numero', 'titulo', 'situacao', 'publicado_em', 'inscricoes_inicio', 'inscricoes_fim', 'atos', 'endereco'], f"{o['slug']}-concursos")
    return templates.TemplateResponse(request, 'portal/concursos.html', dict(ctx, xs=xs, anos=anos, ano=ano, tipo=tipo, situacao=situacao, q=q, CC=CC, legal_txt=LEGAL))


@r.get('/transparencia/concursos/{cid}')
def concurso(request: Request, cid: int, formato: str = '', ato: str = ''):
    ctx = ctx_orgao(request); o = ctx['orgao']
    x = CC.um(o['banco'], cid, publicos=True)
    if not x:
        raise HTTPException(404, 'Concurso não encontrado.')
    atos = [a for a in x['atos'] if not ato or a['tipo'] == ato]
    if formato == 'csv':
        return _csv([[a['data'], a['tipo'], a['titulo'], _abs(request, a['url']) if a['url'] else '', 'sim' if a['texto'] else ''] for a in atos],
                    ['data', 'tipo', 'titulo', 'documento', 'tem_texto'], f"{o['slug']}-concurso-{cid}")
    tipos = [t for t in CC.ATOS if any(a['tipo'] == t for a in x['atos'])]
    return templates.TemplateResponse(request, 'portal/concurso.html', dict(ctx, x=x, atos=atos, tipos=tipos, ato=ato, CC=CC, legal_txt=LEGAL))
