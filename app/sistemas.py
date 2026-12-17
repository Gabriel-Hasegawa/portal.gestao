"""Sistemas de terceiros (25/11/2026): endereços de sistemas contratados pelo órgão que ficam fora deste portal.

  transparencia  portal da transparência da empresa contratada (ex.: o que publica receitas, despesas e dados abertos);
                 aparece como "Transparência em detalhes" na página inicial, no painel de indicadores e na Transparência
  diario         Diário Oficial (na Câmara, pode ser o Diário da Prefeitura, onde ela publica os atos)
  esic           e-SIC (pedidos de acesso à informação)
  ouvidoria      Ouvidoria

Cada endereço abre na mesma aba (padrão) ou em nova aba, conforme o cadastro.
Com o endereço preenchido, os menus e atalhos levam direto ao sistema externo e as páginas próprias (/diario, /e-sic,
/ouvidoria) mostram de onde o serviço é prestado, com o botão para lá — o formulário próprio deixa de ser oferecido, para o
cidadão não ter dois canais. Cada órgão cadastra os seus (configuração 'sistemas_terceiros' do banco do órgão)."""
import re
from urllib.parse import urlsplit
from . import db

CHAVE = 'sistemas_terceiros'

# chave: (nome, para que serve, caminho próprio substituído ou None)
SISTEMAS = {
    'transparencia': ('Portal da Transparência em detalhes', 'Portal da transparência mantido pela empresa contratada, com receitas, despesas, '
                      'licitações, contratos e pessoal em detalhe.', None),
    'diario': ('Diário Oficial', 'Sistema onde o órgão publica os atos oficiais.', '/diario'),
    'esic': ('e-SIC', 'Sistema de pedidos de acesso à informação (LAI).', '/e-sic'),
    'ouvidoria': ('Ouvidoria', 'Sistema de reclamações, sugestões, elogios e denúncias.', '/ouvidoria'),
    'protocolo': ('Protocolo digital', 'Sistema de requerimentos e processos administrativos pela internet (ex.: 1Doc).', '/protocolo'),  # 16/12/2026
}
POR_CAMINHO = {c: k for k, (_, _, c) in SISTEMAS.items() if c}

BASE_LEGAL = {
    'transparencia': 'Lei Complementar nº 101/2000 (LRF), arts. 48 e 48-A; Lei nº 12.527/2011 (LAI), art. 8º',
    'diario': 'Constituição Federal, art. 37 (princípio da publicidade)',
    'esic': 'Lei nº 12.527/2011 (LAI), arts. 9º a 14',
    'ouvidoria': 'Lei nº 13.460/2017, arts. 9º a 17',
    'protocolo': 'Lei nº 14.129/2021 (Governo Digital), arts. 3º e 14; Lei nº 13.460/2017, art. 5º',
}


def url_valida(url):
    """Endereço de um sistema externo: http(s), com domínio, sem espaços, até 300 caracteres."""
    u = (url or '').strip()
    if not u or len(u) > 300 or re.search(r'\s', u):
        return False
    p = urlsplit(u)
    return p.scheme in ('http', 'https') and '.' in (p.hostname or '')


def conf(banco):
    """{chave: {'url', 'empresa', 'nome', 'base'}} só dos sistemas com endereço válido."""
    try:
        bruto = db.cfg(banco, CHAVE, {}) or {}
    except Exception:
        return {}
    out = {}
    for k, (nome, _, _) in SISTEMAS.items():
        x = bruto.get(k) or {}
        if url_valida(x.get('url')):
            out[k] = {'url': x['url'].strip(), 'empresa': (x.get('empresa') or '').strip()[:120], 'nome': nome, 'base': BASE_LEGAL[k],
                      'nova_aba': bool(x.get('nova_aba')),
                      'so': k == 'transparencia' and bool(x.get('so_externo')),
                      'manter': [m for m in (x.get('manter') or []) if m in EXCECOES_OPCIONAIS] if k == 'transparencia' else [],  # 14/12/2026: só o portal externo; a transparência própria fica sem publicação
                      'pedido_simples': bool(x.get('pedido_simples')), 'pedido_simples_em': x.get('pedido_simples_em') or '',
                      'aval': x['aval'].strip() if url_valida(x.get('aval')) else ''}
    return out


def salvar(banco, form):
    """Lê o formulário do admin (url_<k>, empresa_<k>). Devolve (dados, erros); grava só se não houver erro."""
    dados, erros = {}, []
    for k, (nome, _, _) in SISTEMAS.items():
        url = (form.get(f'url_{k}') or '').strip()
        emp = (form.get(f'empresa_{k}') or '').strip()[:120]
        if url and not url_valida(url):
            erros.append(f'{nome}: endereço inválido (use o endereço completo, começando por https://)')
            continue
        if url:
            dados[k] = {'url': url, 'empresa': emp, 'nova_aba': form.get(f'aba_{k}') == 'nova'}
            if k == 'transparencia' and form.get('so_transp') == '1':
                dados[k]['so_externo'] = True
                manter = [m for m in EXCECOES_OPCIONAIS if form.get(f'manter_{m}') == '1']
                if manter:
                    dados[k]['manter'] = manter
            av = (form.get(f'aval_{k}') or '').strip()
            if av and k in ('esic', 'ouvidoria'):  # 10/12/2026: link direto para a avaliação do atendimento no sistema externo
                if not url_valida(av):
                    erros.append(f'{nome}: endereço da avaliação inválido (use o endereço completo, começando por https://)')
                    continue
                dados[k]['aval'] = av
            if k == 'esic' and form.get('simples_esic') == '1':  # 09/12/2026: PNTP 12.4 conferido pelo órgão no sistema externo
                from datetime import date
                ant = (db.cfg(banco, CHAVE, {}) or {}).get('esic') or {}
                dados[k].update(pedido_simples=True, pedido_simples_em=(ant.get('pedido_simples_em') if ant.get('pedido_simples') and ant.get('url') == url else '') or date.today().isoformat())
    if not erros:
        db.set_cfg(banco, CHAVE, dados)
    return dados, erros


# 14/12/2026: páginas da transparência que continuam no portal mesmo com a opção 'só o portal externo':
# concursos (editais cadastrados aqui), relatórios fiscais (Siconfi), licitações e contratos (o portal externo da Câmara
# não tem essas consultas; cadastro pelo painel). Repasses NÃO são exceção (decisão de 14/12/2026): ficam no portal externo.
TRANSP_EXCECOES = ('/transparencia/concursos', '/transparencia/relatorios-fiscais', '/transparencia/licitacoes', '/transparencia/contratos',
                   '/transparencia/complementares',  # 16/12/2026: página que reúne as exceções (botão do card de prestação de contas)
                   '/transparencia/diarias-valores',  # 16/12/2026: tabela de valores das diárias sempre no portal (ou só o link da legislação)
                   '/transparencia/julgamento-das-contas', '/transparencia/educacao', '/transparencia/obras')  # 16/12/2026: julgamento das contas (o portal externo não publica)
#  # 16/12/2026: tabela de valores das diárias sempre no portal (ou só o link da legislação)


# 16/12/2026: exceções que o órgão escolhe (o portal externo da empresa não publica): estagiários, terceirizados e a
# tabela de valores das diárias (Sistemas de terceiros → Portal da Transparência).
EXCECOES_OPCIONAIS = {'estagiarios': ('/transparencia/estagiarios', 'Estagiários'),
                      'terceirizados': ('/transparencia/terceirizados', 'Terceirizados'),
                      'padrao': ('/transparencia/padrao-remuneratorio', 'Padrão remuneratório')}  # 16/12/2026: cargos e referências pela lei (PNTP 6.3)


def manter_excecao(banco, chave):
    """16/12/2026: inclui uma exceção opcional na transparência só externa (usado ao cadastrar o padrão remuneratório pela lei)."""
    dados = db.cfg(banco, CHAVE, {}) or {}
    x = dados.get('transparencia')
    if not (x and (x.get('so_externo') or x.get('so'))) or chave in (x.get('manter') or []):
        return False
    x['manter'] = list(x.get('manter') or []) + [chave]
    db.set_cfg(banco, CHAVE, dados)
    return True


def excecao(caminho, externos=None):
    c = (caminho or '').split('?', 1)[0]
    if c.startswith(TRANSP_EXCECOES):
        return True
    x = (externos or {}).get('transparencia') or {}
    return any(c == p or c.startswith((p + '.', p + '/')) for p in (EXCECOES_OPCIONAIS[m][0] for m in x.get('manter') or [] if m in EXCECOES_OPCIONAIS))


DESC_EXCECOES = {
    '/transparencia/obras': 'Obras no mapa, com situação, empresa, prazos, percentual, planilha contratada, medições e obras paralisadas.',
    '/transparencia/educacao': 'Plano de educação, lista de espera das creches, Conselho do Fundeb e recursos do FNDE e do Fundeb.',
    '/transparencia/julgamento-das-contas': 'Parecer do Tribunal de Contas e julgamento pela Câmara das contas anuais do Prefeito.',
    '/transparencia/licitacoes': 'Processos de compra e contratação, com o edital e o resultado de cada um.',
    '/transparencia/contratos': 'Contratos assinados, com o objeto, o valor, a vigência e os aditivos.',
    '/transparencia/concursos': 'Concursos públicos e processos seletivos: editais, resultados e convocações.',
    '/transparencia/relatorios-fiscais': 'Relatórios da Lei de Responsabilidade Fiscal (RREO e RGF) entregues ao Tesouro Nacional.',
    '/transparencia/estagiarios': 'Lista de estagiários, com a unidade de lotação e o período do estágio.',
    '/transparencia/terceirizados': 'Trabalhadores terceirizados, com a empresa contratada, a função e o local de trabalho.',
    '/transparencia/padrao-remuneratorio': 'Cargos com a referência salarial e as leis que fixam o valor de cada referência.',
    '/transparencia/diarias-valores': 'Valor de cada diária e a legislação que o fixa.',
    'diarias-link': 'Legislação que fixa o valor das diárias (site externo).',
}

def diarias_destino(banco):
    """16/12/2026: destino de "Valores das diárias" nas informações complementares: a página do portal quando a tabela
    vigente tem valores; só o link da legislação quando é tudo o que foi cadastrado; None sem tabela."""
    from . import diarias as DI, config
    try:
        xs = DI.tabelas(banco)
    except Exception:
        return None
    t = DI.vigente_em(xs, config.hoje()) or (xs[0] if xs else None)
    if not t:
        return None
    if not t['valores'] and not t['simples'] and (t.get('legislacao_link') or '').strip():
        return t['legislacao_link'].strip()
    return '/transparencia/diarias-valores'


def excecoes_do(externos, banco=None):
    """(rótulo, caminho) das páginas da transparência própria que continuam publicadas com a opção 'só o portal externo'."""
    x = (externos or {}).get('transparencia') or {}
    di = diarias_destino(banco) if banco else None
    fixas = [('Licitações', '/transparencia/licitacoes'), ('Contratos', '/transparencia/contratos'), ('Concursos e seleções', '/transparencia/concursos'),
             ('Relatórios fiscais (RREO e RGF)', '/transparencia/relatorios-fiscais')]
    try:  # 16/12/2026: julgamento das contas, quando a Prefeitura cadastrou
        if banco and db.um(banco, 'SELECT 1 x FROM contas_prefeito LIMIT 1'):
            fixas.append(('Julgamento das contas', '/transparencia/julgamento-das-contas'))
        from . import educacao as _ED
        if banco and _ED.tem_dados(banco):
            fixas.append(('Educação', '/transparencia/educacao'))
        from . import obras as _OB  # 17/12/2026: na Prefeitura, Obras sempre (PNTP 10; a página diz quando não há obra); na Câmara, só com dados
        from . import orgaos as _ORG
        _exe = next((g.get('tipo') == 'executivo' for g in _ORG.todos() if g.get('banco') == banco), False)
        if banco and (_exe or _OB.tem_dados(banco)):
            fixas.append(('Obras', '/transparencia/obras'))
    except Exception:
        pass
    return fixas + [(EXCECOES_OPCIONAIS[m][1], EXCECOES_OPCIONAIS[m][0]) for m in x.get('manter') or [] if m in EXCECOES_OPCIONAIS] + ([('Valores das diárias', di)] if di else [])


def so_externo(externos):
    """Portal da transparência externo como ÚNICA transparência (14/12/2026): as páginas próprias (/transparencia,
    bases, exportações, /dados-abertos) deixam de ser publicadas e levam ao sistema externo."""
    x = (externos or {}).get('transparencia')
    return x if x and x.get('so') else None


def trocar_destino(destino, externos):
    """Destino de menu/atalho próprio (/diario, /e-sic, /ouvidoria) → sistema externo cadastrado (dict com url e nova_aba) ou None."""
    from .menus import normalizar
    n = normalizar(destino)
    if so_externo(externos) and (n in ('/transparencia', '/dados-abertos') or n.startswith('/transparencia/')) and not excecao(n, externos):
        return externos['transparencia']
    k = POR_CAMINHO.get(n)
    return externos[k] if k and k in externos else None


INTRO = {
    'diario': ('o', 'Atos oficiais publicados pelo órgão: leis, decretos, portarias, editais e demais publicações.'),
    'esic': ('o', 'Peça qualquer informação pública. Você não precisa explicar o motivo do pedido.'),
    'ouvidoria': ('a', 'Reclamações, sugestões, elogios, denúncias e solicitações sobre os serviços públicos.'),
    'protocolo': ('o', 'Abra requerimentos e processos administrativos e acompanhe o andamento pela internet, sem precisar ir pessoalmente.'),
}


def pagina(request, chave):
    """Página própria (/diario, /e-sic, /ouvidoria) quando o serviço é prestado em sistema de terceiros; None se não houver."""
    from .web import templates, ctx_orgao
    ctx = ctx_orgao(request)
    x = ctx['externos'].get(chave)
    if not x or chave not in INTRO:
        return None
    artigo, intro = INTRO[chave]
    outros = [(k, n, c) for k, (n, _, c) in SISTEMAS.items() if k in ('ouvidoria', 'esic', 'protocolo') and k != chave and (k in ctx['externos'] or k != 'protocolo')]
    return templates.TemplateResponse(request, 'portal/externo.html', dict(ctx, x=x, chave=chave, artigo=artigo, intro=intro, legal=None, outros=outros, relatorios=__import__('app.relatorios_atend', fromlist=['x']).listar(ctx['orgao']['banco'], chave)))


# ---------- 14/12/2026: transparência só no portal externo → coletas só do que ainda é publicado ----------
PAUSA_SO_EXTERNO = {'fiorilli', 'tcesp', 'convenios'}  # alimentam só a transparência própria
SEMPRE_COLETA = {'financas_camara', 'siconfi'}  # "Quanto custa a Câmara": duodécimo, emendas, despesa com pessoal
GOVBR_SO_EXTERNO = ('despesas_unidade', 'transferencias')  # o que as finanças da Câmara leem do próprio órgão (prioridade dela)

def coleta_ajustada(o, fonte, p):
    """Parâmetros com que a fonte roda; None = coleta pausada. Sem a opção 'só o portal externo', nada muda.
    Fontes do painel de indicadores só rodam se alimentam um indicador em destaque (cartão "Acompanhe a gestão")."""
    from . import db
    p = p or {}
    try:
        if fonte in SEMPRE_COLETA or not so_externo(conf(o['banco'])):
            return p
    except Exception:
        return p
    if fonte in PAUSA_SO_EXTERNO:
        return None
    if fonte == 'govbr':
        bs = [x for x in p.get('bases', []) if x in GOVBR_SO_EXTERNO]
        return dict(p, bases=bs) if bs else None
    from . import painel as P
    chaves = {c['chave'] for c in P.CATALOGO if c.get('coletor') == fonte}
    if chaves:
        # 16/12/2026: com o Painel de indicadores no portal, as fontes dele continuam coletando (o painel não é a transparência)
        try:
            from .web import modulos_do_orgao
            if modulos_do_orgao(o).get('bi'):
                return p
        except Exception:
            pass
        dest = {r['chave'] for r in db.todos(o['banco'], 'SELECT chave FROM indicadores WHERE destaque AND visivel')}
        return p if chaves & dest else None
    return p

def pausadas(o):
    """Fontes ligadas deste órgão cuja coleta está pausada pela transparência só externa (para o painel)."""
    from . import db
    try:
        if not so_externo(conf(o['banco'])):
            return set()
        return {f['fonte'] for f in db.todos(db.LOCAL, 'SELECT fonte, params FROM fontes WHERE orgao_id=%s AND ativo', (o['id'],))
                if coleta_ajustada(o, f['fonte'], f['params']) is None}
    except Exception:
        return set()


def migrar_protocolo(banco):
    """16/12/2026: o link do protocolo digital, cadastrado por algumas horas em Dados do órgão, passa para Sistemas de terceiros."""
    ident = db.cfg(banco, 'identidade', {}) or {}
    pu = (ident.get('protocolo_url') or '').strip()
    dados = db.cfg(banco, CHAVE, {}) or {}
    if pu and url_valida(pu) and not dados.get('protocolo'):
        dados['protocolo'] = {'url': pu, 'empresa': '1Doc' if '1doc.com.br' in pu else '', 'nova_aba': True}
        db.set_cfg(banco, CHAVE, dados)
    if 'protocolo_url' in ident:
        ident.pop('protocolo_url')
        db.set_cfg(banco, 'identidade', ident)


def tem_protocolo(banco):
    return bool(conf(banco).get('protocolo'))
