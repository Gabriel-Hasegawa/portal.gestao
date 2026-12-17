"""Página da proposta comercial no portal de demonstração e o registro da navegação a partir dela (17/12/2026)."""
import asyncio, secrets, time
from datetime import date
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response
from starlette.requests import Request as _Req
from . import config, db, propostas as PR, metricas as MT
from .web import templates

r = APIRouter(prefix='/_p')
IDADE = 120 * 86400


def _da_demo(request, codigo):
    o = request.state.orgao
    if config.PAPEL == 'no':
        return None
    p = PR.uma(codigo=codigo) if len(codigo) <= 64 else None
    return p if p and p['demo_orgao_id'] == o['id'] and not o.get('no_id') else None


@r.get('/proposta/{codigo}')
def pagina(request: Request, codigo: str, previa: str = ''):
    p = _da_demo(request, codigo)
    if not p:
        raise HTTPException(404)
    o = request.state.orgao
    previa = previa == '1' and bool(request.session.get('gestor'))
    vis = request.cookies.get(PR.COOKIE_V) or secrets.token_urlsafe(16)
    robo = MT.ROBOS.search(request.headers.get('user-agent', '') or '') is not None
    if not previa and not robo:
        PR.evento(p['id'], 'abertura', PR.chave_visitante(vis))
    resp = templates.TemplateResponse(request, 'proposta/pagina.html', dict(
        request=request, p=p, demo=o, itens=p['itens'], totais=PR.totais(p['itens']), cob=PR.COBRANCAS, previa=previa,
        vencida=bool(p['validade'] and p['validade'] < date.today()), plataforma=config.NOME_PLATAFORMA,
        paragrafos=[x.strip() for x in (p['texto'] or '').split('\n\n') if x.strip()],
        condicoes=[x.strip() for x in (p['condicoes'] or '').split('\n\n') if x.strip()]),
        headers={'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex, nofollow', 'Referrer-Policy': 'no-referrer'})
    if not previa:
        seg = dict(max_age=IDADE, httponly=True, samesite='lax', secure=config.COOKIE_SEGURO)
        resp.set_cookie(PR.COOKIE, p['codigo'], **seg)
        resp.set_cookie(PR.COOKIE_V, vis, **seg)
    return resp


@r.post('/proposta/{codigo}/lida')
def lida(request: Request, codigo: str):
    p = _da_demo(request, codigo)
    vis = PR.chave_visitante(request.cookies.get(PR.COOKIE_V, ''))
    if p and vis:
        ja = db.um(db.PLATAFORMA, "SELECT 1 x FROM proposta_eventos WHERE proposta_id=%s AND tipo='lida' AND visitante=%s", (p['id'], vis))
        if not ja:
            primeira = not db.um(db.PLATAFORMA, "SELECT 1 x FROM proposta_eventos WHERE proposta_id=%s AND tipo='lida'", (p['id'],))
            PR.evento(p['id'], 'lida', vis)
            if primeira:
                PR.avisar_abertura(p)
    return Response(status_code=204)


_CACHE = {}

def _proposta_id(codigo, orgao_id):
    agora = time.time()
    c = _CACHE.get(codigo)
    if c and agora - c[0] < 60:
        return c[1]
    p = PR.uma(codigo=codigo) if codigo and len(codigo) <= 64 else None
    pid = p['id'] if p and p['demo_orgao_id'] == orgao_id else None
    if len(_CACHE) > 2000:
        _CACHE.clear()
    _CACHE[codigo] = (agora, pid)
    return pid


class RastreioProposta:
    """Quem chegou pelo link de uma proposta: cada página do portal de demonstração aberta (GET 200) vira um evento."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or config.PAPEL == 'no' or scope['method'] != 'GET' or not scope['path'].startswith('/_p/'):
            return await self.app(scope, receive, send)
        caminho = scope['path'][3:]
        if caminho.startswith('/proposta/') or caminho.startswith(MT.FORA):
            return await self.app(scope, receive, send)
        req = _Req(scope)
        cod = req.cookies.get(PR.COOKIE)
        o = (scope.get('state') or {}).get('orgao')
        if not cod or not o or MT.ROBOS.search(req.headers.get('user-agent', '') or ''):
            return await self.app(scope, receive, send)
        status = {}
        async def enviar(msg):
            if msg['type'] == 'http.response.start':
                status['s'] = msg['status']
            await send(msg)
        await self.app(scope, receive, enviar)
        if status.get('s') == 200:
            vis = PR.chave_visitante(req.cookies.get(PR.COOKIE_V, ''))
            def _grava():
                try:
                    pid = _proposta_id(cod, o['id'])
                    if pid:
                        PR.evento(pid, 'pagina', vis, MT.secao(caminho), caminho)
                except Exception:
                    pass
            await asyncio.to_thread(_grava)
