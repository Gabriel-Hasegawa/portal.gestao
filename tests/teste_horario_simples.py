# Pedido de 08/12/2026: no cadastro simplificado o horário é texto livre (horario_obs) e precisa contar como preenchido
# (chip 2.5 / "falta horário") e aparecer no Fale conosco, na lista e na página da unidade. Nomes FICTÍCIOS. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, estrutura as E
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
B = 'bd_pm_bora'
HS = 'Segunda a sexta, das 7h30 às 11h30'
pm = TestClient(app, base_url='http://pmbora.localhost')
anon = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
db.exe(B, "DELETE FROM secretarias WHERE nome LIKE 'Setor Horario Simples%%'")
antes = E.medida(B)['horario']
c = tok(pm, '/admin/estrutura/nova')
pm.post('/admin/estrutura/nova', data={'csrf': c, 'nome': 'Setor Horario Simples', 'tipo': 'setor', 'cadastro': 'simples', 'publicada': '1', 'simples_campos': '1',
        'telefone': '(14) 3333-0001', 'email': 'horario@pmbora.test', 'horario_obs': HS, 'resp_nome': 'Pessoa Ficticia Horario',
        'resp_cargo': 'Chefe', 'competencias': 'Atende o público.'}, follow_redirects=False)
x = db.um(B, "SELECT * FROM secretarias WHERE nome='Setor Horario Simples'")
checa(x and x['cadastro'] == 'simples' and x['horario_obs'] == HS, 'grava horário simplificado')
checa(E.medida(B)['horario'] == antes + 1, 'medida 2.5 conta o horário em texto')
h = pm.get('/admin/estrutura').text
i = h.find('Setor Horario Simples'); linha = h[i:h.find('</tr>', i)]
checa(i > 0 and 'horário' not in linha, 'admin: não acusa falta de horário')
h = anon.get('/fale-conosco').text
i = h.find('Setor Horario Simples'); linha = h[i:h.find('</tr>', i)]
checa(i > 0 and HS in linha, 'fale conosco mostra o horário')
h = anon.get('/estrutura/' + x['slug']).text
checa(h.count(HS) == 1, 'página da unidade mostra o horário uma vez')
checa('horário geral do órgão' not in h, 'página da unidade não troca pelo horário geral')
h = anon.get('/estrutura').text
checa(HS in h, 'lista da estrutura mostra o horário')
# completo com horários estruturados: observação continua como linha extra
db.exe(B, """UPDATE secretarias SET cadastro='completo', horarios='[{"dias":"seg-sex","inicio":"08:00","fim":"17:00"}]', horario_obs='Plantão aos sábados' WHERE id=%s""", (x['id'],))
h = anon.get('/estrutura/' + x['slug']).text
checa('Plantão aos sábados' in h and 'class="sub">Plantão' in h, 'completo: observação continua como linha extra')
db.exe(B, "DELETE FROM unidade_dirigentes WHERE secretaria_id=%s", (x['id'],))
db.exe(B, "DELETE FROM secretarias WHERE id=%s", (x['id'],))
# 08/12/2026: o simplificado também tem o horário estruturado (dias, início e fim), como o completo
db.exe(B, "DELETE FROM secretarias WHERE nome LIKE 'Setor Horario Estruturado%%'")
h = pm.get('/admin/estrutura/nova').text
checa('name="_dias"' in h and 'name="_inicio"' in h, 'formulário novo traz as linhas de horário')
c = tok(pm, '/admin/estrutura/nova')
pm.post('/admin/estrutura/nova', data={'csrf': c, 'nome': 'Setor Horario Estruturado', 'tipo': 'setor', 'cadastro': 'simples', 'publicada': '1', 'simples_campos': '1',
        'telefone': '(14) 3333-0002', 'email': 'estr@pmbora.test', 'horario_obs': 'Atendimento com agendamento', 'resp_nome': 'Pessoa Ficticia Estr', 'resp_cargo': 'Chefe',
        '_dias': ['seg-sex', 'seg-sex'], '_inicio': ['08:00', '13:00'], '_fim': ['11:00', '17:00']}, follow_redirects=False)
y = db.um(B, "SELECT * FROM secretarias WHERE nome='Setor Horario Estruturado'")
checa(y and y['cadastro'] == 'simples' and len(y['horarios'] or []) == 2, 'simplificado grava horário estruturado')
h = anon.get('/estrutura/' + y['slug']).text
checa('Segunda a sexta, das 8h às 11h' in h and 'das 13h às 17h' in h and 'class="sub">Atendimento com agendamento' in h, 'página: horário estruturado e observação')
h = anon.get('/fale-conosco').text
i = h.find('Setor Horario Estruturado'); linha = h[i:h.find('</tr>', i)]
checa('das 8h às 11h' in linha, 'fale conosco: horário estruturado do simplificado')
h = pm.get(f"/admin/estrutura/{y['id']}").text
checa('value="08:00"' in h and 'value="13:00"' in h, 'edição do simplificado mostra os horários gravados')
c = tok(pm, f"/admin/estrutura/{y['id']}")
r = pm.post(f"/admin/estrutura/{y['id']}", data={'csrf': c, 'acao': 'dados', 'nome': 'Setor Horario Estruturado', 'tipo': 'setor', 'cadastro': 'simples', 'publicada': '1', 'simples_campos': '1',
        'telefone': '(14) 3333-0002', 'email': 'estr@pmbora.test', 'resp_nome': 'Pessoa Ficticia Estr', 'resp_cargo': 'Chefe',
        '_dias': ['seg-sex', ''], '_inicio': ['09:00', ''], '_fim': ['08:00', '']}, follow_redirects=True)
checa('fim precisa ser depois' in r.text, 'horário inválido avisa')
db.exe(B, "DELETE FROM unidade_dirigentes WHERE secretaria_id=%s", (y['id'],))
db.exe(B, "DELETE FROM secretarias WHERE id=%s", (y['id'],))
print('ERROS', erros or 'nenhum')
