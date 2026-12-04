"""Canais oficiais do órgão num lugar só (04/12/2026): YouTube e Facebook/Instagram.

Cada coisa é configurada UMA vez (tela /admin/redes-sociais, uma aba por rede) e daqui vai para onde é usada:
- YouTube: canal em cfg "transmissao" (detecção do ao vivo, Transmissões) + linha "youtube" de Redes sociais
  (ícone no rodapé e últimos vídeos no bloco "Nas redes"); chave da API em credenciais_orgao.
- Meta: token em credenciais_orgao + página/Instagram em cfg "meta_conta" + linhas "facebook"/"instagram" de Redes sociais.
As linhas dessas três redes deixam de ser editadas na aba Redes sociais (lá ficam só para ver, com o link para a tela delas)."""
from . import db

GERIDAS = {'youtube': ('/admin/redes-sociais?aba=youtube', 'Redes sociais → YouTube'), 'facebook': ('/admin/redes-sociais?aba=facebook', 'Redes sociais → Facebook e Instagram'),
           'instagram': ('/admin/redes-sociais?aba=facebook', 'Redes sociais → Facebook e Instagram')}
ORDEM = {'facebook': 10, 'instagram': 20, 'youtube': 30}
NOMES = {'youtube': 'YouTube', 'facebook': 'Facebook', 'instagram': 'Instagram'}

def linhas(b):
    return list((db.cfg(b, 'identidade', {}) or {}).get('redes_v2') or [])

def linha(b, tipo):
    return next((x for x in linhas(b) if x.get('tipo') == tipo), None)

def gravar_linha(b, tipo, url, conta=''):
    """Cria, troca ou (url vazia) remove a linha da rede em Redes sociais, mantendo a ordem escolhida."""
    ident = db.cfg(b, 'identidade', {}) or {}
    redes = list(ident.get('redes_v2') or [])
    atual = next((x for x in redes if x.get('tipo') == tipo), None)
    redes = [x for x in redes if x.get('tipo') != tipo]
    if url:
        redes.append({'tipo': tipo, 'nome': NOMES[tipo], 'url': url[:300], 'conta': (conta or '')[:60],
                      'ordem': (atual or {}).get('ordem', ORDEM[tipo])})
    redes.sort(key=lambda x: x.get('ordem', 100))
    ident['redes_v2'] = redes
    ident['redes'] = [[x['nome'], x['url']] for x in redes]  # compatibilidade com o rodapé antigo
    db.set_cfg(b, 'identidade', ident)

# ---------- YouTube ----------
def youtube(b):
    t = db.cfg(b, 'transmissao', {}) or {}
    return {'canal': t.get('canal', ''), 'canal_url': t.get('canal_url', ''), 'mostrar': t.get('mostrar_redes', True), 'linha': linha(b, 'youtube')}

def salvar_youtube(b, canal, url='', mostrar=None):
    """Grava o canal (ID UC… já conferido) e replica: Transmissões e linha do YouTube em Redes sociais."""
    t = db.cfg(b, 'transmissao', {}) or {}
    if mostrar is None:
        mostrar = t.get('mostrar_redes', True)
    url = url if (url or '').startswith('https://') else ''
    t.update({'canal': (canal or '')[:60], 'canal_url': url[:200], 'mostrar_redes': bool(mostrar)})
    db.set_cfg(b, 'transmissao', t)
    if canal and mostrar:
        gravar_linha(b, 'youtube', url or f'https://www.youtube.com/channel/{canal}', canal)
    else:
        gravar_linha(b, 'youtube', '')

# ---------- Facebook e Instagram ----------
def meta_links(b):
    fb, ig = linha(b, 'facebook'), linha(b, 'instagram')
    return {'facebook': (fb or {}).get('url', ''), 'instagram': (ig or {}).get('url', '')}

def sync_meta(b, info):
    """Depois de cadastrar o token: cria as linhas que faltam (Facebook pela página; Instagram pelo usuário vinculado).
    Endereços já escolhidos pelo órgão são mantidos."""
    if not info:
        return
    for tipo, chave in (('facebook', 'pagina_id'), ('instagram', 'instagram_id')):  # ID digitado antes deixa de valer quando o token informa o dele
        x = linha(b, tipo)
        if x and x.get('conta') and info.get(chave):
            gravar_linha(b, tipo, x['url'], '')
    if not linha(b, 'facebook') and info.get('pagina_id'):
        gravar_linha(b, 'facebook', f"https://www.facebook.com/{info['pagina_id']}")
    if not linha(b, 'instagram') and info.get('instagram_usuario'):
        gravar_linha(b, 'instagram', f"https://www.instagram.com/{info['instagram_usuario']}")

def salvar_links_meta(b, fb_url, ig_url):
    """Endereços públicos do Facebook e do Instagram (ícones do rodapé). Vazio = sem a rede. A conta de cada um vem do token."""
    for tipo, url in (('facebook', fb_url), ('instagram', ig_url)):
        atual = linha(b, tipo)
        gravar_linha(b, tipo, url, '')
