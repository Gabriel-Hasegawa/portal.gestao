"""Painel → e-SIC → Página do e-SIC (09/12/2026, PNTP 12.1, 12.5 e 12.6) e declaração anual de inexistência de
informações classificadas (12.8 e 12.9). Regras em app/sic.py. Fica fora de /atendimento/... porque a rota
/atendimento/{pid} (ficha do pedido) pegaria qualquer nome."""
from fastapi import APIRouter, Request
from . import db, atendimento as A, sic as SIC
from .admin import T
from .web import ler_form, ir, exige, auditar
from .admin_atendimento import _abas, _ctx, _autoridades

r = APIRouter(prefix='/_a')
VOLTA = '/admin/esic/pagina'
VOLTA_CL = '/admin/atendimento/classificadas'


def _tipos(b):
    try:
        return [x['tipo'] for x in db.todos(b, 'SELECT tipo, count(*) n FROM legislacao GROUP BY tipo ORDER BY n DESC, tipo')]
    except Exception:
        return []


def _ident(b):
    i = db.cfg(b, "identidade", {}) or {}
    return {k: (i.get(k) or "") for k in ("endereco", "telefone", "email", "horario")}


@r.get('/esic/pagina')
def pagina(request: Request):
    u = exige(request, 'atendimento_config')
    o = request.state.orgao; b = o['banco']
    c = A.conf(b)
    nome, url, ato = SIC.norma(b, c)
    sug = [] if ato else SIC.sugestoes_norma(b)
    return T('esic_pagina', request, u, A=A, abas=_abas('pagina', 'esic'), c=c, ato=ato, norma_nome=nome, norma_url=url, sugestoes=sug,
             tipos_leg=_tipos(b), autoridades=_autoridades(b), ident=_ident(b), **_ctx('esic'))


@r.post('/esic/pagina')
async def pagina_post(request: Request):
    u = exige(request, 'atendimento_config'); f = await ler_form(request)
    b = request.state.orgao['banco']
    c = A.conf(b)
    if f.get('acao') == 'usar_norma':
        lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
        if not lid or not db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)):
            return ir(VOLTA, 'Ato não encontrado na Legislação.', request)
        c['norma_legislacao_id'] = lid
        db.set_cfg(b, 'atendimento', c)
        auditar(request, 'e-SIC: norma local da LAI vinculada à Legislação')
        return ir(VOLTA, 'Norma vinculada. Ela já aparece na página do e-SIC.', request)
    for k in ('unidade', 'autoridade1_cargo', 'autoridade2_cargo', 'norma_nome', 'norma_url'):
        c[k] = (f.get(k) or '').strip()[:300]
    if c['norma_url'] and not c['norma_url'].startswith(('https://', 'http://', '/')):
        return ir(VOLTA, 'O endereço da norma precisa começar com https:// (ou /).', request)
    lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
    c['norma_legislacao_id'] = lid if lid and db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)) else None
    ids = {x['id'] for x in _autoridades(b)}
    for k in ('autoridade1_id', 'autoridade2_id'):
        v = str(f.get(k) or '')
        c[k] = int(v) if v.isdigit() and int(v) in ids else None
    if c.get('autoridade1_id') and c['autoridade1_id'] == c.get('autoridade2_id'):
        return ir(VOLTA, 'A autoridade da 2ª instância precisa ser outra pessoa.', request)
    db.set_cfg(b, 'atendimento', c)
    auditar(request, 'e-SIC: página do e-SIC (unidade, norma, autoridades) salva')
    return ir(VOLTA, 'Página do e-SIC salva.', request)


@r.post('/esic/classificadas/declarar')
async def declarar(request: Request):
    u = exige(request, 'atendimento_config'); f = await ler_form(request)
    b = request.state.orgao['banco']
    anos_ok = set(SIC.anos(b))
    if f.get('retirar'):
        a = int(f['ano']) if str(f.get('ano') or '').isdigit() else 0
        SIC.retirar(b, a)
        auditar(request, f'Informações classificadas: declaração de inexistência de {a} retirada')
        return ir(VOLTA_CL, f'Declaração de {a} retirada.', request)
    anos = sorted((a for a in anos_ok if f.get(f"ano_{a}")), reverse=True)
    if not anos:
        return ir(VOLTA_CL, 'Marque pelo menos um ano.', request)
    com = [a for a in anos if SIC.tem_no_ano(b, a)]
    if com:
        return ir(VOLTA_CL, f"Há informação classificada cadastrada em {', '.join(map(str, com))}: a declaração de inexistência não cabe nesse ano.", request)
    for a in anos:
        SIC.declarar(b, a, f.get('texto', ''), u['nome'])
    auditar(request, f"Informações classificadas: declaração de inexistência de {', '.join(map(str, anos))}")
    return ir(VOLTA_CL, f"Declaração publicada para {', '.join(map(str, anos))}.", request)


@r.post('/esic/classificadas/conferir')
async def conferir(request: Request):
    exige(request, 'atendimento_config'); await ler_form(request)
    SIC.conferir(request.state.orgao['banco'])
    auditar(request, 'Informações classificadas: rol conferido')
    return ir(VOLTA_CL, 'Rol marcado como conferido hoje.', request)
