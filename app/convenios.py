"""Convênios e parcerias (08/12/2026, PNTP 5.1 a 5.3).

Três tipos, uma aba cada no painel (Transparência → Convênios e parcerias): Recebido (5.1), Concedido (5.2) e Sem repasse
(5.3). Os recebidos também vêm das fontes públicas (coletores/convenios.py); o que o órgão corrige à mão fica em `editados` e
a coleta não sobrescreve. Ano sem convênio: declaração de inexistência (config 'convenios_declaracao' {tipo: {ano: texto}})."""
import re
from datetime import date
from . import db

TIPOS = {'recebidos': 'Recebido', 'concedidos': 'Concedido', 'sem-repasse': 'Sem repasse'}
ABA = {v: k for k, v in TIPOS.items()}
TITULO = {'Recebido': 'Convênios e transferências recebidos', 'Concedido': 'Convênios e parcerias concedidos', 'Sem repasse': 'Acordos sem repasse de recursos'}
CRITERIO = {'Recebido': '5.1', 'Concedido': '5.2', 'Sem repasse': '5.3'}
PARTE = {'Recebido': 'Concedente (quem repassa)', 'Concedido': 'Beneficiário (entidade ou ente que recebe)', 'Sem repasse': 'Partícipe (a outra parte)'}
REALIZADO = {'Recebido': 'Valor recebido até agora', 'Concedido': 'Valor repassado até agora'}
MODALIDADES = ['Convênio', 'Contrato de repasse', 'Termo de fomento', 'Termo de colaboração', 'Acordo de cooperação', 'Termo de cooperação',
               'Transferência especial', 'Transferência fundo a fundo', 'Protocolo de intenções', 'Outro']
FONTES = {'manual': 'Cadastro', 'transferegov': 'Transferegov', 'cgu': 'Portal da Transparência (CGU)', 'sp': 'Governo de SP (dados abertos)'}
# campos que a coleta preenche (e que o órgão pode corrigir: o campo corrigido passa a ser do órgão)
CAMPOS = ('numero', 'ano', 'modalidade', 'parte', 'parte_cnpj', 'objeto', 'inicio', 'fim', 'situacao', 'valor_previsto', 'contrapartida', 'valor_realizado', 'link')
VIGENTE_SQL = ("(coalesce(situacao, '') !~* 'encerr|conclu|rescind|anulad|cancelad|extint|revogad' "
               "AND (fim IS NULL OR fim >= (now() AT TIME ZONE 'America/Sao_Paulo')::date))")

def vigente(x, hoje=None):
    hoje = hoje or date.today()
    return not re.search(r'encerr|conclu|rescind|anulad|cancelad|extint|revogad', x.get('situacao') or '', re.I) and (not x.get('fim') or x['fim'] >= hoje)

def completar(b, x):
    x['aditivos'] = db.todos(b, 'SELECT * FROM convenio_aditivos WHERE convenio_id=%s ORDER BY data NULLS LAST, id', (x['id'],))
    x['ato'] = db.um(b, 'SELECT id, tipo, numero, ano, ementa, data, pdf_url FROM legislacao WHERE id=%s', (x['legislacao_id'],)) if x.get('legislacao_id') else None
    x['vigente'] = vigente(x)
    x['fonte_txt'] = FONTES.get(x['fonte'], x['fonte'])
    x['falta'] = faltas(x)
    return x

def faltas(x):
    f = []
    if not x.get('documento'):
        f.append('inteiro teor')
    if not x.get('objeto'):
        f.append('objeto')
    if not x.get('inicio') or not x.get('fim'):
        f.append('vigência')
    if x['tipo'] != 'Sem repasse' and x.get('valor_previsto') is None:
        f.append('valor previsto')
    if x['tipo'] != 'Sem repasse' and x.get('valor_realizado') is None:
        f.append(REALIZADO[x['tipo']].split(' até')[0].lower())
    if x['tipo'] == 'Sem repasse' and not x.get('obrigacoes'):
        f.append('obrigações')
    return f

def um(b, cid):
    x = db.um(b, 'SELECT * FROM convenios WHERE id=%s', (cid,))
    return completar(b, x) if x else None

def listar(b, tipo, ano=None, situacao='', so_falta=False):
    w, p = ['tipo=%s'], [tipo]
    if ano:
        w.append('(ano=%s OR (inicio IS NOT NULL AND extract(year from inicio) <= %s AND (fim IS NULL OR extract(year from fim) >= %s)))'); p += [ano, ano, ano]
    if situacao == 'vigentes':
        w.append(VIGENTE_SQL)
    elif situacao == 'encerrados':
        w.append('NOT ' + VIGENTE_SQL)
    xs = [completar(b, x) for x in db.todos(b, f"SELECT * FROM convenios WHERE {' AND '.join(w)} ORDER BY ano DESC, inicio DESC NULLS LAST, id DESC", p)]
    return [x for x in xs if x['falta']] if so_falta else xs

def declaracoes(b):
    return db.cfg(b, 'convenios_declaracao', {}) or {}

def declarar(b, tipo, ano, texto):
    d = declaracoes(b)
    d.setdefault(tipo, {})
    if texto:
        d[tipo][str(ano)] = texto
    else:
        d[tipo].pop(str(ano), None)
    db.set_cfg(b, 'convenios_declaracao', d)

def sugestoes(b, limite=20):
    """Leis da Legislação que autorizam firmar convênio, acordo ou parceria e ainda não estão ligadas a um cadastro."""
    usados = {r['legislacao_id'] for r in db.todos(b, 'SELECT legislacao_id FROM convenios WHERE legislacao_id IS NOT NULL')}
    out = []
    for l in db.todos(b, r"""SELECT id, tipo, numero, ano, ementa, data, pdf_url FROM legislacao
                             WHERE ementa ~* '(celebra|firma|assina)\w*\s+(de\s+)?(conv[eê]nio|acordo|termo\s+de\s+(fomento|colabora|coopera)|parceria)'
                             ORDER BY ano DESC NULLS LAST, id DESC LIMIT 200"""):
        if l['id'] not in usados:
            out.append(l)
        if len(out) >= limite:
            break
    return out

# ---------------- PNTP ----------------
def pntp(b, tipo, hoje):
    """5.1, 5.2 ou 5.3: há cadastro do ano (ou vigente) com os dados exigidos e o inteiro teor, ou declaração de inexistência;
    série = os três anos anteriores com cadastro ou declaração."""
    dec = declaracoes(b).get(tipo, {})
    xs = [completar(b, x) for x in db.todos(b, 'SELECT * FROM convenios WHERE tipo=%s AND publicado', (tipo,))]
    def do_ano(a):
        return [x for x in xs if x['ano'] == a or (x['inicio'] and x['inicio'].year <= a and (not x['fim'] or x['fim'].year >= a))]
    atuais = do_ano(hoje.year)
    incomp = [x for x in atuais if x['falta']]
    nome = TITULO[tipo].lower()
    if atuais:
        disp = not incomp
        disp_txt = (f"{len(atuais)} cadastro(s) de {hoje.year} ou vigentes, todos com os dados exigidos e o inteiro teor" if disp else
                    f"{len(incomp)} de {len(atuais)} cadastro(s) de {hoje.year} incompletos: " +
                    '; '.join(f"{x['numero'] or 'sem número'} (falta {', '.join(x['falta'])})" for x in incomp[:4]) + ('…' if len(incomp) > 4 else ''))
    elif dec.get(str(hoje.year)):
        disp, disp_txt = True, f"declaração de inexistência em {hoje.year}: {dec[str(hoje.year)]}"
    else:
        disp, disp_txt = False, f"nada cadastrado em {hoje.year} e sem declaração de inexistência"
    falta_ano = [a for a in range(hoje.year - 3, hoje.year) if not do_ano(a) and not dec.get(str(a))]
    mot = {'disponibilidade': disp_txt, 'atualidade': 'cadastro do ano em dia' if disp else 'complete o cadastro do ano',
           'serie': ('anos anteriores com cadastro ou declaração' if not falta_ano else f"faltam {', '.join(map(str, falta_ano))} (cadastro ou declaração de inexistência)"),
           'gravacao': 'CSV e JSON da base de convênios', 'filtro': 'filtros de ano, tipo, situação e texto'}
    det = f"{TITULO[tipo]}: {disp_txt}."
    return dict(itens=dict(disponibilidade=disp, atualidade=disp, serie=not falta_ano, gravacao=bool(xs) or disp, filtro=bool(xs) or disp),
                det=det[:1].upper() + det[1:], link='/transparencia/convenios', motivos=mot)
