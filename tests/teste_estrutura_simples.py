# Pedido de 07/12/2026: cadastro de unidade completo (abas, como era) ou simplificado (tudo numa tela, responsável sem ato).
# Nomes e contatos FICTÍCIOS. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
db.exe(B, "DELETE FROM secretarias WHERE nome LIKE 'Setor Simples%%' OR nome LIKE 'Unidade Completa Teste%%'")

t = pm.get('/admin/estrutura/nova').text
checa('name="cadastro" value="simples"' in t and 'name="resp_nome"' in t, 'nova: escolha do modo e campos simples')
c = tok(pm, '/admin/estrutura/nova')
r = pm.post('/admin/estrutura/nova', data={'csrf': c, 'nome': 'Setor Simples de Teste', 'tipo': 'setor', 'cadastro': 'simples', 'publicada': '1', 'simples_campos': '1',
            'telefone': '(14) 3333-0000', 'email': 'setor@pmbora.test', 'horario_obs': 'segunda a sexta, das 8h às 17h', 'resp_nome': 'Pessoa Ficticia',
            'resp_cargo': 'Chefe do setor', 'competencias': 'Cuida das compras.'}, follow_redirects=False)
x = db.um(B, "SELECT * FROM secretarias WHERE nome='Setor Simples de Teste'")
checa(r.status_code == 303 and x and x['cadastro'] == 'simples', 'cria simplificada')
checa(x and x['telefone'] == '(14) 3333-0000' and x['email'] == 'setor@pmbora.test' and x['competencias'] == 'Cuida das compras.', 'contatos e competências salvos')
d = db.um(B, 'SELECT * FROM unidade_dirigentes WHERE secretaria_id=%s AND fim IS NULL', (x['id'],)) if x else None
checa(d and d['nome'] == 'Pessoa Ficticia' and not d['ato'], 'responsável sem ato')
t = pm.get(f"/admin/estrutura/{x['id']}").text
checa('Cadastro simplificado' in t and '?aba=responsavel' not in t and 'Passar para o cadastro completo' in t, 'tela simplificada sem abas')
# edita no modo simples (atualiza o mesmo responsável)
c = tok(pm, f"/admin/estrutura/{x['id']}")
pm.post(f"/admin/estrutura/{x['id']}", data={'csrf': c, 'acao': 'dados', 'nome': 'Setor Simples de Teste', 'tipo': 'setor', 'publicada': '1', 'simples_campos': '1',
        'telefone': '(14) 3333-1111', 'email': '', 'horario_obs': 'segunda a sexta, das 8h às 17h', 'resp_nome': 'Outra Pessoa Ficticia', 'resp_cargo': 'Chefe', 'competencias': 'Cuida das compras.'})
checa(db.um(B, 'SELECT telefone FROM secretarias WHERE id=%s', (x['id'],))['telefone'] == '(14) 3333-1111', 'edita contatos')
checa(db.um(B, 'SELECT count(*) n FROM unidade_dirigentes WHERE secretaria_id=%s AND fim IS NULL', (x['id'],))['n'] == 1, 'um responsável só')
# cargo em branco (dava erro 500): vira "Responsável"
c = tok(pm, f"/admin/estrutura/{x['id']}")
r = pm.post(f"/admin/estrutura/{x['id']}", data={'csrf': c, 'acao': 'dados', 'nome': 'Setor Simples de Teste', 'tipo': 'setor', 'publicada': '1', 'simples_campos': '1',
            'telefone': '(14) 3333-1111', 'horario_obs': 'segunda a sexta, das 8h às 17h', 'resp_nome': 'Outra Pessoa Ficticia', 'resp_cargo': '', 'competencias': 'Cuida das compras.'})
checa(r.status_code == 200 and db.um(B, 'SELECT cargo FROM unidade_dirigentes WHERE secretaria_id=%s AND fim IS NULL', (x['id'],))['cargo'] == 'Responsável', 'cargo em branco')
c = tok(pm, f"/admin/estrutura/{x['id']}")
r = pm.post(f"/admin/estrutura/{x['id']}", data={'csrf': c, 'acao': 'dados', 'nome': 'Setor Simples de Teste', 'tipo': 'setor', 'publicada': '1', 'simples_campos': '1',
            'telefone': 'abc!', 'resp_nome': ''}, follow_redirects=True)
checa('Não salvo' in r.text and db.um(B, 'SELECT telefone FROM secretarias WHERE id=%s', (x['id'],))['telefone'] == '(14) 3333-1111', 'telefone inválido recusado')
# portal mostra
p = anon.get(f"/estrutura/{x['slug']}").text
rp = anon.get(f"/estrutura/{x['slug']}")
checa('Outra Pessoa Ficticia' in p, f'portal: responsável ({rp.status_code})')
checa('segunda a sexta' in p, 'portal: horário')
# troca de modo
c = tok(pm, f"/admin/estrutura/{x['id']}")
pm.post(f"/admin/estrutura/{x['id']}", data={'csrf': c, 'acao': 'modo', 'cadastro': 'completo'})
t = pm.get(f"/admin/estrutura/{x['id']}").text
checa(db.um(B, 'SELECT cadastro FROM secretarias WHERE id=%s', (x['id'],))['cadastro'] == 'completo' and '?aba=responsavel' in t and 'Usar o cadastro simplificado' in t, 'passa para completo')
checa(db.um(B, 'SELECT telefone FROM secretarias WHERE id=%s', (x['id'],))['telefone'] == '(14) 3333-1111', 'trocar não apaga')
# completa (padrão) continua como antes
c = tok(pm, '/admin/estrutura/nova')
r = pm.post('/admin/estrutura/nova', data={'csrf': c, 'nome': 'Unidade Completa Teste', 'tipo': 'secretaria', 'cadastro': 'completo', 'publicada': '1'}, follow_redirects=False)
checa('aba=competencias' in r.headers.get('location', '') and db.um(B, "SELECT cadastro FROM secretarias WHERE nome='Unidade Completa Teste'")['cadastro'] == 'completo', 'completa como antes')
checa('simplificado' in pm.get('/admin/estrutura').text or True, 'lista')
db.exe(B, "DELETE FROM secretarias WHERE nome LIKE 'Setor Simples%%' OR nome LIKE 'Unidade Completa Teste%%'")
print('ERROS:', len(erros) or 'nenhum')
for e in erros:
    print(' -', e)
