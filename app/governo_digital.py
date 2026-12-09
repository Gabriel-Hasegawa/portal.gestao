"""LGPD e governo digital (09/12/2026): normas locais que regulamentam a LGPD, o Governo Digital (Lei 14.129/2021,
PNTP 15.5) e a assinatura eletrônica, escolhidas entre os atos da Legislação do portal na área própria do painel
(Painel → Administração → LGPD e governo digital). Aparecem na Política de privacidade; a do Governo Digital também na
Carta de Serviços e no PNTP 15.5."""
from . import db
from .sic import rotulo_ato

CHAVE = 'lgpd'
CHAVE_ANTIGA = 'governo_digital'  # primeira versão (09/12/2026): só a norma do Governo Digital
# chave: (título, lei federal regulamentada, expressão para achar os atos pela ementa)
NORMAS = {
    'lgpd': ('Regulamentação da LGPD', 'Lei Federal nº 13.709/2018 (Lei Geral de Proteção de Dados Pessoais)', r'(13\.?709|protecao de dados|lgpd)'),
    'governo_digital': ('Governo Digital', 'Lei Federal nº 14.129/2021 (Governo Digital) — PNTP 15.5', r'(14\.?129|governo digital)'),
    'assinatura': ('Assinatura eletrônica', 'Lei Federal nº 14.063/2020 (assinatura eletrônica)', r'(14\.?063|assinatura eletronica)'),
}
SEM_ACENTO = "lower(translate(coalesce(ementa, ''), 'áàâãéêíóôõúç', 'aaaaeeiooouc'))"


def conf(b):
    try:
        c = db.cfg(b, CHAVE, {}) or {}
    except Exception:
        return {'normas': {}}
    c.setdefault('normas', {})
    if 'governo_digital' not in c['normas']:
        try:
            v = (db.cfg(b, CHAVE_ANTIGA, {}) or {}).get('legislacao_id')
        except Exception:
            v = None
        if v:
            c['normas']['governo_digital'] = v
    return c


def _ato(b, i):
    if not i:
        return None
    try:
        a = db.um(b, 'SELECT id, tipo, numero, ano, ementa, data, pdf_url FROM legislacao WHERE id=%s', (i,))
    except Exception:
        return None
    return dict(a, rotulo=rotulo_ato(a)) if a else None


def escolhidas(b, c=None):
    """{chave: ato} das normas vinculadas (só as que existem na Legislação)."""
    c = conf(b) if c is None else c
    out = {}
    for k in NORMAS:
        a = _ato(b, c['normas'].get(k))
        if a:
            out[k] = a
    return out


def candidatos(b, k, limite=15):
    """Atos da Legislação cuja ementa cita a lei (para a lista de escolha)."""
    try:
        return [dict(a, rotulo=rotulo_ato(a)) for a in db.todos(b, f"""
            SELECT id, tipo, numero, ano, ementa FROM legislacao WHERE {SEM_ACENTO} ~ %s
             ORDER BY data DESC NULLS LAST, ano DESC NULLS LAST, id DESC LIMIT %s""", (NORMAS[k][2], limite))]
    except Exception:
        return []


def norma(b, c=None):
    """(nome, endereço, ato) da norma do Governo Digital (PNTP 15.5)."""
    a = escolhidas(b, c).get('governo_digital')
    return (a['rotulo'], f"/legislacao/{a['id']}", a) if a else ('', '', None)
