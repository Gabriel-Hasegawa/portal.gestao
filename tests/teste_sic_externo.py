# e-SIC e Ouvidoria em sistema externo (09/12/2026): a página do portal continua com unidade, contatos, norma, prazos,
# procedimento e autoridades (PNTP 12.1–12.6, 14.1), só o formulário vira o botão; números do relatório informados no painel (12.7);
# página da Ouvidoria com responsável e normas. Dados FICTÍCIOS. Só contra banco de TESTE:  PYTHONPATH=. python tests/teste_sic_externo.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, atendimento as A
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'"); B = PM['banco']
hoje = config.hoje(); ANO = hoje.year
antes_sis, antes_at, antes_num = db.cfg(B, 'sistemas_terceiros', {}), db.cfg(B, 'atendimento', {}), db.cfg(B, 'atendimento_numeros', {})
adm = TestClient(app, base_url='http://pmbora.localhost'); entrar(adm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
pub = TestClient(app, base_url='http://pmbora.localhost')
db.set_cfg(B, 'atendimento_numeros', {})
dec = db.um(B, "INSERT INTO legislacao (tipo, numero, ano, data, ementa) VALUES ('Decreto','91419',2013,'2013-09-23','Dispõe sobre o acesso à informação (exemplo)') RETURNING id")['id']
ouvl = db.um(B, "INSERT INTO legislacao (tipo, numero, ano, data, ementa) VALUES ('Lei','98110',2021,'2021-10-08','Cria a Ouvidoria-Geral na Administração Direta (exemplo)') RETURNING id")['id']
db.set_cfg(B, 'atendimento', {'unidade': 'SIC — Paço Municipal (exemplo)', 'norma_legislacao_id': dec, 'autoridade1_cargo': 'Chefe imediato de quem negou (exemplo)',
                              'autoridade2_cargo': 'Comissão Mista de Reavaliação (exemplo)'})
EX_E, EX_O = 'https://esic.exemplo.test/pedido', 'https://ouvidoria.exemplo.test/nova'
db.set_cfg(B, 'sistemas_terceiros', {'esic': {'url': EX_E, 'empresa': 'Empresa Exemplo', 'nova_aba': True}, 'ouvidoria': {'url': EX_O, 'nova_aba': False}})

# ---------- 1. página do e-SIC externa mostra tudo ----------
P = '/admin/esic/pagina'
t = adm.get(P).text
checa('Prazos da norma local' in t and 'name="prazo_decisao"' in t and 'name="autoridade_monitoramento"' in t, 'painel: prazos da norma local e autoridade de monitoramento')
r = adm.post(P, data={'csrf': tok(adm, P), 'unidade': 'SIC — Paço Municipal (exemplo)', 'autoridade1_cargo': 'Chefe imediato de quem negou (exemplo)',
                      'autoridade2_cargo': 'Comissão Mista de Reavaliação (exemplo)', 'legislacao_id': str(dec), 'norma_nome': '', 'norma_url': '',
                      'autoridade_monitoramento': 'Controlador Interno (exemplo)', 'prazo_resposta': '20', 'prazo_prorrogacao': '10', 'prazo_recurso': '10', 'prazo_decisao': '99'}, follow_redirects=True)
checa('de 1 a 60' in r.text and A.conf(B)['prazo_decisao'] == 5, 'prazo fora de 1 a 60 recusado')
r = adm.post(P, data={'csrf': tok(adm, P), 'unidade': 'SIC — Paço Municipal (exemplo)', 'autoridade1_cargo': 'Chefe imediato de quem negou (exemplo)',
                      'autoridade2_cargo': 'Comissão Mista de Reavaliação (exemplo)', 'legislacao_id': str(dec), 'norma_nome': '', 'norma_url': '',
                      'autoridade_monitoramento': 'Controlador Interno (exemplo)', 'prazo_resposta': '20', 'prazo_prorrogacao': '10', 'prazo_recurso': '10', 'prazo_decisao': '10'}, follow_redirects=True)
checa('Página do e-SIC salva' in r.text and A.conf(B)['prazo_decisao'] == 10, 'prazos salvos')
t = pub.get('/e-sic').text
checa(EX_E in t and 'Acessar o e-SIC' in t and 'Empresa Exemplo' in t, 'botão para o e-SIC externo')
checa('name="tipo" value="pedido"' not in t and 'Consultar protocolo' not in t, 'sem formulário nem consulta de protocolo próprios')
checa('SIC — Paço Municipal (exemplo)' in t, '12.1: unidade na página externa')
checa(f'href="/legislacao/{dec}"' in t, '12.5: norma local na página externa')
checa('em até 20 dias, prorrogáveis por mais 10' in t and 'recorra em até 10 dias' in t and 'sai em até 10 dias' in t, '12.6: prazos da norma local')
checa('Chefe imediato de quem negou (exemplo)' in t and 'Comissão Mista de Reavaliação (exemplo)' in t and 'Procedimento:' in t, '12.6: autoridades e procedimento')
checa('Controlador Interno (exemplo)' in t, 'autoridade de monitoramento')
checa('/e-sic/estatisticas' in t and '/e-sic/informacoes-classificadas' in t and 'Base legal:' in t, 'links do relatório e das classificadas, base legal')
med = pntp_auto.medir(PM, hoje)
checa(med['12.3']['itens']['disponibilidade'] and EX_E in med['12.3']['det'], 'PNTP 12.3 com o sistema externo')
checa(med['12.4']['itens'] is None, 'PNTP 12.4 vai para conferência manual com sistema externo')
checa('decisão em 10' in med['12.6']['det'], 'PNTP 12.6 com os prazos da norma local')
checa(not med['12.7']['itens']['disponibilidade'] and 'numeros' in med['12.7']['link'], 'PNTP 12.7 pede os números do sistema externo')

# ---------- 2. números do sistema externo ----------
N = f'/admin/atendimento/numeros?s=esic&ano={ANO - 1}'
t = adm.get(N).text
checa('Números do sistema externo' in t and 'name="recebidos"' in t, 'tela dos números do e-SIC')
r = adm.post('/admin/atendimento/numeros', data={'csrf': tok(adm, N), 's': 'esic', 'ano': str(ANO - 1), 'recebidos': 'doze'}, follow_redirects=True)
checa('use só números' in r.text and not A.numeros_manuais(B, 'esic'), 'número inválido recusado')
r = adm.post('/admin/atendimento/numeros', data={'csrf': tok(adm, N), 's': 'esic', 'ano': str(ANO - 1), 'recebidos': '12', 'respondidos': '11', 'negados': '1',
                                                 'dias_medios': '7,5', 'fonte': 'relatório do sistema (exemplo)'}, follow_redirects=True)
checa('salvos' in r.text and A.numeros_manuais(B, 'esic')[str(ANO - 1)]['recebidos'] == 12, 'números salvos')
t = pub.get(f'/e-sic/estatisticas?ano={ANO - 1}').text
checa('Números informados pelo órgão' in t and 'relatório do sistema (exemplo)' in t and '<td>12</td>' in t and '7,5' in t, 'estatísticas do portal com os números informados')
c = pub.get(f'/e-sic/estatisticas?ano={ANO - 1}&formato=csv').text
checa(f'{ANO - 1},recebidos,Pedidos recebidos,12' in c, 'CSV com os números informados')
checa(pntp_auto.medir(PM, hoje)['12.7']['itens']['disponibilidade'], 'PNTP 12.7 atende com os números informados')

# ---------- 3. Ouvidoria ----------
O = '/admin/ouvidoria/pagina'
t = adm.get(O).text
checa('Página da Ouvidoria' in t and 'Lei nº 98110/2021' in t, 'painel da Ouvidoria sugere a norma da Legislação')
r = adm.post(O, data={'csrf': tok(adm, O), 'acao': 'incluir_norma', 'legislacao_id': str(ouvl)}, follow_redirects=True)
checa('Norma incluída' in r.text and A.conf(B)['ouv_normas'] == [ouvl], 'norma da Ouvidoria incluída')
r = adm.post(O, data={'csrf': tok(adm, O), 'unidade_ouvidoria': 'Ouvidoria-Geral (exemplo)', 'ouvidor': 'Ouvidor(a)-Geral, Portaria nº 1/2026 (exemplo)'}, follow_redirects=True)
checa('Página da Ouvidoria salva' in r.text, 'página da Ouvidoria salva')
t = pub.get('/ouvidoria').text
checa(EX_O in t and 'Acessar a Ouvidoria' in t and 'name="tipo" value="manifestacao"' not in t, 'Ouvidoria externa: botão, sem formulário')
checa('Ouvidoria-Geral (exemplo)' in t and 'Portaria nº 1/2026 (exemplo)' in t and f'href="/legislacao/{ouvl}"' in t, 'Ouvidoria: unidade, responsável e norma')
checa('em até 30 dias' in t and '/ouvidoria/relatorio' in t, 'Ouvidoria: prazos e relatório')
NO = f'/admin/atendimento/numeros?s=ouvidoria&ano={ANO - 1}'
adm.post('/admin/atendimento/numeros', data={'csrf': tok(adm, NO), 's': 'ouvidoria', 'ano': str(ANO - 1), 'recebidas': '30', 'respondidas': '28'}, follow_redirects=True)
t = pub.get(f'/ouvidoria/relatorio?ano={ANO - 1}').text
checa('Números informados pelo órgão' in t and '<td>30</td>' in t, 'relatório da Ouvidoria com os números informados')
checa(pub.get(f'/ouvidoria/relatorio?ano={ANO - 1}&formato=json').status_code == 200, 'JSON da Ouvidoria com números informados')
r = adm.post('/admin/atendimento/numeros', data={'csrf': tok(adm, NO), 's': 'ouvidoria', 'ano': str(ANO - 1), 'acao': 'apagar'}, follow_redirects=True)
checa(str(ANO - 1) not in A.numeros_manuais(B, 'ouvidoria'), 'números apagados')

# ---------- 4. sem sistema externo: formulário de volta ----------
db.set_cfg(B, 'sistemas_terceiros', {})
t = pub.get('/e-sic').text
checa('name="tipo" value="pedido"' in t and 'Consultar protocolo' in t and 'decisão sai em até 5 dias' in t, 'sem sistema externo: formulário e prazos da LAI')

db.set_cfg(B, 'sistemas_terceiros', antes_sis); db.set_cfg(B, 'atendimento', antes_at); db.set_cfg(B, 'atendimento_numeros', antes_num)
db.exe(B, 'DELETE FROM legislacao WHERE id = ANY(%s)', ([dec, ouvl],))
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
