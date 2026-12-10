# Pedido de 08/12/2026 (PNTP 5.1 a 5.3): Convênios e parcerias no painel (abas Recebidos, Concedidos e Sem repasse), coleta
# dos recebidos no Transferegov, no Governo de SP e na CGU (APIs simuladas), página pública e autoavaliação. Dados FICTÍCIOS.
# Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import date
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, convenios as CV
from app.coletores import convenios as CC
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B, CM = 'bd_pm_bora', 'bd_cm_bora'
hoje = config.hoje(); ANO = hoje.year
for b in (B, CM):
    db.exe(b, 'DELETE FROM convenios')
    db.set_cfg(b, 'convenios_declaracao', {})

# ---------- coleta (Transferegov, Governo de SP, CGU) ----------
def tg(fonte, url, params):
    if url.endswith('fundoafundo/plano_acao'):
        return [{'id_plano_acao': 900001, 'codigo_plano_acao': 'FAF-TESTE-1', 'data_inicio_vigencia_plano_acao': f'{ANO - 1}-04-15', 'data_fim_vigencia_plano_acao': f'{ANO + 2}-12-31',
                 'situacao_plano_acao': 'AUTORIZADO', 'valor_total_repasse_plano_acao': 117781.16, 'valor_recursos_proprios_plano_acao': 0, 'nome_orgao_repassador_plano_acao': 'Ministério Ficticio',
                 'cnpj_orgao_repassador_plano_acao': '00000000000191', 'cnpj_ente_recebedor_plano_acao': '44544906000142', 'objetivos_plano_acao': 'Objetivo teste'}]
    if url.endswith('fundoafundo/termo_adesao'):
        return [{'id_plano_acao': 900001, 'objeto_termo_adesao': 'Repasse teste da cultura', 'data_assinatura_termo_adesao': f'{ANO - 1}-04-10'}]
    if url.endswith('plano_acao_especial'):
        checa(params.get('cnpj_beneficiario_plano_acao') == 'eq.44544906000142', f'especiais pelo CNPJ vindo do fundo a fundo: {params}')
        return [{'id_plano_acao': 900002, 'codigo_plano_acao': 'ESP-TESTE-2', 'ano_plano_acao': ANO, 'situacao_plano_acao': 'CIENTE', 'nome_parlamentar_emenda_plano_acao': 'Deputada Ficticia',
                 'valor_custeio_plano_acao': 0, 'valor_investimento_plano_acao': 100000}]
    if url.endswith('executor_especial'):
        return [{'id_plano_acao': 900002, 'objeto_executor': 'Recapeamento teste'}]
    if url.endswith('plano_trabalho_especial'):
        return [{'id_plano_acao': 900002, 'situacao_plano_trabalho': 'EM_EXECUCAO', 'data_inicio_execucao_plano_trabalho': f'{ANO}-02-01T00:00:00', 'data_fim_execucao_plano_trabalho': f'{ANO + 1}-02-01T00:00:00'}]
    return []
CSV_SP = ('﻿Demanda;Portfólio;Nome da Obra;Demandante;Data de criação da demanda;Data da última tramitação;Origem;Origem da Demanda;Valor do estado;Valor da demanda;Ano;Processo;Escritório Regional;Data de Assinatura;Convênio;Solicitação de Aditamento Pendente\n'
          f'99001;PRAÇA;Reforma da Praça Teste;PREFEITURA MUNICIPAL DE BORA;01/01/{ANO-2} 10:00;01/01/{ANO-1} 10:00;SGRI;Demanda;R$ 350.000,00;R$ 380.407,86;{ANO-2};SGRI-PRC-TESTE;ER Marília;28/12/{ANO-2};999262/{ANO-2};Não\n'
          f'99002;PRAÇA;Obra de outro município;PREFEITURA MUNICIPAL DE BORACEIA;01/01/{ANO-2} 10:00;01/01/{ANO-1} 10:00;SGRI;Demanda;R$ 1,00;R$ 1,00;{ANO-2};X;ER;28/12/{ANO-2};1/{ANO-2};Não\n').encode('utf-8')
o_tg, o_sp, o_ibge = CC.buscar, CC.baixar_sp, CC.cadastro.consultar_ibge
CC.buscar, CC.baixar_sp = tg, (lambda: CSV_SP)
CC.cadastro.consultar_ibge = lambda c: {'municipio': 'Borá', 'uf': 'SP'}
try:
    pm_o = db.um('plataforma', 'SELECT * FROM orgaos WHERE banco=%s', (B,))
    res = CC.coletar(pm_o, {'ibge': '3507209', 'sp': True}, hoje)
    checa(all(ok for _, ok, *_ in res) and len(res) == 2, f'coleta sem a chave da CGU: {res}')
    X = {x['chave']: x for x in db.todos(B, 'SELECT * FROM convenios')}
    checa(set(X) == {'tg:faf:900001', 'tg:esp:900002', 'sp:99001'}, f'recebidos coletados (sem Boraceia): {sorted(X)}')
    f = X.get('tg:faf:900001') or {}
    checa(f.get('tipo') == 'Recebido' and f.get('objeto') == 'Objetivo teste' and f.get('parte') == 'Ministério Ficticio' and float(f.get('valor_previsto') or 0) == 117781.16, f'fundo a fundo: {f}')
    e = X.get('tg:esp:900002') or {}
    checa(e.get('objeto') == 'Recapeamento teste' and 'Deputada Ficticia' in e.get('parte', '') and e.get('fim') == date(ANO + 1, 2, 1), f'transferência especial: {e}')
    s = X.get('sp:99001') or {}
    checa(s.get('numero') == f'999262/{ANO-2}' and float(s.get('valor_previsto') or 0) == 350000 and float(s.get('contrapartida') or 0) == 30407.86, f'convênio do Estado: {s}')
    rc = CC.coletar(db.um('plataforma', 'SELECT * FROM orgaos WHERE banco=%s', (CM,)), {'ibge': '3507209'}, hoje)
    checa(not db.um(CM, 'SELECT 1 x FROM convenios'), f'Câmara não coleta: {rc}')
    # CGU com chave (API simulada)
    o_pg = CC.pagina_cgu
    CC.pagina_cgu = lambda chave, ibge, pag: (200, [{'id': 77, 'dimConvenio': {'numero': '912345', 'objeto': 'Convênio federal teste'}, 'dataInicioVigencia': f'01/03/{ANO}',
                                                       'dataFinalVigencia': f'31/12/{ANO + 1}', 'situacao': 'EM EXECUÇÃO', 'valor': 500000.0, 'valorLiberado': 250000.0,
                                                       'orgao': {'nome': 'Ministério Teste'}}] if pag == 1 else [])
    r = CC.cgu(B, {'ibge': '3507209'}, 'chave-falsa')
    CC.pagina_cgu = o_pg
    g = db.um(B, "SELECT * FROM convenios WHERE chave='cgu:77'")
    checa(r[1] and g and float(g['valor_realizado']) == 250000 and g['link'].endswith('/convenios/77'), f'CGU: {r} {g}')
finally:
    CC.buscar, CC.baixar_sp, CC.cadastro.consultar_ibge = o_tg, o_sp, o_ibge

# ---------- painel ----------
pm = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
t = pm.get('/admin/convenios/recebidos')
checa(t.status_code == 200 and all(f'/admin/convenios/{a}"' in t.text for a in CV.TIPOS) and 'FAF-TESTE-1' in t.text and 'Transferegov' in t.text, f'aba Recebidos ({t.status_code})')
checa('Chave da API do Portal da Transparência' in t.text and 'inteiro teor' in t.text, 'Recebidos: fontes e o que falta')
checa(pm.get('/admin/convenios/concedidos').status_code == 200 and pm.get('/admin/convenios/sem-repasse').status_code == 200, 'abas Concedidos e Sem repasse')
c = tok(pm, '/admin/convenios/recebidos')
fid = X['tg:faf:900001']['id']
r = pm.post('/admin/convenios/salvar', data={'csrf': c, 'aba': 'recebidos', 'id': fid, 'numero': 'FAF-TESTE-1', 'ano': ANO - 1, 'modalidade': 'Transferência fundo a fundo',
            'parte': 'Ministério Ficticio', 'parte_cnpj': '00000000000191', 'objeto': 'Objeto corrigido pela Prefeitura', 'inicio': f'{ANO - 1}-04-15', 'fim': f'{ANO + 2}-12-31',
            'situacao': 'AUTORIZADO', 'valor_previsto': '117.781,16', 'contrapartida': '0,00', 'valor_realizado': '50.000,00', 'publicado': '1'},
            files={'documento_arquivo': ('termo.pdf', b'%PDF-1.4 termo de adesao teste', 'application/pdf')})
x = CV.um(B, fid)
checa(x and x['objeto'] == 'Objeto corrigido pela Prefeitura' and set(x['editados']) == {'objeto', 'valor_realizado'} and x['documento'].startswith('/legislacao/arquivo/'), f"correção de registro coletado: {x and x['editados']}")
CC.buscar = tg
try:
    CC.transferegov(B, {'ibge': '3507209'})
finally:
    CC.buscar = o_tg
checa(CV.um(B, fid)['objeto'] == 'Objeto corrigido pela Prefeitura', 'a coleta não desfaz a correção')
r = pm.post('/admin/convenios/apagar', data={'csrf': c, 'id': fid})
checa(CV.um(B, fid) and 'Publicar no portal' in r.text, 'registro coletado não se apaga (desmarca a publicação)')
# concedido manual
r = pm.post('/admin/convenios/salvar', data={'csrf': c, 'aba': 'concedidos', 'numero': '', 'ano': ANO, 'parte': 'APAE Teste', 'objeto': 'x'})
checa('número' in r.text and not db.um(B, "SELECT 1 x FROM convenios WHERE tipo='Concedido'"), 'concedido sem número não salva')
r = pm.post('/admin/convenios/salvar', data={'csrf': c, 'aba': 'concedidos', 'numero': '3/' + str(ANO), 'ano': ANO, 'modalidade': 'Termo de fomento', 'parte': 'APAE Teste',
            'objeto': 'Atendimento educacional especializado', 'inicio': f'{ANO}-01-10', 'fim': f'{ANO}-12-31', 'valor_previsto': '120.000,00', 'valor_realizado': '90.000,00',
            'documento_link': 'https://exemplo.invalid/termo3.pdf', 'adt_numero': '1º Termo Aditivo', 'adt_data': f'{ANO}-06-01', 'adt_descricao': 'Acrescenta R$ 10 mil',
            'publicado': '1'}, files={'adt_arquivo': ('aditivo.pdf', b'%PDF-1.4 aditivo teste', 'application/pdf')})
k = db.um(B, "SELECT * FROM convenios WHERE tipo='Concedido'")
ad = db.todos(B, 'SELECT * FROM convenio_aditivos WHERE convenio_id=%s', (k['id'],)) if k else []
checa(k and float(k['valor_previsto']) == 120000 and len(ad) == 1 and ad[0]['documento'].startswith('/legislacao/arquivo/'), f'concedido com aditivo: {k} {ad}')
# declarações (sem repasse): ano corrente e três anteriores
for a in range(ANO - 3, ANO + 1):
    pm.post('/admin/convenios/declarar', data={'csrf': c, 'aba': 'sem-repasse', 'ano': a})
checa(len(CV.declaracoes(B).get('Sem repasse', {})) == 4, 'declarações de inexistência')

# ---------- portal ----------
pt = TestClient(app, base_url='http://pmbora.localhost')
t = pt.get('/transparencia/convenios?situacao=todas')
checa(t.status_code == 200 and 'APAE Teste' in t.text and 'Reforma da Praça Teste' in t.text and 'Base legal:' in t.text, f'página pública ({t.status_code})')
checa('/convenio/' in t.text, 'link para a página do convênio')
checa('href="/transparencia/convenios"' in pt.get('/transparencia').text + pt.get('/transparencia/tema/repasses').text, 'na Transparência (cartão ou assunto Repasses)')
d = pt.get(f"/convenio/{k['id']}")
checa(d.status_code == 200 and 'Atendimento educacional especializado' in d.text and '1º Termo Aditivo' in d.text and 'termo3.pdf' in d.text, f'página do convênio ({d.status_code})')
checa(pt.get(ad[0]['documento']).status_code == 200 if ad else False, 'documento do aditivo servido')
checa(pt.get(x['documento']).status_code == 200, 'inteiro teor servido')
csvr = pt.get('/transparencia/convenios.csv?situacao=todas')
checa(csvr.status_code == 200 and 'APAE Teste' in csvr.text, 'CSV')
db.exe(B, "UPDATE convenios SET publicado=FALSE WHERE chave='sp:99001'")
sid = db.um(B, "SELECT id FROM convenios WHERE chave='sp:99001'")['id']
checa(pt.get(f'/convenio/{sid}').status_code == 404 and 'Reforma da Praça Teste' not in pt.get('/transparencia/convenios?situacao=todas').text, 'oculto não aparece')

# ---------- autoavaliação ----------
R = pntp_auto.medir(pm_o, hoje, rotas={'/_p/busca'})
checa(not R['5.1']['itens']['disponibilidade'] and 'inteiro teor' in R['5.1']['motivos']['disponibilidade'], f"5.1 aponta o que falta: {R['5.1']['motivos']}")
checa(R['5.2']['itens']['disponibilidade'] and not R['5.2']['itens']['serie'], f"5.2 do ano ok, série incompleta: {R['5.2']}")
checa(all(R['5.3']['itens'].values()), f"5.3 pelas declarações: {R['5.3']}")
t = pm.get('/admin/pntp').text
checa('/admin/convenios/recebidos' in t and '/admin/convenios/sem-repasse' in t, 'autoavaliação leva ao lugar de cadastrar')
# Câmara
cm = TestClient(app, base_url='http://cmbora.localhost')
entrar(cm, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
t = cm.get('/admin/convenios/recebidos')
checa(t.status_code == 200 and 'Chave da API do Portal da Transparência' not in t.text, f'Câmara: abas sem as fontes ({t.status_code})')
for b in (B, CM):
    db.exe(b, 'DELETE FROM convenios')
    db.set_cfg(b, 'convenios_declaracao', {})
print('ERROS', erros or 'nenhum')
