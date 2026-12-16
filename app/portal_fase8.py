"""Páginas públicas da Fase 8."""
import random
import csv, io, re
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse, Response, JSONResponse
from . import config, db, fase8 as F
from .web import templates, ctx_orgao

r = APIRouter(prefix='/_p')
LEG_BASE = 'LAI (Lei 12.527/2011), art. 8º; Lei Orgânica do Município; Lei Complementar 95/1998 (elaboração e alteração de leis).'

# ---------- comunicados ----------
@r.get('/comunicados')
def comunicados(request: Request, tipo: str = '', ano: str = ''):
    ctx = ctx_orgao(request); b = ctx['orgao']['banco']
    anos = [x['a'] for x in db.todos(b, "SELECT DISTINCT extract(year FROM coalesce(publicado_em, criado_em))::int a FROM comunicados WHERE situacao='publicado' ORDER BY 1 DESC")]
    itens = F.comunicados(b, 200, tipo if tipo in F.tipos_comunicado(b) else '', int(ano) if ano.isdigit() else None, so_validos=False)
    from . import anexos as AX
    o = ctx['orgao']; nome_org = 'Câmara' if o['tipo'] == 'legislativo' else 'Prefeitura'
    return templates.TemplateResponse(request, 'portal/comunicados.html', dict(ctx, itens=itens, tipos=F.tipos_comunicado(b), tipo=tipo, ano=ano, anos=anos, quando=F.quando, legal='comunicados',
                                      n_anexos=AX.contagem(b, [x['id'] for x in itens]), capas=AX.capas(b, [x['id'] for x in itens]),
                                      lat=dict(F.lateral(b, ctx['mods'], nome_org, ctx['tokens']['cor'], o.get('ibge')), comunicados=[])))

@r.get('/comunicados/{cid}')
def comunicado(request: Request, cid: int):
    ctx = ctx_orgao(request); b = ctx['orgao']['banco']
    c = next((x for x in F.comunicados(b, 1000, so_validos=False) if x['id'] == cid), None)
    if not c:
        raise HTTPException(404, 'Comunicado não encontrado.')
    from . import anexos as AX
    o = ctx['orgao']; nome_org = 'Câmara' if o['tipo'] == 'legislativo' else 'Prefeitura'
    return templates.TemplateResponse(request, 'portal/comunicado.html', dict(ctx, c=c, quando=F.quando, legal='comunicados', anexos=AX.listar(b, c['id']),
                                      lat=F.lateral(b, ctx['mods'], nome_org, ctx['tokens']['cor'], o.get('ibge'), excluir_comunicado=c['id'])))

@r.get('/anexo/{arquivo}')
def anexo(request: Request, arquivo: str):
    """Arquivo anexo de comunicado. Só sai se o comunicado estiver publicado e visível (fora do defeso, se vedado),
    ou para quem está no painel do próprio órgão (pré-visualização)."""
    from fastapi.responses import FileResponse
    from . import anexos as AX
    if not AX.ARQ_OK.match(arquivo):
        raise HTTPException(404)
    o = request.state.orgao; b = o['banco']
    a = db.um(b, 'SELECT * FROM comunicado_anexos WHERE arquivo=%s', (arquivo,))
    f = AX.pasta(o) / arquivo
    if not a or not f.is_file():
        raise HTTPException(404)
    u = request.session.get('u') or {}
    visivel = any(x['id'] == a['comunicado_id'] for x in F.comunicados(b, 1000, so_validos=False))
    if not visivel and u.get('orgao') != o['slug']:
        raise HTTPException(404)
    mime, _, inline = AX.TIPOS[a['ext']]
    nome = re.sub(r'[^\w.-]+', '-', a['titulo']).strip('-')[:80] or 'anexo'
    disp = 'inline' if inline else 'attachment'
    return FileResponse(f, media_type=mime, filename=f'{nome}.{a["ext"]}', content_disposition_type=disp,
                        headers={'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, max-age=300'})

@r.get('/anexo/{arquivo}/capa')
def anexo_capa(request: Request, arquivo: str):
    """Miniatura do anexo (imagem reduzida ou 1ª página do PDF), com a mesma regra de visibilidade do arquivo."""
    from fastapi.responses import FileResponse
    from . import anexos as AX
    if not AX.ARQ_OK.match(arquivo):
        raise HTTPException(404)
    o = request.state.orgao; b = o['banco']
    a = db.um(b, 'SELECT * FROM comunicado_anexos WHERE arquivo=%s', (arquivo,))
    if not a:
        raise HTTPException(404)
    u = request.session.get('u') or {}
    visivel = any(x['id'] == a['comunicado_id'] for x in F.comunicados(b, 1000, so_validos=False))
    if not visivel and u.get('orgao') != o['slug']:
        raise HTTPException(404)
    f = AX.capa(o, a)
    if not f:
        raise HTTPException(404)
    return FileResponse(f, media_type='image/webp', headers={'X-Content-Type-Options': 'nosniff', 'Cache-Control': ('public, max-age=3600' if visivel else 'private, max-age=60')})

# ---------- Conheça ----------
@r.get('/conheca')
def conheca(request: Request, categoria: str = '', q: str = ''):
    ctx = ctx_orgao(request); b = ctx['orgao']['banco']
    cat = categoria if categoria in F.CATEGORIAS else ''
    return templates.TemplateResponse(request, 'portal/conheca.html', dict(ctx, perfis=F.perfis(b, cat, q.strip()[:80]), categorias=F.CATEGORIAS, categoria=cat, q=q, legal='conheca'))

@r.get('/conheca/{slug}')
def perfil(request: Request, slug: str):
    ctx = ctx_orgao(request); b = ctx['orgao']['banco']
    p = next((x for x in F.perfis(b) if x['slug'] == slug), None)
    if not p:
        raise HTTPException(404, 'Perfil não encontrado.')
    outros = [x for x in F.perfis(b) if x['id'] != p['id']]
    outros = random.sample(outros, 3) if len(outros) > 3 else outros  # varia a cada visita (02/12/2026)
    return templates.TemplateResponse(request, 'portal/perfil.html', dict(ctx, p=p, fotos=F.fotos(b, p['id']), outros=outros,
        videos=db.todos(b, 'SELECT * FROM perfil_videos WHERE perfil_id=%s AND NOT aguarda_aprovacao ORDER BY ordem, id', (p['id'],)), legal='conheca'))

# ---------- Legislação ----------
_CACHE_PREF = {}

def _leg_prefeitura(o):
    """Na Câmara, a legislação municipal vem da API pública da Prefeitura do mesmo município (nunca do banco)."""
    from . import orgaos
    import time as _t
    pm = orgaos.prefeitura_da_camara(o)
    if not pm:
        return [], None
    c = _CACHE_PREF.get(pm['slug'])
    if c and _t.time() - c[0] < 120:  # 10/12/2026: a base da Prefeitura tem milhares de atos; guarda 2 minutos
        return c[1], pm
    from . import integracao
    try:  # mesma instalação: endereço interno; outra: domínio público da Prefeitura em HTTPS (23/11/2026)
        d = integracao.publico(pm, '/legislacao.json')
        regs = d.get('registros', [])
        _CACHE_PREF[pm['slug']] = (_t.time(), regs)
        return regs, pm
    except Exception:
        return None, pm

POR_PAGINA_LEG = 50

def _ordenar_paginar(itens, ordem, pagina):
    """10/12/2026: ordem (recentes, antigos, número) e páginas de 50 atos."""
    chave = lambda x: (str(x.get('data') or ''), x.get('ano') or 0)
    if ordem == 'numero':
        num = lambda x: (x.get('ano') or 0, int(re.match(r'\d*', str(x.get('numero') or '')).group() or 0))
        itens = sorted(itens, key=num, reverse=True)
    else:
        itens = sorted(itens, key=chave, reverse=(ordem != 'antigos'))
    total = len(itens)
    paginas = max(1, -(-total // POR_PAGINA_LEG))
    pg = min(max(1, pagina), paginas)
    return itens[(pg - 1) * POR_PAGINA_LEG: pg * POR_PAGINA_LEG], total, pg, paginas

def _qs_leg(f):
    from urllib.parse import urlencode
    return urlencode({k: v for k, v in f.items() if v})

@r.get('/legislacao')
def legislacao(request: Request, tipo: str = '', situacao: str = '', ano: str = '', q: str = '', origem: str = '', ordem: str = '', pagina: int = 1):
    ctx = ctx_orgao(request); o = ctx['orgao']
    ordem = ordem if ordem in ('antigos', 'numero') else ''
    origem = origem if origem in ('camara', 'prefeitura') else ''
    if o['tipo'] == 'legislativo':  # 09/12/2026: atos da Câmara (banco próprio) + os tipos escolhidos da base da Prefeitura
        b = o['banco']
        F.sincronizar(b)
        tp = tipo if tipo in F.TIPOS_LEGISLACAO else ''
        sit = situacao if situacao in ('vigente', 'alterada', 'revogada') else ''
        proprios = [] if origem == 'prefeitura' else [dict(x) for x in F.lista_legislacao(b, tp, sit, ano, q.strip()[:80])]
        tipos_pref = F.tipos_da_prefeitura(b)
        regs, pm = _leg_prefeitura(o) if tipos_pref else ([], None)
        chaves = {(x['tipo'].lower(), x['numero'], x['ano']) for x in db.todos(b, 'SELECT tipo, numero, ano FROM legislacao')}
        dom = (pm or {}).get('dominio') or ''
        de_fora, anos_pref = [], set()
        ts = F.termos_busca(q.strip()[:80])
        for x in regs or []:
            if x.get('tipo') not in tipos_pref or (str(x.get('tipo', '')).lower(), x.get('numero'), x.get('ano')) in chaves:
                continue
            if x.get('ano'):
                anos_pref.add(x['ano'])
            if origem == 'camara' or (tp and x['tipo'] != tp) or (sit and x.get('situacao') != sit) or (ano and str(x.get('ano')) != ano) or not F.casa_busca(x, ts):
                continue
            de_fora.append(dict(x, ext_url=(f"https://{dom}/legislacao/{x['id']}" if dom and x.get('id') else (f"https://{dom}/legislacao" if dom else '#'))))
        f = dict(tipo=tipo, situacao=situacao, ano=ano, q=q, origem=origem, ordem=ordem)
        itens, total, pg, paginas = _ordenar_paginar(proprios + de_fora, ordem, pagina)
        anos = sorted(anos_pref | {x['ano'] for x in db.todos(b, 'SELECT DISTINCT ano FROM legislacao WHERE ano IS NOT NULL')}, reverse=True)
        return templates.TemplateResponse(request, 'portal/legislacao.html', dict(ctx, itens=itens, total=total, pagina=pg, paginas=paginas, qs=_qs_leg(f),
            externo=None, falhou=regs is None, tipos=F.TIPOS_LEGISLACAO, f=f, anos=anos, legal_txt=LEG_BASE, acervo=(db.cfg(b, 'legislacao_acervo') or {}).get('url'),
            camara=dict(pm_nome=(pm or {}).get('nome', '')), tipos_pref=tipos_pref,
            rotulo=lambda x: f"{x['tipo']} nº {x['numero']}/{x['ano']}" if x.get('numero') else x['tipo']))
    b = o['banco']
    F.sincronizar(b)
    todos_ = F.lista_legislacao(b, tipo if tipo in F.TIPOS_LEGISLACAO else '', situacao if situacao in ('vigente', 'alterada', 'revogada') else '', ano, q.strip()[:80])
    f = dict(tipo=tipo, situacao=situacao, ano=ano, q=q, ordem=ordem)
    itens, total, pg, paginas = _ordenar_paginar([dict(x) for x in todos_], ordem, pagina)
    anos = [x['ano'] for x in db.todos(b, 'SELECT DISTINCT ano FROM legislacao WHERE ano IS NOT NULL ORDER BY ano DESC')]
    return templates.TemplateResponse(request, 'portal/legislacao.html', dict(ctx, itens=itens, total=total, pagina=pg, paginas=paginas, qs=_qs_leg(f),
        externo=None, falhou=False, tipos=F.TIPOS_LEGISLACAO, f=f,
        anos=anos, legal_txt=LEG_BASE, acervo=(db.cfg(b, 'legislacao_acervo') or {}).get('url'), rotulo=F.rotulo))

def _registros(b):
    F.sincronizar(b)
    return [{'id': x['id'], 'tipo': x['tipo'], 'numero': x['numero'], 'ano': x['ano'], 'data': x['data'].isoformat() if x['data'] else None, 'ementa': x['ementa'],
             'situacao': x['situacao'], 'origem': x['origem'], 'edicao': x['edicao'], 'pagina': x['pagina'], 'pdf': x['pdf_url']} for x in F.lista_legislacao(b)]

@r.get('/legislacao.json')
def legislacao_json(request: Request):
    o = request.state.orgao
    return JSONResponse({'orgao': o['nome'], 'base_legal': LEG_BASE, 'registros': _registros(o['banco'])}, headers={'Access-Control-Allow-Origin': '*', 'Cache-Control': 'public, max-age=300'})

@r.get('/legislacao.csv')
def legislacao_csv(request: Request):
    o = request.state.orgao
    regs = _registros(o['banco'])
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=['tipo', 'numero', 'ano', 'data', 'ementa', 'situacao', 'origem', 'edicao', 'pagina', 'pdf'], extrasaction='ignore')
    w.writeheader(); [w.writerow(x) for x in regs]
    return Response('﻿' + buf.getvalue(), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': f'attachment; filename="{o["slug"]}-legislacao.csv"'})

@r.get('/legislacao/arquivo/{nome}')
def legislacao_arquivo(request: Request, nome: str, baixar: str = ''):
    """Documento do ato guardado no repositório do portal (04/12/2026); só arquivo ligado a um ato da Legislação."""
    from fastapi.responses import FileResponse
    from . import legis_arquivos as LA
    o = request.state.orgao
    f = LA.caminho(o, nome)
    x = db.um(o['banco'], 'SELECT tipo, numero, ano FROM legislacao WHERE pdf_url=%s', (LA.PREFIXO + nome,)) if f else None
    rot = F.rotulo(x) if x else None
    if f and not x:  # documento de licitação (Prefeitura e Câmara, 09/12/2026) cadastrada no painel (04/12/2026), no mesmo repositório
        e = db.um(o['banco'], "SELECT a.tipo, l.modalidade, l.numero FROM licitacao_anexos a JOIN licitacoes l ON l.id=a.licitacao_id WHERE a.url=%s", (LA.PREFIXO + nome,))
        if not e:  # documento de contrato cadastrado no painel
            e = db.um(o['banco'], "SELECT a.tipo, 'contrato' modalidade, c.numero FROM contrato_anexos a JOIN contratos c ON c.id=a.contrato_id WHERE a.url=%s", (LA.PREFIXO + nome,))
        rot = f"{e['tipo']} {e['modalidade']} {e['numero']}" if e else None
    if f and not rot:  # julgamento das contas do Prefeito: decisão do TCESP, decreto legislativo e ata (16/12/2026)
        try:
            u = LA.PREFIXO + nome
            e = db.um(o['banco'], "SELECT exercicio, CASE WHEN tce_url=%s THEN 'Decisao TCESP' WHEN ata_url=%s THEN 'Ata julgamento' ELSE 'Decreto legislativo' END k FROM contas_prefeito WHERE %s IN (tce_url, decreto_url, ata_url) LIMIT 1", (u, u, u))
        except Exception:
            e = None
        rot = f"{e['k']} contas {e['exercicio']}" if e else None
    if f and not rot:  # Obras: fotos, documentos, boletins de medição e declaração assinada (16/12/2026)
        try:
            u = LA.PREFIXO + nome
            e = db.um(o['banco'], "SELECT 'Obra ' || tipo t FROM obra_arquivos WHERE url=%s UNION ALL SELECT 'Boletim de medicao' FROM obra_medicoes WHERE url=%s UNION ALL SELECT 'Declaracao obras paralisadas' FROM obra_declaracoes WHERE url_assinada=%s LIMIT 1", (u, u, u))
        except Exception:
            e = None
        rot = e['t'] if e else None
    if f and not rot:  # Educação: documentos e lista de espera das creches (16/12/2026)
        try:
            u = LA.PREFIXO + nome
            e = db.um(o['banco'], "SELECT 'Educacao ' || tipo t FROM edu_documentos WHERE url=%s UNION ALL SELECT 'Lista de espera creches' FROM edu_creche_espera WHERE url=%s LIMIT 1", (u, u))
        except Exception:
            e = None
        rot = e['t'] if e else None
    if f and not rot:  # anexo do PPA, LDO ou LOA, ou relatório completo do RREO/RGF (08/12/2026)
        try:
            e = db.um(o['banco'], 'SELECT titulo FROM planejamento_anexos WHERE url=%s', (LA.PREFIXO + nome,))
        except Exception:
            e = None
        rot = e['titulo'] if e else None
    if f and not rot:  # inteiro teor e aditivos de convênio publicado (08/12/2026)
        try:
            e = db.um(o['banco'], """SELECT 'Convênio ' || numero t FROM convenios WHERE documento=%s AND publicado
                                     UNION ALL SELECT 'Aditivo do convênio ' || c.numero FROM convenio_aditivos a JOIN convenios c ON c.id=a.convenio_id
                                     WHERE a.documento=%s AND c.publicado LIMIT 1""", (LA.PREFIXO + nome, LA.PREFIXO + nome))
        except Exception:
            e = None
        rot = e['t'] if e else None
    if f and not rot:  # plano de contratações anual e decisão de sanção (09/12/2026)
        try:
            e = db.um(o['banco'], "SELECT 'Plano de contratacoes ' || ano t FROM pca WHERE documento=%s UNION ALL SELECT 'Sancao ' || nome FROM sancoes WHERE url=%s LIMIT 1", (LA.PREFIXO + nome, LA.PREFIXO + nome))
        except Exception:
            e = None
        rot = e['t'] if e else None
    if f and not rot:  # norma da tabela de valores das diárias (09/12/2026)
        try:
            e = db.um(o['banco'], 'SELECT 1 x FROM diarias_tabelas WHERE documento=%s', (LA.PREFIXO + nome,))
        except Exception:
            e = None
        rot = 'Tabela de valores das diárias' if e else None
    if f and not rot:  # documento de ato de concurso publicado (09/12/2026)
        try:
            e = db.um(o['banco'], 'SELECT c.titulo, a.tipo FROM concurso_atos a JOIN concursos c ON c.id=a.concurso_id WHERE a.url=%s AND c.publicado LIMIT 1', (LA.PREFIXO + nome,))
        except Exception:
            e = None
        rot = f"{e['titulo']} {e['tipo']}" if e else None
    if not rot:
        raise HTTPException(404)
    ext = nome.rsplit('.', 1)[1]
    import unicodedata
    base = unicodedata.normalize('NFKD', rot).encode('ascii', 'ignore').decode()
    base = re.sub(r'[^A-Za-z0-9]+', '-', base).strip('-') or 'ato'
    disp = 'attachment' if baixar else 'inline'
    return FileResponse(f, media_type=LA.TIPOS[ext], headers={'Content-Disposition': f'{disp}; filename="{base}.{ext}"', 'Cache-Control': 'public, max-age=86400', 'X-Content-Type-Options': 'nosniff'})

@r.get('/legislacao/{lid}')
def ato(request: Request, lid: int):
    ctx = ctx_orgao(request); b = ctx['orgao']['banco']
    x = db.um(b, 'SELECT * FROM legislacao WHERE id=%s', (lid,))
    if not x:
        raise HTTPException(404, 'Ato não encontrado.')
    x['situacao'] = F.situacao(b, lid)
    from . import legis_arquivos as LA
    ext = LA.ext_de(x['pdf_url'])
    doc = {'local': LA.local(x['pdf_url']), 'rotulo': LA.ROTULO.get(ext, ext.upper()), 'tamanho': LA.tamanho_txt(x.get('arquivo_tamanho'))}
    return templates.TemplateResponse(request, 'portal/legislacao_ato.html', dict(ctx, x=x, doc=doc, relacoes=F.relacoes_do(b, lid), rotulo=F.rotulo, legal_txt=LEG_BASE))

# ---------- atendimento: destinos próprios (cada um em uma única barra) ----------
@r.get('/fale-conosco')
def fale_conosco(request: Request):
    from . import estrutura as E
    ctx = ctx_orgao(request)
    return templates.TemplateResponse(request, 'portal/fale_conosco.html', dict(ctx, unidades=E.unidades(ctx['orgao']['banco'], defeso=ctx['defeso']), legal='acesso'))

# /ouvidoria e /e-sic: app/portal_atendimento.py (23/11/2026)

# ---------- governo e links úteis (rodapé) ----------
# /governo virou /estrutura (Estrutura organizacional, app/portal_estrutura.py, 04/12/2026)

@r.get('/links-uteis')
def links_uteis(request: Request):
    ctx = ctx_orgao(request)
    return templates.TemplateResponse(request, 'portal/links_uteis.html', dict(ctx, links=F.links_uteis(ctx['orgao']['banco'])))
