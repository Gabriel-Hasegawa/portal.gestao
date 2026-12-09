"""Painel → Administração → LGPD e governo digital (09/12/2026): encarregado de dados (PNTP 15.1) e as normas locais
que regulamentam a LGPD, o Governo Digital (PNTP 15.5) e a assinatura eletrônica. Cada norma é escolhida numa lista
com os atos da Legislação do portal que citam a lei, ou informada pelo número (ex.: Decreto 1891/2024).
Regras em app/governo_digital.py."""
import re
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from . import db, governo_digital as GD, fase8 as F
from .admin import T
from .web import ler_form, ir, exige, auditar

r = APIRouter(prefix='/_a')
VOLTA = '/admin/lgpd'
EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


@r.get('/lgpd')
def pagina(request: Request):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    c = GD.conf(b)
    esc = GD.escolhidas(b, c)
    normas = []
    for k, (titulo, lei, _) in GD.NORMAS.items():
        cands = GD.candidatos(b, k)
        if k in esc and all(x['id'] != esc[k]['id'] for x in cands):
            cands = [esc[k]] + cands
        normas.append(dict(chave=k, titulo=titulo, lei=lei, ato=esc.get(k), candidatos=cands))
    ident = db.cfg(b, 'identidade', {}) or {}
    return T('lgpd', request, u, normas=normas, ident=ident)


@r.get('/governo-digital')
def antiga(request: Request):
    return RedirectResponse('/admin/lgpd#governo_digital', 303)


@r.post('/lgpd')
async def salvar(request: Request):
    u = exige(request, 'editar'); f = await ler_form(request)
    b = request.state.orgao['banco']
    c = GD.conf(b)
    erros = []
    for k, (titulo, _, _) in GD.NORMAS.items():
        txt = ' '.join(str(f.get(f'num_{k}') or '').split())
        sel = str(f.get(f'ato_{k}') or '')
        if txt:
            i = F.localizar(b, txt)
            if not i:
                erros.append(f'{titulo}: “{txt}” não está na Legislação do portal (escreva como “Decreto 1891/2024” ou cadastre o ato antes)')
                continue
            c['normas'][k] = i
        elif sel.isdigit() and db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (int(sel),)):
            c['normas'][k] = int(sel)
        else:
            c['normas'].pop(k, None)
    if erros:
        return ir(VOLTA, 'Não salvo: ' + '; '.join(erros) + '.', request)
    ident = db.cfg(b, 'identidade', {}) or {}
    nome, email = ' '.join(str(f.get('encarregado') or '').split())[:160], str(f.get('encarregado_email') or '').strip()[:160]
    if email and not EMAIL.match(email):
        return ir(VOLTA, 'Não salvo: e-mail do encarregado inválido.', request)
    if (nome, email) != (ident.get('encarregado') or '', ident.get('encarregado_email') or ''):
        ident.update(encarregado=nome, encarregado_email=email)
        db.set_cfg(b, 'identidade', ident)
    db.set_cfg(b, GD.CHAVE, c)
    auditar(request, 'LGPD e governo digital: encarregado e normas salvos')
    return ir(VOLTA, 'Salvo. As normas aparecem na Política de privacidade' + (' e a do Governo Digital também na Carta de Serviços.' if c['normas'].get('governo_digital') else '.'), request)
