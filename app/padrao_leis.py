"""Padrão remuneratório pelas leis (16/12/2026, PNTP 6.3).

Para o órgão sem folha coletada (ou que prefere a lei como fonte): o painel guarda cada cargo com a referência salarial e
a lei que a fixa; o valor de cada referência fica nas leis marcadas na Legislação como "alteração salarial" (revisão geral,
reajuste, subsídios), listadas no portal da mais recente para a mais antiga. Assim a tabela não muda a cada reajuste:
basta marcar a lei nova."""
import re
import unicodedata
from datetime import timedelta
from . import db

VINCULOS = {'efetivo': 'Efetivo', 'comissao': 'Em comissão', 'funcao': 'Função de confiança', 'politico': 'Agente político'}
_ORDEM = {k: i for i, k in enumerate(VINCULOS)}


def _sa(s):
    return unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower().strip()


def vinculo_de(s):
    t = _sa(s)
    if not t or t.startswith('efet') or t.startswith('perm'):
        return 'efetivo'
    if t.startswith('com'):
        return 'comissao'
    if t.startswith('fun') or t.startswith('fc'):
        return 'funcao'
    if t.startswith('pol') or t.startswith('agente') or t.startswith('eletivo'):
        return 'politico'
    raise ValueError(f'vínculo “{s}” não reconhecido (use efetivo, comissão, função ou político)')


def cargos(b):
    linhas = db.todos(b, '''SELECT c.*, l.tipo l_tipo, l.numero l_numero, l.ano l_ano FROM cargos_referencias c
                            LEFT JOIN legislacao l ON l.id = c.legislacao_id ORDER BY c.ordem, c.id''')
    return sorted(linhas, key=lambda x: (_ORDEM.get(x['vinculo'], 9), _sa(x['cargo'])))


def leis(b):
    return db.todos(b, '''SELECT id, tipo, numero, ano, data, ementa, pdf_url FROM legislacao WHERE alteracao_salarial
                          ORDER BY data DESC NULLS LAST, ano DESC, id DESC''')


def como_texto(b):
    return '\n'.join('; '.join([x['cargo'], x['referencia'], VINCULOS.get(x['vinculo'], x['vinculo'])] + ([x['ato']] if x['ato'] else []))
                     for x in cargos(b))


def ler(b, txt):
    """Uma linha por cargo: Cargo; Referência; Vínculo; Lei (as duas últimas são opcionais). Devolve a lista ou ValueError."""
    from . import fase8 as F
    out, vistos = [], set()
    for n, linha in enumerate((txt or '').splitlines(), 1):
        if not linha.strip():
            continue
        p = [x.strip() for x in re.split(r'[;\t]', linha)]
        p += [''] * (4 - len(p))
        cargo, ref, vin, ato = re.sub(r'\s+', ' ', p[0])[:120], p[1][:60], p[2], p[3][:120]
        if len(cargo) < 2:
            raise ValueError(f'linha {n}: escreva o nome do cargo')
        try:
            vin = vinculo_de(vin)
        except ValueError as e:
            raise ValueError(f'linha {n}: {e}')
        chave = (_sa(cargo), vin)
        if chave in vistos:
            raise ValueError(f'linha {n}: “{cargo}” repetido')
        vistos.add(chave)
        out.append(dict(cargo=cargo, referencia=ref, vinculo=vin, ato=ato, legislacao_id=F.localizar(b, re.sub(r'^\s*LC\b\.?', 'Lei Complementar', ato, flags=re.I)) if ato else None, ordem=n))
    return out


def gravar(b, linhas, autor):
    db.exe(b, 'DELETE FROM cargos_referencias')
    for x in linhas:
        db.exe(b, 'INSERT INTO cargos_referencias (cargo, referencia, vinculo, ato, legislacao_id, ordem, criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s)',
               (x['cargo'], x['referencia'], x['vinculo'], x['ato'], x['legislacao_id'], x['ordem'], autor))


def marcar(b, lid, sim):
    db.exe(b, 'UPDATE legislacao SET alteracao_salarial=%s WHERE id=%s', (bool(sim), lid))


def pntp(b, hoje):
    """PNTP 6.3 pela lei: cargos cadastrados + ao menos uma lei de alteração salarial; atual se a lei mais recente tem até 13 meses."""
    cad, ls = cargos(b), leis(b)
    if not cad:
        return None
    ult = ls[0] if ls else None
    quando = (ult or {}).get('data')
    atual = bool(ult) and (quando is None and ult['ano'] >= hoje.year - 1 or quando is not None and quando >= hoje - timedelta(days=400))
    rot = f"{ult['tipo']} {ult['numero']}/{ult['ano']}" if ult else 'nenhuma lei marcada'
    txt = f'{len(cad)} cargos com a referência salarial; valores pela {rot}' if ult else f'{len(cad)} cargos, sem lei de alteração salarial marcada'
    return dict(itens=dict(disponibilidade=bool(ult), atualidade=atual, serie=True, gravacao=True, filtro=True),
                det=f'Padrão remuneratório pela lei: {txt}.', link='/transparencia/padrao-remuneratorio',
                motivos={'disponibilidade': txt, 'atualidade': f'lei mais recente: {rot}' + ('' if atual else ' (mais de 13 meses)'),
                         'serie': 'não exigido', 'gravacao': 'CSV na página', 'filtro': 'não exigido'})
