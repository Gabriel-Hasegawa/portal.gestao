# Pedido de 08/12/2026: na Autoavaliação PNTP, ao abrir um critério no mapa de preenchimento (ex.: 3.1 a 3.3 da Receita),
# aparece o que já está preenchido e o que falta, item a item. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from app.main import app
from app import db, pntp as P
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
pm = TestClient(app, base_url='http://pmbora.localhost')
entrar(pm, 'admin@pmbora.localhost', 'admin123', 'senhaforte123')
t = pm.get('/admin/pntp').text
checa(t.count('class="pntp-item"') == 96, 'mapa: um descritivo por critério')
i = t.find('id="m-3-1"'); bloco = t[i:t.find('</details>', i)]
checa(i > 0, 'mapa: 3.1 abre o descritivo')
checa('Disponibilidade</strong>:' in bloco and 'Série histórica</strong>:' in bloco and 'Filtro de pesquisa</strong>:' in bloco, '3.1: um motivo por item')
checa(('Já preenchido' in bloco) or ('Falta' in bloco), '3.1: separa preenchido e falta')
checa('registros de' in bloco or 'nenhum registro de' in bloco, '3.1: motivo medido (registros do ano)')
i = t.find('id="m-3-3"'); bloco = t[i:t.find('</details>', i)]
checa('aguardando a marcação' in bloco and 'ainda não existe no portal' in bloco, '3.3: falta marcação e recurso')
checa('ver no quadro do critério' in t, 'mapa: link para o quadro')
checa(t.count('<tr id="c-') == 96, 'quadro: os 96 critérios continuam')
# a função de motivo cobre os três jeitos de avaliar
c = P.por_id('3.1')
l = dict(c=c, itens={'disponibilidade': True, 'atualidade': False}, origem='marcacao', vencida=True, motivos={})
checa('mais de 30 dias' in P.motivo(l, 'atualidade') and P.motivo(l, 'disponibilidade') == 'marcado pelo controle interno', 'motivo: marcação')
l = dict(c=c, itens=None, origem='sem', vencida=False, motivos={})
checa('aguardando' in P.motivo(l, 'serie'), 'motivo: sem marcação')
l = dict(c=c, itens={'serie': False}, origem='auto', vencida=False, motivos={'serie': 'faltam os anos 2023'})
checa(P.motivo(l, 'serie') == 'faltam os anos 2023' and P.motivo(l, 'filtro') == P.NAO_GERAL['filtro'], 'motivo: automático')
print('ERROS', erros or 'nenhum')
