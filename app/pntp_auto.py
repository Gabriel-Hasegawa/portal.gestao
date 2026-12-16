"""Verificações automáticas da autoavaliação PNTP (ver pntp.py): o que o portal consegue medir sozinho, com os dados publicados.

Cada função devolve {'itens': {item: bool}, 'det': texto, 'link': caminho} quando o portal mede o critério inteiro, ou
{'itens': None, 'dica': texto} quando o critério depende de marcação do controle interno (a dica mostra o que o portal já
sabe, para ajudar a marcar). Regra: só é "automático" o que o portal comprova inteiro; o resto vai para marcação.
Exigências conferidas na Cartilha PNTP 2026 (Atricon) e no material de apoio dos Tribunais de Contas."""
from datetime import timedelta
from . import db, legislativo as L

PROPRIOS = ('Decreto', 'Portaria', 'Resolução', 'Decreto Legislativo', 'Instrução Normativa', 'Ato da Mesa')


def _vazio(v):
    s = str(v or '').strip()
    return not s or s.startswith('[')  # "[nome do encarregado de dados]" e afins são marcadores do piloto, não dado real


def _anos(b, tabela, hoje, col='ano'):
    anos = {r['a'] for r in db.todos(b, f'SELECT DISTINCT {col} a FROM {tabela} WHERE {col} BETWEEN %s AND %s', (hoje.year - 3, hoje.year - 1))}
    return [a for a in range(hoje.year - 3, hoje.year) if a not in anos]


def _base(ctx, nome, tabela, data_sql, campos=None, filtro=True, filtro_falta=''):
    """Critério de uma base da transparência: disponibilidade (ano corrente com os campos exigidos), atualidade (≤ 30 dias),
    série (os 3 anos anteriores), gravação (CSV/JSON, sempre) e filtro."""
    b, hoje = ctx['banco'], ctx['hoje']
    if nome not in ctx['bases']:
        return dict(itens={i: False for i in ('disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro')},
                    det='O portal ainda não oferece esta base para este tipo de órgão.', link='/transparencia')
    r = db.um(b, f'SELECT count(*) n, max({data_sql}) d FROM {tabela} WHERE ano=%s', (hoje.year,))
    falta_ano = _anos(b, tabela, hoje)
    disp = bool(r['n']) and not campos
    atual = bool(r['d']) and r['d'] >= hoje - timedelta(days=30)
    partes = [f"{r['n']} registros de {hoje.year}" + (f", o mais recente de {r['d']:%d/%m/%Y}" if r['d'] else '')]
    if campos:
        partes.append(f'falta: {campos}')
    if falta_ano:
        partes.append('sem ' + ', '.join(map(str, falta_ano)) + ' (série histórica)')
    if not filtro:
        partes.append(f'filtro incompleto: {filtro_falta}')
    # 08/12/2026: o motivo de cada item (o que já está preenchido e o que falta), mostrado ao abrir o critério
    serie_ok = [a for a in range(hoje.year - 3, hoje.year) if a not in falta_ano]
    motivos = {
        'disponibilidade': (f"faltam campos exigidos: {campos}" if campos and r['n'] else
                            f"{r['n']} registros de {hoje.year} publicados" if r['n'] else f"nenhum registro de {hoje.year} publicado ainda"),
        'atualidade': (f"atualizado em {r['d']:%d/%m/%Y} (até 30 dias)" if atual else
                       f"o dado mais recente é de {r['d']:%d/%m/%Y}; precisa ser dos últimos 30 dias" if r['d'] else 'sem data de atualização: nenhum registro do ano'),
        'serie': (f"anos anteriores publicados: {', '.join(map(str, serie_ok))}" if not falta_ano else
                  f"faltam os anos {', '.join(map(str, falta_ano))}" + (f" (já tem {', '.join(map(str, serie_ok))})" if serie_ok else '') + ': carregue a série histórica'),
        'gravacao': 'botões para baixar em CSV e JSON na página',
        'filtro': 'filtros por ano, mês e busca' if filtro else f'filtro incompleto: {filtro_falta}'}
    return dict(itens=dict(disponibilidade=disp, atualidade=atual, serie=not falta_ano, gravacao=True, filtro=filtro), det='; '.join(partes) + '.',
                link=f"/transparencia/{nome}", motivos=motivos)


def _dimensao20(ctx):
    """Critérios 20.1–20.11 a partir da autoavaliação legislativa que já existia (legislativo.pntp)."""
    res = {}
    for cod, _, sit, det, link in L.pntp(ctx['banco'], ctx['hoje']):
        ok = sit == 'atendido'
        res[cod] = dict(itens={i: ok for i in ('disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro')},
                        det=('' if ok else ('Parcial: ' if sit == 'parcial' else 'Pendente: ')) + det, link=link)
    return res


def _saude(b, hoje):
    """18.1, 18.2 e 18.5 (11/12/2026): o que a fonte "saude" leu do DigiSUS Gestor, do CNES e da BNAFAR."""
    R, Y = {}, hoje.year
    I = db.todos(b, "SELECT ano, ano_fim, tipo, data FROM saude_instrumentos WHERE url<>''")
    tem = lambda pre, a: any(x['tipo'].startswith(pre) and x['ano'] == a for x in I)
    if not I:
        R['18.1'] = dict(itens=None, dica='Nenhum documento do planejamento da saúde lido do DigiSUS Gestor ainda (fonte "Saúde" em Integrações).')
    else:
        plano = any(x['tipo'].startswith('Plano de Saúde') and x['ano'] <= Y <= (x['ano_fim'] or x['ano']) for x in I)
        rag_ult = Y - 1 if hoje.month >= 4 else Y - 2  # o RAG vai ao Conselho até 30 de março do ano seguinte
        falta = [n for n, ok in (('Plano de Saúde vigente', plano), (f'PAS de {Y}', tem('Programação Anual', Y)), (f'RAG de {rag_ult}', tem('Relatório Anual', rag_ult))) if not ok]
        serie_falta = [a for a in range(rag_ult - 2, rag_ult + 1) if not tem('Relatório Anual', a)]
        ult = max((x['data'] for x in I if x['data']), default=None)
        atual = bool(ult) and ult >= hoje - timedelta(days=183)
        motivos = {'disponibilidade': 'plano vigente, PAS do ano e RAG do último exercício publicados' if not falta else 'falta: ' + ', '.join(falta),
                   'atualidade': (f'documento mais recente de {ult:%d/%m/%Y}' + ('' if atual else '; precisa ser dos últimos 6 meses (RDQA a cada quadrimestre)')) if ult else 'documentos sem data',
                   'serie': 'RAG dos três últimos exercícios publicados' if not serie_falta else 'falta o RAG de ' + ', '.join(map(str, serie_falta)),
                   'gravacao': 'botões para baixar em CSV e JSON na página', 'filtro': 'filtros por ano, instrumento e busca'}
        R['18.1'] = dict(itens=dict(disponibilidade=not falta, atualidade=atual, serie=not serie_falta, gravacao=True, filtro=True),
                         det=f'{len(I)} documento(s) do DigiSUS Gestor em /transparencia/saude-planejamento' + (f"; falta: {', '.join(falta)}" if falta else '') + '.',
                         link='/transparencia/saude-planejamento', motivos=motivos)
    u = db.um(b, 'SELECT count(*) n FROM saude_unidades')['n']
    R['18.2'] = dict(itens=None, dica=f'{u} unidade(s) do CNES com tipo, endereço, telefone e horário em /transparencia/saude-unidades. Faltam os profissionais e as especialidades de cada unidade: confira e marque.'
                     if u else 'Unidades de saúde ainda não lidas do CNES (fonte "Saúde" em Integrações).')
    e = db.um(b, 'SELECT count(*) n, max(posicao) d FROM saude_estoque')
    if e['n']:
        at = bool(e['d']) and e['d'] >= hoje - timedelta(days=30)
        R['18.5'] = dict(itens=dict(disponibilidade=True, atualidade=at, serie=False, gravacao=True, filtro=True), link='/transparencia/saude-estoque',
                         det=f"{e['n']} medicamento(s) em estoque" + (f", posição de {e['d']:%d/%m/%Y}" if e['d'] else '') + ' em /transparencia/saude-estoque.')
    else:
        R['18.5'] = dict(itens=None, dica='A página /transparencia/saude-estoque está pronta, mas o município ainda não envia o estoque à BNAFAR (Hórus ou WebService). Quando enviar, os dados entram sozinhos todo dia.')
    return R


def medir(orgao, hoje, rotas=()):
    from . import transparencia as TR
    b = orgao['banco']
    ident = db.cfg(b, 'identidade', {}) or {}
    ctx = dict(banco=b, hoje=hoje, tipo=orgao['tipo'], bases=set(TR.bases_do(orgao)))
    exe = orgao['tipo'] == 'executivo'
    um = lambda sql, *p: db.um(b, sql, p)
    sim = lambda det, link: dict(itens={i: True for i in ('disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro')}, det=det, link=link)
    nao = lambda det, link='': dict(itens={i: False for i in ('disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro')}, det=det, link=link)
    dica = lambda t: dict(itens=None, dica=t)
    R = {}

    # 1. Informações prioritárias
    R['1.1'] = sim(f"Sítio próprio do órgão ({orgao.get('dominio') or 'domínio do órgão'}).", '/')
    R['1.2'] = sim('Portal da transparência próprio, dentro do sítio.', '/transparencia')
    R['1.3'] = sim('Link “Portal da Transparência” no menu e no rodapé de todas as páginas, inclusive a inicial.', '/')
    # 08/12/2026: as rotas do portal ficam sob o prefixo /_p (o nginx tira o prefixo); antes só '/busca' contava e a busca geral não era reconhecida
    busca = bool({'/busca', '/_p/busca'} & set(rotas))
    R['1.4'] = sim('Busca geral no sítio e na transparência.', '/busca') if busca else nao(
        'A busca do topo procura só na ' + ('Carta de Serviços' if exe else 'lista de proposições') + '; o PNTP exige busca no sítio e no portal da transparência.', '/')

    # 2. Informações institucionais
    # Estrutura organizacional (04/12/2026): automático quando o portal comprova o critério inteiro; senão, dica para marcação
    from . import estrutura as E
    try:
        m = E.medida(b)
    except Exception:  # banco ainda sem a migração 055
        m = None
    org = (ident.get('organograma') or {}).get('url')
    if m and m['n']:
        n = m['n']
        R['2.1'] = sim(f"{n} unidades na Estrutura organizacional, com a norma que institui a estrutura e organograma{' (também em arquivo)' if org else ''}.", '/estrutura') if m['norma'] else \
            dica(f"{n} unidades publicadas em /estrutura; falta informar a norma que institui a estrutura (Estrutura organizacional → Norma e organograma).")
        R['2.2'] = sim(f'Competências de todas as {n} unidades.', '/estrutura') if m['competencias'] == n else \
            dica(f"{m['competencias']} de {n} unidades com as competências publicadas.")
        R['2.3'] = sim(f'Responsável atual de todas as {n} unidades, com nome e cargo.', '/estrutura') if m['responsavel'] == n else \
            dica(f"{m['responsavel']} de {n} unidades com o responsável indicado.")
    else:
        R['2.1'] = dica(f"Nenhuma unidade publicada em /estrutura; organograma {'publicado' if org else 'não publicado'}. Exige também a norma que institui a estrutura.")
        R['2.2'] = dica('Sem unidades com competências publicadas em /estrutura.')
        R['2.3'] = dica('Sem responsáveis indicados em /estrutura.')
    falta = [n for k, n in (('endereco', 'endereço'), ('telefone', 'telefone'), ('email', 'e-mail')) if _vazio(ident.get(k))]
    R['2.4'] = nao('Falta no cadastro do órgão: ' + ', '.join(falta) + '.', '/admin/identidade') if falta else sim('Endereço, telefone e e-mail no rodapé de todas as páginas.', '/')
    R['2.5'] = nao('Horário de atendimento não cadastrado.', '/admin/identidade') if _vazio(ident.get('horario')) else sim(f"Horário no rodapé: {ident['horario']}.", '/')
    lg = um('SELECT count(*) FILTER (WHERE ano=%s) n, max(data) d FROM legislacao WHERE tipo = ANY(%s)', hoje.year, list(PROPRIOS))
    falta_ano = [a for a in range(hoje.year - 3, hoje.year) if not um('SELECT 1 x FROM legislacao WHERE tipo = ANY(%s) AND ano=%s LIMIT 1', list(PROPRIOS), a)]
    R['2.6'] = dict(itens=dict(disponibilidade=bool(lg['n']), atualidade=bool(lg['d']) and lg['d'] >= hoje - timedelta(days=30), serie=not falta_ano, filtro=True),
                    det=f"{lg['n']} atos próprios (decretos, portarias, resoluções) de {hoje.year} na Legislação" + (f"; sem {', '.join(map(str, falta_ano))}" if falta_ano else '') + '.',
                    link='/legislacao')
    R['2.7'] = sim(f"{m['faq']} perguntas frequentes publicadas.", '/perguntas-frequentes') if m and m['faq'] else dica('Nenhuma pergunta frequente publicada (Estrutura organizacional → Perguntas frequentes).')
    redes = ident.get('redes_v2') or ident.get('redes')
    R['2.8'] = sim('Links das redes sociais no rodapé.', '/') if redes else nao('Nenhuma rede social cadastrada.', '/admin/redes-sociais?aba=outras')
    R['2.9'] = sim('Botão “Radar da Transparência Pública” no rodapé de todas as páginas.', '/')

    # 3–4. Receita e despesa
    if exe:
        tem_mes = bool(um('SELECT 1 x FROM receitas WHERE ano=%s AND mes BETWEEN 1 AND 12 LIMIT 1', hoje.year))
        R['3.1'] = _base(ctx, 'receitas', 'receitas', 'coletado_em::date', filtro=tem_mes, filtro_falta='a fonte só traz o acumulado do ano (sem mês)')
        R['3.2'] = dict(R['3.1'], det='Natureza da receita com código e descrição. ' + R['3.1']['det'])
        R['3.3'] = dica('O portal não tem a lista da dívida ativa.')
    else:
        r = um("SELECT count(*) n, max(data) d FROM transferencias WHERE ano=%s", hoje.year)
        falta_ano = _anos(b, 'transferencias', hoje)
        R['3.1'] = dict(itens=dict(disponibilidade=bool(r['n']), atualidade=bool(r['d']) and r['d'] >= hoje - timedelta(days=30), serie=not falta_ano, gravacao=True, filtro=True),
                        det=f"Duodécimos de {hoje.year}: {r['n']} movimentos" + (f"; sem {', '.join(map(str, falta_ano))}" if falta_ano else '') + '.', link='/transparencia/transferencias')
    # 08/12/2026: o 4.1 é medido pelos empenhos (totais empenhado, liquidado e pago, com filtro por mês e por unidade);
    # 4.2 e 4.3 passam a valer quando os empenhos do ano trazem subfunção/código da natureza e objeto (coletor do Fiorilli)
    try:
        cl = um("SELECT count(*) FILTER (WHERE subfuncao<>'' AND natureza_codigo<>'') c, count(*) FILTER (WHERE objeto<>'') o FROM empenhos WHERE ano=%s", hoje.year)
    except Exception:  # banco ainda sem a migração 068
        cl = {'c': 0, 'o': 0}
    R['4.1'] = dict(_base(ctx, 'empenhos', 'empenhos', 'data'), link='/transparencia/empenhos')
    R['4.1']['det'] = 'Totais empenhado, liquidado e pago na base de empenhos (filtro por mês e unidade). ' + R['4.1']['det']
    R['4.2'] = _base(ctx, 'empenhos', 'empenhos', 'data', campos=None if cl['c'] else 'subfunção e código da natureza (há unidade, função, programa, ação e fonte)')
    R['4.3'] = _base(ctx, 'empenhos', 'empenhos', 'data', campos=None if cl['o'] else 'descrição do bem ou serviço (objeto) do empenho')  # 08/12/2026: a busca dos empenhos acha pelo CNPJ do credor

    # 6–7. Pessoal e diárias
    try:  # 08/12/2026: carga horária e desligamento vêm do Fiorilli (migração 069)
        ch = um('SELECT count(*) FILTER (WHERE carga_horaria IS NOT NULL) n FROM servidores WHERE ano=%s', hoje.year)['n']
    except Exception:
        ch = 0
    # 09/12/2026: a folha de um mês vale até o fim dele (era o dia 1º, e a folha do mês anterior aparecia como atrasada)
    R['6.1'] = _base(ctx, 'servidores', 'servidores', "(make_date(ano, mes, 1) + interval '1 month' - interval '1 day')::date", campos=None if ch else 'carga horária e data de exoneração/inativação')
    R['6.2'] = _base(ctx, 'servidores', 'servidores', "(make_date(ano, mes, 1) + interval '1 month' - interval '1 day')::date")
    from . import pessoal as PS, diarias as DI
    if exe:
        R['6.3'] = PS.pntp_63(b, hoje)  # 09/12/2026: padrão remuneratório montado da folha
    R['6.4'] = PS.pntp(b, 'estagiarios', hoje)
    R['6.5'] = PS.pntp(b, 'terceirizados', hoje)
    from . import concursos as CC  # 09/12/2026: concursos e seleções (Painel → Concursos e seleções)
    R.update(CC.pntp(b, hoje))
    R['7.2'] = DI.pntp_72(b, hoje)
    if exe:  # 09/12/2026: disponibilidade medida pelos pagamentos recentes (antes era sempre "falta")
        R['7.1'] = DI.pntp_71(b, hoje, _base(ctx, 'diarias', 'diarias', 'data'))
    else:
        decl = (db.cfg(b, 'diarias_declaracao') or {}).get(str(hoje.year))
        r = um('SELECT count(*) n, max(inicio) d FROM diarias_legislativo WHERE ano=%s', hoje.year)
        if decl and not r['n']:
            R['7.1'] = sim(f'Declaração de inexistência de diárias em {hoje.year}: {decl}', '/transparencia/diarias-camara')
        else:
            R['7.1'] = dict(_base(ctx, 'diarias-camara', 'diarias_legislativo', 'inicio'), link='/transparencia/diarias-camara')

    # 5. Convênios e transferências (08/12/2026): Painel → Convênios e parcerias (recebidos também das fontes públicas)
    from . import convenios as CV
    for k, t in (('5.1', 'Recebido'), ('5.2', 'Concedido'), ('5.3', 'Sem repasse')):
        R[k] = CV.pntp(b, t, hoje)

    # 8–9. Licitações e contratos
    R['8.1'] = _base(ctx, 'licitacoes', 'licitacoes', 'data')
    n_pncp = um("SELECT count(*) n FROM licitacoes WHERE fonte='pncp' AND link<>''")['n']
    from . import licitacoes as LIC  # 09/12/2026: documentos anexados (painel e planilha) medem 8.2 a 8.5
    R8 = LIC.pntp(b, hoje)  # Prefeitura e Câmara
    for k in ('8.2', '8.3', '8.4', '8.5'):
        if R8.get(k) and (R8[k]['itens']['disponibilidade'] or not n_pncp):
            R[k] = R8[k]; continue
        R[k] = dica(f'{n_pncp} licitações com link para o PNCP, onde costumam estar os documentos; confira se a íntegra está lá.' if n_pncp else 'Sem links para documentos das licitações.')
    from . import contratacoes as CT  # 09/12/2026: PCA (PNCP + documento do órgão) e sancionados, Prefeitura e Câmara
    R.update(CT.pntp(b, hoje))
    R['9.1'] = _base(ctx, 'contratos', 'contratos', 'assinatura', campos='aditivos de cada contrato')
    R['9.4'] = _base(ctx, 'ordem-cronologica', 'ordem_cronologica', 'pagamento')

    # 11. Planejamento e prestação de contas (08/12/2026): RGF e RREO com todos os anexos lidos do Siconfi; PPA, LDO e LOA
    # cadastrados em Planejamento e LRF
    from . import planejamento as PL
    R['11.5'] = PL.pntp_lrf(b, 'RGF', hoje, '/transparencia/relatorios-fiscais?relatorio=RGF')
    if exe:
        R['11.6'] = PL.pntp_lrf(b, 'RREO', hoje, '/transparencia/relatorios-fiscais?relatorio=RREO')
        for k, t in (('11.8', 'ppa'), ('11.9', 'ldo'), ('11.10', 'loa')):
            R[k] = PL.pntp_lei(b, t, hoje)
        from . import contas_julgamento as _CJ  # 16/12/2026
        R.update(_CJ.pntp(b, hoje))
        from . import educacao as _ED  # 16/12/2026
        R.update(_ED.pntp(b, hoje))

    from . import obras as _OB  # 16/12/2026: obras (10.1 a 10.4), Prefeitura e Câmara
    R.update(_OB.pntp(b, hoje))

    # 12. SIC
    from . import atendimento as AT
    at = AT.conf(b)
    R['12.1'] = sim(f"Página do e-SIC com a unidade responsável: {at['unidade']}.", '/e-sic') if at['unidade'] else nao('Unidade responsável pelo SIC não informada (Painel → e-SIC → Página do e-SIC).', '/admin/esic/pagina')
    falta = [n for k, n in (('endereco', 'endereço'), ('telefone', 'telefone'), ('email', 'e-mail'), ('horario', 'horário')) if _vazio(ident.get(k))]
    R['12.2'] = nao('Falta no cadastro do órgão: ' + ', '.join(falta) + '.', '/e-sic') if falta else sim('Endereço, telefone, e-mail e horário na página do e-SIC.', '/e-sic')
    from . import sistemas as _SIS
    _ext = _SIS.conf(b)  # 09/12/2026: e-SIC ou Ouvidoria em sistema externo
    if _ext.get('esic'):
        R['12.3'] = sim(f"Pedido eletrônico no e-SIC externo ({_ext['esic']['url']}), com o botão na página do e-SIC.", '/e-sic')
        if _ext['esic'].get('pedido_simples'):  # 09/12/2026: conferido e marcado pelo órgão em Sistemas de terceiros
            _em = '/'.join(reversed(_ext['esic']['pedido_simples_em'].split('-'))) if _ext['esic']['pedido_simples_em'] else ''
            R['12.4'] = sim(f"O órgão conferiu que o e-SIC externo ({_ext['esic']['url']}) não exige documentos, assinatura, declaração de responsabilidade nem maioridade" + (f' (em {_em}).' if _em else '.'), _ext['esic']['url'])
        else:
            R['12.4'] = dica(f"O pedido é feito no sistema externo ({_ext['esic']['url']}): confira se ele não exige documentos, assinatura, declaração ou maioridade e marque em Painel → Sistemas de terceiros → e-SIC.")
    else:
        R['12.3'] = sim('Formulário eletrônico de pedido de informação, com protocolo e código de acesso para acompanhar.', '/e-sic')
        R['12.4'] = sim('O pedido exige só nome e e-mail para a resposta, sem documentos nem motivo.', '/e-sic')
    from . import sic as SIC
    _nn, _nu, _na = SIC.norma(b, at)
    R['12.5'] = sim(f"Norma local da LAI na página do e-SIC: {_nn}" + (' (vinculada à Legislação do portal).' if _na else '.'), '/e-sic') if _nn and _nu else nao('Norma local que regulamenta a LAI não vinculada (Painel → e-SIC → Página do e-SIC).', '/admin/esic/pagina')
    if at['autoridade1_cargo']:
        _pz = (at['prazo_resposta'], at['prazo_prorrogacao'], at['prazo_recurso'], at['prazo_decisao']) if _ext.get('esic') else (20, 10, 10, 5)
        R['12.6'] = sim(f"Prazos ({_pz[0]} + {_pz[1]} dias; recurso em {_pz[2]}, decisão em {_pz[3]}), procedimento e autoridades ({at['autoridade1_cargo']}" + (f"; 2ª instância: {at['autoridade2_cargo']}" if at['autoridade2_cargo'] else '') + ') na página do e-SIC.', '/e-sic')
    else:
        R['12.6'] = nao('A página mostra prazos e procedimento, mas falta a autoridade de recurso (Painel → e-SIC → Página do e-SIC).', '/admin/esic/pagina')
    if _ext.get('esic'):
        _man = AT.numeros_manuais(b, 'esic')
        _anos_ok = sorted((a for a in _man if int(a) >= hoje.year - 1), reverse=True)
        _lk = AT.link_numeros(b, 'esic')  # 16/12/2026
        R['12.7'] = (sim(f'Relatório estatístico publicado no sistema externo ({_lk}), com o link no relatório do portal.', '/e-sic/estatisticas') if _lk and not _anos_ok else sim(f"Relatório estatístico com os números informados do sistema externo ({', '.join(_anos_ok)}), com CSV e JSON.", '/e-sic/estatisticas') if _anos_ok else
                     nao(f'O e-SIC funciona em sistema externo: informe os números de {hoje.year - 1} (Painel → e-SIC → Números do sistema externo).', '/admin/atendimento/numeros?s=esic'))
    else:
        R['12.7'] = sim('Relatório estatístico (recebidos, atendidos, indeferidos, recursos, perfil dos solicitantes) calculado dos registros, com CSV e JSON.', '/e-sic/estatisticas')
    R['12.8'], R['12.9'] = SIC.pntp(b, hoje)

    # 13. Acessibilidade (recursos do modelo do portal, em todas as páginas)
    R['13.1'] = sim('Símbolo e página de acessibilidade em destaque no topo.', '/acessibilidade')
    R['13.2'] = sim('Caminho da página (“Você está em”) nas páginas internas.', '/transparencia')
    R['13.3'] = sim('Botão de alto contraste no topo.', '/')
    R['13.4'] = sim('Botões A+ e A− no topo.', '/')
    R['13.5'] = sim('Mapa do site no rodapé.', '/mapa-do-site')

    # 14. Ouvidoria
    R['14.1'] = nao('Falta no cadastro do órgão: ' + ', '.join(falta) + '.', '/ouvidoria') if falta else sim('Endereço, telefone e horário na página da Ouvidoria.', '/ouvidoria')
    R['14.2'] = (sim(f"Canal eletrônico da Ouvidoria em sistema externo ({_ext['ouvidoria']['url']}), com o botão na página da Ouvidoria.", '/ouvidoria') if _ext.get('ouvidoria') else
                 sim('Formulário eletrônico de manifestação (reclamação, sugestão, elogio, denúncia, solicitação).', '/ouvidoria'))
    try:
        ns = um("SELECT count(*) n FROM servicos WHERE publicado_dados IS NOT NULL AND situacao<>'arquivado'")['n']
    except Exception:
        ns = 0
    R['14.3'] = sim(f'{ns} serviços publicados na Carta de Serviços.', '/servicos') if ns else nao('Nenhuma ficha publicada na Carta de Serviços.', '/servicos')

    # 15. LGPD e governo digital
    if _vazio(ident.get('encarregado')) or _vazio(ident.get('encarregado_email')):
        R['15.1'] = nao('Nome ou e-mail do encarregado de dados não cadastrado (aparece o marcador do piloto).', '/privacidade#encarregado')
    else:
        R['15.1'] = sim(f"Encarregado: {ident['encarregado']}.", '/privacidade#encarregado')
    R['15.2'] = sim('Política de privacidade publicada.', '/privacidade')
    R['15.4'] = sim('Dados abertos em CSV e JSON, com API e regras de uso na página.', '/dados-abertos')
    from . import sistemas as _SIS3
    if _SIS3.tem_protocolo(b):  # 16/12/2026: Fale conosco com Ouvidoria, e-SIC e Protocolo digital
        R['15.3'] = sim('Atendimento digital: Ouvidoria, Acesso à Informação (e-SIC) e Protocolo digital para requerimentos, reunidos no Fale conosco.', '/protocolo')
    from . import governo_digital as _GD  # 09/12/2026: norma local do Governo Digital vinculada no painel
    _gn, _gu, _ga = _GD.norma(b)
    R['15.5'] = (sim(f"Norma que regulamenta a Lei 14.129/2021 publicada: {_gn}" + (' (na Política de privacidade, na Carta de Serviços e na Legislação do portal).' if _ga else '.'), _gu or '/servicos#governo-digital') if _gn and _gu else
                 nao('Norma local que regulamenta a Lei 14.129/2021 (Governo Digital) não vinculada (Painel → Administração → LGPD e governo digital).', '/admin/lgpd#governo_digital'))
    R['15.6'] = sim('Pesquisa de satisfação contínua com resultados publicados em /avaliacao: páginas do portal, Carta de Serviços, Ouvidoria e e-SIC.', '/avaliacao')  # 10/12/2026

    if exe:  # 09/12/2026: renúncia de receitas cadastrada em Painel → Renúncia de receitas (PNTP 16.1 a 16.4)
        from . import renuncias as RN
        R.update(RN.pntp(b, hoje))
    if exe:  # 08/12/2026: emendas lidas do cadastro do sistema contábil; automático quando o portal tem a emenda publicada
        def _em(esferas):
            if not db.um(b, "SELECT 1 x FROM information_schema.columns WHERE table_name='emendas' AND column_name='esfera'"):
                return None
            r = um("SELECT count(*) n, max(coletado_em)::date d FROM emendas WHERE esfera = ANY(%s) AND split_part(numero, '/', 2)=%s", esferas, str(hoje.year))
            anos = {x['a'] for x in db.todos(b, "SELECT DISTINCT split_part(numero, '/', 2) a FROM emendas WHERE esfera = ANY(%s)", (esferas,))}
            falta = [a for a in range(hoje.year - 3, hoje.year) if str(a) not in anos]
            return r, falta
        def _crit(esferas, nome):
            x = _em(esferas)
            if not x or not x[0]['n']:
                return dica(f'Nenhuma emenda {nome} do ano no portal (lidas do cadastro de emendas do sistema contábil). Se não houver, registre a declaração na marcação.')
            r, falta = x
            return dict(itens=dict(disponibilidade=True, atualidade=bool(r['d']) and r['d'] >= hoje - timedelta(days=30), serie=not falta, gravacao=True, filtro=True),
                        det=f"{r['n']} emenda(s) {nome} de {hoje.year} em /emendas, com autor, objeto, valor, forma de repasse e execução" + (f"; sem {', '.join(map(str, falta))} (série histórica)" if falta else '') + '.',
                        link='/emendas')
        R['17.1'] = _crit(['FEDERAL'], 'federal(is)')
        R['17.2'] = _crit(['ESTADUAL', 'MUNICIPAL'], 'estadual(is) ou municipal(is)')
        R['17.3'] = _crit(['FEDERAL', 'ESTADUAL', 'MUNICIPAL'], 'com execução (empenhado, liquidado e pago)')
    if exe and 'saude-planejamento' in ctx['bases']:
        R.update(_saude(b, hoje))
    if not exe:
        R.update(_dimensao20(ctx))
    return R
