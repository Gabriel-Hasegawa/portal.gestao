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

CHAVE_DOM_PREF = 'prefeitura_dominio'

def dominio_limpo(v):
    """'https://Bora.SP.gov.br/legislacao' → 'bora.sp.gov.br'; '' se não for um domínio público (IP, localhost, sem ponto)."""
    import re
    d = re.sub(r'^[a-z]+://', '', str(v or '').strip().lower()).split('/')[0].split(':')[0].strip('.')
    if not re.fullmatch(r'[a-z0-9-]+(\.[a-z0-9-]+)+', d) or re.fullmatch(r'[\d.]+', d) or d.endswith(('.local', '.localhost', '.internal')):
        return ''
    return d

def prefeitura_da_camara(o):
    """10/12/2026: a Prefeitura de onde a Câmara lê legislação e finanças: só a do domínio informado no painel da Câmara
    (ex.: pmbora.sp.gov.br na homologação, bora.sp.gov.br depois). Sem domínio, nenhuma: nada de busca automática pelo
    código do município, que poderia trazer dados de outra Prefeitura cadastrada com o código errado."""
    dom = ''
    try:
        dom = str(db.cfg(o['banco'], CHAVE_DOM_PREF, '') or '').strip().lower()
    except Exception:
        pass
    if not dom:
        return None
    x = next((x for x in todos(tipo='executivo') if (x.get('dominio') or '').lower() == dom), None)
    if x:
        return x
    from . import integracao
    x = next((p for p in integracao.de_fora() if p['tipo'] == 'executivo' and (p.get('dominio') or '').lower() == dom), None)
    # domínio que o diretório não conhece: lido pela API pública, em HTTPS
    if x or not dominio_limpo(dom):
        return x
    return {'id': None, 'slug': 'dominio:' + dom, 'nome': 'Prefeitura', 'tipo': 'executivo', 'dominio': dom, 'ibge': o.get('ibge'), 'parceiro': True}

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
