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
    demo = db.um(db.PLATAFORMA, 'SELECT * FROM orgaos WHERE id=%s', (p['demo_orgao_id'],))
    EM.enviar(p['contato_email'], f"Proposta comercial — {p['titulo']}", texto_email(p, url), html=html_email(p, url, demo))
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


# 17/12/2026: e-mail em HTML no padrão visual do portal de demonstração escolhido (cor, cor de destaque, brasão e nome).
def _abs(url, dominio):
    if not url:
        return ''
    if url.startswith('http'):
        return url
    return f"{'http' if dominio.split(':')[0].endswith('.localhost') else 'https'}://{dominio}{url if url.startswith('/') else '/' + url}"


def _cor(v, padrao):
    return v if isinstance(v, str) and re.fullmatch(r'#[0-9A-Fa-f]{6}', v or '') else padrao


def visual_demo(demo):
    ident = {}
    try:
        ident = db.cfg(demo['banco'], 'identidade', {}) or {}
    except Exception:
        pass
    cor = _cor(ident.get('cor') or demo.get('cor'), '#1B1E30')
    dest = _cor(ident.get('cor_destaque'), '#F0B429')
    bras = ident.get('brasao') or {}
    return dict(cor=cor, dest=dest, texto_dest=_texto_sobre(dest), nome=ident.get('nome') or demo['nome'],
                brasao=_abs(bras.get('url') if isinstance(bras, dict) else '', demo['dominio']))


def _texto_sobre(hexcor):
    r, g, b = (int(hexcor[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return '#1B1E30' if lum > 0.5 else '#FFFFFF'


def html_email(p, url, demo):
    from html import escape as e
    v = visual_demo(demo)
    tot = totais(p['itens'])
    linhas = ''.join(f"<tr><td style=\"padding:8px 0;border-bottom:1px solid #e5e8ee\">{e(x['descricao'])}</td>"
                     f"<td style=\"padding:8px 0;border-bottom:1px solid #e5e8ee;text-align:right;white-space:nowrap\">{_moeda(x['valor'])} <span style=\"color:#6b7385;font-size:12px\">{COBRANCAS.get(x['cobranca'], '')}</span></td></tr>"
                     for x in p['itens'])
    totl = ''.join(f"<tr><td style=\"padding:8px 0;font-weight:700\">Total {COBRANCAS[k]}</td><td style=\"padding:8px 0;font-weight:700;text-align:right\">{_moeda(t)}</td></tr>" for k, t in tot.items())
    bras = f'<img src="{e(v["brasao"])}" alt="" width="56" height="56" style="display:block;width:56px;height:56px;object-fit:contain;margin:0 0 12px">' if v['brasao'] else ''
    validade = f"<p style=\"margin:6px 0 0;color:#ffffffcc;font-size:14px\">Válida até {p['validade'].strftime('%d/%m/%Y')}</p>" if p['validade'] else ''
    ola = e(p['contato_nome']) + ',' if p['contato_nome'] else 'Olá,'
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{e(p['titulo'])}</title></head>
<body style="margin:0;padding:0;background:#f2f4f7;font-family:Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#1d2433">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f2f4f7"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#ffffff;border-radius:12px;overflow:hidden">
<tr><td style="background:{v['cor']};padding:28px 32px;color:#ffffff">{bras}
<p style="margin:0 0 6px;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:{v['dest']};font-weight:700">Proposta comercial</p>
<h1 style="margin:0;font-size:24px;line-height:1.25;color:#ffffff">{e(p['titulo'])}</h1>
<p style="margin:8px 0 0;font-size:15px;color:#ffffff">Para {e(p['cliente'])}</p>{validade}</td></tr>
<tr><td style="height:4px;background:{v['dest']};line-height:4px;font-size:0">&nbsp;</td></tr>
<tr><td style="padding:28px 32px 8px;font-size:15px;line-height:1.6">
<p style="margin:0 0 14px">{ola}</p>
<p style="margin:0 0 14px">Preparamos a proposta <strong>{e(p['titulo'])}</strong> para {e(p['cliente'])}. Nela estão os serviços, os valores e as condições, e você pode conhecer o portal de demonstração {e(v['nome'])}, que mostra como o novo portal vai funcionar.</p></td></tr>
<tr><td style="padding:0 32px 8px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-size:14px">{linhas}{totl}</table></td></tr>
<tr><td align="center" style="padding:24px 32px 8px">
<a href="{e(url)}" style="display:inline-block;background:{v['dest']};color:{v['texto_dest']};text-decoration:none;font-weight:700;font-size:16px;padding:14px 28px;border-radius:8px">Ver a proposta e o portal de demonstração</a></td></tr>
<tr><td style="padding:8px 32px 28px;font-size:13px;color:#6b7385;line-height:1.5">
<p style="margin:12px 0 0">Se o botão não abrir, copie este endereço no navegador:<br><a href="{e(url)}" style="color:{v['cor']};word-break:break-all">{e(url)}</a></p></td></tr>
<tr><td style="background:#f7f8fa;padding:18px 32px;font-size:12px;color:#6b7385;line-height:1.5;border-top:1px solid #e5e8ee">
Atenciosamente,<br><strong style="color:#1d2433">{e(config.NOME_PLATAFORMA)}</strong></td></tr>
</table></td></tr></table></body></html>"""


def _moeda(v):
    s = f'{float(v):,.2f}'
    return 'R$ ' + s.replace(',', 'X').replace('.', ',').replace('X', '.')
