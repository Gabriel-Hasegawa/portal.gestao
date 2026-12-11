# Saúde (11/12/2026, PNTP 18.1, 18.2 e 18.5): DigiSUS Gestor, CNES e estoque BNAFAR. Sem rede: respostas de exemplo. Só banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE.')
from datetime import date, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, config, pntp as P
from app.coletores import saude as S
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = 'bd_pm_bora'
hoje = config.hoje(); Y = hoje.year
anon = TestClient(app, base_url='http://pmbora.localhost')
o = next(x for x in orgaos.todos() if x['banco'] == PM)
rotas = {getattr(x, 'path', '') for x in app.routes}

# leitura das respostas (sem rede)
checa(S.fases('<option value="2">2022 a 2025</option><option value="9" >2026 a 2029</option>') == {2: (2022, 2025), 9: (2026, 2029)}, 'fases da tela do DigiSUS')
checa(S.fases('<html></html>') == S.FASES_PADRAO, 'fases padrão sem a tela')
U_ = 'https://digisusgmp.saude.gov.br/storage/x.pdf'
d = {'nu_anoinicio_gestao': '2026', 'nu_anofim_gestao': '2029', 'projetos': [
    {'co_seq_projeto': 1, 'nu_ano_exercicio': 2026, 'tipo': {'ds_projeto_tipo': 'Plano de Saúde'}, 'status_ocorrencia': {'ds_projeto_status': 'Aprovado'},
     'documentos_vigentes': [{'co_seq_documento': 10, 'ds_descricao': 'Plano de Saúde', 'dt_emissao': '2026-03-01 10:00:00', 'ds_url_download_documento': U_},
                             {'co_seq_documento': 11, 'ds_descricao': 'Aprovar', 'dt_emissao': '2026-03-02', 'ds_url_download_documento': 'http://outro.test/x'}]},
    {'co_seq_projeto': 2, 'nu_ano_exercicio': 2026, 'tipo': {'ds_projeto_tipo': 'RAG'}, 'status_ocorrencia': {'ds_projeto_status': 'Não Iniciado'}, 'documentos_vigentes': []}]}
ls = S.instrumentos(d)
checa(len(ls) == 2 and ls[0]['ano_fim'] == 2029 and ls[0]['periodo'] == '2026 a 2029' and ls[0]['url'] == U_, 'instrumentos: plano com o período e só links do DigiSUS')
checa(ls[1]['tipo'] == 'Relatório Anual de Gestão (RAG)' and ls[1]['url'] == '' and ls[1]['situacao'] == 'Não Iniciado', 'instrumento sem documento aparece com a situação')
checa(S.instrumentos({'erro': 1}) == [] and S.instrumentos(None) == [], 'resposta vazia')
es = S.estoque_linhas([{'codigo_cnes': 1, 'codigo_catmat': 'BR1', 'quantidade_estoque': 10, 'data_posicao_estoque': '2026-12-10', 'data_validade': '2027-05-01', 'descricao_produto': 'DIPIRONA', 'nome_fantasia': 'FARMACIA'},
                       {'codigo_cnes': 1, 'codigo_catmat': 'BR1', 'quantidade_estoque': 5, 'data_posicao_estoque': '2026-12-10', 'data_validade': '2027-01-01', 'descricao_produto': 'DIPIRONA', 'nome_fantasia': 'FARMACIA'}])
checa(len(es) == 1 and es[0]['quantidade'] == 15 and es[0]['validade'] == date(2027, 1, 1), 'estoque: soma dos lotes e validade mais próxima')
un = S.unidades([{'codigo_cnes': 2048604, 'nome_fantasia': 'CENTRO DE SAUDE', 'codigo_tipo_unidade': 2, 'endereco_estabelecimento': 'RUA A', 'numero_estabelecimento': '1', 'codigo_cep_estabelecimento': '19740011',
                   'descricao_turno_atendimento': 'MANHA E TARDE', 'descricao_esfera_administrativa': 'MUNICIPAL'}], {2: 'CENTRO DE SAUDE/UNIDADE BASICA'}, '350720')
checa(un[0]['url'].endswith('coUnidade=3507202048604') and 'CEP 19740-011' in un[0]['endereco'], 'unidade do CNES com a ficha')
checa(S.coletar(dict(o, tipo='legislativo'), {}) [0][2] == 0, 'Câmara: não se aplica')

# páginas e PNTP com dados de exemplo
for t in ('saude_instrumentos', 'saude_unidades', 'saude_estoque'):
    db.exe(PM, f'DELETE FROM {t}')
ins = 'INSERT INTO saude_instrumentos (chave, ano, ano_fim, periodo, tipo, ordem, documento, situacao, data, url) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)'
rag_ult = Y - 1 if hoje.month >= 4 else Y - 2
db.exe(PM, ins, ('t:plano', Y, Y + 3, f'{Y} a {Y + 3}', 'Plano de Saúde', 1, 'Plano de Saúde', 'Aprovado', hoje, U_))
db.exe(PM, ins, ('t:pas', Y, Y, '', 'Programação Anual de Saúde (PAS)', 2, 'Extrato do sistema', 'Aprovado', hoje, U_))
for a in range(rag_ult - 2, rag_ult + 1):
    db.exe(PM, ins, (f't:rag{a}', a, a, '', 'Relatório Anual de Gestão (RAG)', 6, 'Relatório Anual de Gestão', 'Aprovado', hoje - timedelta(days=10), U_))
db.exe(PM, "INSERT INTO saude_unidades (chave, ano, cnes, nome, tipo, esfera, endereco, telefone, turno, url) VALUES ('t:u', %s, '2048604', 'Centro De Saude De Bora', 'Centro de saude', 'Municipal', 'Rua Joao Merci, 150', '(18) 3367-1114', 'Manhã e tarde', 'https://cnes.datasus.gov.br/x')", (Y,))
t = anon.get('/transparencia/saude-planejamento').text
checa('Planejamento da saúde' in t and 'Abrir PDF' in t and f'href="{U_}"' in t and 'Relatório Anual de Gestão (RAG)' in t, 'página do planejamento com o PDF')
checa(anon.get('/transparencia/saude-planejamento.csv').status_code == 200 and anon.get('/dados/saude-planejamento.json').status_code == 200, 'CSV e JSON do planejamento')
t = anon.get('/transparencia/saude-unidades').text
checa('Centro De Saude De Bora' in t and 'Ficha no CNES' in t and 'Manhã e tarde' in t, 'página das unidades')
t = anon.get('/transparencia/saude-estoque').text
checa('Estoque de medicamentos' in t and 'ainda não envia a posição do estoque' in t, 'estoque vazio: aviso pronto')
checa('Saúde' in anon.get('/transparencia').text, 'tema Saúde na central')
av = {l['c']['id']: l for l in P.avaliar(o, rotas=rotas)['linhas']}
l = av.get('18.1')
checa(l and l['origem'] == 'auto' and all(l['itens'][i] for i in ('disponibilidade', 'atualidade', 'serie', 'filtro')), '18.1 automático e atendido')
checa(av.get('18.5') and av['18.5']['origem'] != 'auto', '18.5 sem estoque: não automático')
db.exe(PM, "INSERT INTO saude_estoque (chave, ano, posicao, cnes, unidade, catmat, produto, programa, quantidade, validade) VALUES ('t:e', %s, %s, '1', 'Farmacia Municipal', 'BR1', 'DIPIRONA 500 MG', 'Básico', 1500, %s)", (Y, hoje, hoje + timedelta(days=200)))
t = anon.get('/transparencia/saude-estoque').text
checa('DIPIRONA 500 MG' in t and 'ainda não envia' not in t, 'estoque com dados')
l = {x['c']['id']: x for x in P.avaliar(o, rotas=rotas)['linhas']}['18.5']
checa(l['origem'] == 'auto' and l['itens']['disponibilidade'] and l['itens']['atualidade'], '18.5 com estoque: automático')
adm = TestClient(app, base_url='http://pmbora.localhost')
entrar(adm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
checa('/transparencia/saude-planejamento' in adm.get('/admin/pntp/onde').text, 'onde atende: endereço do 18.1')
# perfil da unidade (11/12/2026): a Secretaria de Saúde publica as consultas no perfil
from apoio import tok
from app import estrutura as E_
db.exe(PM, "DELETE FROM secretarias WHERE nome='Secretaria de Saúde (teste consultas)'")
sid_ = db.um(PM, "INSERT INTO secretarias (nome, sigla) VALUES ('Secretaria de Saúde (teste consultas)', 'SSTC') RETURNING id")['id']
E_.garantir_slugs(PM)
un = db.um(PM, 'SELECT id, slug FROM secretarias WHERE id=%s', (sid_,))
UA = f"/admin/estrutura/{un['id']}"
r = adm.get(UA + '?aba=consultas')
checa('Dados das consultas' in r.text and 'name="c_saude-planejamento"' in r.text and 'name="c_saude-estoque"' in r.text, 'aba de consultas na unidade')
r = adm.post(UA, data={'csrf': tok(adm, UA + '?aba=consultas'), 'acao': 'consultas', 'c_saude-planejamento': '1', 'c_saude-estoque': '1', 'c_inexistente': '1'}, follow_redirects=True)
checa('2 consulta(s) publicada(s)' in r.text, 'consultas salvas (só as disponíveis)')
p = anon.get(f"/estrutura/{un['slug']}").text
checa('Planejamento da saúde' in p and 'href="/transparencia/saude-planejamento"' in p and 'Abrir PDF' in p and 'DIPIRONA 500 MG' in p and 'Unidades e serviços de saúde' not in p, 'perfil mostra as consultas escolhidas')
db.exe(PM, "UPDATE secretarias SET consultas='[]' WHERE id=%s", (un['id'],))
checa('Planejamento da saúde' not in anon.get(f"/estrutura/{un['slug']}").text, 'sem consultas, perfil sem a seção')
db.exe(PM, 'DELETE FROM secretarias WHERE id=%s', (sid_,))
for t in ('saude_instrumentos', 'saude_unidades', 'saude_estoque'):
    db.exe(PM, f"DELETE FROM {t} WHERE chave LIKE 't:%%'")
print('ERROS', erros or 'nenhum')
