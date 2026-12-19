"""Endereço de entrada do painel (17/12/2026, pedido do DTIC de Borá).

O painel só abre para quem entra primeiro por /admin/<token>. Quem chega a /admin, /admin/login ou qualquer outra tela do painel
sem ter passado pela entrada (e sem sessão aberta) volta para o portal, como se o painel não existisse. Depois do login as URLs
são as de sempre: quem protege cada tela é a sessão (senha + segundo fator), não o token.

- O token fica só como hash (sha256 com o slug do órgão) em config 'porta_admin'; ninguém o lê de volta, só troca.
- Sem token cadastrado vale o padrão PORTA_ADMIN_PADRAO (fggfgg).
- O link do convite (/admin/primeiro-acesso) abre a entrada por conta própria, por ser de uso único.
- O acesso da Gestão (/admin/acesso-gestao, app/acesso_gestao.py) também: só entra com passe assinado pelo console, de uso único.
- Tentativas erradas de token: 30 em 10 minutos da mesma conexão bloqueiam essa conexão por 10 minutos (nem o token certo abre).
- Recuperação: o console da gestão redefine o token do órgão (ordem 'porta_admin').
"""
import hashlib, hmac, re, time
from starlette.requests import Request
from . import config, db

PADRAO = config.env('PORTA_ADMIN_PADRAO', 'fggfgg')
LIGADA = config.env('PORTA_ADMIN', '0' if config.env('TESTE') else '1') == '1'   # nos testes antigos fica desligada; teste_porta_admin liga
CHAVE = 'porta_admin'
RX = re.compile(r'[A-Za-z0-9_-]{6,64}')
LIVRES = ('/_a/primeiro-acesso', '/_a/acesso-gestao')
JANELA, MAX_ERROS = 600, 30
_CACHE, _ERROS, _ROTAS = {}, {}, set()


def hash_token(slug, token):
    return hashlib.sha256(f'portal-admin:{slug}:{token}'.encode()).hexdigest()


def _cfg(o):
    agora = time.time()
    c = _CACHE.get(o['slug'])
    if c and agora - c[0] < 15:
        return c[1]
    try:
        v = db.cfg(o['banco'], CHAVE) or {}
    except Exception:
        v = {}
    _CACHE[o['slug']] = (agora, v)
    return v


def situacao(o):
    v = _cfg(o)
    return dict(personalizado=bool(v.get('hash')), em=v.get('em'), por=v.get('por'))


def confere(o, token):
    if not RX.fullmatch(token or ''):
        return False
    h = _cfg(o).get('hash') or hash_token(o['slug'], PADRAO)
    return hmac.compare_digest(h, hash_token(o['slug'], token))


def rotas_admin(app=None):
    """Primeiro trecho de cada rota do painel (/_a/obras → 'obras'): o token não pode coincidir com nenhum."""
    if not _ROTAS and app is not None:
        for r in getattr(app, 'routes', []):
            p = getattr(r, 'path', '')
            if p.startswith('/_a/'):
                _ROTAS.add(p[4:].split('/')[0].split('{')[0])
    return _ROTAS


def validar(token, app=None):
    token = (token or '').strip()
    if not RX.fullmatch(token):
        return 'Use de 6 a 64 caracteres: letras sem acento, números, hífen ou sublinhado.'
    if token.lower() in {x.lower() for x in rotas_admin(app)} | {'admin', 'login', 'sair'}:
        return 'Esse endereço coincide com uma tela do painel. Escolha outro.'
    return ''


def gravar_hash(banco, slug, h, quem):
    from datetime import datetime
    db.set_cfg(banco, CHAVE, {'hash': h, 'em': datetime.now().strftime('%d/%m/%Y %H:%M'), 'por': quem[:120]})
    _CACHE.pop(slug, None)


def salvar(o, token, quem):
    gravar_hash(o['banco'], o['slug'], hash_token(o['slug'], token.strip()), quem)


def _bloqueada(ip):
    agora = time.time()
    lst = [t for t in _ERROS.get(ip, []) if agora - t < JANELA]
    _ERROS[ip] = lst
    return len(lst) >= MAX_ERROS


def _errou(ip):
    _ERROS.setdefault(ip, []).append(time.time())
    if len(_ERROS) > 5000:   # memória: descarta as conexões mais antigas
        for k in sorted(_ERROS, key=lambda k: _ERROS[k][-1] if _ERROS[k] else 0)[:1000]:
            _ERROS.pop(k, None)


async def _ir(send, destino):
    await send({'type': 'http.response.start', 'status': 302,
                'headers': [(b'location', destino.encode()), (b'cache-control', b'no-store'), (b'content-length', b'0'), (b'referrer-policy', b'no-referrer')]})
    await send({'type': 'http.response.body', 'body': b''})


class PortaAdmin:
    """Roda depois da sessão e do roteador por domínio (caminho já em /_a/…)."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not LIGADA or not (scope['path'] == '/_a' or scope['path'].startswith('/_a/')):
            return await self.app(scope, receive, send)
        o = (scope.get('state') or {}).get('orgao')
        s = scope.get('session')
        if not o or s is None:
            return await self.app(scope, receive, send)
        u = s.get('u')
        logado = bool(u and u.get('orgao') == o['slug'])
        seg = scope['path'][3:].strip('/')
        if seg and '/' not in seg and RX.fullmatch(seg) and seg not in rotas_admin(scope.get('app')):
            ip = config.ip_cliente(Request(scope))
            if not _bloqueada(ip) and confere(o, seg):
                s['porta'] = o['slug']
                return await _ir(send, '/admin/' if logado else '/admin/login')
            _errou(ip)
            return await _ir(send, '/')
        if logado or s.get('porta') == o['slug'] or scope['path'].startswith(LIVRES):
            return await self.app(scope, receive, send)
        return await _ir(send, '/')
