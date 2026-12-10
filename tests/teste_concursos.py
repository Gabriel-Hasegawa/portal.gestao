# Concursos e seleções (PNTP 6.6 e 6.7), 09/12/2026. Dados FICTÍCIOS; o site antigo é simulado. Só contra banco de TESTE:
#   PYTHONPATH=. python tests/teste_concursos.py
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import timedelta
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app import db, config, pntp_auto, provision, concursos as CC, legis_arquivos as LA
from app.security import hash_senha
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'")
CM = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='cm-bora'")
B = PM['banco']
hoje = config.hoje(); ANO = hoje.year
provision.aplicar(B, provision.MIG_ORGAO)
if CM:
    provision.aplicar(CM['banco'], provision.MIG_ORGAO)
db.exe(B, "INSERT INTO usuarios (nome, email, perfil, senha_hash, trocar_senha) VALUES ('Editor Exemplo','ed@pmbora.localhost','editor',%s,FALSE) ON CONFLICT (email) DO NOTHING", (hash_senha('senhaforte123'),))
ed = TestClient(app, base_url='http://pmbora.localhost'); entrar(ed, 'ed@pmbora.localhost', 'senhaforte123', 'senhaforte123')
pub = TestClient(app, base_url='http://pmbora.localhost')
def limpar():
    db.exe(B, 'DELETE FROM concursos'); db.set_cfg(B, 'concursos', {}); db.set_cfg(B, 'concursos_importacao', {})
limpar()
L = '/admin/concursos'
PDF = b'%PDF-1.4\n' + b'0' * 300

# 1. vazio
med = pntp_auto.medir(PM, hoje)
checa(not med['6.6']['itens']['disponibilidade'] and not med['6.7']['itens']['disponibilidade'], 'vazio: 6.6 e 6.7 pendentes')
t = ed.get(L).text
checa('6.6 falta' in t and 'Importar do site antigo' in t, 'tela da lista')
checa('Concursos e seleções' in ed.get('/admin/').text, 'menu')
checa(pub.get('/transparencia/concursos').status_code == 200 and 'Nenhum concurso' in pub.get('/transparencia/concursos').text, 'portal vazio')
checa('/transparencia/tema/pessoal' in pub.get('/transparencia').text and '/transparencia/concursos' in pub.get('/transparencia/tema/pessoal').text, 'na Transparência, pelo assunto Pessoal (10/12/2026)')
if CM:
    checa(TestClient(app, base_url='http://cmbora.localhost').get('/transparencia/concursos').status_code == 200, 'Câmara também tem a página')

# 2. classificação e identificação
checa(CC.classificar('Edital', 'EDITAL NORMATIVO DE ABERTURA') == 'Edital de abertura', 'classifica abertura')
checa(CC.classificar('Edital', 'EDITAL DE HOMOLOGAÇÃO FINAL DE RESULTADOS') == 'Homologação', 'classifica homologação')
checa(CC.classificar('Deferimento/Indeferimento', 'EDITAL DE HOMOLOGAÇÃO DAS INSCRIÇÕES DEFERIDAS') == 'Inscrições', 'homologação das inscrições é inscrição')
checa(CC.classificar('Edital', 'Edital 012026') == 'Outro' and CC.classificar('', 'Concurso Público 01/2025', principal=True) == 'Edital de abertura', 'edital principal da publicação')
checa(CC.classificar('', 'Edital de Convocação', principal=True) == 'Convocação e nomeação', 'principal de convocação')
checa(CC.classificar('Retificação', 'EDITAL DE CLASSIFICAÇÃO PRELIMINAR - RETIFICADO') == 'Retificação', 'classifica retificação')
checa(CC.classificar('Edital de Classificação', 'Classificação definitiva') == 'Resultado e classificação', 'classifica classificação')
checa(CC.classificar('Convocação para Atribuição de Aulas', 'Edital nº 06/2026') == 'Atribuição de aulas', 'classifica atribuição')
checa(CC.classificar('Gabaritos', 'Gabarito preliminar') == 'Gabarito', 'classifica gabarito')
checa(CC.identificar({'titulo': 'RESULTADO PARCIAL - CONCURSO PUBLICO N° 001 - 2017', 'modalidade': 'Concurso Público', 'processo': '1/2017'})[:3] == ('concurso', 1, 2017), 'identifica nº 001 - 2017')
checa(CC.identificar({'titulo': 'Processo Seletivo 002/2019', 'modalidade': 'Processo Seletivo', 'processo': '1/2019'})[:3] == ('seletivo', 2, 2019), 'número do título vence o do processo')
checa(CC.identificar({'titulo': 'PROCESSO SELETIVO N° 001/2017', 'modalidade': 'Concurso Público', 'processo': '1/2017'})[:3] == ('seletivo', 1, 2017), 'título vence a modalidade')
checa(CC.identificar({'titulo': 'Concurso publico 2023', 'modalidade': 'Concurso Público', 'processo': '1/2023'})[:3] == ('concurso', 1, 2023), 'sem número no título: processo')

# 3. importação simulada
BASE = 'https://site.exemplo.gov.br'
LISTA = f'''<div class="ed_edital" id="ed10"><a href="/portal/editais/0/3/10/"><div class="ed_titulo_edital">Concurso Público 01/{ANO - 1}</div></a>
<div class="ed_atualizacao_edital sw_lato">Atualizado em: 01/03/{ANO} às 10h00</div></div>
<div class="ed_edital" id="ed11"><a href="/portal/editais/0/3/11/"><div class="ed_titulo_edital">Edital de Convocação</div></a>
<div class="ed_atualizacao_edital sw_lato">Atualizado em: 02/03/{ANO} às 10h00</div></div>
<div class="ed_edital" id="ed99"><a href="/portal/editais/0/1/99/">Pregão</a></div>'''
import itertools
CODIGO = (f'K{i}x' for i in itertools.count())
def det(tit, mod, proc, arqs, desc='', principal=False):
    a = ''.join(f'''<div class="ed_arquivo_edital " data-categoria="1"> <a href="/portal/download/concursos-anexos/{k}/" target="_blank"> <div class="ed_area_info_arquivo">
<div class="ed_data_hora_arquivo sw_lato_bold"> <span> {dt} </span> <span> 10h31 </span> </div> <div class="ed_tipo_arquivo sw_lato"> <span class="ed_descricao_tipo_arquivo"> {cat} </span> </div>
<div class="ed_nome_arquivo sw_lato"> {nome} <span class="ed_info_tamanho_arquivo"> PDF - 1 KB </span> </div></div></a></div>''' for k, dt, cat, nome in arqs)
    if principal:
        a = f'''<div class="ed_arquivo_edital" data-categoria="e"> <a href="/portal/download/concursos/{next(CODIGO)}/" target="_blank"> <div class="ed_area_info_arquivo"> <div class="ed_data_hora_arquivo sw_lato_bold"> <span> 10/01/{ANO - 1} </span> <span> </span> </div> <div class="ed_nome_arquivo sw_lato"> <strong>EDITAL</strong> <span class="ed_info_tamanho_arquivo"> PDF - 9 KB </span> </div></div></a></div>''' + a
    return f'''<html><title>Prefeitura - {tit}</title><div class="ed_titulo_edital sw_lato_bold">\n <span class="sw_leitura_audio">{tit}</span>\n<div class="x"><span>Imprimir</span></div></div>
<div class="ed_navegacao_edital" id="detalhes_edital"><div class="ed_linha_lista_detalhes"><div class="ed_nome_detalhe sw_lato_bold">Situação</div>
<div class="ed_descricao_detalhe sw_lato"><span>Aberto</span></div></div>
<div class="ed_linha_lista_detalhes"><div class="ed_nome_detalhe sw_lato_bold">Modalidade</div><div class="ed_descricao_detalhe sw_lato">{mod}</div></div>
<div class="ed_linha_lista_detalhes"><div class="ed_nome_detalhe sw_lato_bold">Nº do Processo</div><div class="ed_descricao_detalhe sw_lato">{proc}</div></div>
<div class="ed_linha_lista_detalhes"><div class="ed_nome_detalhe sw_lato_bold">Publicado em</div><div class="ed_descricao_detalhe sw_lato">10/01/{ANO - 1} às 08h00</div></div>
<div class="ed_linha_lista_detalhes"><div class="ed_nome_detalhe sw_lato_bold">Início das Inscrições</div><div class="ed_descricao_detalhe sw_lato">11/01/{ANO - 1} às 00h01</div></div>
<div class="ed_linha_lista_detalhes"><div class="ed_nome_detalhe sw_lato_bold">Fim das Inscrições</div><div class="ed_descricao_detalhe sw_lato">11/02/{ANO - 1} às 23h59</div></div>
{('<div class="ed_descricao_edital sw_vermais"><span>' + desc + '</span></div><!-- FIM DESCRIÇÃO -->') if desc else ''}</div>
<div class="ed_navegacao_edital" id="arquivos_edital">{a}</div></html>'''
PAGS = {'/portal/editais/3': LISTA,
        '/portal/editais/0/3/10/': lambda: det(f'Concurso Público 01/{ANO - 1}', f'Concurso Público nº 01/{ANO - 1}', f'1/{ANO - 1}',
                                       [                                        ('BBB', f'10/03/{ANO - 1}', 'Edital de Classificação', 'EDITAL DE CLASSIFICAÇÃO FINAL'),
                                        ('CCC', f'20/03/{ANO - 1}', 'Edital', 'EDITAL DE HOMOLOGAÇÃO')], principal=True),
        '/portal/editais/0/3/11/': det('Edital de Convocação', 'Concurso Público', f'1/{ANO - 1}', [],
                                       'A Prefeitura convoca a candidata aprovada no Concurso Público nº 01/' + str(ANO - 1) + ' (exemplo) a comparecer.')}
pedidos = []
def site(req):
    pedidos.append(req.url.path)
    p = req.url.path
    if p in PAGS:
        return httpx.Response(200, text=PAGS[p]() if callable(PAGS[p]) else PAGS[p], headers={'content-type': 'text/html; charset=utf-8'})
    if p.startswith('/portal/download/'):
        k = p.rstrip('/').rsplit('/', 1)[1]
        return httpx.Response(200, text=f'<meta http-equiv="refresh" content="0; url=/editais/{k} Homologação final.pdf">', headers={'content-type': 'text/html'})
    if p.startswith('/editais/') and p.endswith('.pdf'):  # nome com espaço e acento (o site antigo faz assim)
        return httpx.Response(200, content=PDF, headers={'content-type': 'application/pdf'})
    return httpx.Response(404)
LA.TRANSPORTE = httpx.MockTransport(site); LA.PUBLICO = lambda h: True; CC.PAUSA = 0
r = ed.post(f'{L}/importar', data={'csrf': tok(ed, L), 'url': 'http://site.exemplo.gov.br/portal/editais/3'}, follow_redirects=True)
checa('Importação não iniciada' in r.text, 'só https')
r = ed.post(f'{L}/importar', data={'csrf': tok(ed, L), 'url': BASE + '/portal/editais/3'}, follow_redirects=True)
checa('Importação na fila' in r.text, 'importação pedida')
for _ in range(5):
    CC.avancar(PM, 20)
    if CC.importacao(B).get('estado') in ('ok', 'erro'):
        break
im = CC.importacao(B)
checa(im.get('estado') == 'ok' and '1 concurso(s) e 4 ato(s)' in im.get('msg', ''), f'importação concluída: {im.get("msg")}')
checa('/portal/editais/0/1/99/' not in pedidos, 'não lê outra categoria')
xs = CC.lista(B)
checa(len(xs) == 1 and xs[0]['titulo'] == f'Concurso Público nº 01/{ANO - 1}', f'agrupado num concurso: {[x["titulo"] for x in xs]}')
x = CC.um(B, xs[0]['id'])
tipos = sorted(a['tipo'] for a in x['atos'])
checa(tipos == sorted(['Edital de abertura', 'Resultado e classificação', 'Homologação', 'Convocação e nomeação']), f'tipos dos atos: {tipos}')
checa(all(a['url'].startswith(LA.PREFIXO) for a in x['atos'] if not a['texto']) and len([a for a in x['atos'] if not a['texto']]) == 3, 'documentos copiados para o portal')
checa(x['inscricoes_fim'] and x['inscricoes_fim'].month == 2, 'datas das inscrições')
med = pntp_auto.medir(PM, hoje)
checa(all(med['6.6']['itens'].values()), f"6.6 completo: {med['6.6']['motivos']}")
checa(all(med['6.7']['itens'].values()), f"6.7 completo: {med['6.7']['motivos']}")
# reimportar: nada mudou
n = len(pedidos)
ed.post(f'{L}/importar', data={'csrf': tok(ed, L), 'url': BASE + '/portal/editais/3'})
CC.avancar(PM, 20)
im = CC.importacao(B)
checa(im.get('estado') == 'ok' and len(pedidos) == n + 1 and '0 concurso(s) e 0 ato(s)' in im.get('msg', ''), f'reimportar só lê a lista: {im.get("msg")} {pedidos[n:]}')

# reimportar relendo tudo (o código do link do edital principal muda): nada duplica
c = db.cfg(B, 'concursos_importacao'); c['vistos'] = {}; db.set_cfg(B, 'concursos_importacao', c)
ed.post(f'{L}/importar', data={'csrf': tok(ed, L), 'url': BASE + '/portal/editais/3'})
for _ in range(3):
    CC.avancar(PM, 20)
checa(db.um(B, 'SELECT count(*) n FROM concurso_atos')['n'] == 4, 'releitura não duplica atos')

# 4. portal
t = pub.get('/transparencia/concursos').text
checa(f'Concurso Público nº 01/{ANO - 1}' in t and f'/transparencia/concursos/{x["id"]}' in t, 'portal: lista')
checa(f'Concurso Público nº 01/{ANO - 1}' in pub.get(f'/transparencia/concursos?formato=csv').text, 'portal: CSV da lista')
checa('Nenhum concurso' in pub.get(f'/transparencia/concursos?ano={ANO - 1}&tipo=seletivo').text, 'portal: filtro de tipo')
t = pub.get(f'/transparencia/concursos/{x["id"]}').text
doc = next(a['url'] for a in x['atos'] if a['tipo'] == 'Edital de abertura')
checa(f'Edital: Concurso Público 01/{ANO - 1}' in t and doc in t and 'Ler o texto' in t and 'convoca a candidata' in t, 'portal: atos com documento e texto')
r = pub.get(doc)
checa(r.status_code == 200 and r.content.startswith(b'%PDF') and 'Concurso-Publico' in r.headers.get('content-disposition', ''), 'documento servido pelo portal')
checa('EDITAL DE HOMOLOGA' not in pub.get(f'/transparencia/concursos/{x["id"]}?ato=Gabarito').text, 'portal: filtro de tipo de ato')

# 5. cadastro manual
r = ed.post(f'{L}/salvar', data={'csrf': tok(ed, L), 'tipo': 'seletivo', 'titulo': f'Processo Seletivo nº 01/{ANO}', 'numero': '1', 'ano': str(ANO), 'situacao': 'Em andamento',
                                    'inscricoes_inicio': f'{ANO}-01-10T08:00', 'inscricoes_fim': f'{ANO}-01-05T08:00', 'publicado': '1'}, follow_redirects=True)
checa('Não salvo' in r.text and 'anterior ao início' in r.text, 'inscrição com fim antes do início recusada')
r = ed.post(f'{L}/salvar', data={'csrf': tok(ed, L), 'tipo': 'seletivo', 'titulo': f'Processo Seletivo nº 01/{ANO}', 'numero': '1', 'ano': str(ANO), 'situacao': 'Em andamento',
                                    'cargos': 'Professor PEB I (exemplo) - cadastro reserva', 'publicado': '1'}, follow_redirects=True)
nid = db.um(B, "SELECT id FROM concursos WHERE tipo='seletivo'")['id']
checa('Concurso salvo' in r.text, 'concurso manual salvo')
checa(not pntp_auto.medir(PM, hoje)['6.6']['itens']['disponibilidade'], f'6.6 falta: seleção de {ANO} sem edital')
r = ed.post(f'{L}/ato/salvar', data={'csrf': tok(ed, f'{L}/{nid}'), 'concurso_id': str(nid), 'tipo': 'Edital de abertura', 'titulo': 'Edital de abertura (exemplo)'}, follow_redirects=True)
checa('Ato não salvo' in r.text, 'ato sem documento nem texto recusado')
r = ed.post(f'{L}/ato/salvar', data={'csrf': tok(ed, f'{L}/{nid}'), 'concurso_id': str(nid), 'tipo': 'Edital de abertura', 'titulo': 'Edital de abertura (exemplo)', 'data': f'{ANO}-01-02T09:00'},
            files={'arquivo': ('edital.pdf', PDF, 'application/pdf')}, follow_redirects=True)
a = db.um(B, 'SELECT * FROM concurso_atos WHERE concurso_id=%s', (nid,))
checa('salvo' in r.text and a and a['url'].startswith(LA.PREFIXO) and a['tamanho'], 'ato com documento enviado')
checa(pntp_auto.medir(PM, hoje)['6.6']['itens']['disponibilidade'], '6.6 volta a atender com o edital')
r = ed.post(f'{L}/ato/salvar', data={'csrf': tok(ed, f'{L}/{nid}'), 'concurso_id': str(nid), 'tipo': 'Gabarito', 'titulo': 'Gabarito (exemplo)', 'link': BASE + '/editais/gab.pdf'}, follow_redirects=True)
checa('copiado para o portal em até 1 minuto' in r.text, 'ato por link vai para a fila')
CC.processar(PM, 10)
checa(db.um(B, "SELECT url FROM concurso_atos WHERE titulo='Gabarito (exemplo)'")['url'].startswith(LA.PREFIXO), 'link copiado pelo worker')
checa(ed.get(f'{L}/{nid}?ato={a["id"]}').status_code == 200 and 'Editar o ato' in ed.get(f'{L}/{nid}?ato={a["id"]}').text, 'tela de edição do ato')
ed.post(f'{L}/ato/apagar', data={'csrf': tok(ed, f'{L}/{nid}'), 'id': str(a['id'])})
checa(not db.um(B, 'SELECT 1 x FROM concurso_atos WHERE id=%s', (a['id'],)) and pub.get(a['url']).status_code == 404, 'ato apagado com o documento')
ed.post(f'{L}/salvar', data={'csrf': tok(ed, L), 'id': str(nid), 'tipo': 'seletivo', 'titulo': f'Processo Seletivo nº 01/{ANO}', 'ano': str(ANO), 'situacao': 'Em andamento'})
checa(pub.get(f'/transparencia/concursos/{nid}').status_code == 404, 'não publicado: fora do portal')

# 6. conferência
db.exe(B, "UPDATE concursos SET alterado_em = now() - interval '45 days'"); db.exe(B, "UPDATE concurso_atos SET criado_em = now() - interval '45 days'")
db.set_cfg(B, 'concursos', {'conferido': (hoje - timedelta(days=45)).isoformat()})
checa(not pntp_auto.medir(PM, hoje)['6.6']['itens']['atualidade'], 'conferida há 45 dias: atualidade falta')
r = ed.post(f'{L}/conferir', data={'csrf': tok(ed, L)}, follow_redirects=True)
checa('conferida hoje' in r.text and pntp_auto.medir(PM, hoje)['6.7']['itens']['atualidade'], 'A lista está em dia')
ed.post(f'{L}/apagar', data={'csrf': tok(ed, L), 'id': str(x['id'])})
checa(not CC.um(B, x['id']), 'concurso apagado')

LA.TRANSPORTE = None; LA.PUBLICO = None
limpar()
print('ERROS', erros or 'nenhum')
sys.exit(1 if erros else 0)
