# Anexos das proposições trazidos do site antigo (Webline), 15/12/2026. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, legis_arquivos as LA, pautas_antigas as PA, acervo_antigo as AA
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)

S = 'https://camara.exemplo.test/'
def doc(titulo, num, data, sit, autor, did, ementa, pdf=True):
    arq = (f"""<form name="arq_abre" id="arq_abre_{did}" action="indexAjax.php?pag=ARQ" method="POST" target="_blank"><input type="hidden" name="pag" value="ARQ" />
<input type="hidden" name="nome_arquivo" value="arquivo__{num}.pdf" /> <input type="hidden" name="nome_tabela" value="pdf_x" /> <input type="hidden" name="id" value="{did}" /></form>""" if pdf else '-')
    return f"""<tr><td><div class='row'><div class="col-md-12 "><h4>
            {titulo} N&ordm {num}
        </h4></div></div><div class='row'><div class="col-md-6"><h4>Data Inicial:</h4>{data} </div><div class="col-md-6"><h4>Situa&ccedil;&atilde;o</h4>{sit} </div></div>
<div class='row'><div class="col-md-6"><h4>Autor:</h4>{autor} </div><div class="col-md-6"><h4>Arquivo:</h4>{arq}</div></div>
<div class='row'><div class="col-md-12"><h4>Ementa:</h4>{ementa} </div></div></td></tr>"""
PAG = {
    '/': '<a href="?pag=LST&&tp=1">Indica&ccedil;&otilde;es</a> <a href="?pag=TRAM">Projetos Tramitados</a> <a href="?pag=OUTRA">Licitações</a>',
    '/?pag=LST&&tp=1': '<div class="anoAcess"><a href="?pag=LST&tp=1&ano=2026&x=">2026</a></div>',
    '/?pag=LST&tp=1&ano=2026&x=&pg=1': '<table>' + doc('Indica&ccedil;&atilde;o', '9101-2026', '01/02/2026', 'LIDO', 'Fulano', '11', 'Indica a poda das árvores da praça central.')
        + doc('Indica&ccedil;&atilde;o', '9102-2026', '02/02/2026', 'LIDO', 'Fulano', '12', 'Indica a troca de lâmpadas na rua 3.') + '</table>',
    '/?pag=TRAM': '<td class="TxtProjAcess"><a href="?pag=TPT&view=getTPT&tp=1" > Projeto de Lei </a></td><td><a href="?pag=TPT&view=getTPT&tp=8">Contas Municipais</a></td>',
    '/?pag=TPT&view=getTPT&tp=1': '<a href="?pag=TPT&view=getTPT&tp=1&ano=2025&s=">2025</a>',
    '/?pag=TPT&view=getTPT&tp=1&ano=2025&s=&pg=1': '<table>' + doc('Projeto de Lei', '9103-2025', '05/05/2025', 'APROVADO', 'Prefeito(a) FULANO', '13', 'Dispõe sobre a feira do produtor.', pdf=False).replace('</td></tr>', '<a href="?pag=DET&amp;idprojeto=13&amp;tp=1"><h4>Clique aqui para saber mais detalhes.</h4></a></td></tr>')
        + doc('Projeto de Lei', '9104-2025', '06/05/2025', 'APROVADO', 'Prefeito(a) FULANO', '14', 'Autoriza abertura de crédito suplementar.') + '</table>',
}
FORM = lambda tab, i, nome: f'<form name="arq_abre" action="indexAjax.php?pag=ARQ" method="POST"><input type="hidden" name="nome_arquivo" value="{nome}" /><input type="hidden" name="nome_tabela" value="{tab}" /><input type="hidden" name="id" value="{i}" /></form>'
PAG['/?pag=DET&idprojeto=13&tp=1'] = '<table><tr><td>Arquivo Projeto</td><td>' + FORM('pdf_projeto', '13', 'arquivo_Projeto de Lei_9103-2025.pdf') + '</td></tr></table><h3>Autógrafos</h3><table><tr><td>' + FORM('pdf_autografo', '84', 'arquivo__0027-2025.pdf') + '</td></tr></table>'
PDF = b'%PDF-1.4 teste acervo\n%%EOF'
pedidos = []
def resp(req):
    c = req.url.raw_path.decode(); pedidos.append(c)
    if req.method == 'POST':
        return httpx.Response(200, text="<script>location.href='./temp/x.pdf';</script>")
    if c.startswith('/temp/'):
        return httpx.Response(200, content=PDF, headers={'content-type': 'application/pdf'})
    return httpx.Response(200, text=PAG.get(c, '<p>vazio</p>'), headers={'content-type': 'text/html'})
LA.TRANSPORTE = httpx.MockTransport(resp)
LA.PUBLICO = lambda h: True
PA.PAUSA = 0

checa(PA.ementa_confere('Indica a poda das árvores da praça central.', 'INDICA A PODA DAS ARVORES DA PRACA CENTRAL') and not PA.ementa_confere('Autoriza crédito', 'Dispõe sobre a feira'), 'ementa_confere')

o = next(x for x in orgaos.todos() if x['tipo'] == 'legislativo'); B = o['banco']
def limpar():
    for p in db.todos(B, 'SELECT id FROM proposicoes WHERE numero BETWEEN 9101 AND 9104'):
        for t in ('pauta_itens', 'documentos', 'proposicao_autores', 'tramitacao'):
            db.exe(B, f'DELETE FROM {t} WHERE proposicao_id=%s', (p['id'],))
        db.exe(B, 'DELETE FROM proposicoes WHERE id=%s', (p['id'],))
limpar()
cfg0 = db.cfg(B, AA.CFG, None)
try:
    p1 = db.exe(B, "INSERT INTO proposicoes (tipo, numero, ano, autor, ementa, situacao, origem) VALUES ('Indicação', 9101, 2026, 'Fulano', 'Indica a poda das árvores da praça central', 'Lida', 'importacao') RETURNING id")['id']
    p4 = db.exe(B, "INSERT INTO proposicoes (tipo, numero, ano, autor, ementa, situacao, origem) VALUES ('Projeto de Lei', 9104, 2025, 'Vereador X', 'Institui o dia do ciclista', 'Aprovado', 'importacao') RETURNING id")['id']
    a = TestClient(app, base_url='http://cmbora.localhost'); entrar(a, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
    h = a.get('/admin/proposicoes').text
    checa('Trazer os anexos do site antigo' in h and 'proposição(ões) estão sem PDF' in h, 'painel: caixa do pedido')
    r = a.post('/admin/proposicoes/acervo-antigo', data={'csrf': tok(a, '/admin/proposicoes'), 'url': S}, follow_redirects=False)
    checa(r.status_code in (302, 303) and AA.situacao(B).get('estado') == 'pedido', f'pedido gravado {AA.situacao(B)}')
    AA.avancar(o, 30)
    c = AA.situacao(B)
    checa(c.get('estado') == 'ok' and c.get('anexados') == 1 and c.get('criados') == 2 and c.get('falhas') == 1 and 'outra ementa' in c.get('ult_falha', ''), f'resultado: { {k: c.get(k) for k in ("estado", "anexados", "criados", "falhas", "ult_falha", "msg")} }')
    checa(not any('tp=8' in x and 'ano=' in x for x in pedidos) and not any('OUTRA' in x for x in pedidos), 'não lê contas nem outras páginas')
    d1 = db.um(B, 'SELECT * FROM documentos WHERE proposicao_id=%s', (p1,))
    checa(d1 and d1['tipo'] == 'texto' and d1['bytes'] == len(PDF), 'PDF anexado à proposição que estava sem')
    checa(not db.um(B, 'SELECT 1 x FROM documentos WHERE proposicao_id=%s', (p4,)), 'ementa diferente: não anexa')
    p3 = db.um(B, "SELECT * FROM proposicoes WHERE tipo='Projeto de Lei' AND numero=9103 AND ano=2025")
    checa(p3 and p3['autor'] == 'Poder Executivo' and p3['origem'] == 'portal_antigo', f'projeto criado: {p3}')
    ds3 = db.todos(B, 'SELECT tipo, titulo FROM documentos WHERE proposicao_id=%s ORDER BY id', (p3['id'],))
    checa([x['tipo'] for x in ds3] == ['texto', 'autografo'] and 'autógrafo nº 27/2025' in ds3[1]['titulo'], f'projeto: arquivos da página de detalhes {ds3}')
    p2 = db.um(B, "SELECT id FROM proposicoes WHERE tipo='Indicação' AND numero=9102 AND ano=2026")
    checa(p2 and db.um(B, 'SELECT 1 x FROM documentos WHERE proposicao_id=%s', (p2['id'],)), 'criada com PDF')
    pub = TestClient(app, base_url='http://cmbora.localhost')
    checa(f"/documento/{d1['arquivo']}" in pub.get(f'/proposicoes/{p1}').text, 'portal: anexo na página da proposição')
    t3 = pub.get(f"/proposicoes/{p3['id']}").text
    checa('class="ic-arq"' in t3 and '>PDF</text>' in t3 and '(PDF, ' in t3, 'portal: ícone do tipo de arquivo no anexo')
    checa('[site antigo' not in t3 and 'portal anterior' not in t3 and 'site antigo' not in t3, 'portal: sem menção à origem')
    # de novo: nada muda
    n = db.um(B, 'SELECT count(*) n FROM documentos')['n']
    AA.pedir(B, S, 'teste'); AA.avancar(o, 30)
    checa(db.um(B, 'SELECT count(*) n FROM documentos')['n'] == n and AA.situacao(B).get('anexados') == 0, 'repetir não duplica')
finally:
    limpar()
    db.set_cfg(B, AA.CFG, cfg0 or {})
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
