# Estrutura organizacional (04/12/2026): unidades em árvore, perfil público, responsáveis, horários, redes, galeria,
# perguntas frequentes, norma, organograma, dados abertos, período eleitoral, permissões e PNTP 2.1–2.8.
# Nomes, e-mails e telefones FICTÍCIOS (domínios .invalid/.test). Só contra banco de TESTE:
#   PYTHONPATH=. python tests/teste_estrutura.py
import io, json, os, re, sys
if os.environ.get('PG_HOST', 'db') == 'db' or not os.environ.get('TESTE'):
    sys.exit('Recusado: rode só contra o banco de TESTE (TESTE=1 e PG_HOST de teste).')
from datetime import datetime
from fastapi.testclient import TestClient
from PIL import Image
from app.main import app
from app import db, config, provision, pntp_auto, eleicao, estrutura as E
from app.security import hash_senha
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apoio import entrar, tok

erros = []
def checa(c, nome):
    if not c:
        erros.append(nome)
def png(w=80, h=100):
    b = io.BytesIO(); Image.new('RGB', (w, h), (14, 77, 100)).save(b, 'PNG'); return b.getvalue()
PM = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='pm-bora'")
CMO = db.um(db.PLATAFORMA, "SELECT * FROM orgaos WHERE slug='cm-bora'")
B = PM['banco']
hoje = config.hoje()

# ---------- 0. migração idempotente; a unidade antiga da Carta continua valendo ----------
db.exe(B, "INSERT INTO secretarias (nome, sigla, resumo) VALUES ('Secretaria Antiga da Carta','SAC','Criada antes da estrutura') ON CONFLICT DO NOTHING")
mig = [m for m in provision.MIG_ORGAO if m.name.startswith('055')]
provision.aplicar(B, mig); provision.aplicar(B, mig)
ant = db.um(B, "SELECT * FROM secretarias WHERE nome='Secretaria Antiga da Carta'")
checa(ant and ant['tipo'] == 'secretaria' and ant['publicada'] and ant['pai_id'] is None, 'migração: unidade antiga vira secretaria de primeiro nível, publicada')

for nome, email, perfil in [('Editor Estrutura', 'ed.est@pmbora.localhost', 'editor'), ('Validador Saúde', 'val.est@pmbora.localhost', 'validador')]:
    db.exe(B, "INSERT INTO usuarios (nome, email, perfil, senha_hash, trocar_senha) VALUES (%s,%s,%s,%s,FALSE) ON CONFLICT (email) DO NOTHING", (nome, email, perfil, hash_senha('senhaforte123')))
def cli(email=None, host='pmbora.localhost'):
    c = TestClient(app, base_url=f'http://{host}')
    if email:
        entrar(c, email, 'senhaforte123' if email != 'admin@pmbora.localhost' else 'admin123', 'senhaforte123')
    return c
adm, ed, pub = cli('admin@pmbora.localhost'), cli('ed.est@pmbora.localhost'), cli()
def post(c, url, dados, files=None, form_url=None):
    d = dict(dados); d['csrf'] = tok(c, form_url or url)
    return c.post(url, data=d, files=files, follow_redirects=True)
def msg_ok(r, txt, nome):
    checa(r.status_code == 200 and txt in r.text, f'{nome}: HTTP {r.status_code}' + ('' if txt in r.text else f' (sem "{txt}")'))

# ---------- 1. painel: lista vazia de unidades novas, modelo como exemplo ----------
r = adm.get('/admin/estrutura'); msg_ok(r, 'Informações institucionais (PNTP 2026)', 'lista do painel')
checa('Secretaria Antiga da Carta' in r.text and 'Estrutura organizacional' in r.text, 'lista mostra a unidade antiga e o item no menu')
r = post(adm, '/admin/estrutura', {'acao': 'modelo'}); msg_ok(r, 'criada(s) como exemplo', 'estrutura-modelo')
n_mod = db.um(B, 'SELECT count(*) n FROM secretarias WHERE exemplo')['n']
checa(n_mod == len(E.MODELO['executivo']), f'modelo: {n_mod} unidades de exemplo')
rh = db.um(B, "SELECT s.pai_id, p.nome FROM secretarias s JOIN secretarias p ON p.id=s.pai_id WHERE s.nome='Departamento de Recursos Humanos'")
checa(rh and rh['nome'] == 'Secretaria de Administração', 'modelo: departamento vinculado à secretaria')
r = post(adm, '/admin/estrutura', {'acao': 'modelo'}); msg_ok(r, 'já está toda cadastrada', 'modelo não duplica')
t = pub.get('/estrutura').text
checa('Gabinete do Prefeito' in t and 'class="exemplo"' in t and 'são um modelo' in t, 'portal: unidades-modelo marcadas como exemplo')

# ---------- 2. criar unidades; árvore; nome repetido em outro ramo; ciclo recusado ----------
checa(ed.get('/admin/estrutura/nova').status_code == 403, 'editor não cria unidade')
r = post(adm, '/admin/estrutura/nova', {'nome': 'Secretaria de Teste da Saúde', 'sigla': 'STS', 'tipo': 'secretaria', 'ordem': '5', 'resumo': 'Cuida das unidades de saúde do município (exemplo de teste).', 'publicada': '1', 'icone': 'saude'})
msg_ok(r, 'Unidade criada', 'cria secretaria')
SAU = db.um(B, "SELECT * FROM secretarias WHERE nome='Secretaria de Teste da Saúde'")
checa(SAU['slug'] == 'secretaria-de-teste-da-saude', 'slug sem acentos')
r = post(adm, '/admin/estrutura/nova', {'nome': 'Departamento Administrativo', 'tipo': 'departamento', 'pai_id': str(SAU['id']), 'publicada': '1'}, form_url='/admin/estrutura/nova')
DEP = db.um(B, "SELECT * FROM secretarias WHERE nome='Departamento Administrativo' AND pai_id=%s", (SAU['id'],))
checa(DEP is not None, 'cria departamento vinculado')
ADM_ID = db.um(B, "SELECT id FROM secretarias WHERE nome='Secretaria de Administração'")['id']
post(adm, '/admin/estrutura/nova', {'nome': 'Departamento Administrativo', 'tipo': 'departamento', 'pai_id': str(ADM_ID), 'publicada': '1'}, form_url='/admin/estrutura/nova')
checa(db.um(B, "SELECT count(*) n FROM secretarias WHERE nome='Departamento Administrativo'")['n'] == 2, 'mesmo nome em ramos diferentes')
r = post(adm, '/admin/estrutura/nova', {'nome': 'Departamento Administrativo', 'tipo': 'departamento', 'pai_id': str(ADM_ID)}, form_url='/admin/estrutura/nova')
checa('mesmo ramo' in r.text, 'mesmo nome no mesmo ramo recusado')
U = f"/admin/estrutura/{SAU['id']}"
r = post(adm, U, {'acao': 'dados', 'nome': SAU['nome'], 'tipo': 'secretaria', 'pai_id': str(DEP['id']), 'publicada': '1'})
checa('abaixo dela mesma' in r.text and db.um(B, 'SELECT pai_id FROM secretarias WHERE id=%s', (SAU['id'],))['pai_id'] is None, 'ciclo na árvore recusado')
arv = E.arvore(E.unidades(B))
pos = {x['id']: i for i, x in enumerate(arv)}
checa(pos[SAU['id']] < pos[DEP['id']] and next(x for x in arv if x['id'] == DEP['id'])['nivel'] == 1, 'árvore: pai antes do filho, nível 1')

# ---------- 2b. miniatura (thumbnail) do cartão em /estrutura (04/12/2026) ----------
def DADOS_SAU():
    s = db.um(B, 'SELECT * FROM secretarias WHERE id=%s', (SAU['id'],))
    return {'acao': 'dados', 'nome': s['nome'], 'tipo': s['tipo'], 'pai_id': str(s['pai_id'] or ''), 'ordem': str(s['ordem']), 'sigla': s['sigla'] or '',
            'resumo': s['resumo'] or '', 'unidades': s['unidades'] or '', 'icone': s['icone'] or '', 'publicada': '1' if s['publicada'] else ''}
r = post(adm, U, {**DADOS_SAU()}, files={'miniatura': ('m.png', png(320, 180), 'image/png')}, form_url=U)
mini = db.um(B, 'SELECT miniatura FROM secretarias WHERE id=%s', (SAU['id'],))['miniatura']
checa(mini.startswith('/midia/') and mini.endswith('.webp'), 'miniatura gravada (WEBP)')
checa('Miniatura do cartão' in adm.get(U).text and f'src="{mini}"' in adm.get(U).text, 'painel mostra a miniatura atual')
t = pub.get('/estrutura').text
checa(re.search(r'<a class="un-thumb" href="/estrutura/' + re.escape(SAU['slug']) + r'"[^>]*aria-hidden="true"><img src="' + re.escape(mini), t), 'cartão da unidade com a miniatura')
checa('class="un-thumb vazio"' in t, 'unidade sem imagem: cartão com a sigla/iniciais')
r = post(adm, U, {**DADOS_SAU()}, files={'miniatura': ('x.png', b'nao e imagem', 'image/png')}, form_url=U)
checa(db.um(B, 'SELECT miniatura FROM secretarias WHERE id=%s', (SAU['id'],))['miniatura'] == mini, 'arquivo inválido não troca a miniatura')
post(adm, U, {**DADOS_SAU(), 'sem_miniatura': '1'}, form_url=U)
checa(db.um(B, 'SELECT miniatura FROM secretarias WHERE id=%s', (SAU['id'],))['miniatura'] == '', 'miniatura removida')
post(adm, U, {**DADOS_SAU()}, files={'miniatura': ('m.png', png(320, 180), 'image/png')}, form_url=U)

# ---------- 3. competências (HTML limpo), norma, história ----------
r = post(adm, U, {'acao': 'competencias', 'competencias': '', 'html': '<h1>Compete</h1><ul><li>Planejar a atenção básica</li><li>Vigilância em saúde</li></ul><script>alert(1)</script>',
                  'norma': 'Lei Complementar de exemplo nº 1/2026', 'norma_url': 'javascript:alert(1)'}, form_url=U + '?aba=competencias')
checa('https://' in r.text and not db.um(B, 'SELECT norma FROM secretarias WHERE id=%s', (SAU['id'],))['norma'], 'link da norma inseguro recusado')
r = post(adm, U, {'acao': 'competencias', 'competencias': '', 'html': '<h1>Compete</h1><ul><li>Planejar a atenção básica</li><li>Vigilância em saúde</li></ul><script>alert(1)</script>',
                  'norma': 'Lei Complementar de exemplo nº 1/2026', 'norma_url': '/legislacao'}, form_url=U + '?aba=competencias')
x = db.um(B, 'SELECT * FROM secretarias WHERE id=%s', (SAU['id'],))
checa('<script' not in x['competencias_html'] and '<h2>' in x['competencias_html'] and 'Vigilância em saúde' in x['competencias'], 'competências: HTML limpo e texto extraído')
post(adm, U, {'acao': 'historia', 'historia': 'Criada em 1990 (texto de exemplo).\n\nReorganizada em 2021.', 'html': ''}, form_url=U + '?aba=historia')

# ---------- 4. responsável: atual, foto, biografia; passar para anteriores ----------
r = post(adm, U, {'acao': 'dir_salvar', 'nome': 'Pessoa Exemplo Atual', 'cargo': 'Secretária Municipal de Saúde (exemplo)', 'ato': 'Portaria de exemplo nº 1/2025',
                  'email': 'saude@pmbora.invalid', 'telefone': '(14) 3333-0000', 'inicio': '2025-01-02', 'html': '<p>Enfermeira, <strong>especialista</strong> em saúde pública.</p>'},
         files={'foto': ('f.png', png(), 'image/png')}, form_url=U + '?aba=responsavel')
msg_ok(r, 'Responsável salvo', 'cadastra responsável')
post(adm, U, {'acao': 'dir_salvar', 'nome': 'Pessoa Exemplo Anterior', 'cargo': 'Secretário Municipal de Saúde (exemplo)', 'inicio': '2021-01-01', 'fim': '2024-12-31'}, form_url=U + '?aba=responsavel')
r = post(adm, U, {'acao': 'dir_salvar', 'nome': 'X', 'cargo': ''}, form_url=U + '?aba=responsavel'); checa('nome e o cargo' in r.text, 'responsável sem nome/cargo recusado')
r = post(adm, U, {'acao': 'dir_salvar', 'nome': 'Pessoa Datas', 'cargo': 'Cargo', 'inicio': '2025-02-01', 'fim': '2025-01-01'}, form_url=U + '?aba=responsavel')
checa('antes do início' in r.text, 'saída antes do início recusada')
atuais, anteriores = E.dirigentes(B, SAU['id'])
checa(len(atuais) == 1 and atuais[0]['foto'].startswith('/midia/') and len(anteriores) == 1, 'um atual com foto e um anterior')

# ---------- 5. contatos e horários ----------
r = post(adm, U, {'acao': 'atendimento', 'telefone': '(14) 3333-0000', 'email': 'nao-e-email', '_dias': ['seg-sex'], '_inicio': ['08:00'], '_fim': ['17:00']}, form_url=U + '?aba=atendimento')
checa('e-mail inválido' in r.text, 'e-mail inválido recusado')
r = post(adm, U, {'acao': 'atendimento', '_dias': ['seg-sex'], '_inicio': ['17:00'], '_fim': ['08:00']}, form_url=U + '?aba=atendimento')
checa('depois do início' in r.text, 'horário invertido recusado')
r = post(adm, U, {'acao': 'atendimento', 'endereco': 'Rua de Exemplo, 100, Centro', 'cep': '19740-000', 'telefone': '(14) 3333-0000 / (14) 3333-0001', 'whatsapp': '(14) 99999-0000',
                  'email': 'saude@pmbora.invalid', 'posicao': '-22.1101, -50.5401', '_dias': ['seg-sex', 'seg-sex', ''], '_inicio': ['08:00', '13:00', ''], '_fim': ['11:00', '17:00', ''],
                  'horario_obs': 'Plantão aos sábados (exemplo).'}, form_url=U + '?aba=atendimento')
msg_ok(r, 'Contatos e horários salvos', 'salva contatos e horários')
x = db.um(B, 'SELECT * FROM secretarias WHERE id=%s', (SAU['id'],))
checa(len(x['horarios']) == 2 and x['lat'] and E.horario_texto(x['horarios'])[0] == 'Segunda a sexta, das 8h às 11h', 'horário partido gravado e legível')
checa(E.aberto_agora(x['horarios'], datetime(2026, 12, 2, 9, 30)) is True and E.aberto_agora(x['horarios'], datetime(2026, 12, 2, 12, 0)) is False
      and E.aberto_agora(x['horarios'], datetime(2026, 12, 5, 9, 30)) is False, 'aberto agora: dia útil, intervalo e sábado')
checa(E.whatsapp_link('(14) 99999-0000') == 'https://wa.me/5514999990000' and E.tel_link('(14) 3333-0000') == 'tel:+551433330000', 'links de WhatsApp e telefone')

# ---------- 6. redes sociais ----------
r = post(adm, U, {'acao': 'redes', '_tipo': ['instagram'], '_url': ['https://exemplo.invalid/perfil']}, form_url=U + '?aba=redes')
checa('própria rede' in r.text, 'rede com endereço de outro site recusada')
r = post(adm, U, {'acao': 'redes', '_tipo': ['instagram', 'facebook'], '_url': ['https://www.instagram.com/saude.exemplo', '']}, form_url=U + '?aba=redes')
checa(db.um(B, 'SELECT redes FROM secretarias WHERE id=%s', (SAU['id'],))['redes'][0]['tipo'] == 'instagram', 'rede da unidade salva; linha vazia ignorada')

# ---------- 7. galeria ----------
r = post(adm, U, {'acao': 'midia_foto', 'titulo': 'Equipe', 'tem_pessoas': '1'}, files={'arquivo': ('a.png', png(), 'image/png')}, form_url=U + '?aba=galeria')
checa('autorização de uso de imagem' in r.text, 'foto com pessoas sem autorização recusada')
post(adm, U, {'acao': 'midia_foto', 'titulo': 'Fachada da unidade', 'alt': 'Fachada de exemplo', 'credito': 'Fotógrafo Exemplo'}, files={'arquivo': ('a.png', png(), 'image/png')}, form_url=U + '?aba=galeria')
post(adm, U, {'acao': 'midia_video', 'link': 'https://youtu.be/dQw4w9WgXcQ', 'titulo': 'Vídeo de exemplo da unidade'}, form_url=U + '?aba=galeria')
r = post(adm, U, {'acao': 'midia_video', 'link': 'https://exemplo.invalid/v', 'titulo': 'Ruim'}, form_url=U + '?aba=galeria'); checa('YouTube' in r.text, 'vídeo fora do YouTube recusado')
checa(len(E.midias(B, SAU['id'])) == 2, 'galeria com foto e vídeo')

# ---------- 8. perguntas frequentes (unidade e órgão) ----------
post(adm, U, {'acao': 'faq_salvar', 'pergunta': 'Como agendar consulta na unidade de exemplo?', 'resposta': 'Pelo telefone da unidade (resposta de exemplo).', 'html': '', 'publicada': '1'}, form_url=U + '?aba=perguntas')
post(adm, U, {'acao': 'faq_salvar', 'pergunta': 'Pergunta oculta de exemplo?', 'resposta': 'Oculta.', 'html': ''}, form_url=U + '?aba=perguntas')
r = post(adm, '/admin/estrutura/perguntas', {'acao': 'faq_salvar', 'pergunta': 'Qual o horário da Prefeitura (exemplo)?', 'resposta': 'De segunda a sexta (exemplo).', 'html': '', 'publicada': '1'})
msg_ok(r, 'Pergunta salva', 'pergunta geral')
checa(len(E.perguntas(B, todas=True)) == 2, 'perguntas públicas: só as publicadas')

# ---------- 9. portal: lista, filtro, organograma, perfil, dados abertos, perguntas, /governo, Paço, Fale conosco ----------
t = pub.get('/estrutura').text
checa('<h1>Estrutura organizacional</h1>' in t and t.count('Base legal:') == 1 and 'PNTP 2026, critérios 2.1' in t, '/estrutura: título e base legal uma vez')
checa('Pessoa Exemplo Atual' in t and 'mailto:saude@pmbora.invalid' in t and 'Segunda a sexta, das 8h às 11h' in t and 'Unidades vinculadas (1)' in t, '/estrutura: responsável, e-mail, horário e vinculadas no cartão')
checa(t.find('Secretaria de Teste da Saúde') < t.find('Departamento Administrativo'), 'lista em árvore (pai antes)')
t = pub.get('/estrutura?q=vigilancia').text
checa('Secretaria de Teste da Saúde' in t and 'Gabinete do Prefeito' not in t, 'filtro busca nas competências, sem acento')
t = pub.get('/estrutura?q=administrativo').text
checa('Vinculada a Secretaria de Teste da Saúde' in t and 'Vinculada a Secretaria de Administração' in t, 'filtro: lista plana com a unidade superior')
t = pub.get('/estrutura?ver=organograma').text
checa('class="org-grade"' in t and t.count('class="org-no') >= n_mod + 3, 'organograma desenhado com todas as unidades')
t = pub.get(f"/estrutura/{SAU['slug']}").text
for k, nome in [('Pessoa Exemplo Atual', 'responsável'), ('especialista', 'biografia'), ('Portaria de exemplo nº 1/2025', 'ato de nomeação'), ('Planejar a atenção básica', 'competências'),
                ('Lei Complementar de exemplo nº 1/2026', 'norma'), ('Criada em 1990', 'história'), ('Departamento Administrativo', 'vinculadas'), ('https://wa.me/5514999990000', 'WhatsApp'),
                ('tel:+551433330000', 'telefone'), ('openstreetmap.org', 'mapa'), ('Plantão aos sábados', 'obs. horário'), ('instagram.com/saude.exemplo', 'rede'),
                ('Fachada da unidade', 'foto'), ('data-yt="dQw4w9WgXcQ"', 'vídeo clique-para-carregar'), ('Pessoa Exemplo Anterior', 'anteriores'),
                ('Como agendar consulta', 'pergunta'), ('Base legal:', 'base legal')]:
    checa(k in t, f'perfil da unidade: {nome}')
checa('Pergunta oculta' not in t and '<script' not in t.split('Competências e atribuições')[1].split('</section>')[0], 'perfil: pergunta oculta fora; sem script')
checa(pub.get(f"/estrutura/{DEP['slug']}").text.count('Secretaria de Teste da Saúde') >= 1 and 'aria-label="Você está em"' in pub.get(f"/estrutura/{DEP['slug']}").text, 'migalha com a unidade superior')
checa(pub.get('/estrutura/nao-existe').status_code == 404, 'unidade inexistente: 404')
j = pub.get('/estrutura.json').json()
reg = next(x for x in j['registros'] if x['nome'] == 'Secretaria de Teste da Saúde')
checa(reg['responsavel'] == 'Pessoa Exemplo Atual' and reg['email'] == 'saude@pmbora.invalid' and 'Vigilância' in reg['competencias'], 'JSON com responsável, contato e competências')
c = pub.get('/estrutura.csv'); checa(c.headers['content-type'].startswith('text/csv') and 'Unidade superior' in c.text and 'Departamento Administrativo' in c.text, 'CSV')
t = pub.get('/perguntas-frequentes').text
checa('Qual o horário da Prefeitura' in t and 'Como agendar consulta' in t and 'Pergunta oculta' not in t and 'critério 2.7' in t, '/perguntas-frequentes')
checa('Como agendar' in pub.get('/perguntas-frequentes?q=agendar').text and 'Qual o horário' not in pub.get('/perguntas-frequentes?q=agendar').text, 'busca nas perguntas')
r = pub.get('/governo', follow_redirects=False); checa(r.status_code == 302 and r.headers['location'] == '/estrutura', '/governo leva para /estrutura')
h = pub.get('/').text
i = h.find('class="paco')
checa(i > 0 and 'href="/estrutura"' in h[i:h.find('</section>', i)] and 'Secretarias e departamentos' in h[i:h.find('</section>', i)], 'botão no cartão do Paço')
t = pub.get('/fale-conosco').text; checa('Secretaria de Teste da Saúde' in t and __import__('app.estrutura', fromlist=['x']).rotulo_botao(B) in t, 'Fale conosco com os contatos das unidades')
b = pub.get('/busca?q=vigilancia').text; checa('Secretaria de Teste da Saúde' in b, 'busca geral encontra a unidade')

# ---------- 10. oculta não aparece; período eleitoral ----------
post(adm, U, {'acao': 'publicar'}, form_url=U)
checa(pub.get(f"/estrutura/{SAU['slug']}").status_code == 404 and 'Secretaria de Teste da Saúde' not in pub.get('/estrutura').text, 'unidade oculta fora do portal')
post(adm, U, {'acao': 'publicar'}, form_url=U)
o_def = eleicao.em_defeso
eleicao.em_defeso = lambda b, d=None: True
try:
    t = pub.get(f"/estrutura/{SAU['slug']}").text
    checa('Pessoa Exemplo Atual' in t and 'Portaria de exemplo' in t and 'saude@pmbora.invalid' in t, 'defeso: nome, ato e contatos ficam')
    checa('especialista' not in t and 'Fachada da unidade' not in t and 'data-yt=' not in t and '/midia/' not in t.split('id="h-resp"')[1].split('</section>')[0], 'defeso: sem foto, biografia e galeria')
finally:
    eleicao.em_defeso = o_def

# ---------- 11. permissões: editor edita conteúdo, não move; validador só a própria unidade ----------
r = post(ed, U, {'acao': 'dados', 'nome': 'Nome trocado', 'tipo': 'gabinete', 'pai_id': str(ADM_ID), 'resumo': 'Resumo pelo editor (exemplo).', 'publicada': ''}, form_url=U)
x = db.um(B, 'SELECT * FROM secretarias WHERE id=%s', (SAU['id'],))
checa(x['nome'] == 'Secretaria de Teste da Saúde' and x['pai_id'] is None and x['publicada'] and x['resumo'].startswith('Resumo pelo editor'), 'editor: muda o resumo, não nome/vínculo/publicação')
checa(post(ed, U, {'acao': 'apagar'}, form_url=U).status_code == 403, 'editor não apaga')
VID = db.um(B, "SELECT id FROM usuarios WHERE email='val.est@pmbora.localhost'")['id']
db.exe(B, 'UPDATE usuarios SET secretaria_id=%s WHERE id=%s', (SAU['id'], VID))
val = cli('val.est@pmbora.localhost')
checa(val.get(f"/admin/estrutura/{DEP['id']}?aba=historia").status_code == 200, 'validador edita unidade vinculada à dele')
checa(val.get(f'/admin/estrutura/{ADM_ID}').status_code == 403, 'validador não edita outra secretaria')
checa(cli().get('/admin/estrutura', follow_redirects=False).status_code in (303, 307), 'sem login: vai para o login')

# ---------- 12. apagar: com vinculadas recusa ----------
r = post(adm, U, {'acao': 'apagar'}, form_url=U); checa('mova ou apague' in r.text, 'apagar com vinculadas recusado')

# ---------- 13. PNTP: 2.1–2.3 e 2.7 automáticos quando completos ----------
med = pntp_auto.medir(PM, hoje)
checa(med['2.1']['itens'] is None and med['2.7']['itens'], 'PNTP: sem norma, 2.1 fica para marcação; 2.7 automático')
r = post(adm, '/admin/estrutura/configuracao', {'acao': 'salvar', 'norma': 'Lei Complementar de exemplo nº 2/2026 (estrutura administrativa)', 'norma_url': ''})
msg_ok(r, 'Configuração salva', 'norma geral')
for y in db.todos(B, 'SELECT id FROM secretarias WHERE exemplo OR id NOT IN (%s, %s)', (SAU['id'], DEP['id'])):
    db.exe(B, 'DELETE FROM secretarias WHERE id=%s', (y['id'],))
post(adm, f"/admin/estrutura/{DEP['id']}", {'acao': 'competencias', 'competencias': 'Apoio administrativo (exemplo).', 'html': ''}, form_url=f"/admin/estrutura/{DEP['id']}?aba=competencias")
post(adm, f"/admin/estrutura/{DEP['id']}", {'acao': 'dir_salvar', 'nome': 'Chefe Exemplo', 'cargo': 'Diretor(a) (exemplo)'}, form_url=f"/admin/estrutura/{DEP['id']}?aba=responsavel")
med = pntp_auto.medir(PM, hoje)
checa(all(med[k]['itens'] and all(med[k]['itens'].values()) for k in ('2.1', '2.2', '2.3', '2.7')), 'PNTP 2.1, 2.2, 2.3 e 2.7 atendidos')
checa('Norma que institui a estrutura' in pub.get('/estrutura').text and 'Lei Complementar de exemplo nº 2/2026' in pub.get('/estrutura').text, 'norma geral na página')
pdf = b'%PDF-1.4\n% teste\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'
r = adm.post('/admin/estrutura/configuracao', data={'csrf': tok(adm, '/admin/estrutura/configuracao'), 'acao': 'organograma'}, files={'arquivo': ('org.pdf', pdf, 'application/pdf')}, follow_redirects=True)
checa('Organograma (PDF)' in pub.get('/estrutura').text, 'organograma em arquivo vira botão')

# ---------- 14. Câmara: mesma página, com a Mesa Diretora ----------
cm = TestClient(app, base_url='http://cmbora.localhost')
t = cm.get('/estrutura').text
checa(cm.get('/estrutura').status_code == 200 and '/vereadores' in t and 'ainda não foi publicada' in t, 'Câmara: /estrutura com link da Mesa')
checa('Departamentos da Câmara' in cm.get('/').text or 'class="paco' not in cm.get('/').text, 'Câmara: botão no cartão da sede, quando o bloco está na página')

if erros:
    print('ERROS:', len(erros)); [print(e) for e in erros]; sys.exit(1)
print('estrutura: tudo ok')
