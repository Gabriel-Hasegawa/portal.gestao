"""Propostas comerciais (17/12/2026): cadastro no console da gestão, link único no portal de demonstração e acompanhamento.

- Cada proposta tem um código impossível de adivinhar; o link é https://<domínio do portal de demonstração>/proposta/<código>.
- Abrir o link grava um cookie com o código e um código de visitante aleatório (sem IP). A navegação seguinte no portal de
  demonstração, com esse cookie, fica registrada como "pagina" (seção e caminho).
- "Lida" só conta quando a página da proposta fica alguns segundos aberta num navegador de verdade (o script avisa).
- Os serviços vêm do catálogo de módulos ou são digitados livremente, com valor e forma de cobrança.
"""
import hashlib, re, secrets, threading
from datetime import datetime
from decimal import Decimal, InvalidOperation
from psycopg.types.json import Jsonb
from . import config, db
from .catalogo import MODULOS

COOKIE, COOKIE_V = 'fgg_proposta', 'fgg_visitante'
COBRANCAS = {'mensal': 'por mês', 'anual': 'por ano', 'unica': 'pagamento único'}
LINHAS = 10
TIPOS_EV = {'envio': 'E-mail enviado', 'abertura': 'Proposta aberta', 'lida': 'Proposta lida', 'pagina': 'Visitou o portal', 'aviso': 'Aviso de abertura enviado', 'copia': 'Link copiado'}
SITUACOES = {'rascunho': ('Rascunho', ''), 'enviada': ('Enviada', 'azul'), 'aberta': ('Aberta', 'alerta'), 'lida': ('Lida', 'ok'), 'explorou': ('Explorou o portal', 'ok')}


def modulos():
    return [(m[0], m[1], m[2]) for m in MODULOS]


def valor(s):
    s = (s or '').strip().replace('R$', '').replace(' ', '')
    if not s:
        return None
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        v = Decimal(s)
    except InvalidOperation:
        raise ValueError(f'valor inválido: {s}')
    if v < 0:
        raise ValueError('valor negativo')
    return v


def ler_itens(f):
    """Linhas do formulário (modulo_N, descricao_N, valor_N, cobranca_N) → lista de itens."""
    nomes = {k: n for k, n, _ in modulos()}
    out = []
    for i in range(LINHAS):
        mod = (f.get(f'modulo_{i}') or '').strip()
        desc = (f.get(f'descricao_{i}') or '').strip()
        v = valor(f.get(f'valor_{i}'))
        if not mod and not desc and v is None:
            continue
        if mod and mod not in nomes:
            mod = ''
        if not desc:
            desc = nomes.get(mod, '')
        if not desc:
            raise ValueError(f'linha {i + 1}: informe o serviço')
        cob = f.get(f'cobranca_{i}') if f.get(f'cobranca_{i}') in COBRANCAS else 'mensal'
        out.append({'modulo': mod, 'descricao': desc[:300], 'valor': str(v if v is not None else Decimal(0)), 'cobranca': cob})
    if not out:
        raise ValueError('inclua ao menos um serviço')
    return out


def totais(itens):
    t = {k: Decimal(0) for k in COBRANCAS}
    for x in itens or []:
        t[x.get('cobranca', 'mensal')] += Decimal(x.get('valor') or 0)
    return {k: v for k, v in t.items() if v}


def uma(pid=None, codigo=None):
    if codigo is not None:
        return db.um(db.PLATAFORMA, 'SELECT * FROM propostas WHERE codigo=%s', (codigo,))
    return db.um(db.PLATAFORMA, 'SELECT * FROM propostas WHERE id=%s', (pid,))


def salvar(d, pid=None, quem=''):
    campos = ('titulo', 'cliente', 'cliente_tipo', 'contato_nome', 'contato_email', 'demo_orgao_id', 'itens', 'texto', 'condicoes', 'validade', 'avisar_email')
    vals = [Jsonb(d[k]) if k == 'itens' else d[k] for k in campos]
    if pid:
        db.exe(db.PLATAFORMA, f"UPDATE propostas SET {', '.join(f'{k}=%s' for k in campos)}, atualizado_em=now() WHERE id=%s", (*vals, pid))
        return pid
    r = db.um(db.PLATAFORMA, f"INSERT INTO propostas (codigo, criado_por, {', '.join(campos)}) VALUES (%s,%s,{', '.join(['%s'] * len(campos))}) RETURNING id",
              (secrets.token_urlsafe(18), quem[:120], *vals))
    return r['id']


def evento(pid, tipo, visitante='', secao='', caminho='', detalhe=''):
    db.exe(db.PLATAFORMA, 'INSERT INTO proposta_eventos (proposta_id, tipo, visitante, secao, caminho, detalhe) VALUES (%s,%s,%s,%s,%s,%s)',
           (pid, tipo, visitante[:40], secao[:80], caminho[:300], detalhe[:300]))


def chave_visitante(v):
    return hashlib.sha256(f'proposta:{v}'.encode()).hexdigest()[:16] if v else ''


def link(p, demo=None):
    demo = demo or (db.um(db.PLATAFORMA, 'SELECT dominio FROM orgaos WHERE id=%s', (p['demo_orgao_id'],)) if p['demo_orgao_id'] else None)
    if not demo:
        return ''
    d = demo['dominio']
    return f"{'http' if d.split(':')[0].endswith('.localhost') else 'https'}://{d}/proposta/{p['codigo']}"


def resumo(pid):
    """Indicadores do acompanhamento de uma proposta."""
    ev = db.todos(db.PLATAFORMA, 'SELECT * FROM proposta_eventos WHERE proposta_id=%s ORDER BY quando', (pid,))
    por = lambda t: [e for e in ev if e['tipo'] == t]
    ab, li, pg, en = por('abertura'), por('lida'), por('pagina'), por('envio')
    secoes = {}
    for e in pg:
        secoes[e['secao'] or 'Outras'] = secoes.get(e['secao'] or 'Outras', 0) + 1
    vis = {e['visitante'] for e in ab + li + pg if e['visitante']}
    sit = 'explorou' if pg else 'lida' if li else 'aberta' if ab else 'enviada' if en else 'rascunho'
    return dict(situacao=sit, enviada_em=en[-1]['quando'] if en else None, envios=len(en), aberturas=len(ab), primeira=ab[0]['quando'] if ab else None,
                ultima=max((e['quando'] for e in ab + li + pg), default=None), lida_em=li[0]['quando'] if li else None, visitantes=len(vis),
                paginas=len(pg), secoes=sorted(secoes.items(), key=lambda x: -x[1]), eventos=list(reversed(ev))[:300])


def listar():
    ps = db.todos(db.PLATAFORMA, 'SELECT p.*, o.nome demo_nome FROM propostas p LEFT JOIN orgaos o ON o.id=p.demo_orgao_id ORDER BY p.id DESC')
    for p in ps:
        p['r'] = resumo(p['id'])
        p['total'] = totais(p['itens'])
    return ps


def texto_email(p, url):
    nome = p['contato_nome'] or 'Prezado(a)'
    return (f"{nome},\n\nSegue a proposta comercial \"{p['titulo']}\" para {p['cliente']}.\n\n"
            f"Para ver a proposta e conhecer o portal de demonstração, acesse:\n{url}\n\n"
            + (f"A proposta vale até {p['validade'].strftime('%d/%m/%Y')}.\n\n" if p['validade'] else '')
            + f"Atenciosamente,\n{config.NOME_PLATAFORMA}\n")


def enviar(p, quem):
    from . import email_saida as EM
    url = link(p)
    if not url:
        raise ValueError('escolha o portal de demonstração')
    if not p['contato_email']:
        raise ValueError('informe o e-mail do contato')
    EM.enviar(p['contato_email'], f"Proposta comercial — {p['titulo']}", texto_email(p, url))
    evento(p['id'], 'envio', detalhe=f"para {p['contato_email']} por {quem}")


def avisar_abertura(p):
    """Primeira leitura: avisa quem acompanha a proposta (em segundo plano; erro de e-mail não atrapalha o visitante)."""
    if not p['avisar_email']:
        return
    def _vai():
        try:
            from . import email_saida as EM
            EM.enviar(p['avisar_email'], f"Proposta aberta — {p['cliente']}",
                      f"A proposta \"{p['titulo']}\" para {p['cliente']} acaba de ser lida ({datetime.now().strftime('%d/%m/%Y %H:%M')}).\n\n"
                      f"Acompanhe no console da gestão, em Propostas comerciais.\n")
            evento(p['id'], 'aviso', detalhe=f"para {p['avisar_email']}")
        except Exception as e:
            evento(p['id'], 'aviso', detalhe=f'não enviado: {type(e).__name__}')
    threading.Thread(target=_vai, daemon=True).start()
