"""Painel: autoavaliação PNTP da matriz inteira (Prefeitura e Câmara), com índice estimado, nível e marcação do controle interno.
O cálculo fica em pntp.py; as medições automáticas, em pntp_auto.py."""
import csv, io
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response
from . import pntp as P, pntp_onde as PO
from .admin import T
from .web import ler_form, ir, exige, auditar

r = APIRouter(prefix='/_a')


def _rotas(request):
    return {getattr(x, 'path', '') for x in request.app.routes}


def _paginas(request, o):
    """Sugestões do campo "Página" do checklist: menus do portal, seções da Transparência do órgão e demais páginas públicas sem parâmetro.
    São só sugestões: qualquer caminho do portal (começando com "/") ou endereço completo é aceito."""
    from . import db
    from .transparencia import bases_do
    sug = {}
    for m in db.todos(o['banco'], 'SELECT rotulo, destino FROM menus WHERE ativo ORDER BY ordem'):
        if (m['destino'] or '').startswith('/'):
            sug.setdefault(m['destino'], m['rotulo'].replace(' {cidade}', '').replace('{cidade}', ''))
    for k, b in bases_do(o).items():
        sug.setdefault(f'/transparencia/{k}', 'Transparência — ' + b['titulo'])
    so_leg = 'app.portal_leg'
    for x in request.app.routes:
        p = getattr(x, 'path', '')
        if not p.startswith('/_p/') or '{' in p or 'GET' not in (getattr(x, 'methods', None) or ()):
            continue
        p = p[3:]
        if p.startswith(('/_', '/acesso', '/api/')) or p.endswith(('.csv', '.json', '.xml', '.txt', '.zip', '.pdf', '.ics')):
            continue
        if o['tipo'] != 'legislativo' and getattr(getattr(x, 'endpoint', None), '__module__', '') == so_leg:
            continue
        sug.setdefault(p, '')
    return sorted(sug.items())


@r.get('/pntp')
def pntp(request: Request, dim: str = '', sit: str = ''):
    u = exige(request, 'pntp_ver')
    o = request.state.orgao
    av = P.avaliar(o, rotas=_rotas(request))
    linhas = av['linhas']
    if dim:
        linhas = [l for l in linhas if l['c']['dimensao'] == dim]
    if sit == 'falta':
        linhas = [l for l in linhas if l['nota'] < 0.999]
    elif sit == 'marcar':
        linhas = [l for l in linhas if l['origem'] in ('sem', 'marcacao', 'externo')]
    elif sit == 'essenciais':
        linhas = [l for l in linhas if l['c']['classe'] == 'essencial']
    grupos = {}
    for l in linhas:
        grupos.setdefault(l['c']['dimensao'], []).append(l)
    # 08/12/2026: mapa de preenchimento — cada critério com a situação e o link para o lugar do painel onde se preenche
    mapa = {}
    for l in av['linhas']:
        mapa.setdefault(l['c']['dimensao'], []).append(l)
    return T('pntp', request, u, av=av, grupos=grupos, dims=[d for d in av['por_dim']], dim=dim, sit=sit, P=P, paginas=_paginas(request, o),
             onde=lambda cid: PO.onde(cid, o['tipo']), mapa=mapa, faltam=PO.faltam(av['linhas'], o['tipo']))


@r.get('/pntp/onde')
def pntp_onde(request: Request, dim: str = '', sit: str = ''):
    """11/12/2026: aba "Onde atende cada item" — só o endereço (URL completo) e a seção de cada item, para o questionário do PNTP."""
    u = exige(request, 'pntp_ver')
    o = request.state.orgao
    av = P.avaliar(o, rotas=_rotas(request))
    base = f"https://{o['dominio']}" if o.get('dominio') else ''
    completo = lambda p: (base + p) if p.startswith('/') else p
    grupos = {}
    for l in av['linhas']:
        if dim and l['c']['dimensao'] != dim:
            continue
        linhas = []
        for x in P.checklist(l):
            urls = [dict(url=completo(x['pagina']), rotulo='')] if x['pagina'] else []
            for e in l.get('externos') or []:
                if (e['itens'] or {}).get(x['item']):
                    urls.append(dict(url=e['link'], rotulo=e['nome'] or 'serviço externo'))
            x = dict(x, urls=urls)
            if sit == 'atende' and not x['atende']:
                continue
            if sit == 'sem' and urls:
                continue
            linhas.append(x)
        if linhas:
            grupos.setdefault(l['c']['dimensao'], []).append((l, linhas))
    return T('pntp_onde', request, u, P=P, grupos=grupos, dims=list(av['por_dim']), dim=dim, sit=sit)


@r.post('/pntp')
async def pntp_marcar(request: Request):
    u = exige(request, 'pntp_marcar')
    o = request.state.orgao
    f = await ler_form(request)
    c = P.por_id(f.get('criterio', ''))
    if not c or o['tipo'] not in c['aplica']:
        raise HTTPException(404, 'Critério não encontrado.')
    volta = f"/admin/pntp?dim={c['dimensao']}#c-{c['id'].replace('.', '-')}"
    av = {l['c']['id']: l for l in P.avaliar(o, rotas=_rotas(request))['linhas']}
    ev = P.ler_evidencias(c, f)
    if av[c['id']]['origem'] == 'auto':
        if f.get('acao') != 'locais':
            return ir(volta, 'Este critério é medido automaticamente pelo portal; não há o que marcar.', request)
        erros = P.validar_marcacao(c, {}, '', ev)
        if erros:
            return ir(volta, f"Critério {c['id']}: locais não foram salvos. " + ' '.join(erros), request)
        P.gravar_locais(o['banco'], c['id'], ev, u['nome'])
        auditar(request, f"PNTP {P.CICLO}: critério {c['id']} — locais da evidência registrados ({len(ev)} item(ns))")
        return ir(volta, f"Locais da evidência do critério {c['id']} salvos.", request)
    if f.get('acao') == 'apagar':
        P.apagar_marcacao(o['banco'], c['id'])
        auditar(request, f"PNTP {P.CICLO}: marcação do critério {c['id']} apagada")
        return ir(volta, f"Marcação do critério {c['id']} apagada.", request)
    itens = {i: f.get(f'item_{i}') == '1' for i in P.ITENS if c['itens'][i]}
    erros = P.validar_marcacao(c, itens, f.get('link'), ev)
    if erros:
        return ir(volta, f"Critério {c['id']} não foi marcado: " + ' '.join(erros), request)
    P.gravar_marcacao(o['banco'], c['id'], itens, f.get('link'), f.get('obs'), u['nome'], evidencias=ev)
    marcados = ', '.join(P.NOME_ITEM[i] for i, v in itens.items() if v) or 'não atende'
    auditar(request, f"PNTP {P.CICLO}: critério {c['id']} marcado ({marcados})")
    return ir(volta, f"Critério {c['id']} marcado.", request)


@r.post('/pntp/externo')
async def pntp_externo(request: Request):
    """11/12/2026: serviço externo (link) que também atende o critério, com os itens que ele cumpre."""
    u = exige(request, 'pntp_marcar')
    o = request.state.orgao
    f = await ler_form(request)
    c = P.por_id(f.get('criterio', ''))
    if not c or o['tipo'] not in c['aplica']:
        raise HTTPException(404, 'Critério não encontrado.')
    volta = f"/admin/pntp?dim={c['dimensao']}#c-{c['id'].replace('.', '-')}"
    eid = int(f['id']) if str(f.get('id') or '').isdigit() else None
    if f.get('acao') == 'apagar' and eid:
        P.apagar_externo(o['banco'], c['id'], eid)
        auditar(request, f"PNTP {P.CICLO}: critério {c['id']} — serviço externo retirado")
        return ir(volta, f"Serviço externo retirado do critério {c['id']}.", request)
    itens = {i: f.get(f'ext_{i}') == '1' for i in P.ITENS if c['itens'][i]}
    erros = P.validar_externo(c, f.get('nome'), f.get('link'), itens)
    if erros:
        return ir(volta, f"Critério {c['id']}: serviço externo não foi salvo. " + ' '.join(erros), request)
    P.gravar_externo(o['banco'], c['id'], f.get('nome'), f.get('link'), itens, u['nome'], eid=eid)
    auditar(request, f"PNTP {P.CICLO}: critério {c['id']} — serviço externo {f.get('link', '')[:200]} ({', '.join(P.NOME_ITEM[i] for i, v in itens.items() if v)})")
    return ir(volta, f"Serviço externo do critério {c['id']} salvo.", request)


def _onde_txt(w):
    if w['tipo'] == PO.FALTA:
        return 'Ainda não existe no portal: ' + w['nota']
    if w['tipo'] == PO.PAINEL:
        return '; '.join(f'{t} (/admin{u[6:]})' for u, t in w['links']) + (f" — {w['nota']}" if w['nota'] else '')
    return w['nota']


@r.get('/pntp.csv')
def pntp_csv(request: Request):
    """Planilha da autoavaliação, na ordem da matriz, para apoiar o preenchimento no Avalia (separador ";", UTF-8 com BOM)."""
    exige(request, 'pntp_ver')
    o = request.state.orgao
    av = P.avaliar(o, rotas=_rotas(request))
    out = io.StringIO()
    w = csv.writer(out, delimiter=';')
    w.writerow(['Critério', 'Dimensão', 'Classificação', 'Pergunta'] + [P.NOME_ITEM[i] for i in P.ITENS] + ['Nota do critério (%)', 'Origem', 'Evidência', 'Detalhe', 'Onde no portal (checklist)', 'Onde preencher no painel', 'Serviços externos'])
    for l in av['linhas']:
        c = l['c']
        vals = ['Não se aplica' if not c['itens'][i] else ('Sim' if l['itens'] and l['itens'].get(i) else 'Não') for i in P.ITENS]
        origem = {'externo': 'Serviço externo', 'auto': 'Medido pelo portal', 'marcacao': f"Marcado por {l['marcacao']['por']}" if l['marcacao'] else 'Marcado', 'sem': 'Sem marcação'}[l['origem']]
        link = l['link'] or ''
        if link.startswith('/'):
            link = f"https://{o['dominio']}{link}"
        w.writerow([c['id'], c['dimensao'], P.NOME_CLASSE[c['classe']], c['texto']] + vals + [f"{100 * l['nota']:.0f}", origem, link, l['det'] or l['dica'], P.texto_locais(l), _onde_txt(PO.onde(c['id'], o['tipo'])), P.texto_externos(l)])
    nome = f"autoavaliacao-pntp-{P.CICLO}-{o['slug']}.csv"
    return Response('﻿' + out.getvalue(), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': f'attachment; filename="{nome}"'})
