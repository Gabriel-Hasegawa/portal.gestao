"""Painel → Legislação → Governo digital (09/12/2026, PNTP 15.5): vincula o ato da Legislação do portal que regulamenta
a Lei 14.129/2021. Regras em app/governo_digital.py."""
from fastapi import APIRouter, Request
from . import db, governo_digital as GD
from .admin import T
from .web import ler_form, ir, exige, auditar
from .admin_sic import _tipos

r = APIRouter(prefix='/_a')
VOLTA = '/admin/governo-digital'


@r.get('/governo-digital')
def pagina(request: Request):
    u = exige(request, 'editar'); b = request.state.orgao['banco']
    c = GD.conf(b)
    nome, url, ato = GD.norma(b, c)
    return T('governo_digital', request, u, c=c, ato=ato, norma_nome=nome, norma_url=url, sugestoes=[] if ato else GD.sugestoes(b), tipos_leg=_tipos(b))


@r.post('/governo-digital')
async def salvar(request: Request):
    u = exige(request, 'editar'); f = await ler_form(request)
    b = request.state.orgao['banco']
    c = GD.conf(b)
    lid = int(f['legislacao_id']) if str(f.get('legislacao_id') or '').isdigit() else None
    if lid and not db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)):
        return ir(VOLTA, 'Ato não encontrado na Legislação.', request)
    c['legislacao_id'] = lid
    if f.get('acao') != 'usar':
        c['norma_nome'] = (f.get('norma_nome') or '').strip()[:300]
        c['norma_url'] = (f.get('norma_url') or '').strip()[:500]
        if c['norma_url'] and not c['norma_url'].startswith(('https://', 'http://', '/')):
            return ir(VOLTA, 'O endereço da norma precisa começar com https:// (ou /).', request)
    db.set_cfg(b, GD.CHAVE, c)
    auditar(request, 'Governo digital: norma da Lei 14.129/2021 ' + ('vinculada à Legislação' if lid else 'salva'))
    return ir(VOLTA, 'Norma do Governo Digital salva.' + (' Ela já aparece na Carta de Serviços e conta no PNTP 15.5.' if lid or c.get('norma_nome') else ''), request)
