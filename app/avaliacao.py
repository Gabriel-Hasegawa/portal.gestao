"""Fase 9 — "Avalie esta página": controle de repetição por cookie próprio (sem dado pessoal) e limite por conexão.

- Cookie "aval": lista curta "código-da-página.dia" (código = 10 caracteres do SHA-256 do caminho; dia = dias desde 1970).
  Não identifica a pessoa; só diz que este navegador já avaliou aquela página. Validade = prazo configurado (padrão 30 dias).
- Limite por conexão: no máximo 5 avaliações por hora. Guardamos só o hash do IP com um sal que muda todo dia
  (SHA-256 de SECRET_KEY + data + IP); o hash é apagado depois de 2 dias. O IP puro nunca é gravado."""
import hashlib, time
from datetime import date, timedelta
from . import config, db

COOKIE = 'aval'
LIMITE_HORA = 5
MAX_PAGINAS = 40

def prazo(banco):
    try:
        d = int((db.cfg(banco, 'avaliacao', {}) or {}).get('dias', 30))
    except (TypeError, ValueError):
        d = 30
    return max(1, min(d, 365))

def codigo(pagina):
    return hashlib.sha256(pagina.encode()).hexdigest()[:10]

def hoje_n():
    return (config.hoje() - date(1970, 1, 1)).days

def ler(request):
    out = {}
    for p in (request.cookies.get(COOKIE) or '').split('-'):
        c, _, d = p.partition('.')
        if len(c) == 10 and d.isdigit():
            out[c] = int(d)
    return out

def avaliada_em(request, banco, pagina):
    """Data da avaliação anterior desta página por este navegador, se ainda dentro do prazo; senão None."""
    d = ler(request).get(codigo(pagina))
    if d is None or hoje_n() - d >= prazo(banco):
        return None
    return date(1970, 1, 1) + timedelta(days=d)

def proxima(banco, quando):
    return quando + timedelta(days=prazo(banco))

def gravar_cookie(resp, request, banco, pagina):
    lim = hoje_n() - prazo(banco)
    v = {c: d for c, d in ler(request).items() if d > lim}
    v[codigo(pagina)] = hoje_n()
    itens = sorted(v.items(), key=lambda x: -x[1])[:MAX_PAGINAS]
    resp.set_cookie(COOKIE, '-'.join(f'{c}.{d}' for c, d in itens), max_age=prazo(banco) * 86400, path='/',
                    httponly=True, samesite='lax', secure=config.COOKIE_SEGURO)

def ip_hash(request):
    ip = config.ip_cliente(request)
    return hashlib.sha256(f'{config.SECRET_KEY}|{config.hoje().isoformat()}|{ip}'.encode()).hexdigest()

def excedeu(banco, h):
    db.exe(banco, "UPDATE avaliacoes SET ip_hash='' WHERE ip_hash<>'' AND criado_em < now() - interval '2 days'")
    n = db.um(banco, "SELECT count(*) n FROM avaliacoes WHERE ip_hash=%s AND criado_em > now() - interval '1 hour'", (h,))['n']
    return n >= LIMITE_HORA


def publicadas(banco, pagina):
    """Notas e comentários desta página aprovados pela equipe (03/12/2026). Só o que foi publicado; sem dado pessoal."""
    r = db.um(banco, 'SELECT count(nota) n, round(avg(nota), 1) media FROM avaliacoes WHERE pagina=%s AND publicado AND nota IS NOT NULL', (pagina,))
    c = db.todos(banco, "SELECT nota, comentario, criado_em FROM avaliacoes WHERE pagina=%s AND publicado AND moderacao<>'removido' AND (comentario<>'' OR nota IS NOT NULL) ORDER BY id DESC LIMIT 10", (pagina,))
    return {'n': r['n'], 'media': r['media'], 'itens': c} if (r['n'] or c) else None


# ---------- Página de avaliação (10/12/2026) ----------
# O cidadão escolhe o que avaliar (o portal todo, uma área ou a página de onde veio) e vê os resultados de todas as
# pesquisas de satisfação: páginas do portal, Carta de Serviços, Ouvidoria e e-SIC (PNTP 15.6; Lei 13.460/2017, arts. 23 e 24).
GERAL = '/*'

def areas(o, mods):
    a = [(GERAL, 'O portal como um todo'), ('/', 'Página inicial')]
    if mods.get('noticias'):
        a.append(('/noticias', 'Notícias'))
    a += [('/servicos', 'Serviços (Carta de Serviços)'), ('/transparencia', 'Portal da Transparência'),
          ('/transparencia/licitacoes', 'Licitações e contratos'), ('/legislacao', 'Legislação'),
          ('/e-sic', 'e-SIC (acesso à informação)'), ('/ouvidoria', 'Ouvidoria'), ('/diario', 'Diário Oficial')]
    if o['tipo'] == 'legislativo':
        a += [('/proposicoes', 'Projetos e proposições'), ('/sessoes', 'Sessões e votações'), ('/vereadores', 'Vereadores')]
    else:
        a += [('/estrutura', 'Estrutura e secretarias'), ('/conheca', 'Conheça a cidade')]
    return a

def area_de(pagina, ars):
    """Área de uma página avaliada: igual ao caminho da área ou abaixo dele (o mais específico vence)."""
    melhor = None
    for k, nome in ars:
        if pagina == k or (k not in ('/', GERAL) and pagina.startswith(k + '/')):
            if not melhor or len(k) > len(melhor[0]):
                melhor = (k, nome)
    return melhor or ('', 'Outras páginas')

def resultados(o, mods, meses=12):
    b = o['banco']; ars = areas(o, mods)
    por = {}
    for x in db.todos(b, f"""SELECT pagina, count(*) n, count(*) FILTER (WHERE util) sim, count(*) FILTER (WHERE util = FALSE) nao,
                             count(nota) nn, coalesce(sum(nota), 0) sn FROM avaliacoes WHERE criado_em > now() - interval '{int(meses)} months' GROUP BY 1"""):
        k, nome = area_de(x['pagina'], ars)
        a = por.setdefault(k, dict(area=k, nome=nome, n=0, sim=0, nao=0, nn=0, sn=0))
        for c in ('n', 'sim', 'nao', 'nn', 'sn'):
            a[c] += int(x[c] or 0)
    ordem = [k for k, _ in ars] + ['']
    linhas = sorted(por.values(), key=lambda a: ordem.index(a['area']) if a['area'] in ordem else 99)
    tot = dict(n=0, sim=0, nao=0, nn=0, sn=0)
    for a in linhas:
        for c in tot:
            tot[c] += a[c]
    for a in linhas + [tot]:
        a['pct'] = round(100 * a['sim'] / (a['sim'] + a['nao'])) if (a['sim'] + a['nao']) else None
        a['media'] = round(a['sn'] / a['nn'], 1) if a['nn'] else None
    try:
        sv = db.um(b, f"""SELECT count(*) n, round(avg(nota), 1) media, count(*) FILTER (WHERE conseguiu) sim, count(conseguiu) resp
                         FROM servico_avaliacoes WHERE criado_em > now() - interval '{int(meses)} months'""")
    except Exception:
        sv = None
    atend = {}
    for tipo, chave in (('manifestacao', 'ouvidoria'), ('pedido', 'esic')):
        try:
            atend[chave] = db.um(b, f"""SELECT count(avaliacao) n, round(avg(avaliacao), 1) media, count(*) FILTER (WHERE resolveu) sim, count(resolveu) resp
                                       FROM esic WHERE tipo=%s AND avaliado_em > now() - interval '{int(meses)} months'""", (tipo,))
        except Exception:
            atend[chave] = None
    return dict(areas=linhas, total=tot, servicos=sv, atend=atend, meses=meses)
