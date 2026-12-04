# Pedido de 04/12/2026: cadastrar atos da Legislação no painel (Diário de terceiros), guardar os documentos no repositório
# do portal (link do ato = o do portal; origem só registrada), baixar os documentos na importação e página do ato melhorada.
# Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app import db, legis_arquivos as LA
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
PM = 'bd_pm_bora'
O = {'slug': 'pm-bora', 'banco': PM}
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n' + b'x' * 3000
pedidos = []
def site(req):
    pedidos.append(str(req.url))
    if req.url.path == '/lei10.pdf':
        return httpx.Response(200, content=PDF, headers={'content-type': 'application/pdf'})
    if req.url.path == '/volta':
        return httpx.Response(302, headers={'location': 'https://acervo.exemplo.test/lei10.pdf'})
    if req.url.path == '/portal/download/legislacao/GRoxox/':
        return httpx.Response(200, content=b'<meta http-equiv="refresh" content="0; url=/publicos/lei_10.pdf">', headers={'content-type': 'text/html; charset=utf-8'})
    if req.url.path == '/publicos/lei_10.pdf':
        return httpx.Response(200, content=PDF, headers={'content-type': 'application/pdf'})
    if req.url.path == '/pagina':
        return httpx.Response(200, content=b'<html><body>Pagina</body></html>', headers={'content-type': 'text/html'})
    if req.url.path == '/interno':
        return httpx.Response(302, headers={'location': 'https://intranet.exemplo.test/x.pdf'})
    return httpx.Response(404)
LA.TRANSPORTE = httpx.MockTransport(site)
LA.PUBLICO = lambda h: h != 'intranet.exemplo.test'

t = pm.get('/admin/legislacao').text
checa('Cadastrar ato' in t and 'href="/admin/legislacao"' in pm.get('/admin/').text, 'tela e item do menu')
N = '/admin/legislacao/novo'
# cadastro com PDF enviado
r = pm.post('/admin/legislacao/salvar', data={'csrf': tok(pm, N), 'tipo': 'Lei', 'numero': '1.500', 'ano': '2025', 'data': '2025-03-10',
            'ementa': 'Dispõe sobre a coleta seletiva no município.', 'texto': 'Art. 1º Fica instituída a coleta seletiva.\nArt. 2º Esta lei entra em vigor na data da publicação.'},
            files={'arquivo': ('lei1500.pdf', PDF, 'application/pdf')}, follow_redirects=True)
x = db.um(PM, "SELECT * FROM legislacao WHERE tipo='Lei' AND numero='1500' AND ano=2025")
checa(x and x['origem'] == 'cadastro' and 'cadastrado e publicado' in r.text, 'cadastro manual')
checa(x and LA.local(x['pdf_url']) and x['arquivo_tamanho'] == len(PDF), 'PDF guardado no repositório')
arq = x['pdf_url'] if x else '/x'
f = anon.get(arq)
checa(f.status_code == 200 and f.content == PDF and f.headers['content-type'] == 'application/pdf' and 'inline' in f.headers.get('content-disposition', ''), 'arquivo servido pelo portal')
checa('attachment' in anon.get(arq + '?baixar=1').headers.get('content-disposition', ''), 'baixar = attachment')
checa(anon.get('/legislacao/arquivo/' + 'a' * 32 + '.pdf').status_code == 404 and anon.get('/legislacao/arquivo/..%2Fx.pdf').status_code == 404, 'arquivo solto ou caminho estranho: 404')
# duplicado e relação
r = pm.post('/admin/legislacao/salvar', data={'csrf': tok(pm, N), 'tipo': 'Lei', 'numero': '1500', 'ano': '2025', 'ementa': 'Outra coisa qualquer'}, follow_redirects=True)
checa('já está na Legislação' in r.text, 'duplicado recusado')
r = pm.post('/admin/legislacao/salvar', data={'csrf': tok(pm, N), 'tipo': 'Decreto', 'numero': '20', 'ano': '2025', 'ementa': 'Regulamenta a coleta seletiva.',
            'relacoes': 'revoga: Lei 999/2001'}, follow_redirects=True)
checa('não está na Legislação' in r.text, 'relação com ato inexistente recusada')
r = pm.post('/admin/legislacao/salvar', data={'csrf': tok(pm, N), 'tipo': 'Decreto', 'numero': '20', 'ano': '2025', 'ementa': 'Regulamenta a coleta seletiva.',
            'relacoes': 'regulamenta: Lei 1500/2025', 'link': 'https://acervo.exemplo.test/volta', 'baixar_link': '1'}, follow_redirects=True)
d = db.um(PM, "SELECT * FROM legislacao WHERE tipo='Decreto' AND numero='20' AND ano=2025")
checa(d and LA.local(d['pdf_url']) and d['link_origem'] == 'https://acervo.exemplo.test/volta' and not d['baixar'], 'link do cadastro baixado (com redirecionamento)')
# página do ato
h = anon.get(f"/legislacao/{x['id']}").text
checa('class="ato-leg"' in h and 'Documento oficial' in h and f'href="{arq}?baixar=1"' in h and 'Cadastro da Prefeitura' in h, 'página do ato: documento no portal')
checa('class="ato-art"' in h and 'Em vigor' in h and 'class="ato-rel"' in h and 'Decreto' in h, 'página do ato: artigos e relações')
# link para endereço interno: não baixa, fica o link e o erro
r = pm.post('/admin/legislacao/salvar', data={'csrf': tok(pm, N), 'tipo': 'Portaria', 'numero': '7', 'ano': '2024', 'ementa': 'Nomeia comissão.',
            'link': 'https://acervo.exemplo.test/interno', 'baixar_link': '1'}, follow_redirects=True)
p = db.um(PM, "SELECT * FROM legislacao WHERE tipo='Portaria' AND numero='7'")
checa(p and p['pdf_url'] == 'https://acervo.exemplo.test/interno' and 'internet pública' in p['baixar_erro'] and 'não foi baixado' in r.text, 'endereço interno recusado no download')
checa(not any('intranet' in u for u in pedidos), 'nenhum pedido ao endereço interno')
checa(pm.post('/admin/legislacao/salvar', data={'csrf': tok(pm, N), 'tipo': 'Lei', 'numero': '3', 'ano': '2024', 'ementa': 'Teste de link',
            'link': 'http://acervo.exemplo.test/a.pdf'}, follow_redirects=True).text.count('Não salvo') == 1, 'link sem https recusado')
# importação com download
csv = ('tipo;numero;ano;data;ementa;link;relacoes\n'
       'Lei;10;1998;05/05/1998;Cria o brasão do município.;https://acervo.exemplo.test/lei10.pdf;\n'
       'Lei;11;1998;;Denomina rua.;https://acervo.exemplo.test/sumiu.pdf;\n').encode()
r = pm.post('/admin/importar', data={'csrf': tok(pm, '/admin/importar'), 'modelo': 'legislacao', 'acao': 'gravar', 'baixar_docs': '1'},
            files={'arquivo': ('leg.csv', csv, 'text/csv')})
l10 = db.um(PM, "SELECT * FROM legislacao WHERE numero='10' AND ano=1998")
l11 = db.um(PM, "SELECT * FROM legislacao WHERE numero='11' AND ano=1998")
checa(l10 and LA.local(l10['pdf_url']) and l10['link_origem'] == 'https://acervo.exemplo.test/lei10.pdf', 'importação: documento baixado e link trocado')
checa(l11 and l11['pdf_url'].startswith('https://') and 'HTTP 404' in l11['baixar_erro'] and not l11['baixar'], 'importação: falha registrada após as tentativas')
checa('baixado(s) para o portal agora' in r.text, 'relatório da importação mostra os documentos')
checa('não foi possível baixar' in pm.get('/admin/legislacao').text, 'lista mostra as falhas')
checa(f'href="{l10["pdf_url"]}' in anon.get(f"/legislacao/{l10['id']}").text if l10 else False, 'portal usa o link do repositório')
# ato do Diário não se edita; apagar remove o arquivo
caminho = LA.pasta(O) / arq.rsplit('/', 1)[1]
checa(caminho.is_file(), 'arquivo existe antes de apagar')
pm.post('/admin/legislacao/apagar', data={'csrf': tok(pm, f"/admin/legislacao/{x['id']}"), 'id': str(x['id'])})
checa(not db.um(PM, 'SELECT 1 FROM legislacao WHERE id=%s', (x['id'],)) and not caminho.exists(), 'apagar tira o ato e o arquivo')
checa(anon.get(arq).status_code == 404, 'arquivo apagado: 404')
# página que redireciona por meta refresh (portal antigo) e página sem documento (04/12/2026)
checa(LA.baixar('https://acervo.exemplo.test/portal/download/legislacao/GRoxox/') == PDF, 'meta refresh seguido até o PDF')
try:
    LA.baixar('https://acervo.exemplo.test/pagina'); checa(False, 'página sem documento recusada')
except ValueError as e:
    checa('página do site' in str(e), 'mensagem de página sem documento')
checa(LA.redirecionamento_html(b"<script>window.location.href='/a/b.pdf';</script>") == '/a/b.pdf', 'redirecionamento por script')
print('ERROS:', len(erros), *erros, sep='\n' if erros else ' ')
