"""Cadastro dos órgãos visto pelo portal, pelo painel e pelo worker (separação gestão × portais, etapa A2).

Papel "tudo"/"gestao": tabela `orgaos` do banco de controle, como sempre foi.
Papel "no": os órgãos das licenças recebidas da gestão (assinatura conferida) — o nó não tem o banco de controle.
Só leitura: criar, mudar e apagar órgão é da gestão."""
from . import config, db

def todos(ativos=True, tipo=None):
    if config.PAPEL == 'no':
        from .web import _orgaos_do_no
        lista = sorted(_orgaos_do_no().values(), key=lambda o: o['id'])
    else:  # esta VPS só hospeda os órgãos sem nó; os de nó são servidos (banco, worker, Diário) pelo próprio nó
        lista = db.todos(db.PLATAFORMA, 'SELECT * FROM orgaos WHERE no_id IS NULL ORDER BY id')
    return [o for o in lista if (not ativos or o.get('ativo', True)) and (tipo is None or o['tipo'] == tipo)]

def por_id(oid):
    return next((o for o in todos(ativos=False) if o['id'] == oid), None)

def por_slug(slug):
    return next((o for o in todos(ativos=False) if o['slug'] == slug), None)

def executivo_do(ibge):
    """A Prefeitura (ativa) do mesmo município: primeiro a desta instalação; senão a de outra (diretório no nó; nós, na gestão)."""
    o = next((o for o in todos(tipo='executivo') if o['ibge'] == ibge), None)
    if o:
        return o
    from . import integracao  # outra instalação: no nó, a do diretório; na gestão, a hospedada num nó (falar por HTTPS)
    cand = [p for p in integracao.de_fora() if p['tipo'] == 'executivo' and p['ibge'] == ibge]
    # 10/12/2026: havendo mais de uma (ex.: a de demonstração da gestão com o mesmo IBGE), vale a hospedada em nó e com domínio próprio
    cand.sort(key=lambda p: (p.get('hospedagem') == 'gestao', str(p.get('dominio') or '').endswith('.fggtech.cloud'), p.get('id') or 0))
    return cand[0] if cand else None
