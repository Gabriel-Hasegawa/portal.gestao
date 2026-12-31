"""Portal público de cada órgão (Prefeitura ou Câmara)."""
import random, re, secrets
from pathlib import Path
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from . import config, db, eleicao
from . import avaliacao as AVAL
from .catalogo import BLOCOS, VEDADAS, LARGURA, PARES
from .web import templates, ctx_orgao, ler_form, ir

MOSAICO_CONHECA = 5  # perfis no mosaico do Conheça da página inicial

r = APIRouter(prefix='/_p')

def precisa(ctx, modulo):
    if not ctx['mods'].get(modulo):
        raise HTTPException(404, 'Esta seção não está disponível neste portal.')

def conteudos_publicos(banco, secao=None, limite=50):
    sql = "SELECT * FROM conteudos WHERE situacao='publicado' AND (publicar_em IS NULL OR publicar_em <= %s) AND (tirar_em IS NULL OR tirar_em > %s)"
    p = [config.hoje(), config.hoje()]
    if secao:
        sql += ' AND secao=%s'
        p.append(secao)
    from . import destaque as DS
    sql += ' ORDER BY ' + DS.ordem('coalesce(publicado_em, publicar_em::timestamptz, criado_em)') + ', id DESC LIMIT %s'
    p.append(limite)
    itens = db.todos(banco, sql, p)
    if eleicao.em_defeso(banco):
        itens = [c for c in itens if c['classe'] not in VEDADAS or c['excecao_eleitoral']]
    return itens

def bienio_atual(bienio: str, ano: int) -> bool:
    try:
        a, b = [int(x) for x in bienio.replace('–', '-').split('-')[:2]]
        return a <= ano <= b
    except ValueError:
        return False

def funcoes(b, ver):
    """2ª linha do cartão do vereador (26/11/2026): cargo na Mesa em exercício (campo "cargo") ou nas comissões ativas."""
    com = {}
    for c in db.todos(b, "SELECT m.vereador_id, m.cargo, c.nome FROM comissao_membros m JOIN comissoes c ON c.id=m.comissao_id WHERE c.ativa ORDER BY (m.cargo='Presidente') DESC, (m.cargo='Relator') DESC, c.nome"):
        com.setdefault(c['vereador_id'], []).append(c)
    for v in ver:
        cs = com.get(v['id'], [])
        nome_c = lambda c: c['nome'] if c['nome'].lower().startswith('comiss') else 'Comissão de ' + c['nome']
        partes = ([f"{v['cargo']} da Mesa"] if v.get('cargo') else []) + [f"{c['cargo']} · {nome_c(c)}" if c['cargo'] != 'Membro' else f"Membro · {nome_c(c)}" for c in cs]
        v['funcao'] = partes[0] if partes else ''
        v['funcao_mais'] = len(partes) - 1 if partes else 0
    return ver

def dados_camara(b, hoje):
    leg = db.um(b, 'SELECT max(numero) n FROM legislaturas')['n']
    ver = db.todos(b, 'SELECT * FROM vereadores WHERE legislatura=%s ORDER BY nome', (leg,))
    por_nome = {v['nome']: v for v in ver}
    mesas, atual, pres = [], None, None
    for g in db.todos(b, 'SELECT bienio, array_agg(cargo ORDER BY id) cargos, array_agg(nome ORDER BY id) nomes FROM mesas WHERE legislatura=%s GROUP BY bienio ORDER BY bienio', (leg,)):
        em = bienio_atual(g['bienio'], hoje.year)
        membros = [{'cargo': c, 'nome': n, 'vid': por_nome.get(n, {}).get('id'), 'foto': por_nome.get(n, {}).get('foto_url')} for c, n in zip(g['cargos'], g['nomes']) if n]
        mesas.append({'bienio': g['bienio'], 'atual': em, 'membros': membros})
        if em:
            atual = g['bienio']
            for m in membros:
                if m['vid']:
                    por_nome[m['nome']]['cargo'] = m['cargo']
                if m['cargo'] == 'Presidente':
                    pres = m['vid']
    # só os biênios que já começaram (o 2º aparece quando entra em vigor); antes da legislatura, o 1º
    ini = lambda g: int(re.match(r'\d{4}', g['bienio']).group()) if re.match(r'\d{4}', g['bienio']) else 0
    mesas = [g for g in mesas if ini(g) <= hoje.year] or mesas[:1]
    funcoes(b, ver)
    return dict(legislatura=leg, vereadores=ver, mesas=mesas, bienio_atual=atual, presidente_id=pres,
                mesa_layout='abaixo' if db.cfg(b, 'mesa_layout') == 'abaixo' else 'lado')

@r.get('/')
def home(request: Request):
    ctx = ctx_orgao(request)
    o = ctx['orgao']; b = o['banco']; hoje = config.hoje()
    blocos = []
    for bl in db.todos(b, "SELECT * FROM blocos WHERE pagina='home' AND visivel ORDER BY ordem"):
        info = BLOCOS.get(bl['chave'])
        if not info:
            continue
        if info[2] and not ctx['mods'].get(info[2]) and not (bl['chave'] == 'diario' and o['tipo'] == 'legislativo'):
            continue  # 10/12/2026: a Câmara sem Diário próprio mostra o Diário Oficial do Município (o da Prefeitura)
        if bl['chave'] == 'defeso' and not ctx['defeso']:
            continue
        blocos.append(dict(bl, nome=info[0], largura=LARGURA.get(bl['chave'], '')))
    dados = {'noticias': conteudos_publicos(b, 'Notícias', 6), 'servicos': conteudos_publicos(b, 'Serviços', 8),
             'numeros': db.cfg(b, 'numeros')}  # "números do município": preenchido pelos coletores (Fase 4); vazio = bloco oculto
    if o['tipo'] == 'legislativo':
        dados.update(dados_camara(b, hoje))
        from . import legislativo as _L
        dados['sessoes'] = db.todos(b, 'SELECT * FROM sessoes WHERE data < %s ORDER BY data DESC, id DESC LIMIT %s', (hoje, _L.sessoes_home(b)))  # quantas: Painel → Sessões
        dados['proxima'] = db.um(b, 'SELECT * FROM sessoes WHERE data >= %s ORDER BY data, id LIMIT 1', (hoje,))
        dados['projetos'] = db.todos(b, "SELECT * FROM proposicoes ORDER BY (tipo = 'Indicação'), ano DESC, numero DESC LIMIT 4")
        # 14/12/2026: só as impositivas do exercício corrente; sem nenhuma no exercício, o bloco sai da página inicial
        dados['emendas'] = db.um(b, "SELECT count(*) n, coalesce(sum(valor),0) total, coalesce(sum(pago_cadastro),0) pago, coalesce(sum(pago_empenho),0) pago_emp, count(*) FILTER (WHERE conferencia='divergente') divergentes FROM emendas "
                                 "WHERE split_part(numero, '/', 2)=%s AND coalesce(esfera, 'MUNICIPAL')='MUNICIPAL'", (str(hoje.year),))
        dados['financas'] = db.cfg(b, 'financas', {})
        from .coletores import financas_camara as _FC  # 14/12/2026: duodécimo dos repasses (Câmara primeiro, senão Prefeitura)
        _g = _FC.atual(b)
        # virada do ano: enquanto o exercício novo não tem repasse, fica o do exercício anterior (com o ano dele)
        _r = next((x for x in (_g.get('resumo'), _g.get('anterior')) if x and x.get('duodecimo') and x.get('ano', 0) >= hoje.year - 1), None)
        dados['duo'] = dict(_r['duodecimo'], ano=_r['ano'], periodo=_r.get('periodo', ''), encerrado=_r['ano'] < hoje.year) if _r else None
    if ctx['mods'].get('bi'):  # bloco "Acompanhe a gestão": até 4 indicadores em destaque, no cartão único com ⓘ
        from . import painel as P
        dados['indicadores'] = [P.cartao(m, o) for m in P.destaques(b)]
        dados['ind_atualizado'] = max((m['ult']['coletado_em'] for m in P.destaques(b)), default=None)
    from . import fase8 as F8, menus as MN
    dados['atalhos'] = MN.atalhos(b, ctx['externos'])
    dados['comunicados'] = F8.comunicados(b, 5)
    from . import carta as CT
    dados['servicos_fixos'] = MN.servicos_destaque(b)  # 04/12/2026: fixos do painel primeiro; a Carta completa até 6
    dados['servicos_perfis'] = MN.perfis_em_uso(b, dados['servicos_fixos'])  # botões de filtro por perfil
    dados['servicos_top'] = CT.mais_acessados(b, max(0, 6 - len(dados['servicos_fixos']))) if ctx['mods'].get('carta') else []
    for c in dados['servicos_top']:  # 04/12/2026: ícone do assunto do serviço da Carta (categoria, depois o nome)
        c['icone'] = MN.icone_palpite(c.get('categoria')) if MN.icone_palpite(c.get('categoria')) != 'lista' else MN.icone_palpite(c.get('nome'))
    dados['noticias8'] = F8.noticias_home(b) if ctx['mods'].get('noticias') else None
    # Conheça na página inicial (02/12/2026): até 5 perfis em destaque; com mais de 5, um sorteio novo a cada visita
    dest = F8.perfis(b, destaque=True)
    dados['perfis'] = random.sample(dest, MOSAICO_CONHECA) if len(dest) > MOSAICO_CONHECA else dest
    from . import portal_fase9 as P9  # galeria: últimos álbuns; sem o bloco "Galeria de fotos" visível, o Conheça mostra o botão
    dados['albuns'] = P9.albuns_publicos(b, limite=6, recentes=True)  # home: os 6 álbuns mais recentes
    dados['bloco_fotos'] = any(x['chave'] == 'fotos' for x in blocos)
    eds = F8.editorias(b)
    nome_org = 'Câmara' if o['tipo'] == 'legislativo' else 'Prefeitura'
    if dados.get('noticias8'):
        n8 = dados['noticias8']
        for c in [n8['destaque']] + n8['secundarias'] + n8['lista']:
            c['ed'] = F8.editoria_de(c, eds, nome_org, ctx['tokens']['cor'])
    # vitrine de notícias (15/11/2026); previsão do tempo pelo IBGE do município
    if dados.get('noticias8'):
        n8 = dados['noticias8']
        dados['vit_not'] = F8.vitrine([F8.item_noticia(c, c['ed']) for c in [n8['destaque']] + n8['secundarias'] + n8['lista']], 3, 5)
    from . import tempo as T
    dados['tempo'] = T.previsao(o.get('ibge'))
    vis = [x['chave'] for x in blocos]
    # com foto principal, a previsão flutua sobre ela; 14/12/2026: só com o bloco na região Destaque (como o painel mostra)
    dados['tempo_hero'] = bool(dados['tempo']) and 'hero' in vis and any(x['chave'] == 'tempo' and x['regiao'] == 'destaque' for x in blocos)
    dados['sede_junto'] = bool(dados.get('noticias8')) and 'noticias' in vis and 'sede' in vis
    dados['redes_feed'] = (db.cfg(b, 'redes_feed', {}) or {}).get('itens', [])
    from . import municipio
    try:
        dados['mun_numeros'] = municipio.numeros(o, b)
    except Exception:
        dados['mun_numeros'] = []
    dados['quando'] = F8.quando
    if ctx['mods'].get('transm') or ctx['mods'].get('audiencias'):
        dados['gravacoes'] = db.todos(b, "SELECT * FROM transmissoes WHERE NOT ao_vivo AND video<>'' AND (encerrada_em IS NOT NULL OR previsto_para < now()) ORDER BY coalesce(encerrada_em, previsto_para) DESC NULLS LAST LIMIT 3")
        dados['proxima_tv'] = db.um(b, 'SELECT * FROM transmissoes WHERE NOT ao_vivo AND previsto_para > now() ORDER BY previsto_para LIMIT 1')
    if o['tipo'] in ('executivo', 'legislativo'):  # 10/12/2026: Publicações oficiais também na Câmara
        F8.sincronizar(b)
        from . import licitacoes as LIC
        dados['pub'] = {'comunicados': len(F8.comunicados(b, 500, ano=hoje.year, so_validos=False)), 'tipos_comunicado': F8.tipos_comunicado(b),  # 27/11/2026: no lugar do Diário
                        **dict(zip(('licitacoes', 'modalidades'), LIC.resumo_home(b))),  # 04/12/2026: em aberto, das fontes publicadas
                        'legislacao': db.um(b, 'SELECT count(*) n FROM legislacao')['n']}
        from . import pub_cartoes as PUBC  # 09/12/2026: cartões escolhidos no painel (até 4)
        dados['pub']['cartoes'] = PUBC.escolhidos(o)
        if o['tipo'] == 'legislativo' and 'legislacao' in dados['pub']['cartoes']:  # atos da Câmara + os tipos lidos da Prefeitura
            from . import portal_fase8 as P8
            tp = F8.tipos_da_prefeitura(b)
            try:
                regs = (P8._leg_prefeitura(o)[0] or []) if tp else []
            except Exception:
                regs = []
            dados['pub']['legislacao'] += sum(1 for x in regs if x.get('tipo') in tp)
        if 'proposicoes' in dados['pub']['cartoes']:  # 11/12/2026: cartão de Proposições (Câmara)
            dados['pub']['proposicoes'] = db.um(b, 'SELECT count(*) n FROM proposicoes WHERE ano=%s', (hoje.year,))['n']
            dados['pub']['tipos_proposicao'] = [x['tipo'] for x in db.todos(b, 'SELECT DISTINCT tipo FROM proposicoes ORDER BY 1')]
        if 'concursos' in dados['pub']['cartoes']:
            from . import concursos as CC
            dados['pub']['concursos_andamento'] = sum(1 for x in CC.lista(b, publicos=True) if x['sit'] in ('Inscrições abertas', 'Em andamento'))
    if ctx['mods'].get('diario'):
        from .diario import exibicao_home  # 27/11/2026: cartões lado a lado ou linhas, e quantas (Diário → Exibição no portal)
        dados['diario_exib'] = exibicao_home(b)
        dados['edicoes'] = diario_edicoes(b, dados['diario_exib']['qtd'])  # nativas e das plataformas de terceiros, as mais recentes
    if o['tipo'] == 'legislativo' and not dados.get('edicoes') and any(x['chave'] == 'diario' for x in blocos):  # sem edição própria: a da Prefeitura
        from .diario import exibicao_home
        dados['diario_exib'] = exibicao_home(b)
        eds, todas = diario_da_prefeitura(o, dados['diario_exib']['qtd'])
        if eds is None and not todas and not ctx['externos'].get('diario'):
            blocos = [x for x in blocos if x['chave'] != 'diario']  # sem domínio da Prefeitura nem Diário externo: o bloco some
        dados['edicoes'] = eds or []
        dados['diario_todas'] = todas or '/diario'
    from . import vitrine as VT  # selos, galeria de vídeos e câmeras (26/11/2026); selos e vídeos saem no período eleitoral
    if 'selos' in vis and not ctx['defeso']:
        todos = VT.selos(b)  # home: 2 selos; com mais de 2, botão "Veja mais" leva a /selos
        dados['selos'], dados['n_selos'] = todos[:2], len(todos)
    cx = ctx['ident'].get('conheca') or {}  # câmeras na faixa "Ao vivo" do Conheça (26/11/2026), se a seção aparece
    if 'conheca' in vis and (cx.get('titulo') or cx.get('texto') or dados['perfis']):
        dados['cams_conheca'] = VT.cameras_conheca(b)
    if 'videos' in vis:  # galeria única: vídeos do YouTube e câmeras ao vivo (vídeos saem no período eleitoral);
        # com as câmeras no Conheça, a 2ª coluna mostra a galeria de fotos (se houver álbuns)
        dados['galeria'] = VT.galeria_unica(b, ctx['mods'], ctx['defeso'], fotos=dados['albuns'] if dados.get('cams_conheca') else None)
    destaque = [x for x in blocos if x['regiao'] == 'destaque']
    principal = [x for x in blocos if x['regiao'] == 'principal']
    for a, c in zip(principal, principal[1:]):  # pares que dividem a linha quando vêm em seguida (ex.: Atos oficiais + Selos)
        par = PARES.get((a['chave'], c['chave']))
        if par and dados.get(c['chave']):
            a['largura'], c['largura'] = par
    lateral = [x for x in blocos if x['regiao'] == 'lateral']
    # 14/12/2026: na Câmara, opção do painel de juntar "Quanto custa a Câmara", "Emendas impositivas" e "Acompanhe a gestão"
    # numa seção só, com a barra da transparência configurada embaixo; a seção fica no lugar do primeiro dos três
    if ctx['orgao']['tipo'] == 'legislativo' and (db.cfg(b, 'home_prestacao', {}) or {}).get('agrupar'):
        grupo = [x for x in principal + lateral if x['chave'] in ('contas', 'emendas', 'numeros')]
        tem = {x['chave'] for x in grupo}
        cards = [k for k in ('contas', 'numeros', 'emendas') if k in tem and (k != 'numeros' or dados.get('indicadores')) and (k != 'emendas' or (dados.get('emendas') or {}).get('n'))]
        if cards:  # 14/12/2026: card principal na largura toda; os cartões se ajustam a 3, 2 ou 1
            dados['prest'] = {'chaves': cards, 'chaves_bloco': sorted(tem), 'primeiro': grupo[0]['chave']}
            grupo[0]['largura'] = ''
            if grupo[0] in lateral:  # a seção vai para a coluna principal, na posição do bloco
                lateral.remove(grupo[0]); principal.append(grupo[0])
    # 25/11/2026: a busca fica só no banner principal; o atalho de teclado [3] vai para ela (sem o banner, para /busca)
    ancora = '#q-home' if any(x['chave'] == 'hero' for x in destaque) else None
    return templates.TemplateResponse(request, 'portal/home.html', dict(ctx, destaque=destaque, principal=principal, lateral=lateral, d=dados, ancora_busca=ancora))

_CACHE_DIARIO = {}

def diario_da_prefeitura(o, qtd=4):
    """10/12/2026: Câmara sem Diário próprio: últimas edições do Diário Oficial do Município, lidas da API pública da
    Prefeitura do domínio informado no painel (sem busca automática). Devolve (edições ou None, link de todas as edições)."""
    import time as _t
    from datetime import date as _date
    from . import orgaos, integracao
    pm = orgaos.prefeitura_da_camara(o)
    if not pm or not pm.get('dominio'):
        return None, None
    todas = f"https://{pm['dominio']}/diario"
    c = _CACHE_DIARIO.get(pm['dominio'])
    if c and _t.time() - c[0] < 600:
        regs = c[1]
    else:
        try:
            regs = integracao.publico(pm, '/diario/ultimas.json').get('edicoes', [])
            _CACHE_DIARIO[pm['dominio']] = (_t.time(), regs)
        except Exception:
            return None, todas
    eds = []
    for e in regs[:qtd]:
        try:
            dt = _date.fromisoformat(str(e.get('data'))[:10])
        except ValueError:
            continue
        url = str(e.get('url') or '')
        if not url.startswith('https://'):
            continue
        eds.append({'externo': True, 'url': url, 'data': dt, 'numero': str(e.get('numero') or ''), 'extra': bool(e.get('extra')),
                    'fonte_nome': str(e.get('fonte') or pm.get('nome') or 'Prefeitura')[:80], 'nova_aba': True})
    return eds, todas

@r.get('/diario/ultimas.json')
def diario_ultimas(request: Request):
    """10/12/2026: últimas edições publicadas (Diário nativo e plataformas de terceiros), para a Câmara do município."""
    o = request.state.orgao
    try:
        eds = diario_edicoes(o['banco'], 10)
    except Exception:
        eds = []
    dom = o.get('dominio') or request.url.hostname
    out = []
    for e in eds:
        if e.get('modo_teste'):
            continue
        url = e.get('url') if e.get('externo') else f"https://{dom}/diario/{e['id']}.pdf"
        out.append({'data': e['data'].isoformat(), 'numero': f"{e['numero']}{e.get('letra') or ''}", 'extra': bool(e.get('extra')), 'url': url,
                    'fonte': e.get('fonte_nome') if e.get('externo') else o['nome']})
    return JSONResponse({'orgao': o['nome'], 'edicoes': out}, headers={'Access-Control-Allow-Origin': '*', 'Cache-Control': 'public, max-age=300'})

@r.get('/noticias')
def noticias(request: Request):
    ctx = ctx_orgao(request); precisa(ctx, 'noticias')
    b = ctx['orgao']['banco']; o = ctx['orgao']
    from . import fase8 as F8
    sel = request.query_params.get('secretaria', '')
    agora = config.agora()
    def ja_publicada(c):
        t = c.get('publicado_em')
        if not t:
            return True
        return (t.astimezone().replace(tzinfo=None) if agora.tzinfo is None else t) <= agora
    itens = [c for c in conteudos_publicos(b, 'Notícias', 200) if c['tipo'] == 'Notícia' and ja_publicada(c)]
    if ctx['defeso']:
        itens = []  # notícias são publicidade institucional: fora do ar no defeso (como na página inicial)
    eds = F8.editorias(b)
    nome_org = 'Câmara' if o['tipo'] == 'legislativo' else 'Prefeitura'
    for c in itens:
        c['ed'] = F8.editoria_de(c, eds, nome_org, ctx['tokens']['cor'])
    if sel.isdigit():
        itens = [c for c in itens if c.get('secretaria_id') == int(sel)]
    return templates.TemplateResponse(request, 'portal/noticias.html', dict(ctx, itens=itens, editorias=list(eds.values()), sel=sel, quando=F8.quando, legal='noticias',
                                      lat=dict(F8.lateral(b, ctx['mods'], nome_org, ctx['tokens']['cor'], o.get('ibge')), noticias=[])))

# /servicos (Carta de Serviços) fica em portal_carta.py (Fase 10)

@r.get('/conteudo/{cid}')
def conteudo(request: Request, cid: int):
    ctx = ctx_orgao(request)
    c = db.um(ctx['orgao']['banco'], "SELECT * FROM conteudos WHERE id=%s AND situacao='publicado'", (cid,))
    if not c:
        raise HTTPException(404, 'Conteúdo não encontrado.')
    if eleicao.suspenso(c, ctx['orgao']['banco']):
        return templates.TemplateResponse(request, 'portal/suspenso.html', ctx, status_code=451)
    if c['secao'] == 'Serviços':
        from . import fase8
        fase8.contar_acesso(ctx['orgao']['banco'], c['id'])
    from . import fase8 as F8
    o = ctx['orgao']
    c['ed'] = F8.editoria_de(c, F8.editorias(o['banco']), 'Câmara' if o['tipo'] == 'legislativo' else 'Prefeitura', ctx['tokens']['cor'])
    noticia = c['tipo'] == 'Notícia'
    pai = ('Notícias', '/noticias') if noticia else {'Serviços': ('Carta de Serviços', '/servicos'), 'Transparência': ('Transparência', '/transparencia'), 'Governo': ('Estrutura organizacional', '/estrutura')}.get(c['secao'])
    lat = F8.lateral(o['banco'], ctx['mods'], 'Câmara' if o['tipo'] == 'legislativo' else 'Prefeitura', ctx['tokens']['cor'], o.get('ibge'), excluir_noticia=c['id']) if noticia else None
    from . import noticia_album as NA
    galeria = NA.galeria(o['banco'], c) if noticia else None
    return templates.TemplateResponse(request, 'portal/conteudo.html', dict(ctx, c=c, pai=pai, noticia=noticia, quando=F8.quando, legal='noticias' if noticia else None, lat=lat, galeria=galeria))

# ---------- Câmara ----------
def _norm(s):
    return (s or '').lower().replace('í', 'i').replace('é', 'e').replace('ã', 'a').replace('ç', 'c').replace('á', 'a').replace('ó', 'o').replace('luiz', 'luis')

def proposicoes_de(b, nome):
    n = _norm(nome)
    return [p for p in db.todos(b, 'SELECT * FROM proposicoes ORDER BY ano DESC, numero DESC') if n in _norm(p['autor'])]

@r.get('/vereadores')
def vereadores(request: Request, leg: str = ''):
    ctx = ctx_orgao(request); precisa(ctx, 'ver')
    b = ctx['orgao']['banco']
    if ctx['orgao']['tipo'] != 'legislativo':
        raise HTTPException(404, 'Página da Câmara.')
    legs = db.todos(b, 'SELECT * FROM legislaturas ORDER BY numero DESC')
    notas = db.cfg(b, 'notas_fonte', {}) or {}
    if not legs or leg == 'acervo':   # sem legislatura cadastrada: a página existe e diz isso (o link está no menu)
        return templates.TemplateResponse(request, 'portal/vereadores.html', dict(ctx, legs=legs, leg=None, ver=[], mesas=[], legal='vereadores', notas=notas, verba=_verba(b)))
    num = int(leg) if leg.isdigit() else legs[0]['numero']
    lg = db.um(b, 'SELECT * FROM legislaturas WHERE numero=%s', (num,))
    if not lg:
        raise HTTPException(404, 'Legislatura não encontrada.')
    ver = db.todos(b, 'SELECT * FROM vereadores WHERE legislatura=%s ORDER BY nome', (num,))
    atual = num == legs[0]['numero']
    from . import legislativo as L
    props = {v['id']: len(L.proposicoes_do_vereador(b, v)) for v in ver}
    if atual:  # cargo na Mesa em exercício + comissões (2ª linha do cartão)
        dc = dados_camara(b, config.hoje())
        cargo = {v['id']: v.get('cargo') for v in dc['vereadores']}
        for v in ver:
            v['cargo'] = cargo.get(v['id'])
        funcoes(b, ver)
    return templates.TemplateResponse(request, 'portal/vereadores.html', dict(ctx, legs=legs, leg=lg, ver=ver, loop_atual=atual, props=props,
        mesas=db.todos(b, 'SELECT * FROM mesas WHERE legislatura=%s ORDER BY bienio, id', (num,)), legal='vereadores', notas=notas, verba=_verba(b)))

def _verba(b):
    """Verba indenizatória/cota parlamentar (PNTP 20.10), registrada em Painel → Diárias (21/12/2026)."""
    from . import pntp_leg as PLG
    return PLG.verba(b)

@r.get('/vereador/{vid}')
def vereador(request: Request, vid: int):
    ctx = ctx_orgao(request); precisa(ctx, 'ver')
    b = ctx['orgao']['banco']
    v = db.um(b, 'SELECT * FROM vereadores WHERE id=%s', (vid,))
    if not v:
        raise HTTPException(404, 'Vereador não encontrado.')
    from . import legislativo as L
    props = L.proposicoes_do_vereador(b, v)
    atual = v['legislatura'] == db.um(b, 'SELECT max(numero) n FROM legislaturas')['n']
    emendas = [e for e in db.todos(b, "SELECT * FROM emendas ORDER BY esfera DESC, NULLIF(regexp_replace(split_part(numero, '/', 1), '\\D', '', 'g'), '')::bigint NULLS LAST, numero") if _norm(e['autor']) == _norm(v['nome'])] if atual and ctx['mods'].get('emend') else []
    mandatos = db.todos(b, 'SELECT v.*, l.anos FROM vereadores v JOIN legislaturas l ON l.numero=v.legislatura WHERE v.nome=%s ORDER BY v.legislatura DESC', (v['nome'],))
    cargos = db.todos(b, 'SELECT * FROM mesas WHERE nome=%s ORDER BY legislatura DESC, bienio', (v['nome'],))
    pres, votos, resumo_votos = L.estatisticas_vereador(b, vid)
    grupos = [('Indicações', 'Pedidos ao Poder Executivo', [p for p in props if p['tipo'] == 'Indicação']),
              ('Requerimentos e moções', 'Pedidos de informação, homenagens e manifestações', [p for p in props if p['tipo'] in ('Requerimento', 'Moção')]),
              ('Projetos, emendas e vetos', 'Proposições normativas com autoria ou coautoria', [p for p in props if p['tipo'] not in ('Indicação', 'Requerimento', 'Moção')])]
    return templates.TemplateResponse(request, 'portal/vereador.html', dict(ctx, notas=db.cfg(b, 'notas_fonte', {}) or {}, v=v, props=props, emendas=emendas, mandatos=mandatos, cargos=cargos, pres=pres, grupos=grupos, votos=votos, resumo_votos=resumo_votos, votos_nome=L.VOTOS,
        participacao=L.participacao_vereador(b, vid), tipos_ev=L.EVENTOS,
        leg=db.um(b, 'SELECT * FROM legislaturas WHERE numero=%s', (v['legislatura'],)), legal='vereadores'))

@r.get('/emendas')
def emendas(request: Request):
    ctx = ctx_orgao(request)
    if ctx['orgao']['tipo'] != 'executivo':  # 08/12/2026: na Prefeitura a página existe sem o módulo (emendas recebidas, PNTP 17)
        precisa(ctx, 'emend')
    b = ctx['orgao']['banco']
    # 09/12/2026: filtros de ano e esfera (PNTP 17: série histórica e filtro)
    anos = [int(x['a']) for x in db.todos(b, "SELECT DISTINCT split_part(numero, '/', 2) a FROM emendas WHERE split_part(numero, '/', 2) ~ '^[0-9]{4}$' ORDER BY 1 DESC")]
    q = request.query_params
    ano = int(q['ano']) if q.get('ano', '').isdigit() and int(q['ano']) in anos else None
    esferas = [x['e'] for x in db.todos(b, "SELECT DISTINCT coalesce(esfera, 'MUNICIPAL') e FROM emendas ORDER BY 1")] if ctx['orgao']['tipo'] == 'executivo' else []
    esfera = q.get('esfera', '').upper() if q.get('esfera', '').upper() in esferas else ''
    w, pr = [], []
    if ano:
        w.append("split_part(numero, '/', 2) = %s"); pr.append(str(ano))
    if esfera:
        w.append("coalesce(esfera, 'MUNICIPAL') = %s"); pr.append(esfera)
    onde = (' WHERE ' + ' AND '.join(w)) if w else ''
    return templates.TemplateResponse(request, 'portal/emendas.html', dict(ctx, emendas=db.todos(b, "SELECT * FROM emendas" + onde + " ORDER BY split_part(numero, '/', 2) DESC, esfera DESC, NULLIF(regexp_replace(split_part(numero, '/', 1), '\\D', '', 'g'), '')::bigint NULLS LAST, numero", pr),
        tot=db.um(b, 'SELECT count(*) n, coalesce(sum(valor),0) total, coalesce(sum(pago_cadastro),0) pago, coalesce(sum(pago_empenho),0) pago_emp FROM emendas' + onde, pr), legal='emendas',
        anos=anos, f_ano=ano, esferas=esferas, f_esfera=esfera))

def caminho_emenda(e):
    """Passos da emenda na Prefeitura (cadastro → empenho → anulação → liquidação → pagamento) e totais."""
    d = e['detalhe'] or {}
    passos = [{'n': 1, 't': 'Emenda cadastrada', 'd': d.get('vinculo') or e['objeto'], 'data': '', 'v': e['valor'], 'tipo': ''}]
    emp = anul = liq = pag = 0
    for em in d.get('empenhos', []):
        emp += em.get('valor') or 0
        passos.append({'t': f"Empenho {em['num']} ({em.get('tipo', '')})", 'd': d.get('credor', ''), 'data': em.get('data', ''), 'v': em.get('valor'), 'tipo': ''})
        for dt, v in em.get('anul', []):
            anul += v; passos.append({'t': 'Anulação de empenho', 'd': f"Empenho {em['num']}", 'data': dt, 'v': -v, 'tipo': 'anul'})
        for dt, v in em.get('liq', []):
            liq += v; passos.append({'t': 'Liquidação', 'd': 'Serviço ou material entregue e conferido', 'data': dt, 'v': v, 'tipo': ''})
        for dt, v in em.get('pag', []):
            pag += v; passos.append({'t': 'Pagamento', 'd': f"Empenho {em['num']}", 'data': dt, 'v': v, 'tipo': 'pago'})
    for i, x in enumerate(passos, 1):
        x['n'] = i
    tot = {'indicado': e['valor'], 'empenhado': emp - anul, 'liquidado': liq, 'pago': pag, 'pago_cadastro': e['pago_cadastro']}
    tot['pct'] = float(pag) / float(e['valor']) * 100 if e['valor'] else 0
    return passos, tot

@r.get('/emendas/{ano}/{num}')
def emenda(request: Request, ano: int, num: str):
    ctx = ctx_orgao(request)
    if ctx['orgao']['tipo'] != 'executivo':
        precisa(ctx, 'emend')
    e = db.um(ctx['orgao']['banco'], 'SELECT * FROM emendas WHERE numero=%s', (f'{num[:16]}/{ano}',))
    if not e:
        raise HTTPException(404, 'Emenda não encontrada.')
    passos, tot = caminho_emenda(e)
    return templates.TemplateResponse(request, 'portal/emenda.html', dict(ctx, e=e, passos=passos, tot=tot, legal='emendas'))

# ---------- Diário Oficial ----------
def diario_teste(b):
    from .diario import mostrar_teste
    return mostrar_teste(b)

def diario_edicoes(b, limite):
    """Últimas edições publicadas: as do Diário nativo e as das plataformas de terceiros (o link destas abre na plataforma)."""
    from . import diario_externo as DX
    nat = db.todos(b, "SELECT * FROM diario_edicoes WHERE situacao='publicada' AND (NOT modo_teste OR %s) ORDER BY data DESC, numero DESC, letra DESC LIMIT %s", (diario_teste(b), limite))
    return DX.misturar(nat, DX.edicoes(b, limite), limite)

@r.get('/diario')
def diario(request: Request):
    from . import sistemas as SIS  # 25/11/2026: Diário em sistema de terceiros (na Câmara, pode ser o da Prefeitura)
    ext = SIS.pagina(request, 'diario')
    if ext:
        return ext
    ctx = ctx_orgao(request); precisa(ctx, 'diario')
    b = ctx['orgao']['banco']
    eds = db.todos(b, "SELECT * FROM diario_edicoes WHERE situacao IN ('publicada','invalidada') AND (NOT modo_teste OR %s) ORDER BY data DESC, numero DESC, letra DESC LIMIT 100", (diario_teste(b),))
    from . import diario_externo as DX  # plataformas de terceiros (27/11/2026): só a lista; o link abre a edição na plataforma
    ext = DX.edicoes(b, 500)
    fontes_ext = sorted({(e['fonte_nome'], DX.plataforma(e['fonte_tipo'])) for e in ext})
    return templates.TemplateResponse(request, 'portal/diario.html', dict(ctx, edicoes=eds, invalidadas=[e for e in eds if e['situacao'] == 'invalidada'], externas=ext, fontes_ext=fontes_ext, legal='diario'))

@r.get('/diario/{eid}.pdf')
def diario_pdf(request: Request, eid: int):
    ctx = ctx_orgao(request); precisa(ctx, 'diario')
    e = db.um(ctx['orgao']['banco'], "SELECT * FROM diario_edicoes WHERE id=%s AND situacao IN ('publicada','invalidada') AND (NOT modo_teste OR %s)", (eid, diario_teste(ctx['orgao']['banco'])))
    if not e or not e['pdf_arquivo'] or not Path(e['pdf_arquivo']).exists():
        raise HTTPException(404, 'Edição não encontrada.')
    # abre no navegador (inline) e sempre confere com o servidor (no-cache + ETag): edição de teste refeita ou PDF trocado aparece na hora.
    # O link leva a versão (?v=início do sha256), então uma cópia antiga em cache nunca é reaproveitada.
    return FileResponse(e['pdf_arquivo'], media_type='application/pdf', content_disposition_type='inline', headers={'Cache-Control': 'no-cache'},
                        filename=f"diario-oficial-{e['numero']}{e['letra']}{'-TESTE' if e['modo_teste'] else ''}.pdf")

@r.get('/diario/verificar')
def diario_verificar(request: Request, codigo: str = '', c: str = ''):
    codigo = codigo or c  # QR Code da capa: /diario/verificar?c=CÓDIGO (já mostra o resultado)
    from . import assinatura as A
    ctx = ctx_orgao(request); precisa(ctx, 'diario')
    e = db.um(ctx['orgao']['banco'], "SELECT * FROM diario_edicoes WHERE codigo=%s AND situacao IN ('publicada','invalidada') AND (NOT modo_teste OR %s)", (codigo.strip().upper()[:20], diario_teste(ctx['orgao']['banco']))) if codigo else None
    sigs = []
    if e and e['pdf_arquivo'] and Path(e['pdf_arquivo']).is_file():
        try:
            sigs = A.validar(Path(e['pdf_arquivo']).read_bytes())
        except Exception:
            sigs = [{'campo': f"Assinatura_{x['etapa']}", 'signatario': x.get('signatario', ''), 'integra': True, 'valida': True, 'confiavel': not e['modo_teste'], 'carimbo': x.get('carimbo'), 'carimbo_valido': False} for x in e['assinaturas'] if x.get('feita')]
    return templates.TemplateResponse(request, 'portal/diario_verificar.html', dict(ctx, e=e, codigo=codigo, sigs=sigs, etapas=A.ETAPAS, legal='diario'))

# ---------- Páginas institucionais e mídia ----------
MIDIA_OK = re.compile(r'^([0-9a-f]{32}|favicon-[0-9a-f]{16}(-\d{2,3})?)\.(png|jpg|webp|svg|pdf|mp4|webm)$')
TIPOS = {'png': 'image/png', 'jpg': 'image/jpeg', 'webp': 'image/webp', 'svg': 'image/svg+xml', 'pdf': 'application/pdf', 'mp4': 'video/mp4', 'webm': 'video/webm'}

@r.get('/midia/{arquivo}')
def midia(request: Request, arquivo: str):
    """Fotos enviadas pelo painel (brasão, destaque, Conheça, vereadores), guardadas em DADOS_DIR/<órgão>/midia."""
    if not MIDIA_OK.match(arquivo):
        raise HTTPException(404)
    f = Path(config.DADOS_DIR) / request.state.orgao['slug'] / 'midia' / arquivo
    if not f.is_file():
        raise HTTPException(404)
    h = {'Cache-Control': 'public, max-age=86400', 'X-Content-Type-Options': 'nosniff'}
    if arquivo.endswith('.svg'):  # SVG (favicon) já filtrado no envio; aqui nunca executa script
        h['Content-Security-Policy'] = "default-src 'none'; style-src 'unsafe-inline'"
    return FileResponse(f, media_type=TIPOS[arquivo.rsplit('.', 1)[1]], headers=h)

@r.get('/tempo')
def tempo(request: Request):
    """Previsão completa (15/11/2026): a página inicial mostra só hoje e amanhã."""
    from . import tempo as T
    ctx = ctx_orgao(request); o = ctx['orgao']
    return templates.TemplateResponse(request, 'portal/tempo.html', dict(ctx, t=T.previsao(o.get('ibge')), cidade=ctx['ident'].get('nome_curto') or (o.get('municipio') or '').split(' (')[0] or 'o município'))

@r.get('/busca')
def busca(request: Request, q: str = ''):
    """Busca geral do portal (25/11/2026): tudo o que o órgão publica (app/busca.py)."""
    from . import busca as BU
    ctx = ctx_orgao(request)
    q = (q or '').strip()[:120]
    grupos, total = BU.buscar(ctx, q) if q else ([], 0)
    return templates.TemplateResponse(request, 'portal/busca.html', dict(ctx, q=q, grupos=grupos, total=total, curta=bool(q) and len(BU.norm(q).replace(' ', '')) < BU.MIN_CARACTERES))

@r.get('/privacidade')
def privacidade(request: Request):
    from . import governo_digital as GD  # 09/12/2026: normas de LGPD e governo digital escolhidas no painel
    b = request.state.orgao['banco']
    esc = GD.escolhidas(b)
    normas = [dict(a, titulo=GD.NORMAS[k][0], lei=GD.NORMAS[k][1].split(' — ')[0]) for k, a in esc.items()]
    return templates.TemplateResponse(request, 'portal/pagina.html', dict(ctx_orgao(request), pagina='privacidade', titulo='Política de privacidade', legal='acesso', prazo_aval=AVAL.prazo(b), normas_lgpd=normas))

@r.get('/acessibilidade')
def acessibilidade(request: Request):
    return templates.TemplateResponse(request, 'portal/pagina.html', dict(ctx_orgao(request), pagina='acessibilidade', titulo='Acessibilidade', legal='acessibilidade'))

@r.get('/mapa-do-site')
def mapa(request: Request):
    from . import mapa_site as MS  # 04/12/2026: montado do tipo do órgão, dos módulos e do menu
    ctx = ctx_orgao(request)
    return templates.TemplateResponse(request, 'portal/pagina.html', dict(ctx, pagina='mapa', titulo='Mapa do site', secoes=MS.secoes(ctx)))

# ---------- Acesso à informação: e-SIC e Ouvidoria em app/portal_atendimento.py (23/11/2026) ----------


# Portal oculto enquanto é configurado: o filtro (web.PortalOculto) manda para cá quem não entrou no painel deste órgão
@r.api_route('/_em_preparacao', methods=['GET', 'POST', 'HEAD'])
def em_preparacao(request: Request):
    o = request.state.orgao
    ident = db.cfg(o['banco'], 'identidade', {}) or {}
    manut = db.cfg(o['banco'], 'portal_oculto', False) == 'manutencao'  # 31/12/2026
    return templates.TemplateResponse(request, 'portal/em_preparacao.html', dict(request=request, orgao=o, ident=ident, cor=ident.get('cor') or o['cor'], manutencao=manut),
                                      status_code=503, headers={'Retry-After': '3600' if manut else '86400', 'Cache-Control': 'no-store'})
