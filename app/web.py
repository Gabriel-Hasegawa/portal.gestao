"""Peças comuns: resolução do órgão pelo domínio, templates, sessão e proteção de formulários."""
import re
import time
from datetime import date, datetime
from pathlib import Path
from fastapi import Request, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from . import config, db, eleicao
from .catalogo import MOD, serve, CLASSES, SITUACOES, PERFIS, BASE_LEGAL, PODE, TEMAS
from .security import token, mascara_ip

templates = Jinja2Templates(directory=str(Path(__file__).parent / 'templates'))

def br(d):
    if not d:
        return ''
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    if isinstance(d, datetime):
        if d.tzinfo:  # horário de Brasília (TZ do container), qualquer que seja o fuso da sessão do banco
            d = d.astimezone()
        return d.strftime('%d/%m/%Y %H:%M')
    return d.strftime('%d/%m/%Y')

def data_hora_form(f, campo='publicado_em'):
    """Data e hora digitadas em dois campos opcionais (<campo>_data e <campo>_hora; aceita também o antigo <campo> único).
    Data vazia = None (o sistema usa o momento da aprovação/publicação); hora vazia = 08h00. ValueError se inválida."""
    d, h = (f.get(campo + '_data') or '').strip(), (f.get(campo + '_hora') or '').strip()
    if not d and (f.get(campo) or '').strip():
        v = datetime.fromisoformat(f[campo].strip())
    elif d:
        v = datetime.fromisoformat(f"{d}T{h or '08:00'}")
    else:
        return None
    return v.astimezone() if v.tzinfo is None else v  # hora local do servidor (TZ do contêiner)

def moeda(v):
    if v is None:
        return '—'
    s = f'{float(v):,.2f}'
    return 'R$ ' + s.replace(',', 'X').replace('.', ',').replace('X', '.')

def _rgb(h):
    h = (h or '#1D4E89').lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) == 6 else (29, 78, 137)

def mistura(cor, outra, t):
    """Mistura duas cores #RRGGBB (t = peso da segunda)."""
    a, b = _rgb(cor), _rgb(outra)
    return '#%02X%02X%02X' % tuple(round(x + (y - x) * t) for x, y in zip(a, b))

def iniciais(nome):
    p = [x for x in (nome or '').split() if x[:1].isalpha() and x.lower() not in ('de', 'da', 'do', 'dos', 'das', 'e')]
    return ((p[0][:1] + p[-1][:1]) if len(p) > 1 else (p[0][:2] if p else '?')).upper()

# Ícones de traço 24×24 (caminhos do protótipo do painel + ícones do portal)
ICONES = {
    'painel': 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
    'lista': 'M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6',
    'home': 'M3 4h18v6H3zM3 14h8v6H3zM15 14h6v6h-6z',
    'rede_instagram': 'M4 4h16v16H4zM12 8.5a3.5 3.5 0 1 0 0 7a3.5 3.5 0 1 0 0-7M17 6.8v.4',
    'rede_facebook': 'M14 8h3V4h-3a4 4 0 0 0-4 4v3H7v4h3v6h4v-6h3l1-4h-4V8z',
    'rede_youtube': 'M3 7.5C3 6 4 5 5.5 5h13C20 5 21 6 21 7.5v9c0 1.5-1 2.5-2.5 2.5h-13C4 19 3 18 3 16.5zM10 9v6l5-3z',
    'rede_x': 'M4 4l16 16M20 4L4 20',
    'rede_tiktok': 'M14 4v10.5a3.5 3.5 0 1 1-3.5-3.5M14 4c.5 2.5 2.5 4 5 4',
    'rede_whatsapp': 'M4 20l1.3-4A8 8 0 1 1 8 18.7zM9 9c0 3 3 6 6 6l1-1.5-2-1-1 1c-1-.5-2-1.5-2.5-2.5l1-1-1-2z',
    'rede_linkedin': 'M4 4h16v16H4zM8 10v6M8 7.5v.5M12 16v-6M12 13c0-2 4-2.5 4 0v3',
    'rede_outra': 'M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1',
    'midia': 'M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 6M14 9.5a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0',
    'ident': 'M3 5h18v14H3zM6 16c.8-2 5.2-2 6 0M7 10.5a2 2 0 1 0 4 0a2 2 0 1 0-4 0M15 9h3M15 12h3M15 15h2',
    'vereadores': 'M5 7.5a4 4 0 1 0 8 0a4 4 0 1 0-8 0M2 21c0-4 3-6 7-6s7 2 7 6M16 3.5a4 4 0 0 1 0 7.5M18 15c2.5.5 4 2.5 4 6',
    'sessoes': 'M4 5h16v16H4zM4 9h16M8 3v4M16 3v4M9 15l2 2 4-4',
    'proposicoes': 'M6 3h9l4 4v14H6zM15 3v4h4M9 11h6M9 14h6M9 17h4',
    'emendas': 'M4 6a8 3 0 1 0 16 0a8 3 0 1 0-16 0M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6',
    'diario': 'M4 5h13v14a2 2 0 0 0 2 2H6a2 2 0 0 1-2-2zM17 9h3v10a2 2 0 0 1-2 2M7 9h7M7 13h7M7 17h4',
    'transm': 'M3 6h13v12H3zM16 10l5-3v10l-5-3',
    'bases': 'M4 6a8 3 0 1 0 16 0a8 3 0 1 0-16 0M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
    'integ': 'M4 12a8 8 0 0 1 14-5.3L20 5v6h-6l2.3-2.3A5 5 0 0 0 7 12M20 12a8 8 0 0 1-14 5.3L4 19v-6h6l-2.3 2.3A5 5 0 0 0 17 12',
    'indicadores': 'M4 4v16h16M8 16v-5M12 16V8M16 16v-3',
    'esic': 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 11v6M12 7.5v.01',
    'ouvidoria': 'M4 5h16v11H9l-5 4zM8 9h8M8 12h5',
    'participacao': 'M3 10v4h4l6 5V5l-6 5zM16.5 9a4 4 0 0 1 0 6M19 6.5a7.5 7.5 0 0 1 0 11',
    'mods': 'M4 7h9M17 7h3M4 17h3M11 17h9M15 4v6M9 14v6',
    'eleicao': 'M4 11h16v9H4zM8 11V4h8v7M10 7h4M4 15h16',
    'lgpd': 'M5 11h14v10H5zM8 11V8a4 4 0 0 1 8 0v3M12 15v2',
    'users': 'M5 7.5a4 4 0 1 0 8 0a4 4 0 1 0-8 0M2 21c0-4 3-6 7-6 1.6 0 3 .3 4.1.9M18 14v7M14.5 17.5h7',
    'perfil': 'M8 8a4 4 0 1 0 8 0a4 4 0 1 0-8 0M4 21c0-4 3.5-6 8-6s8 2 8 6',
    'orgaos': 'M4 21V9l8-5 8 5v12M9 21v-6h6v6M8 11h.01M12 11h.01M16 11h.01M2 21h20',
    'operacao': 'M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zM10 20a2 2 0 0 0 4 0',
    'aud': 'M3 12a9 9 0 1 0 3-6.7M3 4v4h4M12 7v5l3 2',
    # portal
    'busca': 'M4 11a7 7 0 1 0 14 0a7 7 0 1 0-14 0M20 20l-4-4',
    'grafico': 'M4 4v16h16M8 16v-5M12 16V8M16 16v-3',
    'atendimento': 'M4 13a8 8 0 0 1 16 0M4 13v4h3v-5H4M20 13v4h-3v-5h3M17 17c0 2-2 3-5 3',
    'predio': 'M3 21h18M5 21V10M19 21V10M9 21v-7h6v7M2 10l10-6 10 6',
    'saude': 'M12 21s-8-5-8-11a4.5 4.5 0 0 1 8-2.8A4.5 4.5 0 0 1 20 10c0 6-8 11-8 11zM9 11h6M12 8v6',
    'educacao': 'M2 9l10-5 10 5-10 5zM6 11v5c3 2.5 9 2.5 12 0v-5M22 9v6',
    'tributos': 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6M9 16h3',
    'empresas': 'M3 8h18v12H3zM8 8V5h8v3M3 13h18',
    'carteira': 'M3 8h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 8l12-4v4M16 14h2',
    'calendario': 'M4 6h16v14H4zM4 10h16M8 3v5M16 3v5M8 14h2M14 14h2M8 17h2',
    'carro': 'M5 16v-5l2-5h10l2 5v5zM5 16v2h3v-2M16 16v2h3v-2M5 11h14M8 13.5h.01M16 13.5h.01',
    'lixo': 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6',
    'cidade': 'M3 21h18M5 21V8l5-3v16M10 21V10h9v11M13 13h3M13 17h3',
    'social': 'M8 7a3 3 0 1 0 6 0a3 3 0 1 0-6 0M3 21c0-3.5 3-6 8-6s8 2.5 8 6M17 4a3 3 0 0 1 0 6',
    'local': 'M12 21s-7-6.1-7-11.5A7 7 0 0 1 19 9.5C19 14.9 12 21 12 21zM9.5 9.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0',
    'relogio': 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 7v5l3 2',
    'email': 'M3 6h18v12H3zM3 7l9 6 9-6',
    'pergunta': 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5v.7M12 17h.01',
    'telefone': 'M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z',
    'whatsapp': 'M4 20l1.5-4A8 8 0 1 1 9 19.5z',
    'radar': 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M8 12a4 4 0 1 0 8 0a4 4 0 1 0-8 0M12 12l6-6',
    'estrela': 'M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z',
    'topo': 'M12 19V5M5 12l7-7 7 7',
    'cadeado': 'M5 11h14v10H5zM8 11V8a4 4 0 0 1 8 0v3',
    'seta': 'M5 12h14M13 6l6 6-6 6',
    'acess': 'M12 4a1.5 1.5 0 1 0 0 .01M6 8l6 1.2L18 8M12 9.2V14m0 0l-3 6m3-6l3 6',
    'libras': 'M8 13V5a1.5 1.5 0 0 1 3 0v6M11 11V4a1.5 1.5 0 0 1 3 0v7M14 11V5.5a1.5 1.5 0 0 1 3 0V14a6 6 0 0 1-6 6h-1a6 6 0 0 1-5-3l-2.5-4a1.5 1.5 0 0 1 2.5-1.6L8 13',
    'play': 'M8 5v14l11-7z',
    'selo': 'M12 2l2.4 1.8 3-.2.9 2.8 2.5 1.7-1 2.9 1 2.9-2.5 1.7-.9 2.8-3-.2L12 20l-2.4-1.8-3 .2-.9-2.8-2.5-1.7 1-2.9-1-2.9 2.5-1.7.9-2.8 3 .2zM8.5 11.5l2.3 2.3 4.7-4.6',
    'camera': 'M3 7h12v10H3zM15 11l6-3.5v9L15 13',
    'menu': 'M4 6h16M4 12h16M4 18h16',
    'cor': 'M12 3a9 9 0 1 0 0 18c1.1 0 1.6-.9 1.2-1.8-.5-1 .2-2.2 1.3-2.2H17a4 4 0 0 0 4-4c0-4.4-4-8-9-8zM7.5 11.5h.01M10 7.5h.01M15 7.5h.01',
    'estrutura': 'M10 3h4v4h-4zM4 17h4v4H4zM16 17h4v4h-4zM12 7v5M6 17v-3h12v3',
    # previsão do tempo (15/11/2026)
    'sol': 'M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4',
    'lua': 'M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z',
    'nuvem': 'M7 18h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 6 11a3.5 3.5 0 0 0 1 7z',
    'sol_nuvem': 'M8 3v1.5M3.5 8H2M4.6 4.6l1 1M11.4 4.6l-1 1M5.5 9.8A3 3 0 1 1 10.6 6.7M9 20h8a3.5 3.5 0 0 0 .4-6.98A5 5 0 0 0 8 13.5a3.25 3.25 0 0 0 1 6.5z',
    'garoa': 'M7 14h10a3.5 3.5 0 0 0 .4-6.98A5 5 0 0 0 6 7.5a3.25 3.25 0 0 0 1 6.5zM8 17v1M12 17v1M16 17v1M10 20v1M14 20v1',
    'chuva': 'M7 14h10a3.5 3.5 0 0 0 .4-6.98A5 5 0 0 0 6 7.5a3.25 3.25 0 0 0 1 6.5zM8 17l-1 3M12 17l-1 3M16 17l-1 3',
    'tempestade': 'M7 14h10a3.5 3.5 0 0 0 .4-6.98A5 5 0 0 0 6 7.5a3.25 3.25 0 0 0 1 6.5zM13 14l-3 4h4l-3 4',
    'nevoeiro': 'M4 9h16M3 13h18M5 17h14',
    'gota': 'M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z',
    'funil': 'M3 5h18l-7 8.5V19l-4 2v-7.5z',
    # 07/12/2026: ícones de tema das unidades (círculo sem foto no organograma e no cartão)
    'obras': 'M4 17h16M6 17v-3a6 6 0 0 1 12 0v3M12 8V5M9 9.5V7M15 9.5V7',
    'tecnologia': 'M3 5h18v11H3zM8 20h8M12 16v4',
    'financas': 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM14.5 9.5c-.5-1-1.5-1.5-2.5-1.5-1.5 0-2.5.8-2.5 2s1 1.6 2.5 2 2.5.9 2.5 2-1 2-2.5 2c-1 0-2-.5-2.5-1.5M12 6.5V8M12 16v1.5',
    'administracao': 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
    'agricultura': 'M12 21v-9M12 12C12 7 8 5 4 5c0 4 3 7 8 7zM12 14c0-4 3-6 8-6 0 4-3 6-8 6z',
    'meio_ambiente': 'M12 22v-6M12 3l6 8h-3l4 5H5l4-5H6z',
    'cultura': 'M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0a3 3 0 0 1 6 0zM20 16a3 3 0 1 1-6 0a3 3 0 0 1 6 0z',
    'esporte': 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM3.5 9.5h17M3.5 14.5h17M12 3c-3 3-3 15 0 18M12 3c3 3 3 15 0 18',
    'seguranca': 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
    'juridico': 'M12 4v16M7 20h10M5 7h14M5 7l-3 6a3 3 0 0 0 6 0zM19 7l-3 6a3 3 0 0 0 6 0z',
    'comunicacao': 'M3 10v4h3l8 5V5L6 10zM17 9a4 4 0 0 1 0 6M19.5 6.5a8 8 0 0 1 0 11',
    'gabinete': 'M5 21V4M5 4h12l-2 4 2 4H5',
    'vento': 'M3 9h11a3 3 0 1 0-3-3M3 15h15a3 3 0 1 1-3 3',
}

def icone(nome, tam=24, classe=''):
    from markupsafe import Markup
    d = ICONES.get(nome, ICONES['lista'])
    return Markup(f'<svg class="ic {classe}" width="{tam}" height="{tam}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="{d}"/></svg>')

templates.env.filters['br'] = br

# 16/12/2026: ícone do tipo de arquivo (PDF, Word, planilha, imagem, compactado...) nas listas de documentos
_ARQ = {'pdf': ('pdf', 'PDF'), 'doc': ('doc', 'DOC'), 'docx': ('doc', 'DOCX'), 'odt': ('doc', 'ODT'), 'rtf': ('doc', 'RTF'), 'txt': ('doc', 'TXT'),
        'xls': ('xls', 'XLS'), 'xlsx': ('xls', 'XLSX'), 'ods': ('xls', 'ODS'), 'csv': ('xls', 'CSV'),
        'png': ('img', 'PNG'), 'jpg': ('img', 'JPG'), 'jpeg': ('img', 'JPG'), 'webp': ('img', 'WEBP'), 'gif': ('img', 'GIF'),
        'zip': ('zip', 'ZIP'), 'rar': ('zip', 'RAR'), '7z': ('zip', '7Z'), 'ppt': ('ppt', 'PPT'), 'pptx': ('ppt', 'PPTX'), 'odp': ('ppt', 'ODP')}


def arq_ext(*textos):
    """Extensão do arquivo pelo endereço ou pelo nome (o PNCP serve '/arquivos/1', sem extensão; o título traz 'Aviso.pdf.pdf')."""
    import re as _re
    for t in textos:
        m = _re.search(r'\.([A-Za-z0-9]{2,4})(?:[?#].*)?$', str(t or '').strip())
        if m and m.group(1).lower() in _ARQ:
            return m.group(1).lower()
    return ''


def arq_icone(*textos):
    from markupsafe import Markup
    e = arq_ext(*textos)
    cls, rot = _ARQ.get(e, ('outro', 'ARQ'))
    return Markup(f'<span class="arq-ico arq-{cls}" aria-hidden="true"><svg viewBox="0 0 32 40" width="32" height="40" focusable="false">'
                  f'<path d="M3 2h18l8 8v28H3z" class="f"/><path d="M21 2v8h8" class="d"/>'
                  f'<rect x="0" y="20" width="32" height="12" rx="2" class="e"/>'
                  f'<text x="16" y="29.2" text-anchor="middle">{rot}</text></svg></span>')


def arq_nome(t):
    """Título sem a extensão repetida ('Aviso de Dispensa.pdf.pdf' → 'Aviso de Dispensa')."""
    import re as _re
    t = str(t or '').strip()
    while True:
        n = _re.sub(r'\.(?:' + '|'.join(_ARQ) + r')$', '', t, flags=_re.I).strip()
        if n == t or not n:
            return t.replace('_', ' ')
        t = n


templates.env.globals.update(arq_icone=arq_icone, arq_ext=arq_ext, arq_nome=arq_nome)
def _rico(h):
    from .editor import exibir
    return exibir(h)
templates.env.filters['rico'] = _rico
templates.env.filters['moeda'] = moeda
templates.env.filters['iniciais'] = iniciais
templates.env.globals.update(CLASSES=CLASSES, SITUACOES=SITUACOES, PERFIS=PERFIS, BASE_LEGAL=BASE_LEGAL, icone=icone, TEMAS=TEMAS)

from jinja2 import pass_context as _pc
@_pc
def _estrutura_rotulo(ctx, leg=False):
    """Botão da Estrutura no cartão da sede: Secretarias, Departamentos ou os dois, conforme as unidades cadastradas (04/12/2026)."""
    from . import estrutura as E
    try:
        return E.rotulo_botao(ctx['request'].state.orgao['banco'], leg)
    except Exception:
        return 'Departamentos da Câmara' if leg else 'Secretarias e departamentos'
templates.env.globals['estrutura_rotulo'] = _estrutura_rotulo

from jinja2 import pass_context

def _conf_diario(ctx):
    o = ctx.get('orgao')
    return (db.cfg(o['banco'], 'diario', {}) or {}) if o else {}

@pass_context
def regras_diario(ctx, banco=None):
    """Regras do Diário (lei, decreto, horários) do órgão da página — ou de outro banco (ex.: a Prefeitura de destino, na Câmara)."""
    from . import diario as D
    b = banco or (ctx.get('orgao') or {}).get('banco')
    return D.regras(b) if b else None

@pass_context
def lei_diario(ctx):
    """Lei de instituição do Diário Oficial do órgão (Diário → Lei e horários); vazio se não informada."""
    return _conf_diario(ctx).get('lei', '')

@pass_context
def legal_topo(ctx, chave):
    """Casco das páginas internas: "Base legal:" logo abaixo da introdução (ajustes da Fase 8).
    O Diário Oficial usa a base legal do próprio órgão, quando informada."""
    from markupsafe import Markup, escape
    if not chave or chave not in BASE_LEGAL:
        return ''
    txt = BASE_LEGAL[chave]
    if chave == 'diario' and ctx.get('orgao'):
        from . import diario as D
        txt = D.base_legal(D.regras(ctx['orgao']['banco']), BASE_LEGAL[chave])
    return Markup(f'<p class="legal legal-topo"><strong>Base legal:</strong> {escape(txt)}</p>')
templates.env.globals['lei_diario'] = lei_diario
from .diario import LEGENDA_TESTE as _LEG_TESTE
templates.env.globals['legenda_teste'] = _LEG_TESTE
templates.env.globals['regras_diario'] = regras_diario
templates.env.globals['legal_topo'] = legal_topo

_cache = {'t': 0, 'orgaos': {}}

def _orgaos_do_no():
    """Papel "no": os órgãos servidos aqui são os das licenças recebidas (assinatura conferida), mesmo vencidas —
    licença vencida põe o órgão em carência, mas o portal (transparência) continua no ar."""
    from . import licenca
    pub, out = licenca.chave_publica(), {}
    for r in db.todos(db.LOCAL, 'SELECT pacote FROM licencas_cache'):
        d = licenca.verificar(r['pacote'], pub)
        if d and d['orgao'].get('ativo', True):
            out[d['orgao']['dominio']] = dict(d['orgao'])
    return out

def _carregar():
    if time.time() - _cache['t'] > 30:
        if config.PAPEL == 'no':
            _cache['orgaos'] = _orgaos_do_no()
        else:
            _cache['orgaos'] = {o['dominio']: o for o in db.todos(db.PLATAFORMA, 'SELECT * FROM orgaos WHERE ativo AND no_id IS NULL')}
        # domínios secundários (18/12/2026): levam ao mesmo órgão; com o principal já publicado, redirecionam para ele
        from . import ativacao as AT
        sec, redir = {}, {}
        for o in _cache['orgaos'].values():
            s_ = [n for s in AT.secundarios(o) for n in AT.variantes(s)]
            if not s_:
                continue
            vai = AT.principal_no_ar(o)
            for n in s_:
                if n not in _cache['orgaos']:
                    sec[n] = o
                    if vai:
                        redir[n] = o['dominio']
        _cache['sec'], _cache['redir'] = sec, redir
        _cache['t'] = time.time()

def orgao_por_dominio(host: str):
    host = (host or '').split(':')[0].lower()
    _carregar()
    return _cache['orgaos'].get(host) or _cache.get('sec', {}).get(host)

def redirecionar_para(host: str):
    """Domínio principal para onde o host (secundário) redireciona; '' se o host não é secundário de órgão publicado."""
    _carregar()
    return _cache.get('redir', {}).get((host or '').split(':')[0].lower(), '')

def limpar_cache():
    _cache['t'] = 0

class RoteadorPorDominio:
    """Envia cada requisição para a área certa conforme o domínio:
    gestao → console (/_g); domínio de órgão → portal (/_p) ou painel (/admin → /_a)."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        host = dict(scope['headers']).get(b'host', b'').decode().split(':')[0].lower()
        path = scope['path']
        if path.startswith('/static/') or path == '/saude':
            return await self.app(scope, receive, send)
        scope.setdefault('state', {})
        if host == config.DOMINIO_GESTAO.lower():
            novo = '/_g' + path if config.PAPEL != 'no' else '/_desconhecido'  # o nó não serve o console
        else:
            o = orgao_por_dominio(host) if config.PAPEL != 'gestao' else None  # a gestão sozinha não serve portais
            alvo = redirecionar_para(host) if o and host != o['dominio'] else ''
            if alvo:  # 18/12/2026: domínio secundário → principal (o nginx já faz isto; aqui é a garantia), mantendo caminho e consulta
                bruto = scope.get('raw_path') or path.encode()
                qs = scope.get('query_string') or b''
                destino = b'https://' + alvo.encode() + bruto + (b'?' + qs if qs else b'')
                await send({'type': 'http.response.start', 'status': 301 if scope.get('method') in ('GET', 'HEAD') else 308,
                            'headers': [(b'location', destino), (b'content-length', b'0'), (b'cache-control', b'max-age=3600')]})
                await send({'type': 'http.response.body', 'body': b''})
                return
            if not o:
                novo = '/_desconhecido'
            else:
                scope['state']['orgao'] = o
                if path == '/admin' or path.startswith('/admin/'):
                    novo = '/_a' + (path[6:] or '/')
                else:
                    novo = '/_p' + path
        scope['path'] = novo
        scope['raw_path'] = novo.encode()
        return await self.app(scope, receive, send)

# ---------- Portal oculto enquanto é configurado (14/11/2026) ----------
# Com a chave ligada (Funcionalidades → Visibilidade do portal), o portal público só abre para quem entrou no painel DESTE
# órgão; os demais veem "Portal em preparação" (HTTP 503, fora dos buscadores). A API pública (/api/…) segue aberta,
# porque outro órgão pode depender dela (ex.: a Câmara lê dados da Prefeitura).
_OCULTO = {}
LIVRES_OCULTO = ('/_p/api/', '/_p/_em_preparacao', '/_p/proposta/')

def portal_oculto(o) -> bool:
    agora = time.time()
    c = _OCULTO.get(o['slug'])
    if c and agora - c[0] < 15:
        return c[1]
    try:
        bruto = db.cfg(o['banco'], 'portal_oculto', False)
    except Exception:
        bruto = False
    v = bool(bruto)
    _OCULTO[o['slug']] = (agora, v, bruto == 'manutencao')  # 31/12/2026: terceiro item = em manutenção
    return v

def limpar_cache_oculto(slug=None):
    _OCULTO.pop(slug, None) if slug else _OCULTO.clear()

def equipe_logada(sessao, o) -> bool:
    """Sessão do painel deste órgão, ainda dentro do limite de inatividade (mesma regra do painel)."""
    u = (sessao or {}).get('u')
    ult = (sessao or {}).get('ultimo')
    return bool(u and u.get('orgao') == o['slug'] and ult and time.time() - ult <= config.SESSAO_INATIVIDADE_MIN * 60)

class PortalOculto:
    """Roda depois da sessão e do roteador por domínio (caminho já em /_p/…)."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not scope['path'].startswith('/_p/'):
            return await self.app(scope, receive, send)
        o = (scope.get('state') or {}).get('orgao')
        if not o or not portal_oculto(o):
            return await self.app(scope, receive, send)
        if not scope['path'].startswith(LIVRES_OCULTO) and not equipe_logada(scope.get('session'), o):
            scope['path'] = '/_p/_em_preparacao'
            scope['raw_path'] = b'/_p/_em_preparacao'
        scope['state']['portal_oculto'] = True
        scope['state']['portal_manutencao'] = _OCULTO.get(o['slug'], (0, None))[2] if len(_OCULTO.get(o['slug'], ())) > 2 else False
        async def enviar(msg):
            if msg['type'] == 'http.response.start':
                msg = dict(msg, headers=list(msg.get('headers', [])) + [(b'x-robots-tag', b'noindex, nofollow')])
            await send(msg)
        return await self.app(scope, receive, enviar)

def situacao_contrato(c, hoje=None):
    hoje = hoje or config.hoje()
    if c['suspenso']:
        return ('Suspensa', 'susp')
    if hoje < c['inicio']:
        return ('Em implantação', 'impl')
    if hoje > c['fim']:
        dias = (hoje - c['fim']).days
        return ('Vencida · carência', 'carencia') if dias <= c['carencia_dias'] else ('Encerrada', 'fim')
    resto = (c['fim'] - hoje).days
    return (f'Ativa · vence em {resto} dias', 'alerta') if resto <= 90 else ('Ativa', 'ativa')

def modulos_do_orgao(o) -> dict:
    """Módulos efetivamente disponíveis: obrigatórios + plano + opcionais contratados, e ligados pelo órgão."""
    # o que foi contratado vem da licença do órgão (papel "tudo": montada na hora do banco de controle, como sempre;
    # papel "no": licença assinada pela gestão; sem licença válida = carência, só o obrigatório)
    from . import licenca
    doc = licenca.vigente(o)
    contratados = set(doc['modulos']) if doc else set()
    ligados = db.cfg(o['banco'], 'modulos_ligados', {}) or {}
    c = licenca.contrato_de(doc)
    fase = 'carencia' if doc is None else (situacao_contrato(c)[1] if c else 'impl')
    res = {}
    for k, m in MOD.items():
        if not serve(k, o['tipo']):
            continue
        if m[3] == 'obr':
            res[k] = True
        elif fase in ('carencia', 'fim', 'susp'):
            res[k] = False  # fora da vigência: só o obrigatório
        elif m[3] == 'plano':
            res[k] = ligados.get(k, True)
        else:
            res[k] = k in contratados and ligados.get(k, True)
    return res

def vizinhos(o):
    """Outros órgãos ativos do mesmo município (ex.: a Câmara, vista pela Prefeitura)."""
    orgao_por_dominio(o['dominio'])
    aqui = [x for x in _cache['orgaos'].values() if x['ibge'] == o['ibge'] and x['id'] != o['id']]
    if config.PAPEL != 'no':
        return aqui
    from . import integracao  # parceiro em outra instalação (diretório da gestão): o link aponta para o domínio dele
    return aqui + parceiros_oficiais(o, aqui, integracao.parceiros_no_no())

def _chave_oficial(p):
    """Menor = mais oficial: hospedado em nó (não na gestão) e com domínio próprio (não *.fggtech.cloud)."""
    return (p.get('hospedagem') == 'gestao', str(p.get('dominio') or '').endswith('.fggtech.cloud'), p.get('id') or 0)

def parceiros_oficiais(o, aqui, parceiros):
    """10/12/2026: um órgão por poder, o oficial. Portais de demonstração da gestão com o mesmo IBGE (ex.: Prefeitura de Alfa)
    não entram no topo nem no rodapé; nem um segundo órgão do mesmo poder que este portal ou que um vizinho local."""
    tipos = {o['tipo']} | {x['tipo'] for x in aqui}
    ids = {x['id'] for x in aqui} | {o['id']}
    out = {}
    for p in sorted((p for p in parceiros if p['ibge'] == o['ibge'] and p['id'] not in ids and p['tipo'] not in tipos), key=_chave_oficial):
        out.setdefault(p['tipo'], p)
    return [p for p in out.values() if not (p.get('hospedagem') == 'gestao' and str(p.get('dominio') or '').endswith('.fggtech.cloud'))
            or len([q for q in parceiros if q['ibge'] == o['ibge'] and q['tipo'] == p['tipo']]) == 1]

LARGURAS = (1320, 1600, 1760, 'tela')  # largura máxima do conteúdo (Identidade > Tema); 'tela' = tela toda
LARGURA_PADRAO = 1760

def largura_css(v):
    return 'none' if v == 'tela' else f'{int(v)}px'

IMAGENS_IDENT = ('brasao', 'mascote', 'hero', 'login', 'rodape')

def ident_valida(o, ident):
    """Imagem cujo arquivo não existe mais vira "sem imagem" (o fallback de cada lugar), nunca <img> quebrada."""
    from pathlib import Path
    from .imagens import existe_midia
    pasta = Path(config.DADOS_DIR) / o['slug'] / 'midia'
    for k in IMAGENS_IDENT:
        if isinstance(ident.get(k), dict) and not existe_midia(pasta, ident[k].get('url')):
            ident[k] = None
    sd = ident.get('sede')
    if isinstance(sd, dict) and isinstance(sd.get('foto'), dict) and not existe_midia(pasta, sd['foto'].get('url')):
        sd['foto'] = None
    fav = ident.get('favicon')
    if isinstance(fav, dict) and not existe_midia(pasta, fav.get('32')):
        ident['favicon'] = None
    cx = ident.get('conheca')
    if isinstance(cx, dict) and isinstance(cx.get('fotos'), list):
        cx['fotos'] = [x for x in cx['fotos'] if isinstance(x, dict) and existe_midia(pasta, x.get('url'))]
    return ident

def ctx_orgao(request: Request, **extra):
    o = request.state.orgao
    ident = ident_valida(o, db.cfg(o['banco'], 'identidade', {}) or {})
    mods = modulos_do_orgao(o)
    cor = ident.get('cor') or o['cor']
    tokens = {'cor': cor, 'cor_escura': mistura(cor, '#000000', .3), 'cor_clara': mistura(cor, '#FFFFFF', .88),
              'destaque': ident.get('cor_destaque') or '#F0B429',
              'largura': ident.get('largura') if ident.get('largura') in LARGURAS else LARGURA_PADRAO}
    tokens['largura_css'] = largura_css(tokens['largura'])
    ao_vivo = db.um(o['banco'], 'SELECT id, titulo, tipo, iniciada_em FROM transmissoes WHERE ao_vivo ORDER BY iniciada_em DESC LIMIT 1') if (mods.get('transm') or mods.get('audiencias')) else None
    defeso = mods.get('eleicao') and eleicao.em_defeso(o['banco'])
    from . import menus, sistemas as SIS
    externos = SIS.conf(o['banco'])  # 25/11/2026: sistemas de terceiros (transparência da contratada, Diário, e-SIC, Ouvidoria)
    try:
        barras = menus.barras(o['banco'], mods, defeso, bool(ao_vivo), externos)
    except Exception:  # banco ainda sem a migração da Fase 8
        barras = {'institucional': [], 'portal': []}
    acess = db.cfg(o['banco'], 'acessibilidade', {}) or {}
    from . import rodape as ROD
    rod = ROD.conf(o['banco'])
    d = dict(request=request, orgao=o, ident=ident, mods=mods, cor=cor, tokens=tokens, vizinhos=vizinhos(o), leg=o['tipo'] == 'legislativo', atual=request.url.path[3:] or '/', ao_vivo=ao_vivo,
             defeso=defeso, eleicao=eleicao.conf(o['banco']), hoje=config.hoje(), barras=barras, vlibras=acess.get('vlibras', True),
             aviso_faixa=db.cfg(o['banco'], 'aviso_faixa', {}) or {},
             rod=rod, rod_style=ROD.css_vars(ident, o['tipo']), masc_rodape=ROD.mascote_visivel(ident, rod, defeso), externos=externos)
    d.update(extra)
    return d

# ---- sessão e formulários ----
def csrf(request: Request) -> str:
    t = request.session.get('csrf')
    if not t:
        t = token()
        request.session['csrf'] = t
    return t

templates.env.globals['csrf_token'] = csrf

# 03/12/2026 (design system): uma versão só para cada arquivo estático, calculada do conteúdo — painel, console, telas de
# login e portal sempre pedem a mesma folha de estilo, e o navegador nunca fica com uma versão antiga em cache.
import hashlib as _hl
_EST_DIR = Path(__file__).parent / 'static'
_EST_V = {}
def estatico(nome):
    if nome not in _EST_V:
        try:
            _EST_V[nome] = _hl.sha256((_EST_DIR / nome).read_bytes()).hexdigest()[:10]
        except OSError:
            _EST_V[nome] = '0'
    return f'/static/{nome}?v={_EST_V[nome]}'
templates.env.globals['estatico'] = estatico

def _avaliada_em(request, banco, pagina):
    from . import avaliacao
    try:
        return avaliacao.avaliada_em(request, banco, pagina)
    except Exception:
        return None
templates.env.globals['avaliada_em'] = _avaliada_em

def _aval_publicadas(banco, pagina):
    from . import avaliacao
    try:
        return avaliacao.publicadas(banco, pagina)
    except Exception:
        return None
templates.env.globals['aval_publicadas'] = _aval_publicadas

async def ler_form(request: Request) -> dict:
    f = await request.form()
    if f.get('csrf') != request.session.get('csrf'):
        raise HTTPException(400, 'Formulário expirado. Volte e tente de novo.')
    return {k: (v.strip() if isinstance(v, str) else v) for k, v in f.items()}

_VOLTA = re.compile(r'^/admin/[A-Za-z0-9/_\-]*(\?[A-Za-z0-9_=&\-]*)?$')
def volta_segura(f, padrao: str) -> str:
    """Endereço de retorno pedido pelo formulário (campo "volta"), só se for uma tela do próprio painel; senão, o padrão."""
    v = (f.get('volta') or '') if f else ''
    return v if _VOLTA.match(v) else padrao

def ir(url: str, msg: str = '', request: Request | None = None):
    if msg and request is not None:
        request.session['msg'] = msg
    return RedirectResponse(url, status_code=303)

def pega_msg(request: Request):
    return request.session.pop('msg', '')

templates.env.globals['pega_msg'] = pega_msg

def usuario(request: Request):
    u = request.session.get('u')
    o = getattr(request.state, 'orgao', None)
    if not u or not o or u.get('orgao') != o['slug']:
        return None
    if u.get('ate') and time.time() > u['ate']:  # sessão da Gestão (app/acesso_gestao.py): tem duração máxima
        request.session.pop('u', None)
        return None
    return u

def exige(request: Request, permissao: str | None = None):
    from .acesso import sessao_expirada
    if request.session.get('u') and sessao_expirada(request):
        request.session['msg'] = 'Sessão encerrada por inatividade. Entre de novo.'
        raise HTTPException(status_code=307, headers={'Location': '/admin/login'})
    u = usuario(request)
    if not u:
        raise HTTPException(status_code=307, headers={'Location': '/admin/login'})
    if u.get('trocar') and request.url.path not in ('/_a/senha',):
        raise HTTPException(status_code=307, headers={'Location': '/admin/senha'})
    if permissao and u['perfil'] not in PODE[permissao]:
        raise HTTPException(403, 'Seu perfil não tem permissão para esta ação.')
    return u

def auditar(request: Request, acao: str, quem: str | None = None):
    o = request.state.orgao
    u = usuario(request)
    ip = config.ip_cliente(request)
    db.exe(o['banco'], 'INSERT INTO auditoria (usuario, acao, ip) VALUES (%s,%s,%s)', (quem or (u['nome'] if u else 'anônimo'), acao, mascara_ip(ip)))

# ---- Fase 9: telas de acesso (login e segundo fator) personalizadas ----
def tela_acesso(request, passo=None, console=False):
    if console:
        try:
            c = db.um(db.LOCAL, "SELECT valor FROM config_console WHERE chave='login'")
        except Exception:  # banco ainda sem a migração 018
            c = None
        v = (c or {}).get('valor') or {}
        return {'console': True, 'nome': f'{config.NOME_PLATAFORMA} — plataforma', 'titulo': v.get('titulo') or 'Console do gestor', 'brasao': '', 'cor': '#1B1E30',
                'fundo': v.get('fundo'), 'passo': passo, 'acao': '/login', 'esqueci': '/esqueci', 'govbr': '/govbr', 'voltar': '/login', 'contato': ''}
    o = request.state.orgao
    ident = ident_valida(o, db.cfg(o['banco'], 'identidade', {}) or {})
    nome = ident.get('nome') or o['nome']
    return {'console': False, 'nome': nome, 'titulo': ident.get('login_titulo') or f'Área restrita — {nome}', 'brasao': (ident.get('brasao') or {}).get('url', ''),
            'cor': ident.get('cor') or o['cor'], 'fundo': ident.get('login'), 'passo': passo, 'acao': '/admin/login', 'esqueci': '/admin/esqueci',
            'govbr': '/admin/govbr', 'voltar': '/admin/login', 'contato': ident.get('email', '')}


# ---------- 14/12/2026: transparência só no portal externo ----------
TRANSP_PROPRIA = ('/_p/transparencia/', '/_p/transparencia.', '/_p/dados/')
# exceções (lista em sistemas.TRANSP_EXCECOES): concursos, relatórios fiscais, licitações e contratos
from .sistemas import TRANSP_EXCECOES as _EXC
TRANSP_EXCECOES = tuple('/_p' + x for x in _EXC)

def transp_externa_url(o, caminho=''):
    try:
        from . import sistemas as SIS
        ext = SIS.conf(o['banco'])
        x = SIS.so_externo(ext)
        return x['url'] if x and not (caminho and SIS.excecao(caminho, ext)) else None
    except Exception:
        return None

class TranspExterna:
    """Com a opção 'só o portal externo' (Sistemas de terceiros), toda página da transparência própria (inclusive as de
    concursos, planejamento, métricas, pessoal, contratações e renúncias) leva ao portal da empresa."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'http':
            p = scope['path']
            if (p in ('/_p/transparencia', '/_p/dados-abertos') or p.startswith(TRANSP_PROPRIA)) and not p.startswith(TRANSP_EXCECOES):
                o = (scope.get('state') or {}).get('orgao')
                url = transp_externa_url(o, p[3:]) if o else None
                if url:
                    from starlette.responses import RedirectResponse
                    return await RedirectResponse(url, 302)(scope, receive, send)
        return await self.app(scope, receive, send)
