"""Menus do cabeçalho (Fase 8): barra institucional (cor principal) e barra do portal (brasão).
Regra: cada destino aparece em uma única barra (UNIQUE no banco + validação no painel + teste automatizado).
Os itens são editáveis em /admin/menus; os padrões abaixo valem para qualquer órgão do mesmo tipo."""
import re
from urllib.parse import urlsplit
from . import db
from .catalogo import VEDADAS

BARRAS = {'institucional': 'Transparência e governo', 'portal': 'Portal'}

# (barra, rótulo, destino, módulo exigido, classe eleitoral)
PADRAO = {
    'executivo': [
        ('institucional', 'Transparência', '/transparencia', '', 'transp'),
        ('institucional', 'Painel de indicadores', '/painel', 'bi', 'transp'),
        ('institucional', 'Diário Oficial', '/diario', 'diario', 'ato'),
        ('institucional', 'Licitações', '/transparencia/licitacoes', '', 'transp'),
        ('institucional', 'Legislação', '/legislacao', '', 'ato'),
        ('institucional', 'Serviços', '/servicos', '', 'serv'),
        ('institucional', 'Ouvidoria', '/ouvidoria', 'ouv', 'serv'),
        ('institucional', 'Acesso à Informação (e-SIC)', '/e-sic', 'sic', 'transp'),
        ('institucional', 'Dados abertos', '/dados-abertos', '', 'transp'),
        ('portal', 'Início', '/', '', 'util'),
        ('portal', 'Notícias', '/noticias', 'noticias', 'util'),
        ('portal', 'Comunicados', '/comunicados', '', 'util'),
        ('portal', 'Conheça {cidade}', '/conheca', '', 'util'),
        ('portal', 'Secretarias', '/estrutura', '', 'transp'),   # 04/12/2026: Estrutura organizacional (PNTP 2.1)
        ('portal', 'Fale conosco', '/fale-conosco', '', 'serv'),
        ('portal', 'Transmissões', '/transmissoes', 'audiencias', 'transp'),
    ],
    'legislativo': [
        ('institucional', 'Transparência', '/transparencia', '', 'transp'),
        ('institucional', 'Sessões', '/sessoes', 'sess', 'transp'),
        ('institucional', 'Proposições', '/proposicoes', 'prop', 'transp'),
        ('institucional', 'Legislação', '/legislacao', '', 'ato'),
        ('institucional', 'Emendas', '/emendas', 'emend', 'transp'),
        ('institucional', 'Diário Oficial', '/diario', 'diario', 'ato'),  # 25/11/2026: aparece com o módulo ou com o Diário externo (ex.: o da Prefeitura)
        ('institucional', 'Serviços', '/servicos', 'carta', 'serv'),
        ('institucional', 'Ouvidoria', '/ouvidoria', 'ouv', 'serv'),
        ('institucional', 'Acesso à Informação (e-SIC)', '/e-sic', 'sic', 'transp'),
        ('institucional', 'Dados abertos', '/dados-abertos', '', 'transp'),
        ('portal', 'Início', '/', '', 'util'),
        ('portal', 'Vereadores', '/vereadores', 'ver', 'util'),
        ('portal', 'Estrutura', '/estrutura', '', 'transp'),     # 04/12/2026: Estrutura organizacional (PNTP 2.1)
        ('portal', 'Notícias', '/noticias', 'noticias', 'util'),
        ('portal', 'Comunicados', '/comunicados', '', 'util'),
        ('portal', 'Fale conosco', '/fale-conosco', '', 'serv'),
        ('portal', 'Transmissões', '/transmissoes', 'transm', 'transp'),
    ],
}

ATALHOS_PADRAO = {
    'executivo': [('Serviços online', 'Peça e acompanhe sem sair de casa', '/servicos', 'atendimento'),
                  ('Portal da Transparência', 'Receitas, despesas, contratos e obras', '/transparencia', 'grafico'),
                  ('Diário Oficial', 'Edições e busca no acervo', '/diario', 'diario'),
                  ('Ouvidoria, e-SIC e Protocolo', 'Reclame, peça informação ou abra um protocolo', '/fale-conosco', 'participacao')],
    'legislativo': [('Sessões e votações', 'Pauta, ata e presença', '/sessoes', 'sessoes'),
                    ('Projetos', 'Indicações, requerimentos e moções', '/proposicoes', 'proposicoes'),
                    ('Transparência da Câmara', 'Duodécimo, pessoal e relatórios fiscais', '/transparencia', 'grafico'),
                    ('Fale com a Câmara', 'e-SIC e Ouvidoria', '/fale-conosco', 'participacao')],
}

def normalizar(destino):
    """Destino comparável: caminho sem barra final + âncora; endereços externos pelo host+caminho."""
    d = (destino or '').strip()
    u = urlsplit(d)
    if u.scheme in ('http', 'https'):
        return f'{u.netloc.lower()}{u.path.rstrip("/") or "/"}{"#" + u.fragment if u.fragment else ""}'
    caminho = (u.path.rstrip('/').lower() or '/') if u.path else '/'
    return caminho + (f'?{u.query}' if u.query else '') + (f'#{u.fragment}' if u.fragment else '')

def destino_valido(destino):
    d = (destino or '').strip()
    # 04/12/2026: aceita também http:// (sistemas de terceiros como o holerite da Fiorilli ainda não têm https)
    return bool(re.match(r'^(/[^\s]*|https?://[^\s/]+[^\s]*)$', d)) and len(d) <= 300

CIDADE = '{cidade}'  # no rótulo, vira o nome curto do município da Identidade na hora de mostrar (02/12/2026)

def rotulo_final(rotulo, cidade):
    return (rotulo or '').replace(CIDADE, cidade or 'a cidade')

def cidade_do_orgao(banco):
    ident = db.cfg(banco, 'identidade', {}) or {}
    return (ident.get('nome_curto') or '').strip()

def semear(banco, tipo, cidade=''):
    """Cria os itens padrão que ainda não existem (nunca altera o que o órgão editou).
    O rótulo guarda "{cidade}" (até 02/12/2026 guardava o nome da época, ex.: "Conheça Borá", e não acompanhava a Identidade)."""
    n = 0
    for i, (barra, rotulo, destino, modulo, classe) in enumerate(PADRAO.get(tipo, [])):
        r = db.exe(banco, 'INSERT INTO menus (barra, rotulo, destino, ordem, modulo, classe) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (destino) DO NOTHING RETURNING 1',
                   (barra, rotulo, destino, (i + 1) * 10, modulo, classe))
        n += 1 if r else 0
    # uma vez por órgão: o "Conheça <nome antigo>" gravado pelo semear antigo passa a acompanhar o nome da Identidade
    if not db.cfg(banco, 'menu_conheca_cidade'):
        db.exe(banco, "UPDATE menus SET rotulo='Conheça {cidade}' WHERE destino='/conheca' AND rotulo LIKE 'Conheça %%' AND rotulo NOT LIKE '%%{cidade}%%'")
        db.set_cfg(banco, 'menu_conheca_cidade', True)
    if not db.cfg(banco, 'atalho_atendimento'):  # 04/12/2026: um card só ("Ouvidoria e e-SIC") que abre a página com os dois serviços separados
        sep = db.um(banco, "SELECT id FROM atalhos WHERE titulo='e-SIC' AND destino='/e-sic' AND descricao='Peça informações públicas (LAI)'")
        if sep:  # desfaz a divisão em dois cards feita mais cedo no mesmo dia
            db.exe(banco, 'DELETE FROM atalhos WHERE id=%s', (sep['id'],))
            db.exe(banco, "UPDATE atalhos SET titulo='Ouvidoria e e-SIC', descricao='Reclame, sugira ou peça informação' WHERE titulo='Ouvidoria' AND destino='/ouvidoria' AND descricao='Reclame, sugira, elogie ou denuncie'")
        db.exe(banco, "UPDATE atalhos SET destino='/fale-conosco' WHERE titulo='Ouvidoria e e-SIC' AND destino='/ouvidoria'")
        db.set_cfg(banco, 'atalho_atendimento', True)
    if tipo == 'executivo' and not db.cfg(banco, 'atalho_protocolo'):  # 16/12/2026: o card de atendimento ganha o Protocolo
        db.exe(banco, "UPDATE atalhos SET titulo='Ouvidoria, e-SIC e Protocolo', descricao=CASE WHEN descricao='Reclame, sugira ou peça informação' THEN 'Reclame, peça informação ou abra um protocolo' ELSE descricao END WHERE titulo='Ouvidoria e e-SIC'")
        db.set_cfg(banco, 'atalho_protocolo', True)
    if not db.cfg(banco, 'menu_esic_nome'):  # 16/12/2026: "e-SIC" passa a "Acesso à Informação (e-SIC)" (só o rótulo padrão)
        db.exe(banco, "UPDATE menus SET rotulo='Acesso à Informação (e-SIC)' WHERE destino='/e-sic' AND rotulo='e-SIC'")
        db.set_cfg(banco, 'menu_esic_nome', True)
    from . import sistemas as _SIS
    _SIS.migrar_protocolo(banco)
    if _SIS.tem_protocolo(banco):  # 16/12/2026: item Protocolo ao lado da Ouvidoria, quando o sistema está cadastrado
        ov = db.um(banco, "SELECT barra, ordem, classe FROM menus WHERE destino='/ouvidoria'") or {'barra': 'institucional', 'ordem': 900, 'classe': 'transp'}
        db.exe(banco, "INSERT INTO menus (barra, rotulo, destino, ordem, modulo, classe) VALUES (%s,'Protocolo','/protocolo',%s,'protocolo',%s) ON CONFLICT (destino) DO NOTHING",
               (ov['barra'], ov['ordem'] + 1, ov['classe']))
    if not db.cfg(banco, 'atalho_transp_camara'):  # 11/12/2026: "Gastos da Câmara" passa a "Transparência da Câmara" (só o título padrão)
        db.exe(banco, "UPDATE atalhos SET titulo='Transparência da Câmara' WHERE titulo='Gastos da Câmara'")
        db.set_cfg(banco, 'atalho_transp_camara', True)
    if not db.um(banco, 'SELECT 1 FROM atalhos LIMIT 1'):
        for i, (t, d, dest, ic) in enumerate(ATALHOS_PADRAO.get(tipo, [])):
            db.exe(banco, 'INSERT INTO atalhos (titulo, descricao, destino, icone, ordem) VALUES (%s,%s,%s,%s,%s)', (t, d, dest, ic, (i + 1) * 10))
    return n

def conflito(banco, destino, barra, ignorar_id=None):
    """Outro item (em qualquer barra) com o mesmo destino normalizado? Devolve o item ou None."""
    alvo = normalizar(destino)
    for m in db.todos(banco, 'SELECT * FROM menus'):
        if m['id'] != ignorar_id and normalizar(m['destino']) == alvo:
            return m
    return None

def barras(banco, mods, defeso, ao_vivo=False, externos=None):
    """Itens ativos por barra, respeitando módulos e o período eleitoral (classes vedadas somem).
    Diário, e-SIC e Ouvidoria com sistema de terceiros cadastrado levam direto a ele, mesmo sem o módulo próprio."""
    from .sistemas import trocar_destino
    out = {b: [] for b in BARRAS}
    cidade = cidade_do_orgao(banco)
    for m in db.todos(banco, 'SELECT * FROM menus WHERE ativo ORDER BY barra, ordem, id'):
        ext = trocar_destino(m['destino'], externos or {})
        if m['modulo'] and not mods.get(m['modulo']) and not ext:
            continue
        if defeso and m['classe'] in VEDADAS:
            continue
        item = dict(m, rotulo=rotulo_final(m['rotulo'], cidade), vivo=bool(ao_vivo and normalizar(m['destino']) == '/transmissoes'), externo=bool(ext), nova_aba=bool(ext and ext['nova_aba']), destino=ext['url'] if ext else m['destino'])
        if item['vivo']:
            item['rotulo'] = 'Ao vivo'
        out[m['barra']].append(item)
    return out

SERVICOS_FIXOS_MAX = 12

# 04/12/2026: biblioteca de ícones para os serviços em destaque (nome do ícone, o que representa)
ICONES_SERVICO = [('perfil', 'Cidadão'), ('users', 'Servidor / pessoas'), ('carteira', 'Holerite / pagamentos'), ('tributos', 'Tributos / IPTU'),
                  ('empresas', 'Empresas / nota fiscal'), ('saude', 'Saúde'), ('educacao', 'Educação'), ('social', 'Assistência social'),
                  ('predio', 'Prefeitura / prédio'), ('cidade', 'Cidade / obras'), ('calendario', 'Agendamento'), ('relogio', 'Prazos / horário'),
                  ('lista', 'Documento / requerimento'), ('diario', 'Publicações / leis'), ('esic', 'Acesso à informação'), ('ouvidoria', 'Ouvidoria'),
                  ('atendimento', 'Atendimento'), ('participacao', 'Participação'), ('cadeado', 'Login / área restrita'), ('busca', 'Consulta'),
                  ('grafico', 'Contas / finanças'), ('carro', 'Trânsito / veículos'), ('lixo', 'Coleta de lixo'), ('gota', 'Água e esgoto'),
                  ('local', 'Endereços / mapa'), ('telefone', 'Telefone'), ('email', 'E-mail'), ('estrela', 'Destaque')]
_PALPITES = [(r'holerite|contracheque|folha de pag|pagamento|salario', 'carteira'), (r'servidor|\brh\b|recursos humanos', 'users'),
             (r'cidadao|munícipe|municipe', 'perfil'), (r'iptu|tribut|imposto|taxa|itbi|divida ativa|certidao|guia', 'tributos'),
             (r'nota fiscal|nfs|\biss\b|empresa|alvara|\bmei\b|comercio', 'empresas'), (r'saude|ubs|vacina|medic|hospital|farmacia', 'saude'),
             (r'escola|educa|matricula|creche|ensino', 'educacao'), (r'social|cras|creas|cadunico|cadastro unico|bolsa', 'social'),
             (r'agend', 'calendario'), (r'ouvidoria|reclama|denuncia', 'ouvidoria'), (r'e-?sic|informacao', 'esic'),
             (r'licita|compra|contrato|financ|despesa|receita|transparen|orcamento', 'grafico'), (r'diario|publica|legisla|lei\b|decreto', 'diario'),
             (r'transito|veiculo|multa|onibus|transporte', 'carro'), (r'lixo|coleta|entulho|residuo', 'lixo'), (r'agua|esgoto|saneamento', 'gota'),
             (r'protocolo|requerimento|processo|solicita', 'lista'), (r'obra|ilumina|buraco|poda|cidade', 'cidade'), (r'login|senha|acesso|portal', 'cadeado'),
             (r'emprego|vaga|trabalho', 'empresas'), (r'cultura|esporte|turismo|evento', 'participacao')]

def icone_palpite(*textos):
    """Ícone da biblioteca que combina com o nome/assunto do serviço; 'lista' se nada combinar."""
    import unicodedata
    t = unicodedata.normalize('NFKD', ' '.join(str(x or '') for x in textos).lower()).encode('ascii', 'ignore').decode()
    for rx, ic in _PALPITES:
        if re.search(rx, t):
            return ic
    return 'lista'

COR_OK = re.compile(r'^#[0-9A-Fa-f]{6}$')
PERFIS_MAX = 8

def _lum(c):
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

def cores_perfil(cor):
    """Cor escolhida para o perfil → texto do botão preenchido e tinta de texto/ícone sobre fundo claro, sempre legíveis
    (contraste ≥ 4,5:1): cor clara demais leva texto escuro."""
    ok = 1.05 / (_lum(cor) + 0.05) >= 4.5
    return {'texto': '#FFFFFF' if ok else '#111827', 'tinta': cor if ok else '#1F2937'}

def perfis(banco):
    """Perfis do quadro "Serviços mais acessados" (04/12/2026): cidadão, servidor, empresa…, com a cor de cada um."""
    return [dict(p, **cores_perfil(p['cor'])) for p in db.todos(banco, 'SELECT * FROM servicos_perfis ORDER BY ordem, id')]

def perfis_em_uso(banco, fixos):
    usados = {x['perfil_id'] for x in fixos if x.get('perfil_id')}
    return [p for p in perfis(banco) if p['id'] in usados]

def servicos_destaque(banco):
    """Serviços fixos do quadro \"Serviços mais acessados\" (04/12/2026), na ordem do painel; endereço https:// abre em nova aba."""
    return [dict(s, externo=s['destino'].startswith(('https://', 'http://')), icone=s.get('icone') or icone_palpite(s['titulo']),
                 tinta=cores_perfil(s['perfil_cor'])['tinta'] if s.get('perfil_cor') else '') for s in
            db.todos(banco, 'SELECT s.*, p.nome perfil, p.cor perfil_cor FROM servicos_destaque s LEFT JOIN servicos_perfis p ON p.id=s.perfil_id '
                            'WHERE s.ativo ORDER BY s.ordem, s.id LIMIT %s', (SERVICOS_FIXOS_MAX,))]

def atalhos(banco, externos=None):
    from .sistemas import trocar_destino
    out = []
    for a in db.todos(banco, 'SELECT * FROM atalhos WHERE ativo ORDER BY ordem, id'):
        ext = trocar_destino(a['destino'], externos or {})
        out.append(dict(a, destino=ext['url'] if ext else a['destino'], externo=bool(ext), nova_aba=bool(ext and ext['nova_aba'])))
    return out
