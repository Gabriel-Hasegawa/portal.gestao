# 17/12/2026: Educação no perfil da unidade. Só contra banco de TESTE.
import os, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb
from app.main import app
from app import db, estrutura as E
erros = []
def checa(c, n):
    if not c: erros.append(n)
B = 'bd_pm_bora'
O = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'")
checa('pg:educacao' in dict(E.consultas_disponiveis(O)), 'educação entre as consultas')
db.exe(B, "INSERT INTO secretarias (nome, sigla, resumo) VALUES ('Departamento de Educação Teste','DET','Teste') ON CONFLICT DO NOTHING")
s = db.um(B, "SELECT id, slug, consultas FROM secretarias WHERE nome='Departamento de Educação Teste'")
if not s['slug']:
    db.exe(B, "UPDATE secretarias SET slug='dep-educacao-teste' WHERE id=%s", (s['id'],)); s['slug'] = 'dep-educacao-teste'
antes = s['consultas']
db.exe(B, 'UPDATE secretarias SET consultas=%s WHERE id=%s', (Jsonb(['pg:educacao']), s['id']))
anon = TestClient(app, base_url='http://pmbora.localhost')
r = anon.get(f"/estrutura/{s['slug']}")
checa(r.status_code == 200 and 'Plano Municipal de Educação' in r.text and '/transparencia/educacao' in r.text, f'perfil com educação {r.status_code}')
db.exe(B, 'DELETE FROM secretarias WHERE id=%s', (s['id'],))
print('ERROS', erros)
