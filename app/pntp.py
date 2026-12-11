"""Autoavaliação PNTP (Programa Nacional de Transparência Pública, Atricon) — matriz inteira, Prefeitura e Câmara (18/11/2026).

A matriz oficial do ciclo (critérios, classificação e itens de verificação aplicáveis) fica em pntp_matriz_2026.json,
gerado da planilha "Matriz de Critérios 2026 (Final)" da Atricon. O cálculo segue a Cartilha PNTP 2026, seção III:
- peso da dimensão (4, 3, 2 ou 1); dentro da dimensão, os critérios dividem o peso dela conforme a classificação
  (essencial 2, obrigatório 1,5, recomendado 1);
- itens de verificação: disponibilidade 30%, atualidade 30%, série histórica 20%, gravação de relatórios 10% e
  filtro de pesquisa 10%; o item que não se aplica tem o percentual rateado entre os demais;
- disponibilidade não atendida zera o critério inteiro;
- Diamante (≥ 95%), Ouro (≥ 85%) e Prata (≥ 75%) exigem 100% dos critérios essenciais; sem eles, "Elevado".

Cada critério é avaliado de um de dois jeitos:
- automático: o portal mede sozinho, com os dados publicados (pntp_auto.py);
- marcação: o controle interno marca, item a item, com o link da evidência (tabela pntp_marcacoes). Marcação com mais
  de 30 dias não conta a atualidade (ela vale "na data da consulta").
Sem marcação, o critério conta zero: nada é dado como atendido sem evidência. É uma ESTIMATIVA interna; a nota oficial
é a do sistema Avalia da Atricon, depois da validação do Tribunal de Contas."""
import json
from datetime import timedelta
from pathlib import Path
from . import config, db

MATRIZ = json.loads((Path(__file__).parent / 'pntp_matriz_2026.json').read_text(encoding='utf-8'))
CICLO = MATRIZ['ciclo']
ITENS = ['disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro']
NOME_ITEM = {'disponibilidade': 'Disponibilidade', 'atualidade': 'Atualidade', 'serie': 'Série histórica', 'gravacao': 'Gravação de relatórios', 'filtro': 'Filtro de pesquisa'}
SIGLA_ITEM = {'disponibilidade': 'D', 'atualidade': 'A', 'serie': 'S', 'gravacao': 'G', 'filtro': 'F'}
PESO_ITEM = MATRIZ['pesos_itens']
PESO_CLASSE = MATRIZ['pesos_classe']
PESO_DIM = {d['nome']: d['peso'] for d in MATRIZ['dimensoes']}
NOME_CLASSE = {'essencial': 'Essencial', 'obrigatorio': 'Obrigatório', 'recomendado': 'Recomendado'}
VALIDADE_MARCACAO = 30  # dias: a atualidade marcada à mão só vale por 30 dias (regra geral da cartilha)
AVALIA = 'https://avalia.atricon.org.br'
RADAR = 'https://radardatransparencia.atricon.org.br'


def criterios(tipo):
    """Critérios do PNTP que valem para o tipo de órgão ('executivo' ou 'legislativo'), na ordem da matriz."""
    return [c for c in MATRIZ['criterios'] if tipo in c['aplica']]


def por_id(cid):
    return next((c for c in MATRIZ['criterios'] if c['id'] == cid), None)


def aplicaveis(c):
    return [i for i in ITENS if c['itens'][i]]


def nota(c, itens):
    """Fração (0 a 1) do critério: soma dos pesos dos itens atendidos sobre a soma dos aplicáveis; sem disponibilidade, 0."""
    if not itens or not itens.get('disponibilidade'):
        return 0.0
    ap = aplicaveis(c)
    total = sum(PESO_ITEM[i] for i in ap)
    return sum(PESO_ITEM[i] for i in ap if itens.get(i)) / total


def nivel(indice, essenciais_ok):
    """Nível de transparência da Tabela 3 da cartilha."""
    if indice >= 75:
        if not essenciais_ok:
            return 'Elevado'
        return 'Diamante' if indice >= 95 else 'Ouro' if indice >= 85 else 'Prata'
    if indice >= 50:
        return 'Intermediário'
    if indice >= 30:
        return 'Básico'
    return 'Inicial' if indice > 0 else 'Inexistente'


def indice(avaliacoes, tipo):
    """avaliacoes: {id: {'itens': {...}}}. Devolve (índice 0–100, {dimensão: % da dimensão})."""
    dims = {}
    for c in criterios(tipo):
        d = dims.setdefault(c['dimensao'], [0.0, 0.0])
        w = PESO_CLASSE[c['classe']]
        d[0] += w * nota(c, (avaliacoes.get(c['id']) or {}).get('itens'))
        d[1] += w
    por_dim = {k: 100 * v[0] / v[1] for k, v in dims.items()}
    soma_pesos = sum(PESO_DIM[k] for k in dims)
    return sum(PESO_DIM[k] * por_dim[k] / 100 for k in dims) / soma_pesos * 100, por_dim


# ---------- marcações do controle interno ----------
def marcacoes(banco, ciclo=CICLO):
    return {m['criterio']: m for m in db.todos(banco, 'SELECT * FROM pntp_marcacoes WHERE ciclo=%s', (ciclo,))}


def _endereco_ok(l):
    return (l.startswith('https://') or l.startswith('http://') or l.startswith('/')) and len(l) <= 500 and not any(ch in l for ch in ' <>"\'')


def ler_evidencias(c, f):
    """Checklist do formulário: {item: {'pagina', 'secao'}} para os itens aplicáveis com página ou seção preenchida."""
    ev = {}
    for i in aplicaveis(c):
        pg, sc = (f.get(f'pagina_{i}') or '').strip(), ' '.join((f.get(f'secao_{i}') or '').split())[:200]
        if pg or sc:
            ev[i] = {'pagina': pg, 'secao': sc}
    return ev


def validar_marcacao(c, itens, link, evidencias=None):
    """Erros da marcação (lista vazia = válida). Regras do Avalia: item "atende" exige o link da evidência; sem disponibilidade, nada mais conta.
    O link da disponibilidade é a página informada no checklist (ou, como antes, o campo "link")."""
    erros, ev = [], evidencias or {}
    if any(itens.get(i) for i in ITENS if not c['itens'][i]):
        erros.append('Há item marcado que não se aplica a este critério.')
    if any(itens.values()) and not itens.get('disponibilidade'):
        erros.append('Sem disponibilidade, os demais itens não contam: marque a disponibilidade ou desmarque os outros.')
    if itens.get('disponibilidade'):
        l = ((ev.get('disponibilidade') or {}).get('pagina') or link or '').strip()
        if not _endereco_ok(l):
            erros.append('Informe a página do portal onde está a evidência (caminho começando com “/” ou endereço completo).')
    ruins = [NOME_ITEM[i] for i, e in ev.items() if e.get('pagina') and not _endereco_ok(e['pagina'])]
    if ruins:
        erros.append('Página inválida em: ' + ', '.join(ruins) + ' (use um caminho começando com “/” ou um endereço completo).')
    return erros


def _ev_json(ev):
    from psycopg.types.json import Jsonb
    return Jsonb({i: {'pagina': e.get('pagina', ''), 'secao': e.get('secao', '')} for i, e in (ev or {}).items()})


def gravar_marcacao(banco, cid, itens, link, obs, por, ciclo=CICLO, evidencias=None):
    from psycopg.types.json import Jsonb
    ev = evidencias or {}
    link = ((ev.get('disponibilidade') or {}).get('pagina') or link or '').strip()
    db.exe(banco, """INSERT INTO pntp_marcacoes (ciclo, criterio, itens, link, obs, por, em, evidencias) VALUES (%s,%s,%s,%s,%s,%s,now(),%s)
                     ON CONFLICT (ciclo, criterio) DO UPDATE SET itens=EXCLUDED.itens, link=EXCLUDED.link, obs=EXCLUDED.obs, por=EXCLUDED.por, em=now(),
                     evidencias=EXCLUDED.evidencias""",
           (ciclo, cid, Jsonb(itens), link, (obs or '').strip()[:1000], por, _ev_json(ev)))


def gravar_locais(banco, cid, evidencias, por, ciclo=CICLO):
    """Critério medido pelo portal: registra só onde a evidência está (os itens e a nota continuam os da medição automática)."""
    ev = evidencias or {}
    link = (ev.get('disponibilidade') or {}).get('pagina', '')
    db.exe(banco, """INSERT INTO pntp_marcacoes (ciclo, criterio, itens, link, obs, por, em, evidencias) VALUES (%s,%s,'{}',%s,'',%s,now(),%s)
                     ON CONFLICT (ciclo, criterio) DO UPDATE SET evidencias=EXCLUDED.evidencias, link=EXCLUDED.link, por=EXCLUDED.por, em=now()""",
           (ciclo, cid, link, por, _ev_json(ev)))


def checklist(l):
    """Linhas do checklist de um critério avaliado: uma por item aplicável, com situação e onde está no portal."""
    c, m = l['c'], l['marcacao']
    ev = dict((m or {}).get('evidencias') or {})
    if m and m.get('link') and not ev.get('disponibilidade') and l['origem'] == 'marcacao':
        ev['disponibilidade'] = {'pagina': m['link'], 'secao': ''}  # marcações antigas: só o link
    if l['origem'] == 'auto' and l['link'] and not ev.get('disponibilidade'):
        ev['disponibilidade'] = {'pagina': l['link'], 'secao': '', 'auto': True}
    return [{'item': i, 'nome': NOME_ITEM[i], 'atende': bool(l['itens'] and l['itens'].get(i)), 'externos': (l.get('ext_por') or {}).get(i, []), 'pagina': (ev.get(i) or {}).get('pagina', ''),
             'secao': (ev.get(i) or {}).get('secao', ''), 'auto': (ev.get(i) or {}).get('auto', False), 'motivo': motivo(l, i)} for i in aplicaveis(c)]


# 08/12/2026: ao abrir um critério, o que já está preenchido e o que falta, item a item
SIM_GERAL = {'disponibilidade': 'publicado no portal', 'atualidade': 'atualizado (até 30 dias)', 'serie': 'série dos 3 anos anteriores publicada',
             'gravacao': 'dá para baixar em formato aberto (CSV ou JSON)', 'filtro': 'tem filtro de pesquisa'}
NAO_GERAL = {'disponibilidade': 'não está publicado no portal', 'atualidade': 'não está atualizado (precisa ter dado dos últimos 30 dias)',
             'serie': 'faltam dados dos 3 anos anteriores', 'gravacao': 'falta baixar em formato aberto (CSV ou JSON)', 'filtro': 'falta filtro de pesquisa'}

def motivo(l, i):
    """Uma frase sobre o item i do critério: por que atende ou o que falta para atender."""
    atende = bool(l['itens'] and l['itens'].get(i))
    ext = (l.get('ext_por') or {}).get(i)
    if ext and not (l.get('base') or {}).get(i):
        return 'atendido por serviço externo: ' + ', '.join(ext)
    if l['origem'] == 'auto':
        return (l.get('motivos') or {}).get(i) or (SIM_GERAL if atende else NAO_GERAL)[i]
    if l['origem'] == 'marcacao':
        if i == 'atualidade' and l.get('vencida'):
            return 'marcação com mais de 30 dias: confirme a atualidade e salve de novo'
        return 'marcado pelo controle interno' if atende else 'não marcado como atendido: marque quando o portal atender, com a evidência'
    return 'aguardando a marcação do controle interno, com a evidência'

def resumo(l):
    """(feitos, faltas) do checklist, para o descritivo do mapa de preenchimento."""
    ck = checklist(l)
    return [x for x in ck if x['atende']], [x for x in ck if not x['atende']]


def texto_locais(l):
    """Resumo do checklist para a planilha: "Disponibilidade: /pagina (seção); …"."""
    return '; '.join(f"{x['nome']}: {x['pagina'] or '—'}" + (f" ({x['secao']})" if x['secao'] else '') for x in checklist(l) if x['pagina'] or x['secao'])


def apagar_marcacao(banco, cid, ciclo=CICLO):
    db.exe(banco, 'DELETE FROM pntp_marcacoes WHERE ciclo=%s AND criterio=%s', (ciclo, cid))


def _da_marcacao(c, m, hoje):
    itens = {i: bool((m['itens'] or {}).get(i)) and c['itens'][i] for i in ITENS}
    vencida = c['itens']['atualidade'] and m['em'] and m['em'].date() < hoje - timedelta(days=VALIDADE_MARCACAO)
    if vencida:
        itens['atualidade'] = False
    return itens, vencida


# ---------- avaliação completa ----------
def avaliar(orgao, hoje=None, rotas=()):
    """Avalia todos os critérios do órgão. Devolve dict com 'linhas' (uma por critério), 'indice', 'nivel', 'por_dim' e contagens."""
    from . import pntp_auto
    hoje = hoje or config.hoje()
    tipo, banco = orgao['tipo'], orgao['banco']
    auto = pntp_auto.medir(orgao, hoje, rotas)
    marc = marcacoes(banco)
    exts = externos(banco)  # 11/12/2026
    linhas, aval = [], {}
    for c in criterios(tipo):
        a = auto.get(c['id'])
        m = marc.get(c['id'])
        if a is not None and a.get('itens') is not None:
            itens = {i: bool(a['itens'].get(i)) and c['itens'][i] for i in ITENS}
            origem, vencida = 'auto', False
        elif m:
            itens, vencida = _da_marcacao(c, m, hoje)
            origem = 'marcacao'
        else:
            itens, vencida, origem = None, False, 'sem'
        # 11/12/2026: o que os serviços externos cumprem soma ao que o portal mede ou ao que foi marcado
        base, ext_por = itens, {}
        for x in exts.get(c['id'], []):
            xi, xv = _do_externo(c, x, hoje)
            x['vencida'] = xv
            for i, v in xi.items():
                if v:
                    ext_por.setdefault(i, []).append(x['nome'] or 'serviço externo')
        if ext_por:
            itens = {i: bool((itens or {}).get(i)) or i in ext_por for i in ITENS}
            if origem == 'sem':
                origem = 'externo'
        aval[c['id']] = {'itens': itens}
        linhas.append(dict(c=c, itens=itens, nota=nota(c, itens), origem=origem, vencida=vencida, marcacao=m, externos=exts.get(c['id'], []), ext_por=ext_por, base=base, motivos=(a or {}).get('motivos') or {},
                           det=(a or {}).get('det', ''), dica=(a or {}).get('dica', ''), link=(a or {}).get('link') or (m['link'] if m else '')))
    ind, por_dim = indice(aval, tipo)
    ess = [l for l in linhas if l['c']['classe'] == 'essencial']
    ess_ok = [l for l in ess if l['nota'] >= 0.999]
    return dict(linhas=linhas, indice=ind, por_dim=por_dim, nivel=nivel(ind, len(ess_ok) == len(ess)), essenciais=len(ess), essenciais_ok=len(ess_ok),
                ess_falta=[l for l in ess if l['nota'] < 0.999], auto=sum(1 for l in linhas if l['origem'] == 'auto'),
                marcados=sum(1 for l in linhas if l['origem'] in ('marcacao', 'externo')), sem=sum(1 for l in linhas if l['origem'] == 'sem'),
                vencidas=sum(1 for l in linhas if l['vencida']), total=len(linhas), hoje=hoje)


# ---------- 11/12/2026: serviços externos que também atendem o critério ----------
def externos(banco, ciclo=CICLO):
    out = {}
    try:
        for x in db.todos(banco, 'SELECT * FROM pntp_externos WHERE ciclo=%s ORDER BY id', (ciclo,)):
            out.setdefault(x['criterio'], []).append(x)
    except Exception:
        pass
    return out


def validar_externo(c, nome, link, itens):
    erros = []
    link = (link or '').strip()
    if not (link.startswith('https://') or link.startswith('http://')) or not _endereco_ok(link):
        erros.append('Informe o endereço completo do serviço externo (começando com https://).')
    if not any(itens.values()):
        erros.append('Marque ao menos um item que o serviço externo cumpre.')
    elif not itens.get('disponibilidade'):
        erros.append('Sem disponibilidade, os demais itens não contam: marque a disponibilidade ou desmarque os outros.')
    if any(itens.get(i) for i in ITENS if not c['itens'][i]):
        erros.append('Há item marcado que não se aplica a este critério.')
    return erros


def gravar_externo(banco, cid, nome, link, itens, por, ciclo=CICLO, eid=None):
    from psycopg.types.json import Jsonb
    nome = ' '.join((nome or '').split())[:120]
    if eid:
        db.exe(banco, 'UPDATE pntp_externos SET nome=%s, link=%s, itens=%s, por=%s, em=now() WHERE id=%s AND ciclo=%s AND criterio=%s',
               (nome, link.strip(), Jsonb(itens), por, eid, ciclo, cid))
    else:
        db.exe(banco, 'INSERT INTO pntp_externos (ciclo, criterio, nome, link, itens, por) VALUES (%s,%s,%s,%s,%s,%s)', (ciclo, cid, nome, link.strip(), Jsonb(itens), por))


def apagar_externo(banco, cid, eid, ciclo=CICLO):
    db.exe(banco, 'DELETE FROM pntp_externos WHERE id=%s AND ciclo=%s AND criterio=%s', (eid, ciclo, cid))


def _do_externo(c, x, hoje):
    """Itens que um serviço externo cumpre; a atualidade marcada vale 30 dias, como na marcação do controle interno."""
    itens = {i: bool((x['itens'] or {}).get(i)) and c['itens'][i] for i in ITENS}
    vencida = itens.get('atualidade') and x['em'] and x['em'].date() < hoje - timedelta(days=VALIDADE_MARCACAO)
    if vencida:
        itens['atualidade'] = False
    return itens, bool(vencida)


def texto_externos(l):
    return '; '.join(f"{x['nome'] or 'Serviço externo'} ({x['link']}): " + ', '.join(NOME_ITEM[i] for i in ITENS if (x['itens'] or {}).get(i))
                     for x in l.get('externos') or [])
