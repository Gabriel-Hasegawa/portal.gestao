"""Destaque numerado nas listas do portal (16/12/2026): notícias, comunicados e álbuns.
Número maior aparece antes. O destaque vale até a data informada; sem data, vale 7 dias a partir de quando foi definido.
Fora do prazo (ou com 0), o item volta para a ordem da data de publicação."""
from datetime import date, timedelta
from . import db, config

TABELAS = ('conteudos', 'comunicados', 'albuns')
DIAS_PADRAO = 7

def ordem(data_sql=None):
    """Trecho de ORDER BY: destaques vigentes primeiro (maior número antes), depois a data (se informada)."""
    h = config.hoje().isoformat()
    s = f"(CASE WHEN destaque_ordem > 0 AND coalesce(destaque_ate, destaque_em + {DIAS_PADRAO - 1}) >= DATE '{h}' THEN destaque_ordem ELSE 0 END) DESC"
    return s + (f", {data_sql} DESC" if data_sql else '')

def ler(f):
    o = str(f.get('destaque_ordem') or '').strip()
    n = max(0, min(999, int(o))) if o.isdigit() else 0
    a = (f.get('destaque_ate') or '').strip()
    try:
        ate = date.fromisoformat(a) if a else None
    except ValueError:
        ate = None
    return n, ate

def gravar(b, tabela, id_, f):
    """Grava o destaque vindo do formulário (só se o formulário tiver o campo)."""
    if tabela not in TABELAS or not id_ or 'destaque_ordem' not in f:
        return
    n, ate = ler(f)
    x = db.um(b, f'SELECT destaque_ordem, destaque_ate, destaque_em FROM {tabela} WHERE id=%s', (id_,))
    if not x:
        return
    if n <= 0:
        em, ate = None, None
    elif x['destaque_ordem'] != n or x['destaque_ate'] != ate or not x['destaque_em']:
        em = config.hoje()
    else:
        em = x['destaque_em']
    db.exe(b, f'UPDATE {tabela} SET destaque_ordem=%s, destaque_ate=%s, destaque_em=%s WHERE id=%s', (n, ate, em, id_))

def vale_ate(x):
    if not x or not x.get('destaque_ordem'):
        return None
    return x.get('destaque_ate') or (x['destaque_em'] + timedelta(days=DIAS_PADRAO - 1) if x.get('destaque_em') else None)

def ativo(x):
    v = vale_ate(x)
    return bool(v and v >= config.hoje())
