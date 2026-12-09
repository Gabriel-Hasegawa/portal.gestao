"""Página do e-SIC e informações classificadas no PNTP (09/12/2026): critérios 12.1, 12.5, 12.6, 12.8 e 12.9.

- 12.1, 12.5 e 12.6: a unidade do SIC, a norma local da LAI e as autoridades de recurso ficam em Painel → e-SIC →
  Página do e-SIC. A norma pode ser um ato da Legislação do portal (escolhido pela busca, com sugestão dos atos cuja
  ementa trata de acesso à informação) ou o nome e o endereço escritos à mão; o ato escolhido vale mais.
- 12.8 e 12.9: o rol das classificadas passa a ser por ano. No ano em que o órgão não tiver nenhuma informação
  classificada, publica a declaração de inexistência daquele ano; quem escolhe o ano no portal vê a declaração no lugar
  da lista, e o aviso de que não houve desclassificação no período. A declaração antiga ("desde" uma data, na
  Configuração) continua valendo para os anos a partir dela até que se publique a primeira declaração por ano.
"""
from datetime import date, timedelta
from . import db, atendimento as A

GRAUS_ORDEM = "array_position(ARRAY['ultrassecreto','secreto','reservado'], grau)"
JANELA_ATUAL = 30  # dias: lista conferida, alterada ou declarada nesse prazo conta como atual


def hoje():
    return A.hoje()


def _salvar(b, c):
    db.set_cfg(b, 'atendimento', c)


# ---------------- norma local da LAI (12.5) ----------------
def rotulo_ato(a):
    return f"{a['tipo']}" + (f" nº {a['numero']}" if a.get('numero') else '') + (f"/{a['ano']}" if a.get('ano') else '')


def norma_ato(b, c=None):
    c = c or A.conf(b)
    i = c.get('norma_legislacao_id')
    if not i:
        return None
    try:
        a = db.um(b, 'SELECT id, tipo, numero, ano, ementa, data, pdf_url FROM legislacao WHERE id=%s', (i,))
    except Exception:
        return None
    if not a:
        return None
    a = dict(a)
    a['rotulo'] = rotulo_ato(a)
    return a


def norma(b, c=None):
    """(nome, endereço, ato) da norma local da LAI: o ato da Legislação do portal vale mais que o texto escrito."""
    c = c or A.conf(b)
    a = norma_ato(b, c)
    if a:
        return a['rotulo'], f"/legislacao/{a['id']}", a
    return (c.get('norma_nome') or '').strip(), (c.get('norma_url') or '').strip(), None


def sugestoes_norma(b, limite=5):
    """Atos da Legislação do portal cuja ementa fala de acesso à informação ou da Lei 12.527 (para escolher com um clique)."""
    try:
        return [dict(a, rotulo=rotulo_ato(a)) for a in db.todos(b, """
            SELECT id, tipo, numero, ano, ementa FROM legislacao
             WHERE lower(translate(coalesce(ementa, ''), 'áàâãéêíóôõúç', 'aaaaeeiooouc')) ~ '(acesso a informac|12\\.?527|transparencia passiva|servico de informacao ao cidadao)'
             ORDER BY data DESC NULLS LAST, id DESC LIMIT %s""", (limite,))]
    except Exception:
        return []


# ---------------- informações classificadas (12.8 e 12.9) ----------------
def declaracoes(b, c=None):
    """{ano: {'texto', 'em', 'por'}}. A declaração antiga (sem_classificadas = data) vale do ano dela até hoje,
    enquanto não houver nenhuma declaração por ano."""
    c = c or A.conf(b)
    d = {str(k): v for k, v in (c.get('classificadas_decl') or {}).items()}
    if not d and c.get('sem_classificadas'):
        try:
            desde = date.fromisoformat(str(c['sem_classificadas'])[:10])
        except ValueError:
            desde = hoje()
        for a in range(desde.year, hoje().year + 1):
            d[str(a)] = {'texto': '', 'em': desde.isoformat(), 'por': ''}
    return d


def texto_declaracao(o_nome, ano, dec):
    base = f"Em {ano}, {o_nome} não possui informação classificada em nenhum grau de sigilo (reservado, secreto ou ultrassecreto) e, por isso, não houve desclassificação no período."
    extra = (dec.get('texto') or '').strip()
    return base + (f" {extra}" if extra else '')


def declarar(b, ano, texto, quem):
    c = A.conf(b)
    d = declaracoes(b, c)
    d[str(ano)] = {'texto': (texto or '').strip()[:600], 'em': hoje().isoformat(), 'por': quem[:120]}
    c['classificadas_decl'] = d
    c['sem_classificadas'] = ''
    c['classificadas_conferido'] = hoje().isoformat()
    _salvar(b, c)


def retirar(b, ano):
    c = A.conf(b)
    d = declaracoes(b, c)
    d.pop(str(ano), None)
    c['classificadas_decl'] = d
    c['sem_classificadas'] = ''
    _salvar(b, c)


def conferir(b):
    c = A.conf(b)
    c['classificadas_conferido'] = hoje().isoformat()
    _salvar(b, c)


def conferido(b, c=None):
    c = c or A.conf(b)
    datas = []
    for v in [c.get('classificadas_conferido'), c.get('sem_classificadas')] + [x.get('em') for x in (c.get('classificadas_decl') or {}).values()]:
        try:
            datas.append(date.fromisoformat(str(v)[:10]))
        except (TypeError, ValueError):
            pass
    try:
        t = db.um(b, 'SELECT max(criado_em) t FROM info_classificadas')['t']
        if t:
            datas.append(t.date())
    except Exception:
        pass
    return max(datas) if datas else None


def anos(b):
    h = hoje().year
    xs = set(range(h, h - 5, -1)) | {int(a) for a in declaracoes(b) if str(a).isdigit()}
    try:
        r = db.um(b, 'SELECT min(extract(year from classificada_em))::int a FROM info_classificadas')
        if r and r['a']:
            xs |= set(range(max(r['a'], h - 20), h + 1))
    except Exception:
        pass
    return sorted((a for a in xs if a <= h), reverse=True)


def periodo(b, ano):
    """Rol do período: no ano corrente, as classificadas hoje e as desclassificadas nos últimos 12 meses (LAI, art. 30);
    num ano passado, as que estiveram classificadas em algum momento do ano e as desclassificadas naquele ano."""
    h = hoje()
    if ano >= h.year:
        ativas, descl = A.classificadas(b)
        rotulo_descl = 'nos últimos 12 meses'
    else:
        ini, fim = date(ano, 1, 1), date(ano, 12, 31)
        ativas = db.todos(b, f'SELECT * FROM info_classificadas WHERE classificada_em <= %s AND (desclassificada_em IS NULL OR desclassificada_em >= %s) ORDER BY {GRAUS_ORDEM}, classificada_em DESC', (fim, ini))
        descl = db.todos(b, 'SELECT * FROM info_classificadas WHERE desclassificada_em BETWEEN %s AND %s ORDER BY desclassificada_em DESC', (ini, fim))
        rotulo_descl = f'em {ano}'
    return ativas, descl, rotulo_descl


def tem_no_ano(b, ano):
    return bool(db.um(b, 'SELECT 1 x FROM info_classificadas WHERE classificada_em <= %s AND (desclassificada_em IS NULL OR desclassificada_em >= %s) LIMIT 1',
                      (date(ano, 12, 31), date(ano, 1, 1))))


def coberto(b, ano, dec=None):
    dec = declaracoes(b) if dec is None else dec
    return str(ano) in dec or tem_no_ano(b, ano)


def pntp(b, h=None):
    """(12.8, 12.9). Disponível: o ano corrente tem rol cadastrado ou declaração de inexistência. Atual: conferido,
    alterado ou declarado nos últimos 30 dias. Série: os três anos anteriores com rol ou declaração. CSV e filtro de ano
    na página."""
    h = h or hoje()
    dec = declaracoes(b)
    ativas, descl, _ = periodo(b, h.year)
    disp = bool(ativas) or str(h.year) in dec
    rec = conferido(b)
    atual = bool(rec) and rec >= h - timedelta(days=JANELA_ATUAL)
    falta_ano = [a for a in range(h.year - 3, h.year) if not coberto(b, a, dec)]
    link = '/e-sic/informacoes-classificadas'
    m_atual = (f"rol conferido ou alterado em {rec:%d/%m/%Y} (até {JANELA_ATUAL} dias)" if atual else
               f"última conferência em {rec:%d/%m/%Y}: confira o rol (botão “O rol está em dia”) a cada mês" if rec else
               'o rol nunca foi conferido: use o botão “O rol está em dia” no painel')
    m_serie = 'anos anteriores com rol ou declaração' if not falta_ano else f"faltam {', '.join(map(str, falta_ano))} (cadastro ou declaração de inexistência)"
    comum = dict(atualidade=disp and atual, serie=not falta_ano, gravacao=True, filtro=True)
    if ativas:
        t8 = f"{len(ativas)} informação(ões) classificada(s) publicada(s) com grau, assunto, categoria, fundamento e prazo"
    elif disp:
        t8 = f"declaração de inexistência de informação classificada em {h.year}"
    else:
        t8 = f"nenhuma informação classificada cadastrada em {h.year} e sem declaração de inexistência"
    t9 = (f"{len(descl)} desclassificada(s) nos últimos 12 meses" if descl else
          'aviso de que não houve desclassificação nos últimos 12 meses' if disp else
          'sem rol de classificadas nem declaração do ano, o aviso de que não houve desclassificação não pode ser publicado')
    mot = lambda t: {'disponibilidade': t, 'atualidade': m_atual, 'serie': m_serie, 'gravacao': 'CSV na página', 'filtro': 'filtro de ano'}
    r8 = dict(itens=dict(disponibilidade=disp, **comum), det=f"Informações classificadas: {t8}.", link=link, motivos=mot(t8), em_dia=atual)
    r9 = dict(itens=dict(disponibilidade=disp, **comum), det=f"Desclassificadas: {t9}.", link=link, motivos=mot(t9), em_dia=atual)
    return r8, r9


def limpar_conflitos(b):
    """Cadastrou ou alterou uma classificada: some a declaração de inexistência dos anos em que ela vale."""
    c = A.conf(b)
    d = declaracoes(b, c)
    tirar = [a for a in d if str(a).isdigit() and tem_no_ano(b, int(a))]
    for a in tirar:
        d.pop(a, None)
    c['classificadas_decl'] = d
    c['sem_classificadas'] = ''
    c['classificadas_conferido'] = hoje().isoformat()
    _salvar(b, c)
    return tirar


def sugestoes_ouvidoria(b, limite=8):
    """Atos da Legislação sobre Ouvidoria, Lei 13.460 e Carta de Serviços (09/12/2026), para a página da Ouvidoria."""
    try:
        return [dict(a, rotulo=rotulo_ato(a)) for a in db.todos(b, """
            SELECT id, tipo, numero, ano, ementa FROM legislacao
             WHERE lower(translate(coalesce(ementa, ''), 'áàâãéêíóôõúç', 'aaaaeeiooouc')) ~ '(ouvidori|13\\.?460|usuario de servico|carta de servico|e-ouv)'
             ORDER BY data DESC NULLS LAST, id DESC LIMIT %s""", (limite,))]
    except Exception:
        return []


def normas_ouvidoria(b, c=None):
    """Atos escolhidos para a página da Ouvidoria, na ordem da escolha."""
    c = c or A.conf(b)
    ids = [i for i in (c.get('ouv_normas') or []) if isinstance(i, int)]
    if not ids:
        return []
    try:
        por = {a['id']: dict(a, rotulo=rotulo_ato(a)) for a in db.todos(b, 'SELECT id, tipo, numero, ano, ementa FROM legislacao WHERE id = ANY(%s)', (ids,))}
    except Exception:
        return []
    return [por[i] for i in ids if i in por]
