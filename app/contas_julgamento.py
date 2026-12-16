"""Julgamento das contas anuais do Prefeito (16/12/2026; PNTP 11.3 e 11.4; só Prefeitura).

Um registro por exercício: parecer prévio do TCESP (processo, parecer, decisão), decreto legislativo da Câmara que julgou
as contas e a ata da sessão. O prefeito da época sai sozinho dos mandatos cadastrados (Estrutura → Prefeito e vice) pelo
exercício, ou é escolhido no cadastro. Os arquivos ficam no repositório da legislação (legis_arquivos)."""
from datetime import date
from . import db, config

RESULTADOS = {'aprovadas': 'Contas aprovadas', 'aprovadas_ressalvas': 'Contas aprovadas com ressalvas', 'rejeitadas': 'Contas rejeitadas',
              'parecer_aprovado': 'Parecer do TCESP aprovado pela Câmara', 'parecer_rejeitado': 'Parecer do TCESP rejeitado pela Câmara',
              'aguardando': 'Aguardando julgamento'}
PARECERES = {'': 'Não informado', 'favoravel': 'Favorável', 'favoravel_ressalvas': 'Favorável com ressalvas', 'desfavoravel': 'Desfavorável'}
CAMPOS = ('exercicio', 'resultado', 'tce_processo', 'tce_parecer', 'tce_data', 'tce_url', 'decreto', 'decreto_data', 'decreto_url', 'ata_url', 'obs', 'governante_id')


def _prefeitos(b):
    return db.todos(b, "SELECT id, nome, inicio, fim, foto FROM governantes WHERE cargo='prefeito'")


def prefeito_do_exercicio(prefeitos, ano):
    """Quem governou a maior parte do exercício (mandatos com sobreposição ao ano; empate: o que começou antes)."""
    ini, fim = date(ano, 1, 1), date(ano, 12, 31)
    melhor, dias = None, 0
    for p in prefeitos:
        a = max(ini, p['inicio'] or ini)
        z = min(fim, p['fim'] or fim)
        d = (z - a).days + 1
        if d > dias:
            melhor, dias = p, d
    return melhor


def listar(b):
    pref = {p['id']: p for p in _prefeitos(b)}
    xs = db.todos(b, 'SELECT * FROM contas_prefeito ORDER BY exercicio DESC')
    for x in xs:
        g = pref.get(x['governante_id']) if x['governante_id'] else prefeito_do_exercicio(pref.values(), x['exercicio'])
        x['prefeito'] = g
        x['resultado_txt'] = RESULTADOS.get(x['resultado'], x['resultado'] or '—')
        x['parecer_txt'] = PARECERES.get(x['tce_parecer'], x['tce_parecer'])
    return xs


def um(b, cid):
    return db.um(b, 'SELECT * FROM contas_prefeito WHERE id=%s', (cid,))


def por_governante(b):
    """{id do prefeito: [exercícios julgados]} para a galeria de prefeitos."""
    m = {}
    for x in listar(b):
        if x['prefeito']:
            m.setdefault(x['prefeito']['id'], []).append(x)
    for v in m.values():
        v.sort(key=lambda x: x['exercicio'])
    return m


def do_prefeito(b, g):
    """Exercícios julgados de todos os mandatos da mesma pessoa (perfil do prefeito em exercício)."""
    if not g:
        return []
    nome = (g.get('nome') or '').strip().lower()
    return sorted((x for x in listar(b) if x['prefeito'] and (x['prefeito']['id'] == g['id'] or (x['prefeito']['nome'] or '').strip().lower() == nome)),
                  key=lambda x: x['exercicio'])


def salvar(b, d, cid=None, quem=''):
    vals = [d.get(k) for k in CAMPOS]
    if cid:
        db.exe(b, 'UPDATE contas_prefeito SET ' + ', '.join(f'{k}=%s' for k in CAMPOS) + ', atualizado_em=now() WHERE id=%s', (*vals, cid))
        return cid
    return db.exe(b, f"INSERT INTO contas_prefeito ({', '.join(CAMPOS)}, criado_por) VALUES ({', '.join(['%s'] * len(CAMPOS))}, %s) RETURNING id",
                  (*vals, quem))['id']


def remover(b, cid):
    return db.exe(b, 'DELETE FROM contas_prefeito WHERE id=%s RETURNING id', (cid,))


def pntp(b, hoje=None):
    """11.4 (resultado do julgamento pela Câmara) e 11.3 (decisão do Tribunal de Contas): automáticos quando há registros."""
    hoje = hoje or config.hoje()
    xs = [x for x in listar(b) if x['resultado'] and x['resultado'] != 'aguardando']
    out = {}
    tudo = lambda v: {i: v for i in ('disponibilidade', 'atualidade', 'serie', 'gravacao', 'filtro')}
    link = '/transparencia/julgamento-das-contas'
    if xs:
        ult = xs[0]['exercicio']
        atual = ult >= hoje.year - 4  # o julgamento costuma sair 2 a 3 anos depois do exercício
        it = tudo(True); it['atualidade'] = atual; it['serie'] = len(xs) >= 3
        out['11.4'] = dict(itens=it, det=f"{len(xs)} exercício(s) julgado(s) pela Câmara, o mais recente de {ult}, com o decreto legislativo.", link=link)
        tce = [x for x in xs if x['tce_url']]
        if tce:
            it3 = tudo(True); it3['atualidade'] = tce[0]['exercicio'] >= hoje.year - 4; it3['serie'] = len(tce) >= 3
            out['11.3'] = dict(itens=it3, det=f"Parecer/decisão do TCESP publicado em {len(tce)} exercício(s).", link=link)
    return out
