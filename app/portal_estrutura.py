"""Portal: Estrutura organizacional (04/12/2026).
/estrutura                 unidades em árvore (lista ou organograma), norma que institui a estrutura, responsáveis, contatos e horários
/estrutura/<unidade>       perfil da unidade: responsável, competências, história, contatos, horários, redes, galeria, serviços,
                           notícias, unidades vinculadas e perguntas frequentes
/estrutura.csv|.json       dados abertos da estrutura (PNTP: gravação em formato aberto)
/perguntas-frequentes      perguntas do órgão e de cada unidade (PNTP 2.7)
/governo                   endereço antigo: leva para /estrutura
/galeria-de-prefeitos      prefeito(a) e vice em exercício e a galeria dos prefeitos (16/12/2026)"""
import csv
import io
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse, Response, RedirectResponse
from . import db, estrutura as E
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')


@r.get('/governo')
def governo(request: Request):
    return RedirectResponse('/estrutura', status_code=302)


@r.get('/estrutura')
def estrutura(request: Request, q: str = '', grupo: str = '', ver: str = ''):
    ctx = ctx_orgao(request)
    b = ctx['orgao']['banco']
    todas = E.arvore(E.unidades(b, defeso=ctx['defeso']))
    q = q.strip()[:80]
    grupo = grupo if grupo in {g for g, _, _ in E.GRUPOS} else ''
    itens = todas
    if q or grupo:
        termos = [t for t in E.sem_acento(q).split() if len(t) > 1]
        def casa(x):
            alvo = E.sem_acento(' '.join(str(x.get(k) or '') for k in ('nome', 'sigla', 'resumo', 'competencias', 'dir_nome', 'dir_cargo', 'endereco')))
            return all(t in alvo for t in termos) and (not grupo or E.GRUPO_DO.get(x['tipo']) == grupo)
        itens = [x for x in todas if casa(x)]
    grupos = [(g, n) for g, n, ts in E.GRUPOS if any(x['tipo'] in ts for x in todas)]
    c = E.conf(b)
    norma_ato = None
    if c.get('legislacao_id'):
        from . import db
        norma_ato = db.um(b, 'SELECT id, tipo, numero, ano, ementa FROM legislacao WHERE id=%s', (c['legislacao_id'],))
    return templates.TemplateResponse(request, 'portal/estrutura.html', dict(
        ctx, itens=itens, total=len(todas), filtrando=bool(q or grupo), f=dict(q=q, grupo=grupo), grupos=grupos, conf=c, norma_ato=norma_ato,
        organograma=E.aninhar(todas) if ver == 'organograma' else None, ver='organograma' if ver == 'organograma' else 'lista',
        gov=_gov(b, ctx), gov_cargos=_cargos(), atualizada=E.atualizada_em(b), n_faq=len(E.perguntas(b, todas=True)), exemplos=any(x['exemplo'] for x in todas), legal='estrutura'))


def _gov(b, ctx):
    """Prefeito(a) e vice em exercício para o topo da estrutura (só Prefeitura)."""
    if ctx['orgao']['tipo'] == 'legislativo':
        return None
    from . import governantes as GV
    g = GV.atuais(b)
    if g.get('prefeito'):  # 16/12/2026: prestação de contas julgadas no perfil do prefeito
        from . import contas_julgamento as CJ
        try:
            g['prefeito'] = dict(g['prefeito'], contas=CJ.do_prefeito(b, g['prefeito']))
        except Exception:
            pass
    g['galeria'] = bool(db.um(b, "SELECT 1 x FROM governantes WHERE cargo='prefeito' LIMIT 1"))
    return g


def _cargos():
    from . import governantes as GV
    return GV.CARGOS


def _dados(request):
    ctx = ctx_orgao(request)
    return E.dados_abertos(ctx['orgao']['banco'], ctx['orgao'].get('dominio') or '')

@r.get('/estrutura.json')
def estrutura_json(request: Request):
    regs = _dados(request)
    return JSONResponse({'descricao': 'Estrutura organizacional: unidades, responsáveis, competências, contatos e horários de atendimento.',
                         'campos': dict(E.COLUNAS_DADOS), 'total_registros': len(regs), 'registros': regs},
                        headers={'Access-Control-Allow-Origin': '*', 'Cache-Control': 'public, max-age=300'})

@r.get('/estrutura.csv')
def estrutura_csv(request: Request):
    regs = _dados(request)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([n for _, n in E.COLUNAS_DADOS] + ['Exemplo'])
    for x in regs:
        w.writerow([x[k] for k, _ in E.COLUNAS_DADOS] + ['sim' if x['exemplo'] else 'não'])
    return Response('﻿' + buf.getvalue(), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="estrutura-organizacional.csv"', 'Cache-Control': 'public, max-age=300'})


@r.get('/galeria-de-prefeitos')
def galeria_prefeitos(request: Request):
    """16/12/2026: prefeito(a) e vice em exercício e a galeria de todos os mandatos."""
    from . import governantes as GV
    ctx = ctx_orgao(request)
    if ctx['orgao']['tipo'] == 'legislativo':
        raise HTTPException(404)
    b = ctx['orgao']['banco']
    pref, vices = GV.galeria(b)
    return templates.TemplateResponse(request, 'portal/galeria_prefeitos.html', dict(ctx, atuais=_gov(b, ctx), pref=pref, vices=vices, cargos=GV.CARGOS, contas=__import__('app.contas_julgamento', fromlist=['x']).por_governante(b)))


@r.get('/estrutura/{slug}')
def unidade(request: Request, slug: str):
    ctx = ctx_orgao(request)
    x = E.perfil(ctx['orgao']['banco'], slug[:80], ctx['mods'], defeso=ctx['defeso'])
    if not x:
        raise HTTPException(404, 'Unidade não encontrada.')
    x['consultas_pub'] = E.consultas_publicas(ctx['orgao'], x)  # 11/12/2026
    try:  # 16/12/2026: atos da Legislação marcados para o perfil desta unidade
        x['leis'] = db.todos(ctx['orgao']['banco'], '''SELECT l.id, l.tipo, l.numero, l.ano, l.data, l.ementa,
              EXISTS (SELECT 1 FROM legislacao_relacoes r WHERE r.destino_id=l.id AND r.tipo='revoga') revogado
              FROM legislacao_unidades lu JOIN legislacao l ON l.id=lu.legislacao_id WHERE lu.secretaria_id=%s
              ORDER BY l.data DESC NULLS LAST, l.ano DESC, l.id DESC LIMIT 30''', (x['id'],))
    except Exception:
        x['leis'] = []
    from . import fase8 as F8
    return templates.TemplateResponse(request, 'portal/estrutura_unidade.html', dict(ctx, x=x, quando=F8.quando, legal='estrutura',
        gov=_gov(ctx['orgao']['banco'], ctx) if x.get('tipo') == 'gabinete' else None, gov_cargos=_cargos()))


@r.get('/perguntas-frequentes')
def perguntas(request: Request, q: str = ''):
    ctx = ctx_orgao(request)
    b = ctx['orgao']['banco']
    q = q.strip()[:80]
    nomes = {x['id']: x for x in E.unidades(b)}
    blocos = [(None, E.perguntas(b, None))]
    for x in E.arvore(list(nomes.values())):
        ps = E.perguntas(b, x['id'])
        if ps:
            blocos.append((x, ps))
    if q:
        termos = [t for t in E.sem_acento(q).split() if len(t) > 1]
        blocos = [(u, [p for p in ps if all(t in E.sem_acento(p['pergunta'] + ' ' + p['resposta']) for t in termos)]) for u, ps in blocos]
    blocos = [(u, ps) for u, ps in blocos if ps]
    return templates.TemplateResponse(request, 'portal/perguntas.html', dict(ctx, blocos=blocos, q=q, legal='perguntas'))
