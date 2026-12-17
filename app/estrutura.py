"""Estrutura organizacional (04/12/2026): o portal das Unidades/Secretarias/Departamentos do órgão.

- A tabela `secretarias` é a lista única das unidades administrativas (a Carta de Serviços, as editorias das notícias e o
  Diário já a usavam); agora é uma árvore (`pai_id`) e cada unidade tem perfil público: competências, história, norma de
  criação, endereço, telefones, e-mail, WhatsApp, horários, redes sociais, foto, galeria, perguntas frequentes e o
  responsável atual (com a galeria dos anteriores).
- `/estrutura` lista tudo em árvore com o que o PNTP pede em "Informações institucionais" (2.1 a 2.5, 2.7 e 2.8):
  estrutura e norma que a institui, competências, responsáveis, contatos, horários, perguntas frequentes e redes.
- Período eleitoral (Lei 9.504/1997, art. 73, VI, b): ficam no ar o nome e o cargo do responsável, o ato de nomeação,
  as competências e os contatos (informação obrigatória); saem a foto e a biografia dos dirigentes, a galeria e os álbuns.
- Estrutura-modelo: nomes típicos de unidades, criados como EXEMPLO (marcados no portal) até o órgão editar cada uma.
Nada aqui é específico de um órgão: tudo vem do banco de cada um."""
import re
import unicodedata
from datetime import datetime, time
from . import config, db

TIPOS = {
    'gabinete': 'Gabinete', 'secretaria': 'Secretaria', 'autarquia': 'Autarquia', 'fundacao': 'Fundação', 'fundo': 'Fundo',
    'procuradoria': 'Procuradoria', 'controladoria': 'Controladoria', 'assessoria': 'Assessoria', 'coordenadoria': 'Coordenadoria',
    'diretoria': 'Diretoria', 'departamento': 'Departamento', 'divisao': 'Divisão', 'setor': 'Setor', 'unidade': 'Unidade de atendimento',
    'escola': 'Unidade escolar', 'saude': 'Unidade de saúde', 'conselho': 'Conselho', 'comissao': 'Comissão', 'outro': 'Outro',
}
# Agrupamento dos filtros da página pública
GRUPOS = [('direcao', 'Direção e órgãos de assessoramento', {'gabinete', 'procuradoria', 'controladoria', 'assessoria'}),
          ('secretarias', 'Secretarias e órgãos equivalentes', {'secretaria', 'coordenadoria', 'diretoria'}),
          ('indireta', 'Administração indireta e fundos', {'autarquia', 'fundacao', 'fundo'}),
          ('internas', 'Departamentos, divisões e setores', {'departamento', 'divisao', 'setor'}),
          ('atendimento', 'Unidades de atendimento', {'unidade', 'escola', 'saude'}),
          ('colegiados', 'Conselhos e comissões', {'conselho', 'comissao', 'outro'})]
GRUPO_DO = {t: g for g, _, ts in GRUPOS for t in ts}

# Horários: dias em opções fixas (para saber se está aberto agora). Feriados e pontos facultativos não entram na conta.
DIAS = {'seg-sex': ('Segunda a sexta', {0, 1, 2, 3, 4}), 'seg-sab': ('Segunda a sábado', {0, 1, 2, 3, 4, 5}), 'todos': ('Todos os dias', set(range(7))),
        'sab': ('Sábado', {5}), 'dom': ('Domingo', {6}), 'sab-dom': ('Sábado e domingo', {5, 6}), 'seg': ('Segunda-feira', {0}), 'ter': ('Terça-feira', {1}),
        'qua': ('Quarta-feira', {2}), 'qui': ('Quinta-feira', {3}), 'sex': ('Sexta-feira', {4})}
HORA = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
TEL = re.compile(r'^[0-9()+\-. /]{8,40}$')
EMAIL = re.compile(r'^[^@\s<>"]{1,64}@[A-Za-z0-9.-]{3,190}\.[A-Za-z]{2,}$')
URL = re.compile(r'^https://[^\s"<>]{3,300}$')
URL_LOCAL = re.compile(r'^/[A-Za-z0-9/_\-.?=&#%]{0,300}$')

MODELO = {
    'executivo': [('gabinete', 'Gabinete do Prefeito', ''), ('procuradoria', 'Procuradoria-Geral do Município', ''), ('controladoria', 'Controladoria Interna', ''),
                  ('secretaria', 'Secretaria de Administração', ''), ('secretaria', 'Secretaria de Finanças', ''), ('secretaria', 'Secretaria de Saúde', ''),
                  ('secretaria', 'Secretaria de Educação', ''), ('secretaria', 'Secretaria de Assistência Social', ''),
                  ('secretaria', 'Secretaria de Obras e Serviços Públicos', ''), ('secretaria', 'Secretaria de Agricultura e Meio Ambiente', ''),
                  ('secretaria', 'Secretaria de Cultura, Esporte e Turismo', ''),
                  ('departamento', 'Departamento de Recursos Humanos', 'Secretaria de Administração'),
                  ('departamento', 'Departamento de Tributação', 'Secretaria de Finanças')],
    'legislativo': [('gabinete', 'Presidência', ''), ('diretoria', 'Diretoria-Geral', ''), ('procuradoria', 'Procuradoria Jurídica', ''),
                    ('controladoria', 'Controladoria Interna', ''), ('departamento', 'Departamento Legislativo', 'Diretoria-Geral'),
                    ('departamento', 'Departamento Administrativo e Financeiro', 'Diretoria-Geral'), ('setor', 'Setor de Comunicação', 'Diretoria-Geral')],
}


# ---------------- nomes e endereços ----------------
def sem_acento(t):
    return ''.join(c for c in unicodedata.normalize('NFD', t or '') if unicodedata.category(c) != 'Mn').lower()

def slugify(nome):
    s = re.sub(r'[^a-z0-9]+', '-', sem_acento(nome)).strip('-')
    return (s[:70].rstrip('-') or 'unidade')

def novo_slug(b, nome, sid=None):
    base, n = slugify(nome), 1
    s = base
    while db.um(b, 'SELECT 1 x FROM secretarias WHERE slug=%s AND id<>%s', (s, sid or 0)):
        n += 1
        s = f'{base}-{n}'
    return s

def garantir_slugs(b):
    """Unidades antigas (Carta) ganham endereço público na primeira leitura."""
    for x in db.todos(b, "SELECT id, nome FROM secretarias WHERE slug='' ORDER BY id"):
        db.exe(b, 'UPDATE secretarias SET slug=%s WHERE id=%s', (novo_slug(b, x['nome'], x['id']), x['id']))

def tel_link(t):
    """Link do (primeiro) número: 'tel:+55DDDNUMERO'. Vários números vêm separados por '/'."""
    d = re.sub(r'\D', '', (t or '').split('/')[0])
    return f'tel:+55{d}' if 10 <= len(d) <= 11 else (f'tel:+{d}' if 12 <= len(d) <= 13 and d.startswith('55') else '')

def telefones(t):
    return [(p.strip(), tel_link(p)) for p in (t or '').split('/') if p.strip()]

def whatsapp_link(t):
    d = re.sub(r'\D', '', t or '')
    if len(d) in (10, 11):
        d = '55' + d
    return f'https://wa.me/{d}' if 12 <= len(d) <= 13 else ''

def ler_posicao(txt):
    """'-22.1101, -50.5401' → (lat, lon); vazio → (None, None); inválido ou fora do Brasil → ValueError (04/12/2026)."""
    txt = (txt or '').strip()
    if not txt:
        return None, None
    m = re.fullmatch(r'(-?\d{1,2}(?:[.,]\d+)?)\s*[,;]\s*(-?\d{1,3}(?:[.,]\d+)?)', txt)
    if not m:
        raise ValueError('localização no mapa: use “latitude, longitude” (ex.: -22.1101, -50.5401).')
    lat, lon = float(m.group(1).replace(',', '.')), float(m.group(2).replace(',', '.'))
    if not (-34 <= lat <= 6 and -75 <= lon <= -28):
        raise ValueError('localização fora do Brasil: confira a ordem (latitude, longitude).')
    return lat, lon

def rota_link(x):
    """Como chegar (OpenStreetMap): o visitante informa o ponto de partida no próprio mapa."""
    if x.get('lat') is None or x.get('lon') is None:
        return ''
    return f"https://www.openstreetmap.org/directions?route=%3B{x['lat']:.6f}%2C{x['lon']:.6f}"

def mapa_link(x):
    if x.get('lat') is None or x.get('lon') is None:
        return ''
    return f"https://www.openstreetmap.org/?mlat={x['lat']:.6f}&mlon={x['lon']:.6f}#map=18/{x['lat']:.6f}/{x['lon']:.6f}"


# ---------------- horários ----------------
def ler_horarios(dias, inicios, fins):
    out = []
    for k, (d, i, f) in enumerate(zip(dias, inicios, fins)):
        d, i, f = (d or '').strip(), (i or '').strip(), (f or '').strip()
        if not d and not i and not f:
            continue
        if d not in DIAS or not HORA.match(i) or not HORA.match(f):
            raise ValueError(f'horário da linha {k + 1}: escolha os dias e informe início e fim (HH:MM).')
        if f <= i:
            raise ValueError(f'horário da linha {k + 1}: o fim precisa ser depois do início.')
        out.append({'dias': d, 'inicio': i, 'fim': f})
    if len(out) > 8:
        raise ValueError('no máximo 8 linhas de horário.')
    return out

def _h(hhmm):
    h, m = hhmm.split(':')
    return f'{int(h)}h' + (m if m != '00' else '')

def horario_texto(horarios):
    """Lista de linhas legíveis: 'Segunda a sexta, das 8h às 17h'."""
    return [f"{DIAS[h['dias']][0]}, das {_h(h['inicio'])} às {_h(h['fim'])}" for h in (horarios or []) if h.get('dias') in DIAS]

def aberto_agora(horarios, agora=None):
    """True/False pelo horário cadastrado; None sem horário. Não considera feriados (o portal avisa)."""
    hs = [h for h in (horarios or []) if h.get('dias') in DIAS]
    if not hs:
        return None
    agora = agora or config.agora()
    t = agora.time().replace(second=0, microsecond=0)
    return any(agora.weekday() in DIAS[h['dias']][1] and time.fromisoformat(h['inicio']) <= t < time.fromisoformat(h['fim']) for h in hs)


# ---------------- leitura ----------------
def _completar(b, x, defeso=False):
    x['tipo_nome'] = TIPOS.get(x['tipo'], 'Unidade')
    x['horario_linhas'] = horario_texto(x.get('horarios'))
    # cadastro simplificado grava o horário só como texto livre (horario_obs): ele passa a ser o horário da unidade
    x['horario_so_texto'] = not x['horario_linhas'] and bool((x.get('horario_obs') or '').strip())
    if x['horario_so_texto']:
        x['horario_linhas'] = [x['horario_obs'].strip()]
    x['tel_link'] = tel_link(x.get('telefone'))
    x['telefones'] = telefones(x.get('telefone'))
    x['wa_link'] = whatsapp_link(x.get('whatsapp'))
    x['mapa'] = mapa_link(x)
    x['rota'] = rota_link(x)
    x['url'] = f"/estrutura/{x['slug']}"
    return x

def unidades(b, publicas=True, defeso=False):
    """Todas as unidades (ou só as publicadas e ativas), com o responsável atual."""
    garantir_slugs(b)
    cond = 'WHERE s.ativa AND s.publicada' if publicas else ''
    lista = db.todos(b, f"""SELECT s.*, d.id dir_id, d.nome dir_nome, d.cargo dir_cargo, d.foto dir_foto, d.foto_alt dir_foto_alt, d.ato dir_ato, d.ato_url dir_ato_url,
                                   d.email dir_email, d.telefone dir_telefone, d.inicio dir_inicio, d.exemplo dir_exemplo
                            FROM secretarias s
                            LEFT JOIN LATERAL (SELECT * FROM unidade_dirigentes x WHERE x.secretaria_id=s.id AND x.fim IS NULL ORDER BY x.ordem, x.id LIMIT 1) d ON TRUE
                            {cond} ORDER BY s.ordem, s.nome""")
    nomes = {x['id']: x['nome'] for x in lista}
    for x in lista:
        _completar(b, x, defeso)
        x['pai_nome'] = nomes.get(x['pai_id'], '')
        if defeso:
            x['dir_foto'] = ''
    return lista

def arvore(lista):
    """Ordena em árvore (pais antes dos filhos) e marca o nível. Unidade cujo pai não está na lista sobe para a raiz."""
    ids = {x['id'] for x in lista}
    filhos = {}
    for x in lista:
        filhos.setdefault(x['pai_id'] if x['pai_id'] in ids else None, []).append(x)
    out = []
    def desce(pai, nivel, visto):
        for x in filhos.get(pai, []):
            if x['id'] in visto:
                continue
            x['nivel'] = nivel
            x['n_filhos'] = len(filhos.get(x['id'], []))
            out.append(x)
            desce(x['id'], nivel + 1, visto | {x['id']})
    desce(None, 0, frozenset())
    return out

def aninhar(lista):
    """Árvore aninhada (para o organograma): cada item ganha 'filhos'."""
    por_id = {x['id']: dict(x, filhos=[]) for x in lista}
    raiz = []
    for x in arvore(lista):
        n = por_id[x['id']]
        (por_id[x['pai_id']]['filhos'] if x['pai_id'] in por_id else raiz).append(n)
    return raiz

def descendentes(b, sid):
    ids, fila = set(), [sid]
    while fila:
        a = fila.pop()
        for r in db.todos(b, 'SELECT id FROM secretarias WHERE pai_id=%s', (a,)):
            if r['id'] not in ids:
                ids.add(r['id']); fila.append(r['id'])
    return ids

def caminho(b, x):
    """Unidades acima desta (da raiz até o pai)."""
    out, visto, p = [], {x['id']}, x.get('pai_id')
    while p and p not in visto:
        visto.add(p)
        pai = db.um(b, 'SELECT id, nome, slug, pai_id, publicada, ativa FROM secretarias WHERE id=%s', (p,))
        if not pai:
            break
        out.insert(0, pai)
        p = pai['pai_id']
    return out

def dirigentes(b, sid, defeso=False):
    lista = db.todos(b, 'SELECT * FROM unidade_dirigentes WHERE secretaria_id=%s ORDER BY (fim IS NULL) DESC, ordem, fim DESC NULLS FIRST, inicio DESC NULLS LAST, id DESC', (sid,))
    if defeso:
        for d in lista:
            d['foto'], d['bio'], d['bio_html'] = '', '', ''
    return [d for d in lista if d['fim'] is None], [d for d in lista if d['fim'] is not None]

def perguntas(b, sid=None, publicas=True, todas=False):
    cond = [] if todas else (['secretaria_id IS NULL'] if sid is None else ['secretaria_id=%s'])
    if publicas:
        cond.append('publicada')
        if todas:
            cond.append('(secretaria_id IS NULL OR secretaria_id IN (SELECT id FROM secretarias WHERE ativa AND publicada))')
    return db.todos(b, 'SELECT * FROM perguntas_frequentes' + (' WHERE ' + ' AND '.join(cond) if cond else '') + ' ORDER BY ordem, id',
                    () if (todas or sid is None) else (sid,))

def midias(b, sid):
    return db.todos(b, 'SELECT * FROM unidade_midias WHERE secretaria_id=%s ORDER BY tipo, ordem, id', (sid,))

def perfil(b, slug, mods, defeso=False, publica=True):
    """Tudo o que a página da unidade mostra. None se não existe (ou não está publicada)."""
    garantir_slugs(b)
    x = db.um(b, 'SELECT * FROM secretarias WHERE slug=%s' + (' AND ativa AND publicada' if publica else ''), (slug,))
    if not x:
        return None
    _completar(b, x, defeso)
    x['caminho'] = [p for p in caminho(b, x) if p['ativa'] and p['publicada']]
    for p in x['caminho']:
        p['url'] = f"/estrutura/{p['slug']}"
    x['atuais'], x['anteriores'] = dirigentes(b, x['id'], defeso)
    x['vinculadas'] = [_completar(b, f) for f in db.todos(b, 'SELECT * FROM secretarias WHERE pai_id=%s AND ativa AND publicada ORDER BY ordem, nome', (x['id'],))]
    x['faq'] = perguntas(b, x['id'])
    x['aberto'] = aberto_agora(x['horarios'])
    x['norma_ato'] = db.um(b, 'SELECT id, tipo, numero, ano, ementa FROM legislacao WHERE id=%s', (x['legislacao_id'],)) if x.get('legislacao_id') else None
    if defeso:
        x['fotos'], x['videos'], x['albuns'] = [], [], []
    else:
        ms = midias(b, x['id'])
        x['fotos'] = [m for m in ms if m['tipo'] == 'foto']
        x['videos'] = [m for m in ms if m['tipo'] == 'video']
        x['albuns'] = []
        for a in db.todos(b, 'SELECT a.id, a.titulo, (SELECT count(*) FROM album_fotos f WHERE f.album_id=a.id) n FROM albuns a WHERE a.publicado AND a.secretaria_id=%s ORDER BY a.ordem, a.id DESC', (x['id'],)):
            capa = db.um(b, 'SELECT url, alt FROM album_fotos WHERE album_id=%s ORDER BY principal DESC, ordem, id LIMIT 1', (a['id'],))
            if capa:
                x['albuns'].append(dict(a, capa=capa))
    vs = [{'youtube_id': m['youtube_id'], 'titulo': m['titulo'], 'quando': None, 'origem': 'unidade', 'exemplo': False} for m in x['videos']]
    x['galeria'] = {'videos': {'palco': vs[0], 'lista': vs[1:]} if vs else None, 'cameras': [], 'fotos': x['albuns']}
    x['servicos'] = []
    if mods.get('carta'):
        from . import carta as CT
        try:
            x['servicos'] = CT.publicados(b, secretaria=str(x['id']))
        except Exception:
            x['servicos'] = []
    x['noticias'] = []
    if mods.get('noticias') and not defeso:
        x['noticias'] = db.todos(b, """SELECT id, titulo, resumo, publicar_em, publicado_em, imagem, imagem_alt, exemplo FROM conteudos
                                      WHERE situacao='publicado' AND tipo='Notícia' AND secretaria_id=%s AND (publicar_em IS NULL OR publicar_em <= %s)
                                      AND (tirar_em IS NULL OR tirar_em > %s) AND (publicado_em IS NULL OR publicado_em <= now())
                                      ORDER BY coalesce(publicado_em, publicar_em::timestamptz) DESC NULLS LAST, id DESC LIMIT 4""", (x['id'], config.hoje(), config.hoje()))
    return x

def conf(b):
    c = {'apresentacao': '', 'norma': '', 'norma_url': '', 'legislacao_id': None, 'mostrar_vazias': True}
    c.update(db.cfg(b, 'estrutura', {}) or {})
    return c

def atualizada_em(b):
    """Data da última mudança na estrutura (unidades, dirigentes ou norma geral)."""
    r = db.um(b, """SELECT greatest((SELECT max(atualizado_em) FROM secretarias), (SELECT max(criado_em) FROM unidade_dirigentes),
                                    (SELECT max(atualizado_em) FROM perguntas_frequentes)) t""")
    t = r['t'] if r else None
    c = conf(b).get('atualizado_em')
    if c:
        try:
            tc = datetime.fromisoformat(c)
            t = max(t, tc) if t and t.tzinfo and tc.tzinfo else (t or tc)
        except ValueError:
            pass
    return t

def tocar(b, sid):
    db.exe(b, 'UPDATE secretarias SET atualizado_em=now() WHERE id=%s', (sid,))


# ---------------- organograma (arquivo) ----------------
def organograma(o, remover, dados):
    """Publica (PDF até 10 MB ou imagem até 3 MB) ou remove o organograma em arquivo. Devolve a mensagem para o registro."""
    import secrets
    from pathlib import Path
    from .imagens import validar_upload
    b = o['banco']
    ident = db.cfg(b, 'identidade', {}) or {}
    if remover:
        ident.pop('organograma', None)
        db.set_cfg(b, 'identidade', ident)
        return 'organograma em arquivo removido'
    if not dados:
        raise ValueError('escolha o arquivo (PDF, PNG, JPG ou WEBP).')
    if dados[:5] == b'%PDF-' and len(dados) <= 10 * 1024 * 1024:
        ext = 'pdf'
    else:
        try:
            ext = validar_upload(dados)
        except ValueError as e:
            raise ValueError(f'{e} (ou envie um PDF de até 10 MB)')
    pasta = Path(config.DADOS_DIR) / o['slug'] / 'midia'
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f'{secrets.token_hex(16)}.{ext}'
    (pasta / nome).write_bytes(dados)
    ident['organograma'] = {'url': f'/midia/{nome}', 'tipo': ext}
    db.set_cfg(b, 'identidade', ident)
    return 'organograma em arquivo publicado'


# ---------------- dados abertos ----------------
COLUNAS_DADOS = [('id', 'Código'), ('nome', 'Unidade'), ('sigla', 'Sigla'), ('tipo', 'Tipo'), ('superior', 'Unidade superior'), ('responsavel', 'Responsável'),
                 ('cargo', 'Cargo'), ('ato_nomeacao', 'Ato de nomeação'), ('competencias', 'Competências'), ('norma', 'Norma'), ('endereco', 'Endereço'),
                 ('telefone', 'Telefone'), ('email', 'E-mail'), ('horario', 'Horário de atendimento'), ('pagina', 'Página'), ('atualizado_em', 'Atualizado em')]

def dados_abertos(b, dominio=''):
    lista = arvore(unidades(b))
    nomes = {x['id']: x['nome'] for x in lista}
    out = []
    for x in lista:
        out.append({'id': x['id'], 'nome': x['nome'], 'sigla': x['sigla'], 'tipo': x['tipo_nome'], 'superior': nomes.get(x['pai_id'], ''),
                    'responsavel': x['dir_nome'] or '', 'cargo': x['dir_cargo'] or '', 'ato_nomeacao': x['dir_ato'] or '',
                    'competencias': x['competencias'] or x['resumo'], 'norma': x['norma'], 'endereco': x['endereco'], 'telefone': x['telefone'],
                    'email': x['email'], 'horario': '; '.join(x['horario_linhas']) + (f" ({x['horario_obs']})" if x['horario_obs'] and not x['horario_so_texto'] else ''),
                    'pagina': (f'https://{dominio}' if dominio else '') + x['url'], 'atualizado_em': x['atualizado_em'].date().isoformat(),
                    'exemplo': x['exemplo']})
    return out


# ---------------- PNTP 2.1–2.8 ----------------
def medida(b):
    lista = unidades(b)
    reais = [x for x in lista if not x['exemplo']]
    n = len(reais)
    c = conf(b)
    return {'n': n, 'exemplos': len(lista) - n,
            'norma': bool(c.get('norma') or c.get('legislacao_id')),
            'competencias': sum(1 for x in reais if (x['competencias'] or '').strip()),
            'responsavel': sum(1 for x in reais if x['dir_nome'] and not x['dir_exemplo']),
            'contato': sum(1 for x in reais if x['telefone'] and x['email'] and x['endereco']),
            'horario': sum(1 for x in reais if x['horarios'] or (x['horario_obs'] or '').strip()),
            'redes': sum(1 for x in reais if x['redes']),
            'faq': db.um(b, 'SELECT count(*) n FROM perguntas_frequentes WHERE publicada')['n']}


# ---------------- estrutura-modelo ----------------
def criar_modelo(b, tipo_orgao, quem):
    """Cria as unidades típicas que ainda não existem, marcadas como EXEMPLO. Devolve quantas criou."""
    n = 0
    for k, (tipo, nome, pai) in enumerate(MODELO.get(tipo_orgao, [])):
        pai_id = None
        if pai:
            p = db.um(b, 'SELECT id FROM secretarias WHERE lower(nome)=lower(%s) AND pai_id IS NULL', (pai,))
            pai_id = p['id'] if p else None
        if db.um(b, 'SELECT 1 x FROM secretarias WHERE coalesce(pai_id, 0)=%s AND lower(nome)=lower(%s)', (pai_id or 0, nome)):
            continue
        db.exe(b, 'INSERT INTO secretarias (nome, tipo, pai_id, ordem, slug, exemplo, publicada) VALUES (%s,%s,%s,%s,%s,TRUE,TRUE)',
               (nome, tipo, pai_id, (k + 1) * 10, novo_slug(b, nome)))
        n += 1
    return n

def rotulo_botao(banco, leg=False):
    """Nome do botão da Estrutura no cartão da sede (04/12/2026), conforme o tipo das unidades publicadas:
    só secretarias → "Secretarias"; só departamentos/diretorias → "Departamentos"; os dois → "Secretarias e departamentos"."""
    if leg:
        return 'Departamentos da Câmara'
    t = {r['tipo']: r['n'] for r in db.todos(banco, 'SELECT tipo, count(*) n FROM secretarias WHERE ativa AND publicada GROUP BY tipo')}
    sec = t.get('secretaria', 0)
    dep = t.get('departamento', 0) + t.get('diretoria', 0)
    if sec and dep:
        return 'Secretarias e departamentos'
    if sec:
        return 'Secretarias'
    if dep:
        return 'Departamentos'
    return 'Estrutura administrativa' if t else 'Secretarias e departamentos'


# 11/12/2026: dados de consultas externas no perfil da unidade (ex.: Secretaria de Saúde mostra o planejamento do DigiSUS, as
# unidades do CNES e o estoque da BNAFAR). As consultas possíveis são as bases da Transparência marcadas com "perfil".
def consultas_disponiveis(o):
    from . import transparencia as TR
    return [(k, b) for k, b in TR.bases_do(o).items() if b.get('perfil')] + _paginas_disponiveis(o)


def consultas_publicas(o, x):
    """Para cada consulta escolhida na unidade: título, as primeiras linhas, o total e o link para a página completa."""
    disp = dict(consultas_disponiveis(o))
    out = []
    for k in x.get('consultas') or []:
        b = disp.get(k)
        if not b:
            continue
        if k.startswith('pg:'):  # 17/12/2026: página própria (resumo + link)
            try:
                out.append(dict(chave=k, pagina=True, titulo=b['titulo'], desc=b['desc'], fonte=' · '.join(b['fontes'].values()), resumo=b['resumo'](o), href=b['href']))
            except Exception:
                pass
            continue
        pf = b['perfil']
        cols = [c[0] for c in pf['colunas']]
        try:
            n = db.um(o['banco'], f"SELECT count(*) n, max(coletado_em) t FROM {b['tabela']} WHERE {pf['onde']}")
            linhas = db.todos(o['banco'], f"SELECT {', '.join(cols)} FROM {b['tabela']} WHERE {pf['onde']} ORDER BY {pf['ordem']} LIMIT %s", (pf['limite'],))
        except Exception:
            continue
        out.append(dict(chave=k, titulo=b['titulo'], desc=b['desc'], fonte=' · '.join(b['fontes'].values()), colunas=pf['colunas'], linhas=linhas, n=n['n'], atualizado=n['t'],
                        url_rotulo=b.get('url_rotulo') or 'Abrir', vazio=b.get('vazio_txt') or 'Nenhum registro ainda.', href=f'/transparencia/{k}'))
    return out


# 17/12/2026: páginas próprias da Transparência que também podem ir para o perfil da unidade (ex.: Educação no
# Departamento de Educação), com um resumo e o link para a página completa. Chave 'pg:<página>'.
def _resumo_educacao(o):
    from . import educacao as ED
    b = o['banco']; out = []
    docs = ED.documentos(b)
    plano = [d for d in docs if d['tipo'] == 'plano']
    out.append(('Plano Municipal de Educação', plano[0]['titulo'] if plano else 'ainda não publicado'))
    d, cr = ED.creche_atual(b)
    out.append(('Lista de espera das creches', f"{sum(c['quantidade'] for c in cr)} criança(s) em {d.strftime('%d/%m/%Y')}" if cr else 'ainda não publicada'))
    mem = ED.conselho(b)
    out.append(('Conselho do Fundeb', f'{len(mem)} conselheiro(s)' if mem else 'composição ainda não publicada'))
    anos = ED.repasses_anos(b)
    if anos:
        tot = sum(r['total'] for r in ED.resumo(b, anos[0]))
        out.append((f'Recursos recebidos em {anos[0]}', 'R$ ' + f'{tot:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')))
    return out


PAGINAS_PERFIL = {
    'pg:educacao': dict(titulo='Educação', desc='Plano Municipal de Educação, lista de espera das creches, Conselho do Fundeb e recursos recebidos.',
                        fontes={'p': 'Cadastro do órgão, FNDE e Tesouro Nacional'}, href='/transparencia/educacao', resumo=_resumo_educacao, so_executivo=True),
}


def _paginas_disponiveis(o):
    return [(k, p) for k, p in PAGINAS_PERFIL.items() if not (p.get('so_executivo') and o.get('tipo') != 'executivo')]
