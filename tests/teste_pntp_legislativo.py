# 21/12/2026: PNTP dimensão 20 medida quesito a quesito, sessões com filtros/CSV/JSON, proposições paginadas,
# verba de gabinete (20.10), busca nas seções da transparência e textos com acentuação corrompida. Só banco de TESTE.
import os, sys, re, json, csv, io
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
os.environ['DATA_SIMULADA'] = '2026-12-21'
from datetime import date, timedelta
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, legislativo as L, pntp_leg as PLG, pntp as P, pntp_onde as PO
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros, n = [], [0]
def checa(c, nome):
    n[0] += 1
    if not c: erros.append(nome)
CM = 'bd_cm_bora'
HOJE = config.hoje(); Y = HOJE.year
checa(HOJE == date(2026, 12, 21), 'data simulada')
anon = TestClient(app, base_url='http://cmbora.localhost')
cm = TestClient(app, base_url='http://cmbora.localhost')
entrar(cm, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')

# ---------- textos corrompidos ----------
MOJI = 'Foto oficial \u00e2\u20ac\u201d C\u00c3\u00a2mara Municipal de Bor\u00c3\u00a1.'
checa(L.consertar_texto(MOJI) == 'Foto oficial — Câmara Municipal de Borá.', 'consertar_texto')
checa(L.consertar_texto('Vereadora de São José — ação') == 'Vereadora de São José — ação', 'texto normal fica igual')
checa(L.consertar_texto('') == '' and L.consertar_texto(None) == '', 'texto vazio')

# ---------- cenário próprio: legislatura 99 e sessões/proposições só do teste ----------
db.exe(CM, 'DELETE FROM contas_julgamento')
db.exe(CM, 'DELETE FROM sessoes')
db.exe(CM, "INSERT INTO legislaturas (numero, anos) VALUES (99, '2025–2028') ON CONFLICT DO NOTHING")
db.exe(CM, 'DELETE FROM vereadores WHERE legislatura=99')
va = db.exe(CM, "INSERT INTO vereadores (nome, partido, legislatura, foto_url, bio) VALUES ('Ana Teste', 'AAA', 99, '/f/a.jpg', 'Professora.') RETURNING id")['id']
vb = db.exe(CM, "INSERT INTO vereadores (nome, partido, legislatura, foto_url, foto_credito, bio) VALUES ('Bia Teste', 'BBB', 99, '/f/b.jpg', %s, '') RETURNING id", (MOJI,))['id']
checa(L.legislatura_atual(CM) == 99, 'legislatura de teste é a atual')

def ses(num, dias, pauta=True, ata=False, pres=False, vot=False, sit='realizada', tipo='Ordinária'):
    d = HOJE - timedelta(days=dias)
    s = db.exe(CM, """INSERT INTO sessoes (nome, data, tipo, situacao, pauta_publicada, ata_publicada, presenca_publicada, votacao_publicada)
                      VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""", (f'Sessão {tipo} nº {num}/{d.year}', d, tipo, sit, pauta, ata, pres, vot))['id']
    if pauta:
        it = db.exe(CM, "INSERT INTO pauta_itens (sessao_id, ordem, descricao, resultado) VALUES (%s, 1, %s, %s) RETURNING id", (s, f'Item da sessão {num}', 'aprovado' if vot else None))['id']
        if vot:
            for v in (va, vb):
                db.exe(CM, "INSERT INTO votos (item_id, vereador_id, voto) VALUES (%s,%s,'sim')", (it, v))
    if pres:
        for v in (va, vb):
            db.exe(CM, "INSERT INTO presencas (sessao_id, vereador_id, situacao) VALUES (%s,%s,'presente')", (s, v))
    if ata:
        db.exe(CM, "INSERT INTO documentos (arquivo, tipo, titulo, descricao, sessao_id, bytes, enviado_por) VALUES (%s,'ata','Ata','Ata da sessão de teste',%s,10,'teste')", (f'{s:032x}.pdf', s))
    return s

s1 = ses(1, 40, ata=True, pres=True, vot=True)
s3 = ses(3, 14)
ses(1, 20, pauta=False, sit='agendada', tipo='Extraordinária')
checa(PLG.lacunas_sessoes(CM, Y) == {'Ordinária': [2]}, f'lacuna na numeração: {PLG.lacunas_sessoes(CM, Y)}')
R = PLG.pntp20(CM, HOJE)
checa(set(R) == {f'20.{i}' for i in range(1, 12)}, 'onze critérios')
r4 = R['20.4']
checa(r4['itens']['gravacao'] and r4['itens']['filtro'], '20.4 gravação e filtro (CSV/JSON e filtros na página)')
checa(not r4['itens']['disponibilidade'] and '1 sessão(ões) faltando' in r4['motivos']['disponibilidade'], f"20.4 não superestima: {r4['motivos']['disponibilidade']}")
checa('Ordinária de 2026 nº 2' in r4['det'], '20.4 diz qual sessão falta')
checa(not R['20.1']['itens']['disponibilidade'] and 'biografia de 1' in R['20.1']['motivos']['disponibilidade'], f"20.1 motivo: {R['20.1']['motivos']}")
r6 = R['20.6']
checa(not r6['itens']['disponibilidade'] and not r6['itens']['atualidade'], '20.6 parcial: só uma sessão com ata e presença')
checa('passada(s) ainda como agendada' in r6['det'], f"20.6 aponta sessão passada sem registro: {r6['det']}")
checa(R['20.7']['itens']['disponibilidade'] and R['20.7']['itens']['gravacao'], f"20.7 votação publicada: {R['20.7']['motivos']}")
checa(not R['20.9']['itens']['disponibilidade'], '20.9 sem vídeo')
ses(2, 28)
db.exe(CM, "UPDATE sessoes SET situacao='cancelada' WHERE tipo='Extraordinária'")
R = PLG.pntp20(CM, HOJE)
checa(R['20.4']['itens']['disponibilidade'] and R['20.4']['itens']['atualidade'], f"20.4 completo com a sessão nº 2: {R['20.4']['motivos']}")
sit = {c: s for c, _, s, _, _ in L.pntp(CM, HOJE)}
checa(len(sit) == 11 and sit['20.4'] == 'atendido' and sit['20.6'] == 'parcial', f'resumo antigo coerente: {sit}')

# ---------- 20.10: diárias não contam; verba de gabinete ----------
db.exe(CM, "INSERT INTO diarias_legislativo (chave, fonte, ano, beneficiario, inicio, valor) VALUES ('t-pntp-1','cadastro',%s,'Fulano',%s,100) ON CONFLICT (chave) DO NOTHING", (Y, HOJE))
db.set_cfg(CM, 'verba_parlamentar', {})
r10 = PLG.pntp20(CM, HOJE)['20.10']
checa(not any(r10['itens'].values()) and 'Diárias não contam' in r10['det'], f'20.10 não conta diárias: {r10}')
checa(sit['20.10'] == 'pendente', '20.10 pendente no resumo')
t = cm.get('/admin/diarias').text
checa('id="verba"' in t and 'Verba de gabinete' in t, 'tela da verba no painel (Diárias)')
c = tok(cm, '/admin/diarias')
r = cm.post('/admin/diarias', data={'csrf': c, 'acao': 'verba', 'situacao': 'nao_paga', 'fundamento': 'curto'}, follow_redirects=True)
checa('Diga o fundamento' in r.text, 'recusa declaração sem fundamento')
c = tok(cm, '/admin/diarias')
r = cm.post('/admin/diarias', data={'csrf': c, 'acao': 'verba', 'situacao': 'paga', 'fundamento': 'Cota parlamentar mensal.'}, follow_redirects=True)
checa('Informe a norma' in r.text, 'verba paga exige norma e valores')
c = tok(cm, '/admin/diarias')
r = cm.post('/admin/diarias', data={'csrf': c, 'acao': 'verba', 'situacao': 'nao_paga', 'fundamento': 'Os vereadores recebem apenas o subsídio fixado em resolução.', 'desde': '2020'}, follow_redirects=True)
checa('Verba de gabinete registrada' in r.text, 'declaração salva')
r10 = PLG.pntp20(CM, HOJE)['20.10']
checa(all(r10['itens'].values()), f'20.10 atendido pela declaração: {r10}')
v = anon.get('/vereadores').text
checa('id="verba"' in v and 'não paga verba indenizatória' in v and 'desde 2020' in v, 'declaração no portal (Vereadores)')
c = tok(cm, '/admin/diarias')
cm.post('/admin/diarias', data={'csrf': c, 'acao': 'verba', 'situacao': 'paga', 'fundamento': '', 'norma': 'Resolução nº 9/2024', 'norma_url': '/legislacao/1', 'valores_url': 'https://exemplo.gov.br/cota'})
r10 = PLG.pntp20(CM, HOJE)['20.10']
checa(r10['itens'] is None and 'Resolução nº 9/2024' in r10['dica'], 'verba paga: confere e marca (dica com a norma)')
v = anon.get('/vereadores').text
checa('Resolução nº 9/2024' in v and 'https://exemplo.gov.br/cota' in v, 'norma e valores no portal')
c = tok(cm, '/admin/diarias')
r = cm.post('/admin/diarias', data={'csrf': c, 'acao': 'verba', 'situacao': 'paga', 'norma': 'X', 'valores_url': 'javascript:alert(1)'}, follow_redirects=True)
checa('endereços completos' in r.text, 'recusa link inválido')
o = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE banco=%s", (CM,))
av = {l['c']['id']: l for l in P.avaliar(o, HOJE)['linhas']}
checa(av['20.10']['origem'] in ('auto', 'sem') and av['20.4']['nota'] == 1 and av['20.6']['itens']['gravacao'] and not av['20.6']['itens']['disponibilidade'], f"avaliação usa a medida por quesito: 20.4={av['20.4']['nota']} 20.6={av['20.6']['itens']}")
checa(av['20.6']['motivos'].get('disponibilidade'), 'motivos por quesito na avaliação')
ond = PO.onde('20.10', 'legislativo')
checa(ond['links'] and ond['links'][0][0] == '/admin/diarias', 'onde preencher o 20.10')

# ---------- 20.8: decretos de julgamento na Legislação ----------
db.exe(CM, "INSERT INTO legislacao (origem, tipo, numero, ano, data, ementa) VALUES ('cadastro', 'Decreto Legislativo', '777', %s, %s, 'Dispõe sobre aprovação do Parecer do Tribunal de Contas do Estado de São Paulo, contas de 2024.')", (Y, HOJE - timedelta(days=30)))
r8 = PLG.pntp20(CM, HOJE)['20.8']
checa(len(PLG.decretos_contas(CM)) >= 1, 'decreto de contas reconhecido')
checa(r8['itens']['atualidade'] and not r8['itens']['disponibilidade'] and 'falta o teor' in r8['motivos']['disponibilidade'], f'20.8 com decreto e sem teor: {r8}')

# ---------- proposições: paginação, situações e link do 20.2 ----------
db.exe(CM, 'DELETE FROM proposicoes WHERE ano=2099')
for i in range(1, 61):
    s = 'Aprovado' if i <= 20 else 'Aprovada' if i <= 30 else ('Encaminhada ao Presidente' if i <= 33 else 'Encaminhada ao presidente' if i == 34 else 'Em tramitação')
    db.exe(CM, "INSERT INTO proposicoes (tipo, numero, ano, autor, ementa, situacao) VALUES ('Indicação', %s, 2099, 'Ana Teste', %s, %s)", (i, f'Indicação de teste {i}', s))
p1 = anon.get('/proposicoes?ano=2099').text
checa('<strong>60</strong> proposição(ões)' in p1 and 'Página 1 de 2' in p1 and 'pagina=2' in p1, 'paginação das proposições')
p2 = anon.get('/proposicoes?ano=2099&pagina=2').text
checa('Página 2 de 2' in p2 and 'Indicação de teste 10' in p2 and 'Indicação de teste 60' not in p2, 'segunda página com as mais antigas')
pa = anon.get('/proposicoes?ano=2099&situacao=Aprovad').text
checa('<strong>30</strong> proposição(ões)' in pa, 'link do 20.2 pega Aprovada e Aprovado')
from app.portal_leg import situacoes_prop
sp = situacoes_prop(CM)
checa(len(sp) == len({x.lower() for x in sp}), f'situações sem repetir maiúsculas: {sp}')
pp = anon.get('/proposicoes?ano=2099&situacao=Encaminhada ao presidente').text
checa('<strong>4</strong> proposição(ões)' in pp, 'filtro de situação sem diferença de maiúsculas')

# ---------- migração 105: textos corrompidos e situações ----------
sql = (Path(__file__).resolve().parent.parent / 'app' / 'migrations' / '105_orgao_textos_legislativo.sql').read_text(encoding='utf-8')
with db.conn(CM) as cx:
    cx.execute(sql)
checa(db.um(CM, 'SELECT foto_credito FROM vereadores WHERE id=%s', (vb,))['foto_credito'] == 'Foto oficial — Câmara Municipal de Borá.', 'migração conserta o crédito da foto')
checa(db.um(CM, 'SELECT bio FROM vereadores WHERE id=%s', (va,))['bio'] == 'Professora.', 'migração não mexe no texto certo')
checa(db.um(CM, "SELECT count(*) n FROM proposicoes WHERE situacao='Encaminhada ao presidente'")['n'] == 0, 'situação unificada (grafia mais usada)')
checa(db.um(CM, "SELECT count(*) n FROM proposicoes WHERE ano=2099 AND situacao='Encaminhada ao Presidente'")['n'] == 4, 'as 4 com a grafia mais usada')
with db.conn(CM) as cx:
    cx.execute(sql)  # idempotente
checa(db.um(CM, 'SELECT foto_credito FROM vereadores WHERE id=%s', (vb,))['foto_credito'] == 'Foto oficial — Câmara Municipal de Borá.', 'migração idempotente')
c = tok(cm, f'/admin/vereadores/{vb}')
cm.post(f'/admin/vereadores/{vb}', data={'csrf': c, 'partido': 'BBB', 'bio': 'Bio com C\u00c3\u00a2mara', 'foto_credito': MOJI})
x = db.um(CM, 'SELECT bio, foto_credito FROM vereadores WHERE id=%s', (vb,))
checa(x['bio'] == 'Bio com Câmara' and x['foto_credito'] == 'Foto oficial — Câmara Municipal de Borá.', f'painel conserta texto colado corrompido: {x}')

# ---------- sessões: filtros, CSV e JSON ----------
t = anon.get(f'/sessoes?ano={Y}&tipo=Ordinária').text
checa('<strong>3</strong> sessão(ões) com esses filtros' in t and 'Extraordinária nº 1' not in t, f'filtro por ano e tipo')
checa(f'/sessoes.csv?ano={Y}&amp;tipo=Ordin' in t and '/sessoes.json?' in t, 'links de CSV e JSON com os filtros')
t = anon.get('/sessoes?ano=1999').text
checa('Nenhuma sessão com esses filtros' in t, 'filtro sem resultado')
r = anon.get(f'/sessoes.csv?ano={Y}')
linhas = list(csv.DictReader(io.StringIO(r.content.decode('utf-8-sig'))))
checa(r.status_code == 200 and 'text/csv' in r.headers['content-type'] and len(linhas) == 4 and 'pauta_publicada' in linhas[0], f'CSV das sessões ({len(linhas)})')
j = anon.get(f'/sessoes.json?ano={Y}&tipo=Ordinária').json()
por = {s['id']: s for s in j['sessoes']}
checa(len(j['sessoes']) == 3 and j['filtros'] == {'ano': str(Y), 'tipo': 'Ordinária'}, 'JSON com filtros')
checa(por[s1]['presenca'] and por[s1]['pauta'][0]['votos'] and por[s1]['atas'], 'JSON com presença, votos e ata publicados')
checa('presenca' not in por[s3] and por[s3]['pauta'][0]['votos'] == [] and por[s3]['pauta'][0]['resultado'] is None, 'JSON não mostra o que não foi publicado')
checa(anon.get('/sessoes.json').headers.get('access-control-allow-origin') == '*', 'JSON aberto (CORS)')

# ---------- busca: seções da transparência ----------
b = anon.get('/busca?q=diarias').text
checa('Seções da transparência' in b and '/transparencia/diarias-camara' in b, 'busca acha a seção de diárias da transparência')
b = anon.get('/busca?q=licitacoes').text
checa('/transparencia/licitacoes' in b, 'busca acha a seção de licitações')

db.exe(CM, 'DELETE FROM proposicoes WHERE ano=2099')
db.exe(CM, "DELETE FROM diarias_legislativo WHERE chave='t-pntp-1'")
print(f'=== teste_pntp_legislativo {n[0]} verificações · ERROS {erros}')
