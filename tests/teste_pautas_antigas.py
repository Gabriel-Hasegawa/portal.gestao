# Pautas das sessões trazidas do site antigo (Webline), 15/12/2026. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import date
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app import db, orgaos, legis_arquivos as LA, pautas_antigas as PA
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok
erros = []
def checa(c, n):
    if not c: erros.append(n)

S = 'https://camara.exemplo.test/'
LISTA = S + '?pag=PAUTAS&pg=1'
def doc(titulo, num, data, sit, autor, tabela, did, ementa):
    return f"""<tr><td><div class='row'><div class="col-md-12 "><h4>{titulo} N&ordm {num}</h4></div></div><hr class='hrListagem'>
<div class='row'><div class="col-md-6"><h4>Data Inicial:</h4>{data} </div><div class="col-md-6"><h4>Situa&ccedil;&atilde;o</h4>{sit} </div></div><hr class='hrListagem'>
<div class='row'><div class="col-md-6"><h4>Autor:</h4>{autor} </div><div class="col-md-6"><h4>Arquivo:</h4><form name="arq_abre" id="arq_abre_{did}" action="indexAjax.php?pag=ARQ" method="POST" target="_blank">
<input type="hidden" name="pag" value="ARQ" /> <input type="hidden" name="nome_arquivo" value="arquivo__{num}.pdf" /> <input type="hidden" name="nome_tabela" value="{tabela}" /> <input type="hidden" name="id" value="{did}" /> <input type="image" src="x.jpg" alt="i"/></form></div></div>
<hr class='hrListagem'><div class='row'><div class="col-md-12"><h4>Ementa:</h4>{ementa} </div></div></td></tr>"""
PAGINAS = {
    '/?pag=PAUTAS&pg=1': """<ul><li><a href="?pag=SES&id=247"><strong>Sessão Ordinária 0016-2026</strong> Clique para visualizar a Pauta da Sessão.</a> <a href="?pag=SES&id=247">19/10/2026 19:00</a></li>
<li><a href="?pag=SES&id=246">Sessão Ordinária 0015-2026</a> <a href="?pag=SES&id=246">05/10/2026 19:00</a></li></ul>""",
    '/?pag=PAUTAS&pg=2': '<p>nada</p>',
    '/?pag=SES&id=247': """<table class="table"><thead><th><span>Requerimentos</span></th><th><span>Indica&ccedil;&otilde;es</span></th><th><span>Mo&ccedil;&otilde;es</span></th></thead>
<tbody><tr><td><div><a href="?pag=DOC&view=LIST-SES-DOC&tp=3&id=247">2 requerimentos encontrado(s)</a></div></td><td><div><a href="?pag=DOC&view=LIST-SES-DOC&tp=1&id=247">1 indicações encontrada(s)</a></div></td><td><span>Nenhum cadastro efetuado.</span></td></tr></tbody></table>
<table class="table"><thead><th>Documentos que ser&atilde;o apresentados</th><th>Proposituras que ser&atilde;o deliberadas</th><th>Den&uacute;ncias</th></thead><tbody><tr><td><span>Nenhum</span></td>
<td><a href="?pag=DOC&view=LIST-SES-DOC&tp=7&id=247">1 propositura(s) encontrada(s)</a></td><td><span>Nenhum</span></td></tr></tbody></table>""",
    '/?pag=DOC&view=LIST-SES-DOC&tp=3&id=247': '<h3 class="tituloPagina">Requerimentos</h3><table><tbody>'
        + doc('Requerimento', '9013-2026', '03/12/2026', 'APROVADO', 'IGOR DONISETE GUIDO', 'pdf_requerimento', '78', 'Requeiro que seja oficiada a empresa de telefonia sobre o sinal.')
        + doc('Requerimento', '9012-2026', '03/12/2026', 'APROVADO', 'IGOR DONISETE GUIDO', 'pdf_requerimento', '77', 'Requeiro informações ao DER sobre o recapeamento.') + '</tbody></table>',
    '/?pag=DOC&view=LIST-SES-DOC&tp=1&id=247': '<table><tbody>' + doc('Indicação', '9028-2026', '10/10/2026', 'LIDO EM PLENÁRIO', 'IVANETE MAXIMINA DE CARVALHO', 'pdf_indicacao', '631', 'Indica programa de atendimento veterinário.') + '</tbody></table>',
    '/?pag=DOC&view=LIST-SES-DOC&tp=7&id=247': '<table><tbody>' + doc('Projeto de Lei', '9021-2026', '01/10/2026', 'EM TRAMITAÇÃO', 'Prefeito(a) LUIZ CARLOS RODRIGUES', 'pdf_projeto', '120', 'Institui o Prêmio Municipal de Boas Práticas em Alfabetização.') + '</tbody></table>',
}
PDF = b'%PDF-1.4 teste pauta\n%%EOF'
posts = []
def resp(req):
    u = req.url
    caminho = u.raw_path.decode()
    if req.method == 'POST' and caminho.startswith('/indexAjax.php'):
        if not req.headers.get('user-agent', '').startswith('Mozilla/5.0'):
            return httpx.Response(200, text='<!DOCTYPE html><html>página do site</html>')
        posts.append(req.content.decode())
        return httpx.Response(200, text="<script>location.href='./temp/15122026arquivo_x.pdf';</script>")
    if caminho.startswith('/temp/'):
        return httpx.Response(200, content=PDF, headers={'content-type': 'application/pdf'})
    return httpx.Response(200, text=PAGINAS.get(caminho, '<p>vazio</p>'), headers={'content-type': 'text/html'})
LA.TRANSPORTE = httpx.MockTransport(resp)
LA.PUBLICO = lambda h: True
PA.PAUSA = 0

# leitura das páginas
ls = PA.ler_lista_sessoes(PAGINAS['/?pag=PAUTAS&pg=1'], LISTA)
checa(len(ls) == 2 and ls[0]['numero'] == 16 and ls[0]['ano'] == 2026 and ls[0]['data'] == date(2026, 10, 19) and ls[0]['tipo'] == 'Ordinária', f'lista de sessões: {ls}')
gs = PA.ler_grupos(PAGINAS['/?pag=SES&id=247'], S + '?pag=SES&id=247')
checa([g for g, _ in gs] == ['Requerimentos', 'Indicações', 'Proposituras deliberadas'], f'grupos: {gs}')
ds = PA.ler_documentos(PAGINAS['/?pag=DOC&view=LIST-SES-DOC&tp=3&id=247'])
checa(len(ds) == 2 and ds[0]['tipo'] == 'Requerimento' and ds[0]['numero'] == 9013 and ds[0]['autor'] == 'IGOR DONISETE GUIDO' and 'telefonia' in ds[0]['ementa']
      and ds[0]['form']['campos']['id'] == '78', f'documentos: {ds[:1]}')
checa(PA.tipo_portal('Indicação') == 'Indicação' and PA.tipo_portal('Projeto de Lei') == 'Projeto de Lei', 'tipos')

o = next(x for x in orgaos.todos() if x['tipo'] == 'legislativo')
B = o['banco']
VER = db.um(B, 'SELECT id, nome FROM vereadores ORDER BY legislatura DESC, id LIMIT 1')
for k in PAGINAS:
    PAGINAS[k] = PAGINAS[k].replace('IGOR DONISETE GUIDO', VER['nome'].upper())
NUMS = (9012, 9013, 9021, 9028)
def limpar():
    for p in db.todos(B, 'SELECT id FROM proposicoes WHERE ano=2026 AND numero = ANY(%s)', (list(NUMS),)):
        db.exe(B, 'DELETE FROM pauta_itens WHERE proposicao_id=%s', (p['id'],))
        db.exe(B, 'DELETE FROM documentos WHERE proposicao_id=%s', (p['id'],))
        db.exe(B, 'DELETE FROM proposicao_autores WHERE proposicao_id=%s', (p['id'],))
        db.exe(B, 'DELETE FROM tramitacao WHERE proposicao_id=%s', (p['id'],))
        db.exe(B, 'DELETE FROM proposicoes WHERE id=%s', (p['id'],))
    db.exe(B, "DELETE FROM sessoes WHERE nome='Sessão Ordinária nº 16/2026 (teste pautas)'")
limpar()
cfg0 = db.cfg(B, PA.CFG, None)
outra = db.todos(B, "SELECT id FROM sessoes WHERE tipo='Ordinária' AND data IN ('2026-10-19', '2026-10-05')")
try:
    db.exe(B, "UPDATE sessoes SET tipo='Especial' WHERE id = ANY(%s)", ([x['id'] for x in outra],))  # não casar com sessões do banco de teste
    sid = db.exe(B, "INSERT INTO sessoes (nome, data, hora, tipo, pauta, pauta_publicada) VALUES ('Sessão Ordinária nº 16/2026 (teste pautas)', '2026-10-19', '19h', 'Ordinária', '2 requerimentos encontrado(s) | 1 indicações encontrada(s) | 1 propositura(s) encontrada(s)', TRUE) RETURNING id")['id']

    a = TestClient(app, base_url='http://cmbora.localhost'); entrar(a, 'admin@cmbora.localhost', 'admin123', 'senhaforte123')
    h = a.get('/admin/sessoes').text
    checa('Trazer as pautas do site antigo' in h and 'action="/admin/sessoes/pautas-antigas"' in h, 'painel: caixa do pedido')
    # quantas sessões na página inicial
    from app import legislativo as L
    q0 = db.cfg(B, 'sessoes_home', None)
    checa('action="/admin/sessoes/exibicao"' in h and L.sessoes_home(B) == ((q0 or {}).get('qtd') or 4), 'painel: campo da quantidade')
    a.post('/admin/sessoes/exibicao', data={'csrf': tok(a, '/admin/sessoes'), 'qtd': '7'}, follow_redirects=False)
    checa(L.sessoes_home(B) == 7, 'quantidade salva')
    a.post('/admin/sessoes/exibicao', data={'csrf': tok(a, '/admin/sessoes'), 'qtd': '50'}, follow_redirects=False)
    checa(L.sessoes_home(B) == 7, 'quantidade fora de 1 a 20 recusada')
    db.set_cfg(B, 'sessoes_home', q0 or {})
    r = a.post('/admin/sessoes/pautas-antigas', data={'csrf': tok(a, '/admin/sessoes'), 'url': 'https://camara.exemplo.test/sem-pagina'}, follow_redirects=False)
    checa(PA.situacao(B).get('estado') != 'pedido' or PA.situacao(B).get('url') != 'https://camara.exemplo.test/sem-pagina', 'endereço sem pag= recusado')
    r = a.post('/admin/sessoes/pautas-antigas', data={'csrf': tok(a, '/admin/sessoes'), 'url': LISTA}, follow_redirects=False)
    checa(r.status_code in (302, 303) and PA.situacao(B).get('estado') == 'pedido', f'pedido gravado: {r.status_code} {PA.situacao(B)}')

    PA.avancar(o, 30)
    c = PA.situacao(B)
    checa(c.get('estado') == 'ok' and c.get('itens') == 4 and c.get('pdfs') == 4 and not c.get('falhas'), f'importação: {c}')
    its = db.todos(B, 'SELECT i.id, i.fase, p.tipo, p.numero FROM pauta_itens i JOIN proposicoes p ON p.id=i.proposicao_id WHERE sessao_id=%s ORDER BY ordem', (sid,))
    its_ids = [x['id'] for x in its]
    checa([(x['fase'], x['numero']) for x in its] == [('Requerimentos', 9013), ('Requerimentos', 9012), ('Indicações', 9028), ('Proposituras deliberadas', 9021)], f'itens: {its}')
    p = db.um(B, "SELECT id, situacao, autor, origem FROM proposicoes WHERE tipo='Requerimento' AND numero=9013 AND ano=2026")
    checa(p and p['situacao'] == 'Aprovado' and p['autor'] == VER['nome'] and p['origem'] == 'portal_antigo', f'proposição criada: {p}')
    checa(db.um(B, 'SELECT vereador_id FROM proposicao_autores WHERE proposicao_id=%s', (p['id'],))['vereador_id'] == VER['id'], 'autor ligado ao vereador')
    pl = db.um(B, "SELECT autor FROM proposicoes WHERE tipo='Projeto de Lei' AND numero=9021 AND ano=2026")
    checa(pl and pl['autor'] == 'Poder Executivo', f'prefeito -> Poder Executivo: {pl}')
    d = db.um(B, "SELECT * FROM documentos WHERE proposicao_id=%s", (p['id'],))
    checa(d and d['tipo'] == 'texto' and d['bytes'] == len(PDF), f'PDF anexado: {d}')
    checa(any('nome_tabela=pdf_requerimento' in x and 'id=78' in x for x in posts), 'POST do arquivo com os campos do formulário')

    c2 = TestClient(app, base_url='http://cmbora.localhost')
    t = c2.get(f'/sessoes/{sid}').text
    checa('Requerimentos <span class="chip">2</span>' in t and 'Indicações <span class="chip">1</span>' in t and 'Proposituras deliberadas <span class="chip">1</span>' in t, 'página: grupos com a quantidade')
    checa(f'href="/proposicoes/{p["id"]}"' in t and f'/documento/{d["arquivo"]}' not in t, 'página da sessão: link para o registro, sem o anexo')
    checa(f'/documento/{d["arquivo"]}' in c2.get(f'/proposicoes/{p["id"]}').text, 'página do registro mostra o anexo')
    checa('>Requerimento nº 9013/2026</a>' in t and 'telefonia' in t, 'página: título e ementa')
    checa(f'Autoria: <a href="/vereador/{VER["id"]}">{VER["nome"]}</a>' in t, 'página: autoria com link para o perfil')
    checa(f'/proposicoes/{p["id"]}' in c2.get(f'/vereador/{VER["id"]}').text, 'perfil do vereador lista o requerimento')
    checa(t.index('Requerimentos <span') < t.index('Indicações <span') < t.index('Proposituras deliberadas <span'), 'ordem dos grupos')
    checa(c2.get(f'/documento/{d["arquivo"]}').status_code == 200, 'PDF abre')

    # item sem proposição (ofício): página própria com o anexo; a lista da sessão não mostra o anexo
    iid = db.exe(B, "INSERT INTO pauta_itens (sessao_id, ordem, descricao, fase) VALUES (%s, 99, 'Leitura do Ofício nº 5/2026 da Prefeitura', 'Documentos apresentados') RETURNING id", (sid,))['id']
    db.exe(B, "INSERT INTO documentos (arquivo, tipo, titulo, descricao, bytes, enviado_por, pauta_item_id, sessao_id) VALUES ('0123456789abcdef0123456789abcdef.pdf', 'outro', 'Ofício 5/2026', '', 1000, 'teste', %s, %s)", (iid, sid))
    t = c2.get(f'/sessoes/{sid}').text
    checa(f'href="/sessoes/{sid}/itens/{iid}"' in t and '0123456789abcdef0123456789abcdef.pdf' not in t, 'ofício: link para a página do item, sem anexo na lista')
    ti = c2.get(f'/sessoes/{sid}/itens/{iid}')
    checa(ti.status_code == 200 and 'Leitura do Ofício nº 5/2026' in ti.text and '/documento/0123456789abcdef0123456789abcdef.pdf' in ti.text, f'ofício: página com o anexo {ti.status_code}')
    r = c2.get(f'/sessoes/{sid}/itens/{its_ids[0]}', follow_redirects=False)
    checa(r.status_code == 303 and r.headers['location'].startswith('/proposicoes/'), 'item com proposição vai para a página dela')
    checa(c2.get(f'/sessoes/{sid}/itens/999999').status_code == 404, 'item inexistente 404')
    db.exe(B, 'DELETE FROM documentos WHERE pauta_item_id=%s', (iid,)); db.exe(B, 'DELETE FROM pauta_itens WHERE id=%s', (iid,))

    # de novo: a sessão já tem itens, nada muda
    PA.pedir(B, LISTA, 'teste'); PA.avancar(o, 30)
    checa(db.um(B, 'SELECT count(*) n FROM pauta_itens WHERE sessao_id=%s', (sid,))['n'] == 4 and PA.situacao(B).get('itens') == 0, f'repetir não duplica: {PA.situacao(B)}')
finally:
    limpar()
    db.exe(B, "UPDATE sessoes SET tipo='Ordinária' WHERE id = ANY(%s)", ([x['id'] for x in outra],))
    db.set_cfg(B, PA.CFG, cfg0 or {})
print('ERROS', erros or 'nenhum'); sys.exit(1 if erros else 0)
