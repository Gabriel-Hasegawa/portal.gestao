"""Redes sociais (Fase 9): últimas publicações das contas oficiais, só por fonte oficial.

- YouTube (04/12/2026): feed público do canal (youtube.com/feeds/videos.xml), SEM chave e sem cota; conta = ID do canal (UC…),
  descoberto sozinho pelo endereço do canal quando a aba Redes sociais é salva.
- Instagram / Facebook: token "meta" do órgão (Credenciais de API). Conta = a da linha ou, vazia, a página e o Instagram
  descobertos no próprio token quando ele é cadastrado (cfg meta_conta, 04/12/2026).
- Outras redes (X, TikTok, LinkedIn, WhatsApp): só o link com ícone — sem API gratuita/oficial adequada.
- As miniaturas são baixadas e servidas pelo próprio portal (/midia): o navegador do cidadão não fala com servidores das redes (LGPD).
- Sem credencial ou sem conta informada: nada a fazer (lista vazia). Erros registram só o código HTTP (as URLs levam o token)."""
import secrets
from datetime import datetime, timezone
from pathlib import Path
import re
import httpx
from .. import config, db, credenciais as CR
from .comum import anotar

GRAPH = 'https://graph.facebook.com/v21.0'
RSS = 'https://www.youtube.com/feeds/videos.xml'
MAX = 6
TIPOS = ('youtube', 'instagram', 'facebook')

def _get(fonte, url, params):
    import time
    t0 = time.monotonic()
    try:
        with httpx.Client(timeout=30, headers={'User-Agent': config.USER_AGENT, 'Accept': 'application/json'}) as c:
            r = c.get(url, params=params)
    except Exception as e:
        anotar(fonte, url, params, 0, int((time.monotonic() - t0) * 1000), erro=type(e).__name__)
        raise RuntimeError(f'falha de conexão ({type(e).__name__})') from None
    ms = int((time.monotonic() - t0) * 1000)
    if r.status_code != 200:
        motivo = ''
        try:  # a Graph API diz o motivo (sem o token); 04/12/2026
            e = (r.json() or {}).get('error') or {}
            motivo = re.sub(r'EAA[A-Za-z0-9]+', '***', str(e.get('message') or ''))[:200]
            if e.get('code'):
                motivo += f" (código {e['code']})"
        except Exception:
            pass
        anotar(fonte, url, params, r.status_code, ms, erro=f'HTTP {r.status_code}' + (f': {motivo}' if motivo else ''))
        raise RuntimeError(f'HTTP {r.status_code}' + (f': {motivo}' if motivo else ''))
    d = r.json()
    anotar(fonte, url, params, 200, ms, d)
    return d

def _miniatura(o, url):
    """Baixa a imagem (até 3 MB, formato conferido) para a pasta de mídia do órgão. Devolve a URL local ou ''."""
    if not url or not url.startswith('https://'):
        return ''
    if db.ENSAIO.get() is not None:
        return ''
    from ..imagens import validar_upload, LIMITE_UPLOAD
    try:
        with httpx.Client(timeout=30, follow_redirects=True, headers={'User-Agent': config.USER_AGENT}) as c:
            r = c.get(url)
        dados = r.content[:LIMITE_UPLOAD + 1]
        ext = validar_upload(dados)
    except Exception:
        return ''
    pasta = Path(config.DADOS_DIR) / o['slug'] / 'midia'
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f'{secrets.token_hex(16)}.{ext}'
    (pasta / nome).write_bytes(dados)
    return f'/midia/{nome}'

def youtube(o, conta, key=None):
    """Últimos vídeos pelo feed público do canal: sem chave e sem cota (04/12/2026)."""
    import time
    import xml.etree.ElementTree as ET
    if not conta.startswith('UC') or len(conta) != 24:
        raise RuntimeError('ID do canal deve começar com UC e ter 24 caracteres')
    t0 = time.monotonic(); q = {'channel_id': conta}
    try:
        with httpx.Client(timeout=30, headers={'User-Agent': config.USER_AGENT}) as c:
            r = c.get(RSS, params=q)
    except Exception as e:
        anotar('redes', RSS, q, 0, int((time.monotonic() - t0) * 1000), erro=type(e).__name__)
        raise RuntimeError(f'falha de conexão ({type(e).__name__})') from None
    ms = int((time.monotonic() - t0) * 1000)
    if r.status_code != 200:
        anotar('redes', RSS, q, r.status_code, ms, erro=f'HTTP {r.status_code}')
        raise RuntimeError(f'HTTP {r.status_code}' + (' (canal não encontrado)' if r.status_code == 404 else ''))
    ns = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
    try:
        raiz = ET.fromstring(r.content)
    except ET.ParseError:
        anotar('redes', RSS, q, 200, ms, erro='resposta não é o feed esperado')
        raise RuntimeError('resposta não é o feed esperado') from None
    out = []
    for e in raiz.findall('a:entry', ns)[:MAX]:
        vid = e.findtext('yt:videoId', '', ns)
        if not vid:
            continue
        out.append({'rede': 'youtube', 'texto': (e.findtext('a:title', '', ns) or '')[:200], 'link': f'https://www.youtube.com/watch?v={vid}',
                    'quando': e.findtext('a:published', '', ns), 'img_origem': f'https://i.ytimg.com/vi/{vid}/mqdefault.jpg'})
    anotar('redes', RSS, q, 200, ms, {'items': [{'titulo': x['texto'], 'link': x['link'], 'quando': x['quando']} for x in out]})
    return out

def instagram(o, conta, token):
    d = _get('redes', f'{GRAPH}/{conta}/media', {'fields': 'caption,media_type,media_url,thumbnail_url,permalink,timestamp', 'limit': MAX, 'access_token': token})
    return [{'rede': 'instagram', 'texto': (x.get('caption') or '')[:200], 'link': x.get('permalink', ''), 'quando': x.get('timestamp', ''),
             'img_origem': x.get('thumbnail_url') if x.get('media_type') == 'VIDEO' else x.get('media_url', '')} for x in d.get('data', []) if x.get('permalink')]

def facebook(o, conta, token):
    d = _get('redes', f'{GRAPH}/{conta}/posts', {'fields': 'message,permalink_url,created_time,full_picture', 'limit': MAX, 'access_token': token})
    return [{'rede': 'facebook', 'texto': (x.get('message') or '')[:200], 'link': x.get('permalink_url', ''), 'quando': x.get('created_time', ''),
             'img_origem': x.get('full_picture', '')} for x in d.get('data', []) if x.get('permalink_url')]

def contas(o):
    """[(tipo, conta)] a sincronizar. Facebook/Instagram sem conta na linha usam o que o token da Meta informou (04/12/2026)."""
    b = o['banco']
    ident = db.cfg(b, 'identidade', {}) or {}
    mc = db.cfg(b, 'meta_conta', {}) or {}
    auto = {'facebook': mc.get('pagina_id', ''), 'instagram': mc.get('instagram_id', '')}
    out = []
    for r in ident.get('redes_v2', []):
        if r.get('tipo') in TIPOS:
            # Facebook/Instagram: vale a página/Instagram do token (um ID digitado antes não funciona com outro token)
            c = (auto.get(r['tipo']) or (r.get('conta') or '').strip()) if r['tipo'] in auto else (r.get('conta') or '').strip()
            if c:
                out.append((r['tipo'], c))
    return out

def coletaveis(o):
    """Contas que dá para coletar agora (YouTube não precisa de chave; Facebook/Instagram precisam do token)."""
    meta = CR.obter_orgao(o['banco'], 'meta')
    return [(t, c) for t, c in contas(o) if t == 'youtube' or meta]

def pendencias(o):
    """O que falta para o bloco "Nas redes" funcionar, em frases para a tela (04/12/2026)."""
    b = o['banco']
    ident = db.cfg(b, 'identidade', {}) or {}
    linhas = [r for r in ident.get('redes_v2', []) if r.get('tipo') in TIPOS]
    if not linhas:
        return ['nenhum canal configurado: use Administração → Redes sociais → YouTube e Administração → Redes sociais → Facebook e Instagram']
    mc = db.cfg(b, 'meta_conta', {}) or {}
    tem_meta = bool(CR.obter_orgao(b, 'meta'))
    out = []
    for r in linhas:
        if (r.get('conta') or '').strip():
            if r['tipo'] != 'youtube' and not tem_meta:
                out.append(f"{r['tipo'].capitalize()}: falta o token da Meta (Administração → Redes sociais → Facebook e Instagram)")
            continue
        if r['tipo'] == 'youtube':
            out.append('YouTube: o ID do canal não foi descoberto; salve o canal de novo em Administração → Redes sociais → YouTube')
        elif not tem_meta:
            out.append(f"{r['tipo'].capitalize()}: falta o token da Meta (Administração → Redes sociais → Facebook e Instagram)")
        elif r['tipo'] == 'facebook' and not mc.get('pagina_id'):
            out.append('Facebook: não sei de qual página é o token da Meta; cadastre o token de novo em Administração → Redes sociais → Facebook e Instagram')
        elif r['tipo'] == 'instagram' and not mc.get('instagram_id'):
            out.append('Instagram: a página do token não tem Instagram vinculado (ou falta a permissão instagram_basic); gere o token de novo em Administração → Redes sociais → Facebook e Instagram')
    return list(dict.fromkeys(out))

def coletar(o, p, hoje=None):
    meta = CR.obter_orgao(o['banco'], 'meta')  # só a do próprio órgão; o YouTube não precisa de chave
    res, feed = [], []
    for tipo, conta in contas(o):
        if tipo != 'youtube' and not meta:
            continue  # sem token: só o link com ícone
        try:
            itens = {'youtube': youtube, 'instagram': instagram, 'facebook': facebook}[tipo](o, conta, meta[1] if meta else None)
            for x in itens:
                x['img'] = _miniatura(o, x.pop('img_origem', ''))
            feed += itens
            res.append((tipo, True, len(itens), f"{len(itens)} publicação(ões)"))
        except (RuntimeError, ValueError, KeyError) as e:
            res.append((tipo, False, 0, str(e)[:120]))
    if feed and db.ENSAIO.get() is None:
        feed.sort(key=lambda x: x.get('quando') or '', reverse=True)
        antigo = (db.cfg(o['banco'], 'redes_feed', {}) or {}).get('itens', [])
        db.set_cfg(o['banco'], 'redes_feed', {'itens': feed[:MAX * 2], 'atualizado': datetime.now(timezone.utc).isoformat()})
        for x in antigo:  # miniaturas que saíram do feed são apagadas
            if x.get('img', '').startswith('/midia/'):
                f = Path(config.DADOS_DIR) / o['slug'] / 'midia' / x['img'].rsplit('/', 1)[1]
                f.unlink(missing_ok=True)
    return res
