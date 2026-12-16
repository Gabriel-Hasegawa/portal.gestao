"""Painel: Estrutura organizacional (04/12/2026) — unidades em árvore, perfil público completo, responsáveis,
horários, redes sociais, galeria, perguntas frequentes e a norma que institui a estrutura (PNTP 2.1–2.8).

Quem faz o quê:
- administrador e DTIC (publicador): criam, movem, publicam e apagam unidades; norma geral; estrutura-modelo;
- editor: edita o conteúdo de qualquer unidade;
- responsável/validador da Carta: edita o conteúdo da própria unidade e das vinculadas a ela."""
import re
from datetime import date
from fastapi.responses import JSONResponse
from fastapi import APIRouter, Request, HTTPException
from . import config, db, editor as ED, estrutura as E, vitrine as VT
from .web import ir, exige, auditar
from .admin import T

r = APIRouter(prefix='/_a')
ABAS = [('dados', 'Dados'), ('competencias', 'Competências e norma'), ('historia', 'História'), ('responsavel', 'Responsável'),
        ('atendimento', 'Contatos e horários'), ('redes', 'Redes sociais'), ('galeria', 'Fotos e vídeos'), ('perguntas', 'Perguntas frequentes'), ('consultas', 'Dados das consultas')]
ABAS_SIMPLES = [('dados', 'Dados'), ('consultas', 'Dados das consultas')]      # 07/12/2026: cadastro simplificado, tudo numa tela
GERE = {'admin', 'publicador'}             # criam, movem, publicam e apagam unidades
EDITA_TUDO = {'admin', 'publicador', 'editor'}


async def _form(request):
    """Como web.ler_form, mas os campos repetidos cujo nome começa com "_" (linhas de horário, redes, álbuns) vêm em lista."""
    f = await request.form()
    if f.get('csrf') != request.session.get('csrf'):
        raise HTTPException(400, 'Formulário expirado. Volte e tente de novo.')
    d = {k: (v.strip() if isinstance(v, str) else v) for k, v in f.items()}
    for k in set(f.keys()):
        if k.startswith('_'):
            d[k] = f.getlist(k)
    return d

def _int(v):
    return int(v) if str(v or '').isdigit() else 0

def _txt(f, k, n):
    return re.sub(r'\s+', ' ', str(f.get(k) or '')).strip()[:n]

def _arquivo(f, k):
    a = f.get(k)
    return a if a is not None and not isinstance(a, str) and getattr(a, 'filename', '') else None

def pode_unidade(u, b, sid):
    """Editor e acima: qualquer unidade. Responsável/validador da Carta: a própria unidade e as que ficam abaixo dela."""
    if u['perfil'] in EDITA_TUDO:
        return True
    if u['perfil'] != 'validador':
        return False
    minha = (db.um(b, 'SELECT secretaria_id FROM usuarios WHERE id=%s', (u['id'],)) or {}).get('secretaria_id')
    return bool(minha) and (sid == minha or sid in E.descendentes(b, minha))

def _unidade(request, sid, gerir=False):
    u = exige(request, 'estrutura_ver'); b = request.state.orgao['banco']
    x = db.um(b, 'SELECT * FROM secretarias WHERE id=%s', (sid,))
    if not x:
        raise HTTPException(404, 'Unidade não encontrada.')
    if gerir and u['perfil'] not in GERE:
        raise HTTPException(403, 'Só o administrador ou a DTIC criam, movem, publicam e apagam unidades.')
    if not pode_unidade(u, b, sid):
        raise HTTPException(403, 'Seu perfil não edita esta unidade.')
    return u, b, x

def _rico(f, campo):
    """(texto, html) a partir do editor: com HTML, limpa no servidor e tira o texto dele; sem, fica o texto simples."""
    h = (f.get('html') or '').strip()
    if h:
        limpo, _ = ED.limpar(h)
        return ED.texto(limpo)[:20000], limpo[:60000]
    return str(f.get(campo) or '').strip()[:20000], ''

def _legislacao(b, atual_id=None):
    """Para a escolha do ato com busca (admin/_ato.html, 05/12/2026): se há atos, os tipos (filtro) e o ato já escolhido.
    A lista em si vem da busca (/admin/legislacao-busca); antes, um select com os 400 atos mais recentes."""
    try:
        tem = bool(db.um(b, 'SELECT 1 x FROM legislacao LIMIT 1'))
    except Exception:
        return None
    if not tem:
        return None
    tipos = [r['tipo'] for r in db.todos(b, 'SELECT tipo, count(*) n FROM legislacao GROUP BY tipo ORDER BY n DESC, tipo')]
    atual = db.um(b, 'SELECT id, tipo, numero, ano, ementa FROM legislacao WHERE id=%s', (atual_id,)) if atual_id else None
    return {'tem': True, 'tipos': tipos, 'atual': atual}

_ACENTOS = ('áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ', 'aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOOUUUUC')

def _sem_acento(s):
    return str(s or '').translate(str.maketrans(*_ACENTOS)).lower()

@r.get('/legislacao-busca')
def legislacao_busca(request: Request, q: str = '', tipo: str = ''):
    """Busca de atos para a escolha da norma (estrutura e unidades): cada palavra precisa aparecer no tipo, número/ano ou ementa."""
    exige(request, 'editar'); b = request.state.orgao['banco']
    alvo = f"lower(translate(tipo || ' ' || numero || '/' || coalesce(ano::text, '') || ' ' || coalesce(ano::text, '') || ' ' || ementa, '{_ACENTOS[0]}', '{_ACENTOS[1]}'))"
    w, p = [], []
    for t in _sem_acento(q).replace('nº', ' ').replace('n°', ' ').split()[:8]:
        w.append(f'{alvo} LIKE %s'); p.append('%' + t.replace('%', '').replace('_', '')[:60] + '%')
    if tipo.strip():
        w.append('tipo = %s'); p.append(tipo.strip()[:80])
    onde = (' WHERE ' + ' AND '.join(w)) if w else ''
    try:
        total = db.um(b, 'SELECT count(*) n FROM legislacao' + onde, p)['n']
        itens = db.todos(b, 'SELECT id, tipo, numero, ano, data, ementa FROM legislacao' + onde + ' ORDER BY data DESC NULLS LAST, id DESC LIMIT 30', p)
    except Exception:
        total, itens = 0, []
    def rot(a):
        return f"{a['tipo']}" + (f" nº {a['numero']}" if a['numero'] else '') + (f"/{a['ano']}" if a['ano'] else '')
    return JSONResponse({'total': total, 'itens': [{'id': a['id'], 'rotulo': rot(a), 'ementa': (a['ementa'] or '')[:220],
                                                    'data': a['data'].strftime('%d/%m/%Y') if a['data'] else ''} for a in itens]},
                        headers={'Cache-Control': 'no-store'})


# ---------------- lista ----------------
@r.get('/estrutura')
def lista(request: Request):
    u = exige(request, 'estrutura_ver'); o = request.state.orgao; b = o['banco']
    itens = E.arvore(E.unidades(b, publicas=False))
    for x in itens:
        x['pode'] = pode_unidade(u, b, x['id'])
    return T('estrutura', request, u, itens=itens, med=E.medida(b), conf=E.conf(b), atualizada=E.atualizada_em(b), gere=u['perfil'] in GERE,
             tem_modelo=bool(E.MODELO.get(o['tipo'])))

@r.post('/estrutura')
async def lista_post(request: Request):
    u = exige(request, 'estrutura_ver'); o = request.state.orgao; b = o['banco']
    f = await _form(request)
    if u['perfil'] not in GERE:
        raise HTTPException(403)
    if f.get('acao') == 'modelo':
        n = E.criar_modelo(b, o['tipo'], u['nome'])
        auditar(request, f'Estrutura: {n} unidade(s) da estrutura-modelo criada(s) como exemplo')
        return ir('/admin/estrutura', f'{n} unidade(s) criada(s) como exemplo. Edite cada uma com os dados reais (ao salvar, deixa de ser exemplo) ou apague as que o órgão não tem.' if n else 'A estrutura-modelo já está toda cadastrada.', request)
    raise HTTPException(400)


# ---------------- configuração geral: norma, apresentação e organograma (PNTP 2.1) ----------------
@r.get('/estrutura/configuracao')
def configuracao(request: Request):
    u = exige(request, 'estrutura_ver'); b = request.state.orgao['banco']
    if u['perfil'] not in GERE:
        raise HTTPException(403)
    return T('estrutura_config', request, u, conf=E.conf(b), atos=_legislacao(b, (E.conf(b) or {}).get('legislacao_id')))

@r.post('/estrutura/configuracao')
async def configuracao_post(request: Request):
    u = exige(request, 'estrutura_ver'); o = request.state.orgao; b = o['banco']
    if u['perfil'] not in GERE:
        raise HTTPException(403)
    f = await _form(request)
    acao = f.get('acao')
    if acao == 'organograma':
        try:
            msg = E.organograma(o, f.get('remover') == '1', await _ler(f.get('arquivo'), 10 * 1024 * 1024 + 1))
        except ValueError as e:
            return ir('/admin/estrutura/configuracao', f'Organograma: {e}', request)
        auditar(request, f'Estrutura: {msg}')
        return ir('/admin/estrutura/configuracao', msg[:1].upper() + msg[1:] + '.', request)
    c = E.conf(b)
    norma, url = _txt(f, 'norma', 200), _txt(f, 'norma_url', 300)
    if url and not (E.URL.match(url) or E.URL_LOCAL.match(url)):
        return ir('/admin/estrutura/configuracao', 'Não salvo: o endereço da norma deve começar com https:// ou ser uma página do portal (/legislacao/…).', request)
    lid = _int(f.get('legislacao_id'))
    if lid and not db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)):
        lid = 0
    c.update(norma=norma, norma_url=url, legislacao_id=lid or None, apresentacao=str(f.get('apresentacao') or '').strip()[:1200],
             atualizado_em=config.agora().astimezone().isoformat())
    db.set_cfg(b, 'estrutura', c)
    auditar(request, 'Estrutura: norma e apresentação atualizadas')
    return ir('/admin/estrutura/configuracao', 'Configuração salva.', request)

async def _ler(arq, limite):
    if arq is None or isinstance(arq, str) or not getattr(arq, 'filename', ''):
        return b''
    return await arq.read(limite)


# ---------------- perguntas frequentes do órgão (PNTP 2.7) ----------------
@r.get('/estrutura/perguntas')
def perguntas(request: Request, ed: int = 0):
    u = exige(request, 'estrutura_ver'); b = request.state.orgao['banco']
    gerais = E.perguntas(b, None, publicas=False)
    por_unidade = db.todos(b, 'SELECT s.id, s.nome, count(p.id) n FROM perguntas_frequentes p JOIN secretarias s ON s.id=p.secretaria_id GROUP BY s.id, s.nome ORDER BY s.nome')
    return T('estrutura_perguntas', request, u, gerais=gerais, por_unidade=por_unidade, ed=next((p for p in gerais if p['id'] == ed), None),
             pode_gerais=u['perfil'] in EDITA_TUDO)

@r.post('/estrutura/perguntas')
async def perguntas_post(request: Request):
    u = exige(request, 'estrutura_ver'); b = request.state.orgao['banco']
    if u['perfil'] not in EDITA_TUDO:
        raise HTTPException(403)
    f = await _form(request)
    msg = _faq(request, u, b, None, f)
    return ir('/admin/estrutura/perguntas', msg, request)

def _faq(request, u, b, sid, f):
    acao, pid = f.get('acao'), _int(f.get('pergunta_id'))
    p = db.um(b, 'SELECT * FROM perguntas_frequentes WHERE id=%s AND secretaria_id IS NOT DISTINCT FROM %s', (pid, sid)) if pid else None
    if pid and not p:
        raise HTTPException(404)
    if acao == 'faq_apagar' and p:
        db.exe(b, 'DELETE FROM perguntas_frequentes WHERE id=%s', (pid,))
        auditar(request, f"Perguntas frequentes: apagada “{p['pergunta'][:60]}”")
        return 'Pergunta apagada.'
    if acao != 'faq_salvar':
        raise HTTPException(400)
    pergunta = _txt(f, 'pergunta', 300)
    texto, html = _rico(f, 'resposta')
    if len(pergunta) < 5 or not texto:
        return 'Não salvo: escreva a pergunta (ao menos 5 caracteres) e a resposta.'
    ordem, pub = max(0, min(999, _int(f.get('ordem')) or 100)), f.get('publicada') == '1'
    if p:
        db.exe(b, 'UPDATE perguntas_frequentes SET pergunta=%s, resposta=%s, resposta_html=%s, ordem=%s, publicada=%s, atualizado_em=now() WHERE id=%s',
               (pergunta, texto, html, ordem, pub, pid))
    else:
        db.exe(b, 'INSERT INTO perguntas_frequentes (secretaria_id, pergunta, resposta, resposta_html, ordem, publicada, criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s)',
               (sid, pergunta, texto, html, ordem, pub, u['nome']))
    auditar(request, f"Perguntas frequentes: “{pergunta[:60]}” salva")
    return 'Pergunta salva.' + ('' if pub else ' Está oculta: marque “Mostrar no portal” para publicar.')


# ---------------- nova unidade ----------------
@r.get('/estrutura/nova')
def nova(request: Request, pai: int = 0):
    u = exige(request, 'estrutura_ver'); b = request.state.orgao['banco']
    if u['perfil'] not in GERE:
        raise HTTPException(403, 'Só o administrador ou a DTIC criam unidades.')
    return T('estrutura_unidade', request, u, x=None, aba='dados', abas=ABAS, pais=E.arvore(E.unidades(b, publicas=False)), pai_sel=pai, tipos=E.TIPOS,
             gere=True, icones=_icones(), rotulo_icone=_rotulos(), dias=E.DIAS)

def _icones():
    from . import fase8 as F8
    return F8.ICONES_EDITORIA

def _rotulos():
    from . import fase8 as F8
    return F8.ROTULO_ICONE

@r.post('/estrutura/nova')
async def nova_post(request: Request):
    u = exige(request, 'estrutura_ver'); o = request.state.orgao; b = o['banco']
    if u['perfil'] not in GERE:
        raise HTTPException(403)
    f = await _form(request)
    try:
        d = _dados(b, f, None)
    except ValueError as e:
        return ir('/admin/estrutura/nova', f'Não salvo: {e}', request)
    d['slug'] = E.novo_slug(b, d['nome'])
    try:
        sid = db.exe(b, f"INSERT INTO secretarias ({', '.join(d)}) VALUES ({', '.join(['%s'] * len(d))}) RETURNING id", tuple(d.values()))['id']
    except Exception:
        return ir('/admin/estrutura/nova', 'Não salvo: já existe uma unidade com esse nome no mesmo ramo da estrutura.', request)
    try:
        _simples(b, sid, f, None)
    except ValueError as e:
        auditar(request, f"Estrutura: unidade “{d['nome']}” criada")
        return ir(f'/admin/estrutura/{sid}', f'Unidade criada, mas os contatos não foram salvos: {e}', request)
    auditar(request, f"Estrutura: unidade “{d['nome']}” criada ({'simplificada' if d['cadastro'] == 'simples' else 'completa'})")
    if d['cadastro'] == 'simples':
        return ir(f'/admin/estrutura/{sid}', 'Unidade criada (cadastro simplificado). Complete o que tiver quando puder.', request)
    return ir(f'/admin/estrutura/{sid}?aba=competencias', 'Unidade criada. Agora descreva as competências e cadastre o responsável, os contatos e o horário.', request)

def _dados(b, f, x):
    nome = _txt(f, 'nome', 120)
    if len(nome) < 3:
        raise ValueError('informe o nome oficial da unidade (ao menos 3 letras).')
    tipo = f.get('tipo') if f.get('tipo') in E.TIPOS else 'secretaria'
    pai = _int(f.get('pai_id')) or None
    if pai:
        if x and (pai == x['id'] or pai in E.descendentes(b, x['id'])):
            raise ValueError('a unidade não pode ficar abaixo dela mesma nem de uma unidade vinculada a ela.')
        if not db.um(b, 'SELECT 1 x FROM secretarias WHERE id=%s', (pai,)):
            pai = None
    from . import fase8 as F8
    return {'nome': nome, 'sigla': _txt(f, 'sigla', 20), 'tipo': tipo, 'pai_id': pai, 'ordem': max(0, min(999, _int(f.get('ordem')) or 100)),
            'resumo': str(f.get('resumo') or '').strip()[:400], 'publicada': f.get('publicada') == '1',
            'icone': f.get('icone') if f.get('icone') in F8.ICONES_EDITORIA else 'predio', 'unidades': _txt(f, 'unidades', 300),
            'cadastro': 'simples' if f.get('cadastro') == 'simples' else ('completo' if f.get('cadastro') == 'completo' or not x else x.get('cadastro') or 'completo')}

def _simples(b, sid, f, x):
    """Cadastro simplificado (07/12/2026): contatos, horário em texto, competências em texto e o responsável (nome e cargo,
    sem exigir ato), tudo opcional. Só age se o formulário trouxe esses campos (simples_campos=1)."""
    if f.get('simples_campos') != '1':
        return
    tel, email = _txt(f, 'telefone', 80), _txt(f, 'email', 200).lower()
    for t in [p.strip() for p in tel.split('/') if p.strip()]:
        if not E.TEL.match(t):
            raise ValueError('telefone com caracteres inválidos (use números, espaço, parênteses, + e -; separe vários com “/”).')
    if email and not E.EMAIL.match(email):
        raise ValueError('e-mail inválido.')
    comp = str(f.get('competencias') or '').strip()[:20000]
    mudou_comp = comp != ((x or {}).get('competencias') or '')
    # 08/12/2026: horário estruturado (dias, início e fim) também no simplificado; a observação segue em texto
    from psycopg.types.json import Jsonb
    horarios = E.ler_horarios(f.get('_dias', []), f.get('_inicio', []), f.get('_fim', [])) if '_dias' in f else (x or {}).get('horarios') or []
    db.exe(b, 'UPDATE secretarias SET telefone=%s, email=%s, endereco=%s, horarios=%s, horario_obs=%s' + (', competencias=%s, competencias_html=%s' if mudou_comp else '') +
           ', atualizado_em=now() WHERE id=%s',
           (tel, email, _txt(f, 'endereco', 300), Jsonb(horarios), _txt(f, 'horario_obs', 300)) + ((comp, '') if mudou_comp else ()) + (sid,))
    nome, cargo = _txt(f, 'resp_nome', 120), _txt(f, 'resp_cargo', 120)
    if not nome:
        return
    if len(nome) < 3:
        raise ValueError('nome do responsável muito curto.')
    if len(cargo) < 2:  # 07/12/2026: cargo em branco no simplificado (o banco exige ao menos 2 letras)
        cargo = 'Responsável'
    atual = db.um(b, 'SELECT id FROM unidade_dirigentes WHERE secretaria_id=%s AND fim IS NULL ORDER BY ordem, id LIMIT 1', (sid,))
    if atual:
        db.exe(b, 'UPDATE unidade_dirigentes SET nome=%s, cargo=%s, exemplo=FALSE WHERE id=%s', (nome, cargo, atual['id']))
    else:
        db.exe(b, "INSERT INTO unidade_dirigentes (secretaria_id, nome, cargo, ato, exemplo) VALUES (%s,%s,%s,'',FALSE)", (sid, nome, cargo))


# ---------------- edição de uma unidade (abas) ----------------
# ---------------- prefeito(a), vice e galeria dos prefeitos (16/12/2026) ----------------
from . import governantes as GV

def _gov(request):
    u = exige(request, 'estrutura_ver'); o = request.state.orgao
    if o['tipo'] == 'legislativo':
        raise HTTPException(404)
    if u['perfil'] not in GERE:
        raise HTTPException(403, 'Só o administrador ou a DTIC cadastram o prefeito, o vice, o chefe de gabinete e a galeria.')
    return u, o, o['banco']

def _antigo_sugerido(b):
    v = db.um(b, 'SELECT dominio FROM migracao_varreduras ORDER BY id DESC LIMIT 1') if db.um(b, "SELECT to_regclass('migracao_varreduras') t")['t'] else None
    return f"https://{v['dominio']}/portal/galeria-de-prefeitos/" if v else ''

@r.get('/estrutura/governo')
def governo(request: Request, id: int = 0, novo: str = ''):
    u, o, b = _gov(request)
    ed = db.um(b, 'SELECT * FROM governantes WHERE id=%s', (id,)) if id else None
    return T('estrutura_governo', request, u, atuais=GV.atuais(b), itens=GV.lista(b), ed=ed, novo=novo in GV.CARGOS and novo,
             cargos=GV.CARGOS, sugerido=_antigo_sugerido(b))

@r.post('/estrutura/governo')
async def governo_post(request: Request):
    u, o, b = _gov(request)
    f = await _form(request)
    acao, gid = f.get('acao'), _int(f.get('id'))
    volta = '/admin/estrutura/governo'
    g = db.um(b, 'SELECT * FROM governantes WHERE id=%s', (gid,)) if gid else None
    if gid and not g:
        raise HTTPException(404)
    if acao == 'importar':
        try:
            msg = GV.importar(o, _txt(f, 'url', 300), u['nome'])
        except ValueError as e:
            return ir(volta, f'Importação: {e}', request)
        auditar(request, f'Estrutura: galeria de prefeitos importada ({msg})')
        return ir(volta, msg, request)
    if acao == 'apagar' and g:
        db.exe(b, 'DELETE FROM governantes WHERE id=%s', (gid,))
        VT.apagar_arquivo(o, g['foto'])
        auditar(request, f"Estrutura: mandato de {g['nome']} apagado")
        return ir(volta, f"Registro de {g['nome']} apagado.", request)
    if acao == 'sem_foto' and g:
        db.exe(b, "UPDATE governantes SET foto='', foto_alt='' WHERE id=%s", (gid,))
        VT.apagar_arquivo(o, g['foto'])
        return ir(f'{volta}?id={gid}', 'Foto removida.', request)
    if acao != 'salvar':
        raise HTTPException(400)
    aqui = f'{volta}?id={gid}' if gid else f"{volta}?novo={f.get('cargo') or 'prefeito'}"
    try:
        cargo = f.get('cargo') if f.get('cargo') in GV.CARGOS else 'prefeito'
        nome = _txt(f, 'nome', 120)
        if len(nome) < 3:
            raise ValueError('informe o nome.')
        email, tel = _txt(f, 'email', 200).lower(), _txt(f, 'telefone', 40)
        if email and not E.EMAIL.match(email):
            raise ValueError('e-mail inválido.')
        if tel and not E.TEL.match(tel):
            raise ValueError('telefone inválido.')
        ato_url = _txt(f, 'ato_url', 300)
        if ato_url and not (E.URL.match(ato_url) or E.URL_LOCAL.match(ato_url)):
            raise ValueError('o link do ato deve começar com https:// ou ser uma página do portal.')
        try:
            inicio = date.fromisoformat(f['inicio']) if f.get('inicio') else None
            fim = date.fromisoformat(f['fim']) if f.get('fim') else None
        except ValueError:
            raise ValueError('data inválida.')
        if inicio and fim and fim < inicio:
            raise ValueError('o fim não pode ser antes do início.')
        texto, html = _rico(f, 'bio')
        campos = {'cargo': cargo, 'nome': nome, 'partido': _txt(f, 'partido', 60), 'inicio': inicio, 'fim': fim, 'email': email, 'telefone': tel,
                  'ato': _txt(f, 'ato', 200), 'ato_url': ato_url, 'bio': texto, 'bio_html': html, 'foto_alt': _txt(f, 'foto_alt', 300)}
        img = _arquivo(f, 'foto')
        if img:
            campos['foto'] = VT.guardar_imagem(o, await img.read(3 * 1024 * 1024 + 1), 800)
            campos['foto_alt'] = campos['foto_alt'] or f'Foto de {nome}'
    except ValueError as e:
        return ir(aqui, f'Não salvo: {e}', request)
    if g:
        db.exe(b, 'UPDATE governantes SET ' + ', '.join(f'{k}=%s' for k in campos) + ' WHERE id=%s', (*campos.values(), gid))
        if img:
            VT.apagar_arquivo(o, g['foto'])
    else:
        campos['criado_por'] = u['nome']
        gid = db.exe(b, f"INSERT INTO governantes ({', '.join(campos)}) VALUES ({', '.join(['%s'] * len(campos))}) RETURNING id", tuple(campos.values()))
    auditar(request, f'Estrutura: {GV.CARGOS[cargo].lower()} {nome} salvo')
    return ir(volta, f'{nome} salvo.', request)


@r.get('/estrutura/{sid}')
def unidade(request: Request, sid: int, aba: str = 'dados', ed: int = 0):
    u, b, x = _unidade(request, sid)
    aba = aba if aba in dict(ABAS) else 'dados'
    E.garantir_slugs(b)
    x = db.um(b, 'SELECT * FROM secretarias WHERE id=%s', (sid,))
    x['horario_linhas'] = E.horario_texto(x['horarios'])
    atuais, anteriores = E.dirigentes(b, sid)
    extra = dict(atuais=atuais, anteriores=anteriores, ed=None)
    if aba == 'responsavel' and ed:
        extra['ed'] = db.um(b, 'SELECT * FROM unidade_dirigentes WHERE id=%s AND secretaria_id=%s', (ed, sid))
    if aba == 'perguntas':
        faq = E.perguntas(b, sid, publicas=False)
        extra.update(faq=faq, ed=next((p for p in faq if p['id'] == ed), None))
    if aba == 'consultas':  # 11/12/2026
        extra.update(consultas_disp=E.consultas_disponiveis(request.state.orgao))
    if aba == 'galeria':
        extra.update(midias=E.midias(b, sid), albuns=db.todos(b, 'SELECT id, titulo, publicado, secretaria_id FROM albuns ORDER BY id DESC LIMIT 200'))
    from .admin_fase9 import REDES
    return T('estrutura_unidade', request, u, x=x, aba=aba, abas=ABAS_SIMPLES if x.get('cadastro') == 'simples' else ABAS, pais=[p for p in E.arvore(E.unidades(b, publicas=False)) if p['id'] != sid and p['id'] not in E.descendentes(b, sid)],
             tipos=E.TIPOS, gere=u['perfil'] in GERE, icones=_icones(), rotulo_icone=_rotulos(), atos=_legislacao(b, x.get('legislacao_id')) if aba == 'competencias' else None, dias=E.DIAS, redes_tipos=REDES,
             filhos=db.todos(b, 'SELECT id, nome FROM secretarias WHERE pai_id=%s ORDER BY ordem, nome', (sid,)), **extra)

@r.post('/estrutura/{sid}')
async def unidade_post(request: Request, sid: int):
    u, b, x = _unidade(request, sid)
    o = request.state.orgao
    f = await _form(request)
    acao = f.get('acao', '')
    aba = {'dados': 'dados', 'modo': 'dados', 'foto': 'dados', 'sem_foto': 'dados', 'competencias': 'competencias', 'historia': 'historia', 'atendimento': 'atendimento',
           'redes': 'redes', 'dir_salvar': 'responsavel', 'dir_encerrar': 'responsavel', 'dir_apagar': 'responsavel', 'dir_sem_foto': 'responsavel',
           'midia_foto': 'galeria', 'midia_video': 'galeria', 'midia_apagar': 'galeria', 'albuns': 'galeria', 'faq_salvar': 'perguntas', 'faq_apagar': 'perguntas', 'consultas': 'consultas'}.get(acao)
    if not aba and acao not in ('apagar', 'publicar'):
        raise HTTPException(400)
    volta = f'/admin/estrutura/{sid}?aba={aba}'
    gere = u['perfil'] in GERE
    try:
        if acao == 'dados':
            d = _dados(b, f, x)
            if not gere:  # quem só edita o conteúdo não move nem publica a unidade
                d.update(pai_id=x['pai_id'], publicada=x['publicada'], tipo=x['tipo'], nome=x['nome'], ordem=x['ordem'])
            d['foto_alt'] = _txt(f, 'foto_alt', 300)
            try:
                db.exe(b, 'UPDATE secretarias SET ' + ', '.join(f'{k}=%s' for k in d) + ', exemplo=FALSE, atualizado_em=now() WHERE id=%s', (*d.values(), sid))
            except Exception:
                return ir(volta, 'Não salvo: já existe uma unidade com esse nome no mesmo ramo da estrutura.', request)
            img = _arquivo(f, 'foto')
            if img:
                nova = VT.guardar_imagem(o, await img.read(3 * 1024 * 1024 + 1), 1600)
                db.exe(b, 'UPDATE secretarias SET foto=%s WHERE id=%s', (nova, sid))
                VT.apagar_arquivo(o, x['foto'])
            mini = _arquivo(f, 'miniatura')  # thumbnail do cartão na lista /estrutura (04/12/2026)
            if mini:
                nova = VT.guardar_imagem(o, await mini.read(3 * 1024 * 1024 + 1), 800)
                db.exe(b, 'UPDATE secretarias SET miniatura=%s WHERE id=%s', (nova, sid))
                VT.apagar_arquivo(o, x['miniatura'])
            elif f.get('sem_miniatura') == '1' and x['miniatura']:
                db.exe(b, "UPDATE secretarias SET miniatura='' WHERE id=%s", (sid,))
                VT.apagar_arquivo(o, x['miniatura'])
            _simples(b, sid, f, x)
            msg = 'Dados salvos.'
        elif acao == 'modo':
            novo = 'simples' if f.get('cadastro') == 'simples' else 'completo'
            db.exe(b, 'UPDATE secretarias SET cadastro=%s WHERE id=%s', (novo, sid))
            msg = 'Cadastro simplificado: tudo numa tela só.' if novo == 'simples' else 'Cadastro completo: use as abas para cada parte.'
        elif acao == 'sem_foto':
            db.exe(b, "UPDATE secretarias SET foto='', foto_alt='', atualizado_em=now() WHERE id=%s", (sid,))
            VT.apagar_arquivo(o, x['foto'])
            msg = 'Foto removida.'
        elif acao == 'competencias':
            texto, html = _rico(f, 'competencias')
            norma, url = _txt(f, 'norma', 200), _txt(f, 'norma_url', 300)
            if url and not (E.URL.match(url) or E.URL_LOCAL.match(url)):
                raise ValueError('o endereço da norma deve começar com https:// ou ser uma página do portal (/legislacao/…).')
            lid = _int(f.get('legislacao_id'))
            lid = lid if lid and db.um(b, 'SELECT 1 x FROM legislacao WHERE id=%s', (lid,)) else None
            db.exe(b, 'UPDATE secretarias SET competencias=%s, competencias_html=%s, norma=%s, norma_url=%s, legislacao_id=%s, exemplo=FALSE, atualizado_em=now() WHERE id=%s',
                   (texto, html, norma, url, lid, sid))
            msg = 'Competências e norma salvas.'
        elif acao == 'historia':
            texto, html = _rico(f, 'historia')
            db.exe(b, 'UPDATE secretarias SET historia=%s, historia_html=%s, exemplo=FALSE, atualizado_em=now() WHERE id=%s', (texto, html, sid))
            msg = 'História salva.'
        elif acao == 'consultas':  # 11/12/2026: dados de consultas externas no perfil
            from psycopg.types.json import Jsonb
            disp = [k for k, _ in E.consultas_disponiveis(o)]
            escolha = [k for k in disp if f.get(f'c_{k}') == '1']
            db.exe(b, 'UPDATE secretarias SET consultas=%s, atualizado_em=now() WHERE id=%s', (Jsonb(escolha), sid))
            msg = f'{len(escolha)} consulta(s) publicada(s) no perfil.' if escolha else 'Nenhuma consulta no perfil.'
        elif acao == 'atendimento':
            msg = _atendimento(b, sid, f)
        elif acao == 'redes':
            msg = _redes(b, sid, f)
        elif acao.startswith('dir_'):
            msg = await _dirigente(request, u, b, o, sid, acao, f)
        elif acao.startswith('midia_') or acao == 'albuns':
            msg = await _galeria(request, u, b, o, sid, acao, f)
        elif acao.startswith('faq_'):
            msg = _faq(request, u, b, sid, f)
            E.tocar(b, sid)
        elif acao == 'publicar':
            if not gere:
                raise HTTPException(403)
            db.exe(b, 'UPDATE secretarias SET publicada = NOT publicada, atualizado_em=now() WHERE id=%s', (sid,))
            auditar(request, f"Estrutura: “{x['nome']}” {'retirada do' if x['publicada'] else 'publicada no'} portal")
            return ir(f'/admin/estrutura/{sid}', 'Unidade ' + ('retirada do portal.' if x['publicada'] else 'publicada no portal.'), request)
        elif acao == 'apagar':
            if not gere:
                raise HTTPException(403)
            if db.um(b, 'SELECT 1 x FROM secretarias WHERE pai_id=%s', (sid,)):
                return ir(f'/admin/estrutura/{sid}', 'Não apagada: antes, mova ou apague as unidades vinculadas a ela.', request)
            uso = db.um(b, """SELECT (SELECT count(*) FROM servicos WHERE secretaria_id=%s) s, (SELECT count(*) FROM conteudos WHERE secretaria_id=%s) c,
                                     (SELECT count(*) FROM usuarios WHERE secretaria_id=%s) u""", (sid, sid, sid))
            if (uso['s'] or uso['u']) and f.get('confirmar') != '1':
                return ir(f'/admin/estrutura/{sid}', f"Esta unidade tem {uso['s']} serviço(s) na Carta e {uso['u']} usuário(s) vinculados. Para manter o histórico, prefira desmarcar "
                          '“Publicada no portal”. Se quiser apagar mesmo assim, marque a confirmação.', request)
            for m in E.midias(b, sid):
                VT.apagar_arquivo(o, m['url'])
            for d in db.todos(b, 'SELECT foto FROM unidade_dirigentes WHERE secretaria_id=%s', (sid,)):
                VT.apagar_arquivo(o, d['foto'])
            VT.apagar_arquivo(o, x['foto'])
            VT.apagar_arquivo(o, x['miniatura'])
            db.exe(b, 'DELETE FROM secretarias WHERE id=%s', (sid,))
            auditar(request, f"Estrutura: unidade “{x['nome']}” apagada")
            return ir('/admin/estrutura', 'Unidade apagada.', request)
    except ValueError as e:
        return ir(volta, f'Não salvo: {e}', request)
    if acao not in ('publicar', 'apagar') and not acao.startswith('faq_'):
        auditar(request, f"Estrutura: “{x['nome']}” — {dict(ABAS).get(aba, aba)} ({acao})")
    return ir(volta, msg, request)


def _atendimento(b, sid, f):
    tel, wa, email, site = _txt(f, 'telefone', 80), _txt(f, 'whatsapp', 40), _txt(f, 'email', 200).lower(), _txt(f, 'site', 300)
    for t in [p.strip() for p in tel.split('/') if p.strip()]:
        if not E.TEL.match(t):
            raise ValueError('telefone com caracteres inválidos (use números, espaço, parênteses, + e -; separe vários com “/”).')
    if wa and not E.whatsapp_link(wa):
        raise ValueError('WhatsApp: informe DDD e número (ex.: 14 99999-0000).')
    if email and not E.EMAIL.match(email):
        raise ValueError('e-mail inválido.')
    if site and not E.URL.match(site):
        raise ValueError('o site deve começar com https://.')
    lat, lon = E.ler_posicao(_txt(f, 'posicao', 60))
    horarios = E.ler_horarios(f.get('_dias', []), f.get('_inicio', []), f.get('_fim', []))
    from psycopg.types.json import Jsonb
    db.exe(b, """UPDATE secretarias SET endereco=%s, cep=%s, telefone=%s, whatsapp=%s, email=%s, site=%s, lat=%s, lon=%s, horarios=%s, horario_obs=%s,
                 exemplo=FALSE, atualizado_em=now() WHERE id=%s""",
           (_txt(f, 'endereco', 300), _txt(f, 'cep', 9), tel, wa, email, site, lat, lon, Jsonb(horarios), _txt(f, 'horario_obs', 300), sid))
    return 'Contatos e horários salvos.'

def _redes(b, sid, f):
    from .admin_fase9 import rede_valida, REDES
    redes, erros = [], []
    for k, (t, url) in enumerate(zip(f.get('_tipo', []), f.get('_url', []))):
        url = (url or '').strip()
        if not url:
            continue
        if not rede_valida(t, url):
            erros.append(f'linha {k + 1} ({REDES.get(t, t)})')
            continue
        redes.append({'tipo': t, 'nome': REDES[t], 'url': url[:300], 'ordem': (k + 1) * 10})
    if erros:
        raise ValueError('use o endereço https:// da própria rede em ' + ', '.join(erros) + '.')
    from psycopg.types.json import Jsonb
    db.exe(b, 'UPDATE secretarias SET redes=%s, atualizado_em=now() WHERE id=%s', (Jsonb(redes), sid))
    return f'Redes sociais salvas ({len(redes)}).'

async def _dirigente(request, u, b, o, sid, acao, f):
    did = _int(f.get('dirigente_id'))
    d = db.um(b, 'SELECT * FROM unidade_dirigentes WHERE id=%s AND secretaria_id=%s', (did, sid)) if did else None
    if did and not d:
        raise HTTPException(404)
    if acao == 'dir_apagar' and d:
        db.exe(b, 'DELETE FROM unidade_dirigentes WHERE id=%s', (did,))
        VT.apagar_arquivo(o, d['foto'])
        E.tocar(b, sid)
        return 'Registro do responsável apagado.'
    if acao == 'dir_sem_foto' and d:
        db.exe(b, "UPDATE unidade_dirigentes SET foto='', foto_alt='' WHERE id=%s", (did,))
        VT.apagar_arquivo(o, d['foto'])
        return 'Foto removida.'
    if acao == 'dir_encerrar' and d:
        try:
            fim = date.fromisoformat(f.get('fim') or '') if f.get('fim') else config.hoje()
        except ValueError:
            raise ValueError('data de saída inválida.')
        if d['inicio'] and fim < d['inicio']:
            raise ValueError('a saída não pode ser antes do início.')
        db.exe(b, 'UPDATE unidade_dirigentes SET fim=%s WHERE id=%s', (fim, did))
        E.tocar(b, sid)
        return f"{d['nome']} passou para a galeria dos responsáveis anteriores."
    if acao != 'dir_salvar':
        raise HTTPException(400)
    nome, cargo = _txt(f, 'nome', 120), _txt(f, 'cargo', 120)
    if len(nome) < 3 or len(cargo) < 2:
        raise ValueError('informe o nome e o cargo do responsável.')
    email, tel = _txt(f, 'email', 200).lower(), _txt(f, 'telefone', 40)
    if email and not E.EMAIL.match(email):
        raise ValueError('e-mail inválido.')
    if tel and not E.TEL.match(tel):
        raise ValueError('telefone inválido.')
    ato_url = _txt(f, 'ato_url', 300)
    if ato_url and not (E.URL.match(ato_url) or E.URL_LOCAL.match(ato_url)):
        raise ValueError('o link do ato deve começar com https:// ou ser uma página do portal.')
    try:
        inicio = date.fromisoformat(f['inicio']) if f.get('inicio') else None
        fim = date.fromisoformat(f['fim']) if f.get('fim') else None
    except ValueError:
        raise ValueError('data inválida.')
    if inicio and fim and fim < inicio:
        raise ValueError('a saída não pode ser antes do início.')
    texto, html = _rico(f, 'bio')
    campos = {'nome': nome, 'cargo': cargo, 'email': email, 'telefone': tel, 'ato': _txt(f, 'ato', 200), 'ato_url': ato_url, 'inicio': inicio, 'fim': fim,
              'ordem': max(0, min(999, _int(f.get('ordem')) or 100)), 'bio': texto, 'bio_html': html, 'foto_alt': _txt(f, 'foto_alt', 300), 'exemplo': False}
    img = _arquivo(f, 'foto')
    if img:
        campos['foto'] = VT.guardar_imagem(o, await img.read(3 * 1024 * 1024 + 1), 800)
    if d:
        db.exe(b, 'UPDATE unidade_dirigentes SET ' + ', '.join(f'{k}=%s' for k in campos) + ' WHERE id=%s', (*campos.values(), did))
        if img:
            VT.apagar_arquivo(o, d['foto'])
    else:
        campos.update(secretaria_id=sid, criado_por=u['nome'])
        db.exe(b, f"INSERT INTO unidade_dirigentes ({', '.join(campos)}) VALUES ({', '.join(['%s'] * len(campos))})", tuple(campos.values()))
    E.tocar(b, sid)
    return 'Responsável salvo.' + (' Com a data de saída preenchida, aparece entre os anteriores.' if fim else '')

async def _galeria(request, u, b, o, sid, acao, f):
    if acao == 'midia_apagar':
        m = db.um(b, 'SELECT * FROM unidade_midias WHERE id=%s AND secretaria_id=%s', (_int(f.get('midia_id')), sid))
        if not m:
            raise HTTPException(404)
        db.exe(b, 'DELETE FROM unidade_midias WHERE id=%s', (m['id'],))
        VT.apagar_arquivo(o, m['url'])
        return 'Item retirado da galeria.'
    if acao == 'albuns':
        marcados = {int(v) for v in f.get('_albuns', []) if str(v).isdigit()}
        db.exe(b, 'UPDATE albuns SET secretaria_id=NULL WHERE secretaria_id=%s', (sid,))
        for a in marcados:
            db.exe(b, 'UPDATE albuns SET secretaria_id=%s WHERE id=%s', (sid, a))
        return f'{len(marcados)} álbum(ns) ligado(s) à unidade.'
    n = db.um(b, 'SELECT count(*) n FROM unidade_midias WHERE secretaria_id=%s', (sid,))['n']
    if n >= 60:
        raise ValueError('a galeria da unidade tem no máximo 60 itens; para mais fotos, use um álbum e ligue-o à unidade.')
    titulo = _txt(f, 'titulo', 160)
    if acao == 'midia_video':
        yid = VT.youtube_id(f.get('link', ''))
        if not yid:
            raise ValueError('cole o link do vídeo no YouTube (youtube.com/watch?v=…, youtu.be/…).')
        if len(titulo) < 3:
            raise ValueError('dê um título ao vídeo (lido pelo leitor de tela).')
        db.exe(b, "INSERT INTO unidade_midias (secretaria_id, tipo, youtube_id, titulo, ordem, criado_por) VALUES (%s,'video',%s,%s,%s,%s)",
               (sid, yid, titulo, (n + 1) * 10, u['nome']))
        return 'Vídeo acrescentado.'
    img = _arquivo(f, 'arquivo')
    if not img:
        raise ValueError('escolha a foto (PNG, JPG ou WEBP, até 3 MB).')
    pessoas, autoriz = f.get('tem_pessoas') == '1', f.get('autorizacao_imagem') == '1'
    if pessoas and not autoriz:
        raise ValueError('foto com pessoas identificáveis só com a autorização de uso de imagem (Código Civil, art. 20; LGPD).')
    url = VT.guardar_imagem(o, await img.read(3 * 1024 * 1024 + 1), 1600)
    db.exe(b, """INSERT INTO unidade_midias (secretaria_id, tipo, url, titulo, alt, credito, tem_pessoas, autorizacao_imagem, ordem, criado_por)
                 VALUES (%s,'foto',%s,%s,%s,%s,%s,%s,%s,%s)""",
           (sid, url, titulo, _txt(f, 'alt', 300), _txt(f, 'credito', 120), pessoas, autoriz, (n + 1) * 10, u['nome']))
    return 'Foto acrescentada.'
