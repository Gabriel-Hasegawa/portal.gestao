"""Governo Digital (09/12/2026, PNTP 15.5): norma local que regulamenta a Lei Federal nº 14.129/2021, vinculada a um ato
da Legislação do portal (ou, se não estiver lá, nome e endereço). Aparece na Carta de Serviços e no PNTP."""
from . import db
from .sic import rotulo_ato

CHAVE = 'governo_digital'


def conf(b):
    try:
        return db.cfg(b, CHAVE, {}) or {}
    except Exception:
        return {}


def ato(b, c=None):
    c = conf(b) if c is None else c
    i = c.get('legislacao_id')
    if not i:
        return None
    try:
        a = db.um(b, 'SELECT id, tipo, numero, ano, ementa, data, pdf_url FROM legislacao WHERE id=%s', (i,))
    except Exception:
        return None
    return dict(a, rotulo=rotulo_ato(a)) if a else None


def norma(b, c=None):
    """(nome, endereço, ato): o ato da Legislação do portal vale mais que o texto escrito."""
    c = conf(b) if c is None else c
    a = ato(b, c)
    if a:
        return a['rotulo'], f"/legislacao/{a['id']}", a
    return (c.get('norma_nome') or '').strip(), (c.get('norma_url') or '').strip(), None


def sugestoes(b, limite=5):
    """Atos cuja ementa cita a Lei 14.129 ou o governo digital (para escolher com um clique)."""
    try:
        return [dict(a, rotulo=rotulo_ato(a)) for a in db.todos(b, """
            SELECT id, tipo, numero, ano, ementa FROM legislacao
             WHERE lower(translate(coalesce(ementa, ''), 'áàâãéêíóôõúç', 'aaaaeeiooouc')) ~ '(14\\.?129|governo digital)'
             ORDER BY data DESC NULLS LAST, id DESC LIMIT %s""", (limite,))]
    except Exception:
        return []
