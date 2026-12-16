"""Mapa do site (04/12/2026): todas as páginas públicas do portal, por assunto, montadas a partir do tipo do órgão
(Prefeitura ou Câmara), dos módulos ligados e do que está cadastrado — assim o mapa acompanha o portal sozinho.
Itens do menu criados no painel que não estão no mapa entram em "Outros atalhos"."""
from urllib.parse import urlsplit
from . import db

def _tem(banco, sql):
    try:
        return bool(db.um(banco, sql))
    except Exception:
        return False

def _rotulo_estrutura(banco, leg):
    from . import estrutura as E
    try:
        return E.rotulo_botao(banco, leg)
    except Exception:
        return 'Departamentos da Câmara' if leg else 'Secretarias e departamentos'

def _bases(o):
    from . import transparencia as TR
    try:
        return [(b['titulo'], f'/transparencia/{k}') for k, b in TR.bases_do(o).items()]
    except Exception:
        return []

def _caminho(u):
    p = urlsplit(u or '')
    return (p.path.rstrip('/') or '/') if not p.netloc else u

def secoes(ctx):
    o = ctx['orgao']; b = o['banco']; mods = ctx['mods']; leg = ctx['leg']
    ext = ctx.get('externos') or {}; ident = ctx.get('ident') or {}
    cidade = ident.get('nome_curto') or 'a cidade'
    org = 'Câmara' if leg else 'Prefeitura'
    diario = bool(mods.get('diario') or ext.get('diario'))
    S = []

    def sec(titulo, *itens):
        itens = [dict(rotulo=i[0], url=i[1]) for i in itens if i]
        if itens:
            S.append(dict(titulo=titulo, itens=itens))

    sec('Comece por aqui',
        ('Página inicial', '/'), ('Busca no portal', '/busca'),
        mods.get('carta') and ('Carta de Serviços', '/servicos'),
        mods.get('carta') and ('Carta de Serviços em PDF', '/carta-de-servicos.pdf'),
        ('Perguntas frequentes', '/perguntas-frequentes'), ('Fale conosco', '/fale-conosco'))
    if leg:
        sec('A Câmara',
            ('Vereadores e Mesa Diretora', '/vereadores'), ('Comissões', '/comissoes'),
            (_rotulo_estrutura(b, True), '/estrutura'))
        sec('Atividade legislativa',
            ('Sessões e votações', '/sessoes'), ('Projetos e proposições', '/proposicoes'),
            mods.get('emend') and ('Emendas impositivas', '/emendas'), ('Contas do Prefeito', '/contas'),
            ('Legislação', '/legislacao'),
            (mods.get('transm') or mods.get('audiencias')) and ('Transmissões', '/transmissoes'))
    else:
        sec(f'A cidade e a {org}',
            (f'Conheça {cidade}', '/conheca'), (_rotulo_estrutura(b, False), '/estrutura'))
    sec('Notícias e atos oficiais',
        mods.get('noticias') and ('Notícias', '/noticias'), ('Comunicados', '/comunicados'),
        diario and ('Diário Oficial', '/diario'),
        mods.get('diario') and ('Verificar autenticidade do Diário', '/diario/verificar'),
        (not leg) and ('Legislação', '/legislacao'),
        (not leg) and (mods.get('transm') or mods.get('audiencias')) and ('Transmissões e audiências públicas', '/transmissoes'))
    sec('Fotos, vídeos e câmeras',
        ('Fotos', '/fotos'), ('Vídeos', '/videos'),
        _tem(b, 'SELECT 1 FROM cameras WHERE ativa LIMIT 1') and ('Câmeras ao vivo', '/cameras-ao-vivo'),
        _tem(b, 'SELECT 1 FROM selos WHERE visivel LIMIT 1') and ('Selos e certificações', '/selos'))
    xt = (ext.get('transparencia') or {}) if (ext.get('transparencia') or {}).get('so') else None  # 14/12/2026: só o portal externo
    if xt:
        from . import sistemas as _SIS
        sec('Portal da Transparência', (f'Portal da Transparência da {org}', xt['url']), *_SIS.excecoes_do(ext, b), mods.get('bi') and ('Painel de indicadores', '/painel'))
    else:
      sec('Portal da Transparência',
        ('Página da Transparência', '/transparencia'), *_bases(o),
        mods.get('bi') and ('Painel de indicadores', '/painel'), ('Dados abertos', '/dados-abertos'))
    sec('Acesso à informação e Ouvidoria',
        ('Pedido de informação (e-SIC)', '/e-sic'), ('Estatísticas do e-SIC', '/e-sic/estatisticas'),
        ('Informações classificadas', '/e-sic/informacoes-classificadas'),
        ('Ouvidoria', '/ouvidoria'), ('Relatório da Ouvidoria', '/ouvidoria/relatorio'))
    sec('Sobre o portal',
        ('Acessibilidade', '/acessibilidade'), ('Avaliação do portal', '/avaliacao'), ('Política de privacidade', '/privacidade'),
        ('Encarregado de dados (LGPD)', '/privacidade#encarregado'), ('Links úteis', '/links-uteis'))

    # menu do cabeçalho: o que o órgão acrescentou no painel e ainda não está acima
    vistos = {_caminho(i['url']) for s in S for i in s['itens']}
    extras = []
    for lado in ('institucional', 'portal'):
        for m in (ctx.get('barras') or {}).get(lado, []):
            u, r = m.get('destino') or '', m.get('rotulo') or ''
            if r and u and not u.startswith('/admin') and _caminho(u) not in vistos:
                vistos.add(_caminho(u)); extras.append((r, u))
    sec('Outros atalhos', *extras)
    viz = [((('Câmara' if v['tipo'] == 'legislativo' else 'Prefeitura') + f": {v['nome']}"), f"https://{v['dominio']}/") for v in (ctx.get('vizinhos') or [])]
    sec('Outros portais do município', *viz)
    return S
