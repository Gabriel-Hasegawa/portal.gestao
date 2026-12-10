# Renúncia de receitas (PNTP 16.1 a 16.4), 09/12/2026. Dados FICTÍCIOS. Só contra banco de TESTE:  PYTHONPATH=. python tests/teste_renuncias.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import timedelta
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, provision, renuncias as RN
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
provision.aplicar(B, provision.MIG_ORGAO)  # migração idempotente
db.exe(B, "INSERT INTO usuarios (nome, email, perfil, senha_hash, trocar_senha) VALUES ('Editor Exemplo','ed@pmbora.localhost','editor',%s,FALSE) ON CONFLICT (email) DO NOTHING", (hash_senha('senhaforte123'),))
ed = TestClient(app, base_url='http://pmbora.localhost'); entrar(ed, 'ed@pmbora.localhost', 'senhaforte123', 'senhaforte123')
pub = TestClient(app, base_url='http://pmbora.localhost')
cm = TestClient(app, base_url='http://cmbora.localhost')
db.set_cfg(B, 'renuncias', {})
db.exe(B, 'DELETE FROM renuncias'); db.exe(B, 'DELETE FROM incentivos_cultura')
L = '/admin/renuncias'

# 1. sem nada
med = pntp_auto.medir(PM, hoje)
checa(not any(med[k]['itens']['disponibilidade'] for k in ('16.1', '16.2', '16.3', '16.4')), 'sem cadastro: 16.1 a 16.4 pendentes')
t = ed.get(L).text
checa('16.1 falta' in t and 'Ano sem renúncia de receita' in t and f'name="ano_{ANO}"' in t, 'tela: situação e declaração por ano')
checa('Renúncia de receitas' in ed.get('/admin/').text, 'menu Renúncia de receitas na Prefeitura')
checa(pub.get('/transparencia/renuncia-de-receitas').status_code == 200 and 'Nenhuma renúncia de receita cadastrada' in pub.get('/transparencia/renuncia-de-receitas').text, 'portal: página vazia honesta')
checa(cm.get('/transparencia/renuncia-de-receitas').status_code == 404, 'Câmara não tem a página')
checa('/transparencia/renuncia-de-receitas' in pub.get('/transparencia').text + pub.get('/transparencia/tema/receitas').text, 'na Transparência (cartão ou assunto Receitas)')

# 2. declaração de inexistência
r = ed.post('/admin/renuncias/declarar', data={'csrf': tok(ed, L), 'aba': 'desoneracoes', f'ano_{ANO}': '1', 'texto': 'Conforme o relatório do sistema contábil (exemplo).'}, follow_redirects=True)
checa(f'Declaração publicada para {ANO}' in r.text, 'declaração publicada')
t = pub.get('/transparencia/renuncia-de-receitas').text
checa('Declaração de inexistência' in t and 'não concedeu renúncia de receita' in t and 'relatório do sistema contábil (exemplo)' in t, 'portal mostra a declaração do ano')
checa('declaracao_de_inexistencia' in pub.get(f'/transparencia/renuncia-de-receitas?ano={ANO}&formato=csv&parte=desoneracoes').text, 'CSV traz a declaração')
med = pntp_auto.medir(PM, hoje)
checa(all(med[k]['itens']['disponibilidade'] and med[k]['itens']['atualidade'] for k in ('16.1', '16.2', '16.3')) and not med['16.2']['itens']['serie'] and med['16.1']['itens']['serie'], f"declaração: 16.1 a 16.3 disponíveis; série do 16.2 falta: {med['16.2']['itens']}")
checa(not med['16.4']['itens']['disponibilidade'], '16.4 é separado (incentivos)')
ed.post('/admin/renuncias/declarar', data={'csrf': tok(ed, L), 'aba': 'desoneracoes', f'ano_{ANO - 1}': '1', f'ano_{ANO - 2}': '1', f'ano_{ANO - 3}': '1'})
checa(all(pntp_auto.medir(PM, hoje)['16.2']['itens'].values()), '16.2 completo com a série declarada')
r = ed.post('/admin/renuncias/declarar', data={'csrf': tok(ed, L), 'aba': 'incentivos', f'ano_{ANO}': '1', f'ano_{ANO - 1}': '1', f'ano_{ANO - 2}': '1', f'ano_{ANO - 3}': '1'}, follow_redirects=True)
checa(all(pntp_auto.medir(PM, hoje)['16.4']['itens'].values()) and 'não aprovou projeto de incentivo' in pub.get('/transparencia/renuncia-de-receitas').text, '16.4 pela declaração; portal mostra')

# 3. cadastro de desoneração tira a declaração do ano; campos que faltam
lid = db.um(B, "INSERT INTO legislacao (tipo, numero, ano, data, ementa) VALUES ('Lei Complementar','10',2015,'2015-03-01','Institui o Código Tributário (exemplo)') RETURNING id")['id']
r = ed.post('/admin/renuncias/salvar', data={'csrf': tok(ed, L), 'aba': 'desoneracoes', 'ano': str(ANO), 'tributo': 'IPTU', 'especie': 'Isenção', 'beneficio': 'Isenção de IPTU para aposentados (exemplo)',
                                              'legislacao_id': str(lid), 'previsto': '12.000,00', 'bn_0': 'Aposentados de baixa renda (exemplo, 40 imóveis)', 'bv_0': '11.500,00'}, follow_redirects=True)
checa('Cadastro salvo' in r.text and f'declaração de inexistência de {ANO} foi retirada' in r.text and str(ANO) not in RN.declaracoes(B, 'desoneracoes'), 'cadastro retira a declaração do ano')
med = pntp_auto.medir(PM, hoje)
checa(med['16.1']['itens']['disponibilidade'] and med['16.3']['itens']['disponibilidade'] and not med['16.2']['itens']['disponibilidade'], f"sem realizado: 16.2 falta, 16.1 e 16.3 ok: {med['16.2']['det']}")
x = RN.desoneracoes(B, ANO)[0]
r = ed.post('/admin/renuncias/salvar', data={'csrf': tok(ed, L), 'aba': 'desoneracoes', 'id': str(x['id']), 'ano': str(ANO), 'tributo': 'IPTU', 'especie': 'Isenção', 'beneficio': x['beneficio'],
                                              'legislacao_id': str(lid), 'previsto': '12.000,00', 'realizado': '11.500,00', 'bn_0': 'Aposentados de baixa renda (exemplo, 40 imóveis)', 'bv_0': '11.500,00',
                                              'bn_1': 'Associação Exemplo', 'bd_1': '12.345.678/0001-95', 'bn_2': 'Pessoa Exemplo', 'bd_2': '123.456.789-09', 'bv_2': '300'}, follow_redirects=True)
x = RN.desoneracoes(B, ANO)[0]
checa(len(x['beneficiarios']) == 3 and not x['falta'], f'alteração com três beneficiários: {x["falta"]}')
med = pntp_auto.medir(PM, hoje)
checa(all(med[k]['itens']['disponibilidade'] for k in ('16.1', '16.2', '16.3')), '16.1 a 16.3 atendidos pelo cadastro')
t = pub.get('/transparencia/renuncia-de-receitas').text
checa('Isenção de IPTU para aposentados (exemplo)' in t and f'href="/legislacao/{lid}"' in t and 'Lei Complementar nº 10/2015' in t, 'portal: benefício com a lei')
checa('12.345.678/0001-95' in t and '***.456.789-**' in t and '123.456.789-09' not in t, 'CNPJ inteiro, CPF mascarado')
checa('Previsto e realizado por tributo e espécie' in t, 'portal: totais por espécie')
csv = pub.get(f'/transparencia/renuncia-de-receitas?ano={ANO}&formato=csv&parte=beneficiarios').text
checa('Associação Exemplo' in csv and '123.456.789-09' not in csv, 'CSV dos beneficiários sem CPF completo')
r = ed.post('/admin/renuncias/salvar', data={'csrf': tok(ed, L), 'aba': 'desoneracoes', 'ano': str(ANO), 'beneficio': 'Teste', 'previsto': 'abc'}, follow_redirects=True)
checa('valor inválido' in r.text and len(RN.desoneracoes(B, ANO)) == 1, 'valor inválido recusado')
r = ed.post('/admin/renuncias/declarar', data={'csrf': tok(ed, L), 'aba': 'desoneracoes', f'ano_{ANO}': '1'}, follow_redirects=True)
checa('não cabe nesse ano' in r.text, 'ano com cadastro não aceita declaração')
t = pub.get(f'/transparencia/renuncia-de-receitas?ano={ANO - 1}').text
checa('Declaração de inexistência' in t and 'Isenção de IPTU' not in t, 'ano anterior: declaração, sem o cadastro de hoje')

# 4. incentivo à cultura
ed.post('/admin/renuncias/salvar', data={'csrf': tok(ed, L), 'aba': 'incentivos', 'ano': str(ANO), 'area': 'Esporte', 'projeto': 'Escolinha de futebol (exemplo)', 'beneficiario': 'Clube Exemplo', 'valor_aprovado': '5.000,00'})
t = pub.get('/transparencia/renuncia-de-receitas').text
checa('Escolinha de futebol (exemplo)' in t and 'não aprovou projeto de incentivo' not in t, 'portal: projeto no lugar da declaração')
checa(pntp_auto.medir(PM, hoje)['16.4']['itens']['disponibilidade'], '16.4 pelo cadastro')

# 5. conferência
c = db.cfg(B, 'renuncias', {})
velho = (hoje - timedelta(days=45)).isoformat()
for k in c:
    c[k]['conferido'] = velho
    for d in (c[k].get('decl') or {}).values():
        d['em'] = velho
db.set_cfg(B, 'renuncias', c)
db.exe(B, "UPDATE renuncias SET alterado_em = now() - interval '45 days'")
checa(not pntp_auto.medir(PM, hoje)['16.2']['itens']['atualidade'], 'conferida há 45 dias: atualidade falta')
r = ed.post('/admin/renuncias/conferir', data={'csrf': tok(ed, L), 'aba': 'desoneracoes'}, follow_redirects=True)
checa('conferida hoje' in r.text and pntp_auto.medir(PM, hoje)['16.2']['itens']['atualidade'], '“A lista está em dia” renova a atualidade')
checa(ed.get('/admin/renuncias/desoneracoes/novo').status_code == 200 and 'data-ato-busca' in ed.get('/admin/renuncias/incentivos/novo').text, 'telas de cadastro abrem')

db.set_cfg(B, 'renuncias', {})
db.exe(B, 'DELETE FROM renuncias'); db.exe(B, 'DELETE FROM incentivos_cultura')
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
