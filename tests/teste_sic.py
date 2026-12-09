# Página do e-SIC (PNTP 12.1, 12.5, 12.6) e rol anual das informações classificadas com declaração de inexistência
# (12.8, 12.9), 09/12/2026. Dados FICTÍCIOS. Só contra banco de TESTE:  PYTHONPATH=. python tests/teste_sic.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import date, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, atendimento as A, sic as SIC
from app.security import hash_senha
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'")
B = PM['banco']
hoje = config.hoje(); ANO = hoje.year
db.exe(B, "INSERT INTO usuarios (nome, email, perfil, senha_hash, trocar_senha) VALUES ('Ouvidora Exemplo','ouv@pmbora.localhost','ouvidoria',%s,FALSE) ON CONFLICT (email) DO NOTHING", (hash_senha('senhaforte123'),))
db.exe(B, "INSERT INTO usuarios (nome, email, perfil, senha_hash, trocar_senha) VALUES ('Editor Exemplo','ed@pmbora.localhost','editor',%s,FALSE) ON CONFLICT (email) DO NOTHING", (hash_senha('senhaforte123'),))
def cli(email=None):
    c = TestClient(app, base_url='http://pmbora.localhost')
    if email:
        entrar(c, email, 'senhaforte123', 'senhaforte123')
    return c
ouv, ed, pub = cli('ouv@pmbora.localhost'), cli('ed@pmbora.localhost'), cli()
P = '/admin/esic/pagina'
CL = '/admin/atendimento/classificadas'
db.set_cfg(B, 'atendimento', {})
db.exe(B, 'DELETE FROM info_classificadas')

# ---------- 1. sem nada: 12.1, 12.5, 12.6, 12.8, 12.9 pendentes; a tela aponta o que falta ----------
med = pntp_auto.medir(PM, hoje)
checa(not any(med[k]['itens']['disponibilidade'] for k in ('12.1', '12.5', '12.6', '12.8', '12.9')), 'sem configuração: 12.1, 12.5, 12.6, 12.8 e 12.9 pendentes')
checa(med['12.1']['link'] == P and med['12.5']['link'] == P, 'PNTP aponta para a Página do e-SIC')
checa(ed.get(P).status_code == 403, 'editor não mexe na página do e-SIC')
t = ouv.get(P).text
checa('12.1 falta' in t and '12.5 falta' in t and '12.6 falta' in t, 'tela: situação de cada critério')
checa('Página do e-SIC' in ouv.get('/admin/esic').text, 'aba Página do e-SIC no e-SIC')
checa('Página do e-SIC' not in ouv.get('/admin/ouvidoria').text, 'aba só no e-SIC, não na Ouvidoria')
checa('name="unidade"' not in ouv.get('/admin/atendimento/configuracao?s=esic').text, 'configuração do e-SIC não repete os campos da página')

# ---------- 2. sugestão da norma pela Legislação, vínculo com um clique ----------
lid = db.um(B, "INSERT INTO legislacao (tipo, numero, ano, data, ementa) VALUES ('Decreto','1419',2013,'2013-05-10','Dispõe sobre o acesso à informação previsto no inciso XXXIII do art. 5º da Constituição (exemplo)') RETURNING id")['id']
db.exe(B, "INSERT INTO legislacao (tipo, numero, ano, data, ementa) VALUES ('Lei','99',2020,'2020-01-10','Dispõe sobre a poda de árvores (exemplo)')")
sug = SIC.sugestoes_norma(B)
checa([s['id'] for s in sug] == [lid], f'sugestão só do ato sobre acesso à informação: {sug}')
t = ouv.get(P).text
checa('Sugestão para a norma local da LAI' in t and 'Decreto nº 1419/2013' in t and 'data-ato-busca' in t, 'tela mostra a sugestão e a busca do ato')
r = ouv.post(P, data={'csrf': tok(ouv, P), 'acao': 'usar_norma', 'legislacao_id': str(lid)}, follow_redirects=True)
checa('Norma vinculada' in r.text and A.conf(B)['norma_legislacao_id'] == lid, 'norma vinculada com um clique')
checa('Sugestão para a norma' not in r.text and '12.5 atende' in r.text, 'vinculada: sem sugestão, 12.5 atende')
t = pub.get('/e-sic').text
checa(f'href="/legislacao/{lid}"' in t and 'Decreto nº 1419/2013' in t, 'página do e-SIC leva à norma na Legislação')

# ---------- 3. unidade e autoridades ----------
r = ouv.post(P, data={'csrf': tok(ouv, P), 'unidade': 'SIC — Secretaria de Administração (exemplo)', 'autoridade1_cargo': 'Secretário(a) de Administração (exemplo)',
                      'autoridade2_cargo': 'Prefeito(a) (exemplo)', 'legislacao_id': str(lid), 'norma_nome': '', 'norma_url': ''}, follow_redirects=True)
checa('Página do e-SIC salva' in r.text and '12.1 atende' in r.text and '12.6 atende' in r.text, 'unidade e autoridades salvas')
c = A.conf(B)
checa(c['unidade'].startswith('SIC') and c['norma_legislacao_id'] == lid and c['autoridade2_cargo'] == 'Prefeito(a) (exemplo)', 'gravado na configuração do atendimento')
r = ouv.post(P, data={'csrf': tok(ouv, P), 'unidade': 'x', 'norma_url': 'ftp://exemplo', 'legislacao_id': ''}, follow_redirects=True)
checa('precisa começar com https://' in r.text and A.conf(B)['unidade'].startswith('SIC'), 'endereço da norma inválido recusado sem gravar')
t = pub.get('/e-sic').text
checa('SIC — Secretaria de Administração (exemplo)' in t and 'Prefeito(a) (exemplo)' in t, 'página do e-SIC mostra unidade e autoridades')
med = pntp_auto.medir(PM, hoje)
checa(all(med[k]['itens']['disponibilidade'] for k in ('12.1', '12.5', '12.6')), 'PNTP 12.1, 12.5 e 12.6 atendidos')
# norma escrita à mão, sem ato: continua valendo
r = ouv.post(P, data={'csrf': tok(ouv, P), 'unidade': c['unidade'], 'autoridade1_cargo': c['autoridade1_cargo'], 'legislacao_id': '', 'norma_nome': 'Decreto de exemplo nº 0/2026', 'norma_url': 'https://pmbora.localhost/legislacao/0'}, follow_redirects=True)
checa(SIC.norma(B)[0] == 'Decreto de exemplo nº 0/2026' and pntp_auto.medir(PM, hoje)['12.5']['itens']['disponibilidade'], 'norma escrita à mão também atende')
ouv.post(P, data={'csrf': tok(ouv, P), 'unidade': c['unidade'], 'autoridade1_cargo': c['autoridade1_cargo'], 'legislacao_id': str(lid), 'norma_nome': '', 'norma_url': ''})

# ---------- 4. classificadas: declaração por ano, aviso no portal, série e conferência ----------
t = ouv.get(CL).text
checa('12.8 e 12.9 falta' in t and 'Ano sem informação classificada' in t and f'name="ano_{ANO}"' in t, 'tela: situação, declaração por ano')
r = ouv.post('/admin/esic/classificadas/declarar', data={'csrf': tok(ouv, CL)}, follow_redirects=True)
checa('Marque pelo menos um ano' in r.text, 'declaração sem ano recusada')
r = ouv.post('/admin/esic/classificadas/declarar', data={'csrf': tok(ouv, CL), f'ano_{ANO}': '1', 'texto': 'Conforme levantamento da comissão (exemplo).'}, follow_redirects=True)
checa(f'Declaração publicada para {ANO}' in r.text and str(ANO) in SIC.declaracoes(B), 'declaração do ano corrente publicada')
med = pntp_auto.medir(PM, hoje)
m8, m9 = med['12.8']['itens'], med['12.9']['itens']
checa(m8['disponibilidade'] and m8['atualidade'] and m9['disponibilidade'] and not m8['serie'], f'12.8/12.9 disponíveis e atuais; série ainda falta: {m8}')
t = pub.get('/e-sic/informacoes-classificadas').text
checa('Declaração do órgão' in t and 'não possui informação classificada' in t and 'Conforme levantamento da comissão' in t, 'portal: declaração do período')
checa('não houve informação desclassificada nos últimos 12 meses' in t, 'portal: aviso de que não houve desclassificação')
t = pub.get(f'/e-sic/informacoes-classificadas?ano={ANO - 1}').text
checa('Declaração do órgão' not in t and f'Nenhuma informação classificada cadastrada para {ANO - 1}' in t, 'ano sem declaração: sem aviso falso')
csv = pub.get(f'/e-sic/informacoes-classificadas?ano={ANO}&formato=csv').text
checa('declaracao_de_inexistencia' in csv, 'CSV do ano declarado traz a declaração')
ouv.post('/admin/esic/classificadas/declarar', data={'csrf': tok(ouv, CL), f'ano_{ANO - 1}': '1', f'ano_{ANO - 2}': '1', f'ano_{ANO - 3}': '1'})
med = pntp_auto.medir(PM, hoje)
checa(all(med['12.8']['itens'].values()) and all(med['12.9']['itens'].values()), f"com os três anos anteriores declarados, 12.8 e 12.9 completos: {med['12.8']['itens']}")
checa('Declaração do órgão' in pub.get(f'/e-sic/informacoes-classificadas?ano={ANO - 2}').text, 'portal: declaração de ano anterior')
# conferência vencida
c = A.conf(B); velho = (hoje - timedelta(days=45)).isoformat()
c['classificadas_conferido'] = velho
for d in c['classificadas_decl'].values():
    d['em'] = velho
db.set_cfg(B, 'atendimento', c)
checa(not pntp_auto.medir(PM, hoje)['12.8']['itens']['atualidade'], 'rol conferido há 45 dias: atualidade falta')
r = ouv.post('/admin/esic/classificadas/conferir', data={'csrf': tok(ouv, CL)}, follow_redirects=True)
checa('conferido hoje' in r.text and pntp_auto.medir(PM, hoje)['12.8']['itens']['atualidade'], '“O rol está em dia” renova a atualidade')

# ---------- 5. cadastro de classificada tira a declaração do ano; ano com rol não aceita declaração ----------
r = ouv.post(CL, data={'csrf': tok(ouv, CL), 'grau': 'reservado', 'assunto': 'Plano de exemplo', 'fundamento': 'LAI, art. 23, VIII (exemplo)', 'classificada_em': date(ANO, 1, 15).isoformat()}, follow_redirects=True)
checa('Informação classificada gravada' in r.text and str(ANO) not in SIC.declaracoes(B) and str(ANO - 1) in SIC.declaracoes(B), 'classificada cadastrada: declaração do ano retirada, a dos outros anos fica')
r = ouv.post('/admin/esic/classificadas/declarar', data={'csrf': tok(ouv, CL), f'ano_{ANO}': '1'}, follow_redirects=True)
checa('não cabe nesse ano' in r.text and str(ANO) not in SIC.declaracoes(B), 'ano com classificada não aceita declaração')
t = pub.get('/e-sic/informacoes-classificadas').text
checa('Plano de exemplo' in t and 'Declaração do órgão' not in t and 'não houve informação desclassificada nos últimos 12 meses' in t, 'portal: rol do ano e aviso de nenhuma desclassificação')
checa(pntp_auto.medir(PM, hoje)['12.8']['itens']['disponibilidade'], '12.8 atendido pelo rol')
ci = db.um(B, "SELECT id FROM info_classificadas WHERE assunto='Plano de exemplo'")['id']
ouv.post(CL, data={'csrf': tok(ouv, CL), 'id': str(ci), 'acao': 'desclassificar', 'motivo': 'Fim da necessidade (exemplo)'})
t = pub.get('/e-sic/informacoes-classificadas').text
checa('Fim da necessidade (exemplo)' in t, 'desclassificada aparece nos últimos 12 meses')
t = pub.get(f'/e-sic/informacoes-classificadas?ano={ANO - 1}').text
checa('Plano de exemplo' not in t and 'Declaração do órgão' in t, 'ano anterior continua com a declaração')
r = ouv.post('/admin/esic/classificadas/declarar', data={'csrf': tok(ouv, CL), 'ano': str(ANO - 3), 'retirar': '1'}, follow_redirects=True)
checa(str(ANO - 3) not in SIC.declaracoes(B) and not pntp_auto.medir(PM, hoje)['12.8']['itens']['serie'], 'declaração retirada: série volta a faltar')

# ---------- 6. declaração antiga ("desde" uma data) continua valendo ----------
db.exe(B, 'DELETE FROM info_classificadas')
db.set_cfg(B, 'atendimento', {'sem_classificadas': date(ANO - 1, 6, 1).isoformat()})
d = SIC.declaracoes(B)
checa(set(d) == {str(ANO - 1), str(ANO)}, f'declaração antiga vale do ano dela até hoje: {d}')
checa('Declaração do órgão' in pub.get('/e-sic/informacoes-classificadas').text, 'portal: declaração antiga ainda aparece')
db.set_cfg(B, 'atendimento', {})

print('ERROS:', len(erros))
for e in erros:
    print(' -', e)
sys.exit(1 if erros else 0)
