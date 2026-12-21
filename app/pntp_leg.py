"""PNTP 2026, dimensão 20 (Atividades finalísticas do Legislativo), medida quesito a quesito (21/12/2026).

Antes a dimensão era "tudo ou nada": um critério parcial zerava todos os quesitos e um completo marcava também gravação e
filtro sem conferir se existiam. Agora cada quesito (disponibilidade, atualidade, série histórica, gravação, filtro) é
medido do que está publicado, com o motivo, como nas demais dimensões. Regras que mudaram:
- 20.4/20.6 não contam só as sessões cadastradas: buracos na numeração e sessões passadas ainda "agendadas" pesam contra;
- 20.8 aceita os decretos legislativos de julgamento das contas já publicados na Legislação (falta então o teor do julgamento);
- 20.10 deixou de contar diárias: pede a norma e os valores da verba indenizatória/cota parlamentar, ou a declaração de
  que a Câmara não paga essa verba (Painel → Diárias → Verba de gabinete)."""
import re
from datetime import date, timedelta
from . import config, db

ITENS = ('disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro')
DIAS_ATUAL = 60          # sessões a cada 15 dias; 60 dias cobrem o recesso de julho
CFG_VERBA = 'verba_parlamentar'
RX_CONTAS = r'(tribunal de contas|contas (anuais|do (prefeito|executivo|munic))|parecer pr[eé]vio)'
RX_NUM = re.compile(r'n[º°o.]*\s*(\d{1,3})\s*/\s*(\d{4})', re.I)


def _r(itens, det, link, motivos, algum=False):
    """algum: há dado publicado, embora nenhum quesito esteja completo (o resumo mostra "parcial", não "pendente")."""
    return dict(itens={i: bool(itens.get(i)) for i in ITENS}, det=det, link=link, motivos=motivos, algum=algum)


def _anos_serie(hoje):
    return list(range(hoje.year - 3, hoje.year))


def _recente(d, hoje, dias=DIAS_ATUAL):
    return bool(d) and d >= hoje - timedelta(days=dias)


def _br(d):
    return d.strftime('%d/%m/%Y') if d else '—'


# ---------- verba indenizatória / cota parlamentar (20.10) ----------
def verba(b):
    return db.cfg(b, CFG_VERBA, {}) or {}


def gravar_verba(b, f, quem):
    """f: situacao ('nao_paga' | 'paga'), fundamento, desde, norma, norma_url, valores_url. Devolve o dict gravado."""
    sit = f.get('situacao')
    if sit not in ('nao_paga', 'paga'):
        raise ValueError('Escolha se a Câmara paga ou não verba indenizatória ou cota parlamentar.')
    url = lambda k: (f.get(k) or '').strip()
    for k in ('norma_url', 'valores_url'):
        if url(k) and not re.match(r'^(https?://|/)[^\s<>"]{1,400}$', url(k)):
            raise ValueError('Informe endereços completos (começando com https://) ou caminhos do próprio portal (começando com /).')
    fund = (f.get('fundamento') or '').strip()[:600]
    desde = (f.get('desde') or '').strip()
    if desde and not (desde.isdigit() and 1988 <= int(desde) <= config.hoje().year):
        raise ValueError('Ano inicial inválido.')
    if sit == 'nao_paga' and len(fund) < 10:
        raise ValueError('Diga o fundamento: por exemplo, que os vereadores recebem só o subsídio fixado pela resolução tal.')
    if sit == 'paga' and not ((f.get('norma') or '').strip() and url('valores_url')):
        raise ValueError('Informe a norma que regulamenta a verba e onde estão publicados os valores pagos.')
    v = dict(situacao=sit, fundamento=fund, desde=int(desde) if desde else None, norma=(f.get('norma') or '').strip()[:300],
             norma_url=url('norma_url'), valores_url=url('valores_url'), por=quem[:120], em=config.hoje().isoformat())
    db.set_cfg(b, CFG_VERBA, v)
    return v


def _p20_10(b, hoje):
    v = verba(b)
    link = '/vereadores#verba'
    if not v.get('situacao'):
        return _r({}, 'Nem a norma e os valores da verba indenizatória/cota parlamentar, nem a declaração de que a Câmara não paga essa verba (Painel → Diárias → Verba de gabinete). Diárias não contam para este critério.',
                  link, {i: 'falta registrar a verba de gabinete ou a declaração de inexistência' for i in ITENS})
    try:
        em = date.fromisoformat(v.get('em') or '')
    except ValueError:
        em = None
    atual = bool(em) and em.year == hoje.year
    if v['situacao'] == 'nao_paga':
        serie = bool(v.get('desde')) and v['desde'] <= hoje.year - 3
        mot = {'disponibilidade': f"declaração publicada: {v['fundamento']}", 'atualidade': f'confirmada em {_br(em)}' if atual else f'confirmada em {_br(em)}; confirme de novo em {hoje.year}',
               'serie': f"vale desde {v.get('desde')}" if serie else 'informe desde quando a Câmara não paga a verba (pelo menos três anos para trás)',
               'gravacao': 'nada a baixar: não há pagamentos', 'filtro': 'nada a filtrar: não há pagamentos'}
        return _r(dict(disponibilidade=True, atualidade=atual, serie=serie, gravacao=True, filtro=True), 'Declaração de que a Câmara não paga verba indenizatória nem cota parlamentar.', link, mot)
    # paga: o portal mostra a norma e o link dos valores; série, gravação e filtro dependem de onde estão os valores
    return dict(itens=None, link=link, dica=f"Norma: {v['norma']}; valores em {v['valores_url']}. Confira no endereço dos valores a atualidade, a série de três anos, o download e o filtro, e marque.")


# ---------- sessões ----------
def lacunas_sessoes(b, ano):
    """Números faltando na sequência de cada tipo de sessão do ano (pelo número do campo ou do nome: "nº 7/2026")."""
    nums = {}
    for s in db.todos(b, "SELECT tipo, numero, nome FROM sessoes WHERE extract(year FROM data)=%s AND situacao<>'cancelada'", (ano,)):
        n = s['numero']
        if not n:
            m = RX_NUM.search(s['nome'] or '')
            n = int(m.group(1)) if m and int(m.group(2)) == ano else None
        if n:
            nums.setdefault(s['tipo'], set()).add(int(n))
    falta = {}
    for t, ns in nums.items():
        f = sorted(set(range(1, max(ns) + 1)) - ns)
        if f and t in ('Ordinária', 'Extraordinária'):
            falta[t] = f
    return falta


def _texto_lacunas(lac):
    return '; '.join(f"{t} nº {', '.join(map(str, ns[:12]))}{'…' if len(ns) > 12 else ''}" for t, ns in lac.items())


# ---------- julgamento das contas (20.8) ----------
def decretos_contas(b):
    """Decretos legislativos de julgamento das contas do Executivo publicados na Legislação (parecer do TCE aprovado ou rejeitado)."""
    return db.todos(b, "SELECT id, tipo, numero, ano, data, ementa, pdf_url FROM legislacao WHERE tipo ILIKE 'Decreto Legislativo%%' AND ementa ~* %s ORDER BY ano DESC, data DESC NULLS LAST", (RX_CONTAS,))


# ---------- a dimensão inteira ----------
def pntp20(b, hoje=None):
    """Critério → dict(itens, det, link, motivos) ou dict(itens=None, dica) quando só a marcação manual resolve."""
    from . import legislativo as L
    hoje = hoje or config.hoje()
    um = lambda sql, *p: db.um(b, sql, p)
    R, S = {}, _anos_serie(hoje)
    ano_atras = date(hoje.year - 1, hoje.month, min(hoje.day, 28))
    proj = list(L.PROJETOS)

    # 20.1 composição com biografia
    leg = L.legislatura_atual(b)
    v = um("SELECT count(*) n, count(*) FILTER (WHERE coalesce(bio,'')<>'') bio, count(*) FILTER (WHERE coalesce(foto_url,'')<>'') foto FROM vereadores WHERE legislatura=%s", leg)
    falta = [x for x, k in (('biografia', 'bio'), ('foto', 'foto')) if v['n'] and v[k] < v['n']]
    R['20.1'] = _r(dict(disponibilidade=bool(v['n']) and not falta), f"{v['n']} vereadores na {leg}ª Legislatura; {v['bio']} com biografia e {v['foto']} com foto.", '/vereadores',
                   {'disponibilidade': 'composição, partido, foto e biografia de todos' if v['n'] and not falta else
                    ('nenhum vereador cadastrado' if not v['n'] else 'faltam ' + ' e '.join(f"{x} de {v['n'] - v[k]}" for x, k in (('biografia', 'bio'), ('foto', 'foto')) if v[k] < v['n']))},
                   algum=bool(v['n']))

    # 20.2 leis e atos produzidos (projetos aprovados com a norma/autógrafo; atos próprios na Legislação)
    ap = "p.tipo = ANY(%s) AND p.situacao ~* '^(aprovad|sancionad|promulgad)'"
    lei = um(f"""SELECT count(*) n, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM documentos d WHERE d.proposicao_id=p.id AND d.tipo IN ('lei','autografo'))) doc,
                 max(p.apresentada) ult FROM proposicoes p WHERE {ap} AND p.ano >= %s""", proj, hoje.year - 1)
    proprios = um("SELECT max(data) d FROM legislacao WHERE tipo ~* '^(resolu|decreto legislativo|emenda)'")['d']
    anos_ok = {x['ano'] for x in db.todos(b, f'SELECT DISTINCT p.ano FROM proposicoes p WHERE {ap}', (proj,))} | \
              {x['ano'] for x in db.todos(b, "SELECT DISTINCT ano FROM legislacao WHERE tipo ~* '^(resolu|decreto legislativo|emenda)'")}
    sem_doc = lei['n'] - lei['doc']
    ult = max([d for d in (lei['ult'], proprios) if d], default=None)
    R['20.2'] = _r(dict(disponibilidade=lei['n'] > 0 and sem_doc == 0, atualidade=_recente(ult, hoje, 90), serie=all(a in anos_ok for a in S), filtro=True),
                   f"{lei['n']} projetos aprovados em {hoje.year - 1}–{hoje.year}; {lei['doc']} com a lei ou o autógrafo em PDF. Atos próprios (resoluções, decretos legislativos, emendas) em /legislacao.",
                   '/proposicoes?situacao=Aprovad',
                   {'disponibilidade': 'todos os projetos aprovados com a lei ou o autógrafo' if lei['n'] and not sem_doc else (f'{sem_doc} projeto(s) aprovado(s) sem a lei ou o autógrafo em PDF' if lei['n'] else 'nenhum projeto aprovado no período'),
                    'atualidade': f'ato mais recente de {_br(ult)}' + ('' if _recente(ult, hoje, 90) else ' (mais de 90 dias)'),
                    'serie': 'anos anteriores publicados' if all(a in anos_ok for a in S) else 'faltam ' + ', '.join(str(a) for a in S if a not in anos_ok),
                    'gravacao': 'não exigido', 'filtro': 'filtros por tipo, ano, situação, autor e texto'})

    # 20.3 projetos com tramitação, ementa, documentos, situação e autor/relator
    pj = um(f"""SELECT count(*) n,
        count(*) FILTER (WHERE length(coalesce(ementa,'')) > 3 AND coalesce(situacao,'') NOT IN ('','-') AND coalesce(autor,'') NOT IN ('','-') AND coalesce(relator,'')<>''
            AND EXISTS (SELECT 1 FROM documentos d WHERE d.proposicao_id=p.id) AND EXISTS (SELECT 1 FROM tramitacao t WHERE t.proposicao_id=p.id)) ok,
        count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM tramitacao t WHERE t.proposicao_id=p.id)) sem_tram,
        count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM documentos d WHERE d.proposicao_id=p.id)) sem_doc,
        count(*) FILTER (WHERE coalesce(autor,'') IN ('','-') OR length(coalesce(ementa,'')) <= 3) sem_aut,
        count(*) FILTER (WHERE coalesce(situacao,'') IN ('','-')) sem_sit,
        count(*) FILTER (WHERE coalesce(relator,'')='') sem_rel
        FROM proposicoes p WHERE p.tipo = ANY(%s) AND p.ano >= %s""", proj, hoje.year - 1)
    tr = um('SELECT max(t.data) d FROM tramitacao t')['d']
    ult_pj = um('SELECT max(apresentada) d FROM proposicoes WHERE tipo = ANY(%s)', proj)['d']
    anos_pj = {x['ano'] for x in db.todos(b, 'SELECT DISTINCT ano FROM proposicoes WHERE tipo = ANY(%s)', (proj,))}
    falt = [f'{n} {t}' for n, t in ((pj['sem_tram'], 'sem tramitação'), (pj['sem_doc'], 'sem documento'), (pj['sem_aut'], 'sem autor ou ementa'), (pj['sem_sit'], 'sem situação'), (pj['sem_rel'], 'sem relator')) if n]
    R['20.3'] = _r(dict(disponibilidade=pj['n'] > 0 and pj['ok'] == pj['n'], atualidade=_recente(tr, hoje) or (_recente(ult_pj, hoje) and bool(tr)), serie=all(a in anos_pj for a in S), filtro=True),
                   f"{pj['n']} projetos de {hoje.year - 1}–{hoje.year}; {pj['ok']} completos (ementa, autor, relator, situação, documento e tramitação).", '/proposicoes',
                   {'disponibilidade': 'todos completos' if pj['n'] and pj['ok'] == pj['n'] else ('; '.join(falt) or 'nenhum projeto no período'),
                    'atualidade': f'última tramitação em {_br(tr)}' if tr else 'nenhum evento de tramitação registrado',
                    'serie': 'projetos dos anos anteriores publicados' if all(a in anos_pj for a in S) else 'faltam ' + ', '.join(str(a) for a in S if a not in anos_pj),
                    'gravacao': 'não exigido', 'filtro': 'filtros por tipo, ano, situação, autor e texto'})

    # sessões dos últimos 12 meses (pauta, ata, presença, votação, vídeo)
    ses = db.todos(b, """SELECT s.*, (pauta_publicada AND (coalesce(pauta,'')<>'' OR EXISTS (SELECT 1 FROM pauta_itens i WHERE i.sessao_id=s.id))) tem_pauta,
                         (ata_publicada AND (coalesce(ata,'')<>'' OR EXISTS (SELECT 1 FROM documentos d WHERE d.sessao_id=s.id AND d.tipo='ata'))) tem_ata,
                         (presenca_publicada AND EXISTS (SELECT 1 FROM presencas p WHERE p.sessao_id=s.id)) tem_pres,
                         EXISTS (SELECT 1 FROM pauta_itens i WHERE i.sessao_id=s.id AND i.resultado IN ('aprovado','rejeitado')) votou,
                         (votacao_publicada AND EXISTS (SELECT 1 FROM votos v JOIN pauta_itens i ON i.id=v.item_id WHERE i.sessao_id=s.id)) tem_vot,
                         (coalesce(video_url,'')<>'' OR EXISTS (SELECT 1 FROM transmissoes t WHERE t.sessao_id=s.id AND t.video<>'')) tem_video
                         FROM sessoes s WHERE data <= %s AND data > %s AND situacao<>'cancelada' ORDER BY data""", (hoje, ano_atras))
    lac = {}
    for a in sorted({hoje.year, ano_atras.year}):
        for t, ns in lacunas_sessoes(b, a).items():
            lac[f'{t} de {a}'] = ns
    n_lac = sum(len(x) for x in lac.values())
    pendentes = [s for s in ses if s['situacao'] == 'agendada' and s['data'] < hoje - timedelta(days=7)]
    ult = ses[-1] if ses else None
    txt_lac = f' Faltam no portal {n_lac} sessão(ões) pela numeração ({_texto_lacunas(lac)}).' if n_lac else ''
    txt_pend = f" {len(pendentes)} sessão(ões) passada(s) ainda como agendada(s), sem o registro do que aconteceu ({', '.join(s['nome'] for s in pendentes[-4:])})." if pendentes else ''
    serie_ses = lambda campo: [a for a in S if not um(f"""SELECT 1 x FROM sessoes s WHERE extract(year FROM data)=%s AND {campo} LIMIT 1""", a)]

    # 20.4 pauta do Plenário
    np = sum(1 for s in ses if s['tem_pauta'])
    R['20.4'] = _r(dict(disponibilidade=bool(ses) and np == len(ses) and not n_lac, atualidade=bool(ult) and ult['tem_pauta'] and _recente(ult['data'], hoje), gravacao=True, filtro=True),
                   f'{len(ses)} sessões cadastradas nos últimos 12 meses; {np} com pauta publicada.{txt_lac}', '/sessoes',
                   {'disponibilidade': ('pauta em todas as sessões' if ses and np == len(ses) else f'{len(ses) - np} sessão(ões) sem pauta' if ses else 'nenhuma sessão nos últimos 12 meses') + (f'; {n_lac} sessão(ões) faltando pela numeração' if n_lac else ''),
                    'atualidade': (f"última sessão cadastrada: {ult['nome']} ({_br(ult['data'])})" + ('' if ult['tem_pauta'] and _recente(ult['data'], hoje) else ' — sem pauta ou com mais de 60 dias')) if ult else 'nenhuma sessão',
                    'serie': 'não exigida', 'gravacao': 'CSV e JSON das sessões na página', 'filtro': 'filtros por ano e tipo de sessão'})

    # 20.5 pauta das comissões
    # comissão que nunca se reuniu não tem pauta: basta haver pauta publicada; as que não têm nenhuma aparecem no motivo
    com = um("""SELECT count(*) n, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM comissao_reunioes r WHERE r.comissao_id=c.id AND r.publicada AND coalesce(r.pauta,'')<>'')) ok,
                (SELECT max(r.data) FROM comissao_reunioes r WHERE r.publicada AND coalesce(r.pauta,'')<>'') ult FROM comissoes c WHERE ativa""")
    R['20.5'] = _r(dict(disponibilidade=com['ok'] > 0, atualidade=_recente(com['ult'], hoje, 90)),
                   f"{com['n']} comissões ativas; {com['ok']} com pauta de reunião publicada.", '/comissoes',
                   {'disponibilidade': 'nenhuma comissão cadastrada' if not com['n'] else ('nenhuma pauta de reunião publicada' if not com['ok'] else
                        f"pauta publicada em {com['ok']} comissão(ões)" + (f"; {com['n'] - com['ok']} sem nenhuma pauta publicada" if com['ok'] < com['n'] else '')),
                    'atualidade': f"última reunião publicada em {_br(com['ult'])}" if com['ult'] else 'nenhuma reunião publicada',
                    'serie': 'não exigida', 'gravacao': 'a página das comissões ainda não tem download', 'filtro': 'a página das comissões ainda não tem filtro'})

    # 20.6 atas com presença
    real = [s for s in ses if s['situacao'] == 'realizada' or s['tem_ata']]
    na = sum(1 for s in real if s['tem_ata'] and s['tem_pres'])
    ult_r = real[-1] if real else None
    sa = serie_ses("s.ata_publicada AND EXISTS (SELECT 1 FROM documentos d WHERE d.sessao_id=s.id AND d.tipo='ata')")
    R['20.6'] = _r(dict(disponibilidade=bool(real) and na == len(real) and not n_lac and not pendentes, atualidade=bool(ult_r) and ult_r['tem_ata'] and ult_r['tem_pres'] and _recente(ult_r['data'], hoje),
                        serie=not sa, gravacao=True, filtro=True),
                   f"{len(real)} sessões realizadas nos últimos 12 meses; {sum(1 for s in real if s['tem_ata'])} com ata e {sum(1 for s in real if s['tem_pres'])} com presença publicada.{txt_lac}{txt_pend}", '/sessoes',
                   {'disponibilidade': 'ata e presença em todas' if real and na == len(real) and not n_lac and not pendentes else
                        '; '.join(x for x in (f'{len(real) - na} sessão(ões) sem ata ou sem presença' if na < len(real) else '', f'{n_lac} sessão(ões) faltando' if n_lac else '',
                                               f'{len(pendentes)} sessão(ões) passada(s) sem registro' if pendentes else '') if x) or 'nenhuma sessão realizada',
                    'atualidade': f"última sessão realizada: {ult_r['nome']} ({_br(ult_r['data'])})" if ult_r else 'nenhuma sessão realizada',
                    'serie': 'atas dos três anos anteriores' if not sa else 'faltam atas de ' + ', '.join(map(str, sa)),
                    'gravacao': 'CSV e JSON das sessões na página', 'filtro': 'filtros por ano e tipo de sessão'})

    # 20.7 votações nominais
    vot = [s for s in ses if s['votou'] or s['tem_vot']]
    nv = sum(1 for s in vot if s['tem_vot'])
    sv = serie_ses('s.votacao_publicada AND EXISTS (SELECT 1 FROM votos v JOIN pauta_itens i ON i.id=v.item_id WHERE i.sessao_id=s.id)')
    ult_v = max((s['data'] for s in vot if s['tem_vot']), default=None)
    R['20.7'] = _r(dict(disponibilidade=bool(vot) and nv == len(vot), atualidade=_recente(ult_v, hoje), serie=not sv, gravacao=True, filtro=True),
                   f'{len(vot)} sessões com itens votados nos últimos 12 meses; {nv} com o voto de cada vereador publicado.', '/sessoes',
                   {'disponibilidade': 'voto nominal publicado em todas' if vot and nv == len(vot) else ('nenhuma votação registrada' if not vot else f'{len(vot) - nv} sessão(ões) sem o voto de cada vereador'),
                    'atualidade': f'última votação publicada em {_br(ult_v)}' if ult_v else 'nenhuma votação nominal publicada',
                    'serie': 'votações dos três anos anteriores' if not sv else 'faltam ' + ', '.join(map(str, sv)),
                    'gravacao': 'votos no JSON das sessões', 'filtro': 'filtros por ano e tipo de sessão'})

    # 20.8 julgamento das contas: decreto + teor do julgamento
    cj = db.todos(b, """SELECT c.*, EXISTS (SELECT 1 FROM documentos d WHERE d.contas_id=c.id AND d.tipo='parecer_tce') tce,
                        (c.pauta_item_id IS NOT NULL AND EXISTS (SELECT 1 FROM pauta_itens i JOIN sessoes s ON s.id=i.sessao_id WHERE i.id=c.pauta_item_id AND (s.votacao_publicada OR s.ata_publicada))
                         OR EXISTS (SELECT 1 FROM documentos d WHERE d.contas_id=c.id AND d.tipo='ata')) teor
                        FROM contas_julgamento c WHERE publicado""")
    dec = decretos_contas(b)
    completos = [c for c in cj if c['decreto'] and c['teor']]
    anos_j = {c['exercicio'] for c in completos} | {d['ano'] for d in dec}
    ult_j = max([d['ano'] for d in dec] + [c['exercicio'] + 1 for c in completos], default=None)
    so_dec = bool(dec) and not completos
    R['20.8'] = _r(dict(disponibilidade=bool(completos) and all(c['decreto'] and c['teor'] for c in cj), atualidade=bool(ult_j) and ult_j >= hoje.year - 1,
                        serie=len([a for a in anos_j if a >= hoje.year - 4]) >= 3, filtro=bool(dec) or bool(cj)),
                   f'{len(cj)} julgamento(s) em /contas ({len(completos)} com decreto e teor do julgamento); {len(dec)} decreto(s) legislativo(s) de julgamento das contas na Legislação.', '/contas',
                   {'disponibilidade': 'decreto e teor do julgamento publicados' if completos and len(completos) == len(cj) else
                        ('há os decretos legislativos na Legislação, mas falta o teor do julgamento (ata ou resumo da sessão que votou as contas)' if so_dec else
                         'falta o decreto ou o teor do julgamento em algum exercício' if cj else 'nenhum julgamento publicado'),
                    'atualidade': f'julgamento mais recente em {ult_j}' if ult_j else 'nenhum julgamento',
                    'serie': f'{len(anos_j)} julgamento(s) publicados' if anos_j else 'nenhum julgamento',
                    'gravacao': 'não exigido', 'filtro': 'decretos na Legislação, com busca e filtros' if dec else 'sem julgamentos'}, algum=bool(dec or cj))

    # 20.9 transmissão
    tv = sum(1 for s in ses if s['tem_video'])
    canal = um("SELECT count(*) n FROM transmissoes WHERE video<>''")['n']
    R['20.9'] = _r(dict(disponibilidade=bool(tv or canal)), f'{tv} de {len(ses)} sessões dos últimos 12 meses com vídeo; {canal} transmissão(ões) com vídeo.', '/transmissoes',
                   {'disponibilidade': 'sessões com vídeo publicado' if tv or canal else 'nenhuma sessão com vídeo nem transmissão cadastrada'})

    R['20.10'] = _p20_10(b, hoje)

    # 20.11 atividade dos parlamentares (proposições e presença no perfil)
    at = um("""SELECT count(*) n, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM proposicao_autores a WHERE a.vereador_id=v.id)) prop,
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM presencas p JOIN sessoes s ON s.id=p.sessao_id WHERE p.vereador_id=v.id AND s.presenca_publicada)) pres
               FROM vereadores v WHERE legislatura=%s""", leg)
    ult_p = um('SELECT max(s.data) d FROM sessoes s WHERE s.presenca_publicada AND EXISTS (SELECT 1 FROM presencas p WHERE p.sessao_id=s.id)')['d']
    anos_a = {x['ano'] for x in db.todos(b, 'SELECT DISTINCT p.ano FROM proposicoes p JOIN proposicao_autores a ON a.proposicao_id=p.id WHERE a.vereador_id IS NOT NULL')}
    R['20.11'] = _r(dict(disponibilidade=at['n'] > 0 and at['prop'] == at['n'] and at['pres'] == at['n'], atualidade=_recente(ult_p, hoje), serie=all(a in anos_a for a in S), filtro=True),
                    f"{at['n']} perfis; {at['prop']} com proposições vinculadas e {at['pres']} com presença publicada.", '/vereadores',
                    {'disponibilidade': 'proposições e presença em todos os perfis' if at['n'] and at['prop'] == at['n'] and at['pres'] == at['n'] else
                         '; '.join(x for x in (f"{at['n'] - at['prop']} perfil(is) sem proposições vinculadas" if at['prop'] < at['n'] else '', f"{at['n'] - at['pres']} sem presença publicada" if at['pres'] < at['n'] else '') if x) or 'nenhum vereador',
                     'atualidade': f'presença mais recente em {_br(ult_p)}' if ult_p else 'nenhuma presença publicada',
                     'serie': 'proposições por vereador nos anos anteriores' if all(a in anos_a for a in S) else 'faltam ' + ', '.join(str(a) for a in S if a not in anos_a),
                     'gravacao': 'não exigido', 'filtro': 'proposições filtradas por autor'})
    return R


def situacao(r, criterio):
    """'atendido' | 'parcial' | 'pendente' para as telas antigas (legislativo.pntp)."""
    if r.get('itens') is None:
        return 'parcial'
    vale = [i for i in ITENS if criterio['itens'].get(i)] if criterio else list(ITENS)
    feitos = [i for i in vale if r['itens'].get(i)]
    return 'atendido' if len(feitos) == len(vale) else ('parcial' if r['itens'].get('disponibilidade') or feitos or r.get('algum') else 'pendente')
