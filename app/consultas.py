"""Fase 9 — consultas de dados: como cada integração é montada, parâmetros editáveis, teste sem gravar e histórico.

Vale para todas as integrações (indicadores, transparência/Fiorilli, PNCP, Siconfi, TCESP, IBGE, INEP, CNES, MDS, IEG-M, YouTube).
O teste roda o próprio coletor em modo ENSAIO (db.ENSAIO): toda escrita é bloqueada e cada requisição HTTP é anotada
(método, endereço sem segredos, código HTTP, tempo, registros e trecho da resposta com CPF mascarado)."""
import hashlib, json, re
from datetime import datetime, timedelta, timezone
from psycopg.types.json import Jsonb
from . import config, db

FIORILLI_BASES = {'receitas': 'Receitas', 'despesas_unidade': 'Despesas por unidade', 'empenhos': 'Empenhos', 'diarias': 'Diárias',
                  'restos_pagar': 'Restos a pagar', 'ordem_cronologica': 'Ordem cronológica de pagamentos', 'licitacoes': 'Licitações',
                  'contratos': 'Contratos', 'transferencias': 'Transferências', 'servidores': 'Pessoal (servidores)', 'emendas': 'Emendas impositivas'}

def _govbr():
    from .coletores import govbr
    return govbr

GOVBR_BASES = {'receitas': 'Receitas (arrecadação)', 'despesas_unidade': 'Despesas por unidade', 'empenhos': 'Empenhos', 'diarias': 'Diárias',
               'restos_pagar': 'Restos a pagar', 'licitacoes': 'Licitações', 'contratos': 'Contratos', 'servidores': 'Pessoal (folha)',
               'transferencias': 'Transferências (duodécimo)'}
OPCOES_BASES = {'fiorilli': FIORILLI_BASES, 'govbr': GOVBR_BASES}

# Campo: (nome, rótulo, tipo, de onde vem o valor). Tipos: url, ibge, int, texto, slug, sn (sim/não), poder, anos, bases
_IBGE = ('ibge', 'Código IBGE do município', 'ibge', 'código IBGE do órgão (cadastro no console)')
ESQUEMA = {
    'fiorilli': [('base', 'Endereço da API de dados abertos', 'url', 'fornecedor do sistema contábil (Fiorilli)'),
                 ('empresa', 'Código da entidade (Empresa)', 'int', 'cadastro da entidade no sistema contábil'),
                 ('bases', 'Bases coletadas', 'bases', 'escolha do órgão'),
                 ('recebedora', 'Nome da recebedora nas transferências (opcional)', 'texto', 'usado pela Câmara para achar os repasses')],
    'govbr': [('base', 'Endereço do portal TransparênciaBR (Pronim TB)', 'url', 'endereço público do portal da transparência (termina em /pronimtb/)'),
              ('unidades', 'Unidade gestora no XML (vírgula separa; vazio = todas)', 'texto', 'nome exatamente como aparece em UnidadeGestora, ex.: PREFEITURA MUNICIPAL'),
              ('bases', 'Bases coletadas', 'bases', 'escolha do órgão'),
              ('meses_recentes', 'Meses relidos nas execuções rápidas (1 a 3)', 'int', 'uma execução a cada 24 h relê o ano inteiro'),
              ('pessoal', 'Entidades de pessoal (códigos, vírgula separa; vazio = todas)', 'texto', 'combo “Entidade” da tela Exportar Dados › Folha de Pagamento, ex.: DW_LC131_AP_3'),
              ('recebedora', 'Órgão recebedor nas transferências (opcional)', 'texto', 'usado pela Câmara, ex.: PODER LEGISLATIVO'),
              ('api', 'Endereço da API de dados abertos (opcional)', 'url_opc', 'só alguns portais GOVBR têm; termina em /dadosabertos/ e tem Swagger'),
              ('api_entidade', 'Entidade na API (vazio = a primeira oferecida)', 'texto', 'combo “Entidade” da página Dados Abertos, ex.: PREFEITURA DE …'),
              ('api_pessoal', 'Entidades de pessoal na API (vírgula separa; vazio = todas)', 'texto', 'combo “Entidade” do bloco Pessoal da página Dados Abertos'),
              ('modos', 'Como buscar cada base', 'modos', 'automático = API e, se ela falhar, a exportação XML')],
    'financas': [('base', 'Endereço da API de dados abertos', 'url', 'o mesmo da fonte Fiorilli do órgão'),
                 ('empresa', 'Código da entidade (Empresa)', 'int', 'o mesmo da fonte Fiorilli do órgão')],
    'pncp': [_IBGE, ('cnpj', 'CNPJ do órgão', 'texto', 'cadastro do órgão')],
    # 23/11/2026: na Câmara, finanças da Prefeitura por fonte pública (Prefeitura cliente, portal de dados abertos dela ou Siconfi)
    'financas_prefeitura': [('modo', 'De onde vêm as finanças da Prefeitura', 'escolha', 'automático = Prefeitura cliente do portal; senão o portal de dados abertos (se informado); senão o Siconfi'),
                            _IBGE,
                            ('base', 'API de dados abertos do portal da Prefeitura (opcional)', 'url_opc', 'portal da transparência da Prefeitura (Fiorilli: termina em /VersaoJson/)'),
                            ('empresa', 'Código da entidade da Prefeitura nessa API (opcional)', 'texto', 'cadastro da entidade no sistema contábil da Prefeitura'),
                            ('link', 'Página pública do portal da Prefeitura (opcional)', 'url_opc', 'mostrada como “ver a fonte” no painel'),
                            ('nome', 'Nome da Prefeitura (opcional)', 'texto', 'como aparece no painel; o Siconfi já informa')],
    # 11/12/2026: finanças da PRÓPRIA Câmara; a origem só muda quando o órgão troca aqui (nunca sozinha)
    'financas_camara': [('origem', 'De onde vêm as finanças da Câmara', 'escolha', 'automático: o dado da Câmara tem prioridade e o que faltar (despesa, duodécimo) vem da Prefeitura'),
                        ('base', 'API de dados abertos do sistema contábil da Prefeitura', 'url_opc', 'Fiorilli: termina em /VersaoJson/ (usada nas origens Automático e Prefeitura)'),
                        ('emendas', 'Emendas impositivas dos vereadores', 'escolha', 'lidas da API da Prefeitura quando a Câmara não tem cadastro próprio no exercício'),
                        ('empresa', 'Código da entidade da Prefeitura nessa API', 'texto', 'a consulta é consolidada; a Câmara sai pela unidade abaixo'),
                        ('unidade', 'Unidade orçamentária da Câmara (parte do nome)', 'texto', 'ex.: CAMARA (como aparece em Despesas por unidade)'),
                        ('link', 'Página pública da fonte (opcional)', 'url_opc', 'mostrada como “ver a fonte” no painel')],
    'siconfi': [_IBGE, ('rreo', 'Coletar o RREO (Anexo 14)', 'sn', 'só o Executivo publica o RREO'), ('rgf_poder', 'Poder do RGF (E ou L)', 'poder', 'E = Executivo, L = Legislativo')],
    'convenios': [_IBGE, ('cnpj', 'CNPJ do município', 'texto', 'Administração → Dados do órgão; o fundo a fundo do Transferegov também informa'),
                  ('sp', 'Ler os convênios do Governo de SP (dados abertos)', 'sn', 'arquivo “Convênios com Municípios” da Secretaria de Governo')],
    'tcesp': [('municipio', 'Município no portal do TCESP', 'slug', 'nome do município no endereço do TCESP'), ('anos', 'Anos fechados a buscar', 'anos', 'anos anteriores sem dado no sistema contábil')],
    'ibge': [_IBGE], 'cnes': [_IBGE], 'inep': [_IBGE], 'iegm': [_IBGE], 'mds': [_IBGE], 'pni': [_IBGE], 'painel': [_IBGE],
    'saude': [_IBGE],
    'youtube': [], 'redes': [],
    'tempo': [_IBGE, ('lat', 'Latitude (opcional)', 'texto', 'vazio = centro do município informado pelo IBGE'), ('lon', 'Longitude (opcional)', 'texto', 'vazio = centro do município informado pelo IBGE')],
}
ESCOLHAS = {'financas_camara': {'origem': {'auto': 'Automático: Câmara primeiro; o que faltar, da Prefeitura', 'prefeitura': 'Só dados abertos da Prefeitura', 'camara': 'Só dados abertos da Câmara'},
                                'emendas': {'prefeitura': 'Ler da Prefeitura quando a Câmara não tiver', 'nao': 'Não ler'}}, 'financas_prefeitura': {'modo': {'auto': 'Automático', 'siconfi': 'Siconfi (Tesouro Nacional), por bimestre', 'portal': 'Portal de dados abertos da Prefeitura, mês a mês'}}}
NOMES = {'financas_camara': 'Finanças da Câmara (dados abertos)', 'financas_prefeitura': 'Finanças da Prefeitura (fonte pública)', 'fiorilli': 'Sistema contábil (Fiorilli)', 'govbr': 'Portal da transparência (GOVBR — TransparênciaBR)', 'financas': 'Sistema contábil — série mensal (Fiorilli)', 'pncp': 'PNCP (contratações públicas)',
         'siconfi': 'Siconfi (Tesouro Nacional)', 'convenios': 'Convênios recebidos (Transferegov, CGU e Governo de SP)', 'saude': 'Saúde (DigiSUS Gestor, CNES e estoque de medicamentos)', 'tcesp': 'TCESP — Transparência', 'ibge': 'IBGE', 'cnes': 'CNES (Ministério da Saúde)', 'inep': 'INEP',
         'iegm': 'TCESP — IEG-M', 'mds': 'MDS', 'pni': 'Ministério da Saúde (vacinação)', 'painel': 'Cálculo do painel (dados já coletados + Siconfi)',
         'youtube': 'YouTube (transmissões)', 'redes': 'Redes sociais (últimas publicações)', 'tempo': 'Previsão do tempo (Open-Meteo)', 'portal': 'Este portal (e-SIC e Ouvidoria)', 'manual': 'Lançamento manual'}
FORMATO = {'redes': 'JSON (Meta) e XML/Atom (feed do YouTube)', 'govbr': 'XML dentro de ZIP (exportação do portal; sem login e sem captcha)', 'inep': 'planilha (ZIP com XLSX)', 'painel': 'cálculo interno + JSON', 'portal': 'banco do próprio portal', 'manual': '—'}
CREDENCIAL = {'iegm': 'iegm'}                          # da plataforma (console)
CREDENCIAL_ORGAO = {'youtube': ('youtube',), 'redes': ('meta',), 'convenios': ('cgu',)}  # do órgão (admin do portal); o feed do YouTube nas redes não usa chave (04/12/2026)

# Como a consulta é montada (endpoints), com o significado de cada parâmetro
def endpoints(fonte, p):
    ano = config.hoje().year
    ib = str(p.get('ibge', '{ibge}'))
    per = {'Ano': ano, 'Empresa': p.get('empresa', '{empresa}'), 'DiaInicioPeriodo': '01', 'MesInicialPeriodo': '01', 'DiaFinalPeriodo': '{dia de hoje}',
           'MesFinalPeriodo': '{mês de hoje}', 'MostraDadosConsolidado': 'False', 'ConectarExercicio': ano}
    base = (p.get('base') or '{base}').rstrip('/')
    if fonte == 'fiorilli':
        out = []
        for k in (p.get('bases') or []):
            caminho, q = {'receitas': ('Receitas/', dict(per, Listagem='ReceitaOrcamentaria')), 'despesas_unidade': ('Despesas/', dict(per, Listagem='DespesasPorUnidade')),
                          'empenhos': ('Despesas/', dict(per, Listagem='DespesasGerais', MostrarFornecedor='True', MostrarCNPJFornecedor='True')),
                          'diarias': ('Despesas/', dict(per, Listagem='Diarias')), 'restos_pagar': ('Despesas/', dict(per, Listagem='DespesasRestosPagar', ApresentaNomeFavorecido='True')),
                          'ordem_cronologica': ('Despesas/', {'Listagem': 'DespesasporExigibilidade', 'DiaInicioPeriodo': f'01/01/{ano}', 'DiaFinalPeriodo': '{hoje dd/mm/aaaa}', 'Empresa': p.get('empresa')}),
                          'licitacoes': ('LicitacoesEContratos/', {'Listagem': 'Licitacoes', 'Ano': ano, 'Empresa': p.get('empresa'), 'MostraDadosConsolidado': 'False', 'ConectarExercicio': ano}),
                          'contratos': ('LicitacoesEContratos/', {'Listagem': 'Contratos', 'Ano': ano, 'Empresa': p.get('empresa'), 'MostraDadosConsolidado': 'False', 'ConectarExercicio': ano}),
                          'transferencias': ('Transferencias/', {'Listagem': 'Transf', 'Empresa': p.get('empresa'), 'MostraDadosConsolidado': 'False', 'ConectarExercicio': ano}),
                          'servidores': ('Pessoal/', {'Listagem': 'Servidores', 'Empresa': p.get('empresa'), 'Ano': ano, 'MesFinalPeriodo': '{cada mês}', 'ConectarExercicio': ano}),
                          'emendas': ('Transferencias/', {'Listagem': 'CadEmendasImpositivas', 'Empresa': p.get('empresa'), 'MostraDadosConsolidado': 'False', 'ConectarExercicio': ano}),
                          }.get(k, ('', {}))
            if caminho:
                out.append((FIORILLI_BASES.get(k, k), 'GET', f'{base}/{caminho}', q, k))
        return out
    if fonte == 'govbr':
        return _govbr().endpoints(p)
    if fonte == 'financas':
        return [('Receitas do mês', 'GET', f'{base}/Receitas/', dict(per, Listagem='ReceitaOrcamentaria', MesFinalPeriodo='{cada mês}'), ''),
                ('Despesas do mês', 'GET', f'{base}/Despesas/', dict(per, Listagem='DespesasPorUnidade', MesFinalPeriodo='{cada mês}'), '')]
    if fonte == 'financas_camara':
        if (p.get('origem') or 'auto') == 'camara':
            return [('Banco da Câmara: despesas por unidade e transferências coletadas do portal dela', 'GET', '(sem consulta externa)', {}, '')]
        pc = dict(per, MostraDadosConsolidado='True')
        return [('Despesas da unidade da Câmara (consolidado)', 'GET', f'{base}/Despesas/', dict(pc, Listagem='DespesasPorUnidade'), ''),
                ('Mês a mês', 'GET', f'{base}/Despesas/', dict(pc, Listagem='DespesasPorUnidade', MesFinalPeriodo='{cada mês}'), ''),
                ('Duodécimo (transferências)', 'GET', f'{base}/Transferencias/', {'Listagem': 'Transf', 'Empresa': p.get('empresa', '{empresa}'), 'ConectarExercicio': '{ano}'}, ''),
                ('Emendas impositivas (cadastro)', 'GET', f'{base}/Transferencias/', {'Listagem': 'CadEmendasImpositivas', 'Empresa': p.get('empresa', '{empresa}'), 'ConectarExercicio': '{ano}'}, '')]
    if fonte == 'financas_prefeitura':
        T = 'https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo'
        out = [('Prefeitura cliente: resumo do painel dela', 'GET', 'https://{domínio da Prefeitura}/painel/api/financas.json', {}, '')] if (p.get('modo') or 'auto') == 'auto' else []
        if p.get('modo') in ('portal', 'auto', None) and p.get('base'):
            out += [('Portal da Prefeitura — receitas', 'GET', f'{base}/Receitas/', dict(per, Listagem='ReceitaOrcamentaria'), ''),
                    ('Portal da Prefeitura — despesas por unidade', 'GET', f'{base}/Despesas/', dict(per, Listagem='DespesasPorUnidade'), '')]
        if p.get('modo') in ('siconfi', 'auto', None):
            out += [(f'Siconfi — RREO {a}', 'GET', T, {'an_exercicio': '{ano}', 'nr_periodo': '{bimestre}', 'co_tipo_demonstrativo': 'RREO', 'no_anexo': f'RREO-{a}', 'id_ente': ib}, '') for a in ('Anexo 01', 'Anexo 02')]
        return out
    if fonte == 'pncp':
        return [('Editais publicados', 'GET', 'https://pncp.gov.br/api/search/', {'tipos_documento': 'edital', 'municipios': ib, 'status': 'todos', 'ordenacao': '-data', 'pagina': '{1, 2, …}', 'tam_pagina': 50}, '')]
    if fonte == 'siconfi':
        T = 'https://apidatalake.tesouro.gov.br/ords/siconfi/tt/'
        return [('Extrato de entregas', 'GET', T + 'extrato_entregas', {'id_ente': ib, 'an_referencia': ano}, ''),
                ('RREO — Anexo 14', 'GET', T + 'rreo', {'an_exercicio': '{ano}', 'nr_periodo': '{bimestre}', 'co_tipo_demonstrativo': 'RREO', 'no_anexo': 'RREO-Anexo 14', 'id_ente': ib}, ''),
                ('RGF — Anexo 01', 'GET', T + 'rgf', {'an_exercicio': '{ano}', 'in_periodicidade': 'Q', 'nr_periodo': '{quadrimestre}', 'co_tipo_demonstrativo': 'RGF', 'co_poder': p.get('rgf_poder', 'E'), 'id_ente': ib}, '')]
    if fonte == 'convenios':
        TG = 'https://api.transferegov.gestao.gov.br/'
        return [('Transferegov — fundo a fundo', 'GET', TG + 'fundoafundo/plano_acao', {'codigo_ibge_municipio_ente_recebedor_plano_acao': f'eq.{ib}'}, ''),
                ('Transferegov — transferências especiais', 'GET', TG + 'transferenciasespeciais/plano_acao_especial', {'cnpj_beneficiario_plano_acao': 'eq.{cnpj}'}, ''),
                ('Governo de SP — convênios com municípios (CSV)', 'GET', 'https://dadosabertos.sp.gov.br/ (Convênios com Municípios)', {}, ''),
                ('CGU — convênios (com a chave do órgão)', 'GET', 'https://api.portaldatransparencia.gov.br/api-de-dados/convenios', {'codigoIBGE': ib, 'pagina': '{n}'}, '')]
    if fonte == 'saude':
        return [('DigiSUS Gestor — documentos do planejamento (por fase)', 'GET', 'https://digisusgmp.saude.gov.br/v1.5/transparencia/downloads/list', {'co_fase': '{fase}', 'sg_uf': '{UF}', 'co_municipio_ibge': ib[:6]}, ''),
                ('CNES — estabelecimentos', 'GET', 'https://apidadosabertos.saude.gov.br/cnes/estabelecimentos', {'codigo_municipio': ib[:6], 'limit': 20, 'offset': '{0, 20, …}'}, ''),
                ('Estoque de medicamentos (BNAFAR)', 'GET', 'https://apidadosabertos.saude.gov.br/daf/estoque-medicamentos-bnafar-horus', {'codigo_municipio': ib[:6], 'limit': 1000, 'offset': '{0, 1000, …}'}, '')]
    if fonte == 'tcesp':
        return [('Receitas do mês', 'GET', f"https://transparencia.tce.sp.gov.br/api/json/receitas/{p.get('municipio', '{municipio}')}/{{ano}}/{{mês}}", {}, '')]
    if fonte == 'ibge':
        return [('Períodos da pesquisa', 'GET', 'https://servicodados.ibge.gov.br/api/v1/pesquisas/{pesquisa}/periodos', {}, ''),
                ('Agregados (população, PIB…)', 'GET', 'https://servicodados.ibge.gov.br/api/v3/agregados/{agregado}/periodos/{período}/variaveis/{variável}', {'localidades': f'N6[{ib}]'}, ''),
                ('Tabelas SIDRA (registro civil)', 'GET', f'https://apisidra.ibge.gov.br/values/t/{{tabela}}/n6/{ib}/v/all/p/last%20{{n}}', {}, '')]
    if fonte == 'cnes':
        return [('Estabelecimentos de saúde', 'GET', 'https://apidadosabertos.saude.gov.br/cnes/estabelecimentos', {'codigo_municipio': ib[:6], 'limit': 20, 'offset': '{0, 20, …}'}, ''),
                ('Tipos de unidade', 'GET', 'https://apidadosabertos.saude.gov.br/cnes/tipounidades', {}, '')]
    if fonte == 'inep':
        return [('IDEB por município (cada etapa)', 'HEAD/GET', 'https://download.inep.gov.br/ideb/resultados/divulgacao_{etapa}_municipios_{edição}.zip', {}, ''),
                ('Comparação SP e Brasil', 'HEAD/GET', 'https://download.inep.gov.br/ideb/resultados/divulgacao_{brasil|regioes_ufs}_ideb_{edição}.zip', {}, '')]
    if fonte == 'iegm':
        return [('Painel IEG-M (Pentaho CDA)', 'GET', 'https://painel.tce.sp.gov.br/pentaho/plugin/cda/api/doQuery', {'parampExercicio_mapa': '{ano}', '…': 'consulta do painel público'}, '')]
    if fonte == 'mds':
        return [('MI Social', 'GET', 'https://aplicacoes.mds.gov.br/sagi/servicos/misocial/', {'q': '*:*', 'fq': f'codigo_ibge:{ib[:6]}', 'fl': '{campos}'}, '')]
    if fonte == 'painel':
        return [('RREO Anexo 14 (mínimos de saúde e educação)', 'GET', 'https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo', {'an_exercicio': '{ano}', 'nr_periodo': '{bimestre}', 'co_tipo_demonstrativo': 'RREO', 'no_anexo': 'RREO-Anexo 14', 'id_ente': ib}, ''),
                ('Cálculos sobre dados já coletados', '—', 'banco do órgão (receitas, despesas, contratações, e-SIC, ouvidoria)', {}, '')]
    if fonte == 'youtube':
        return [('Vídeos recentes do canal', 'GET', 'https://www.googleapis.com/youtube/v3/playlistItems', {'part': 'contentDetails', 'playlistId': 'UU{canal sem UC}', 'maxResults': 10, 'key': '***'}, ''),
                ('Detalhes dos vídeos', 'GET', 'https://www.googleapis.com/youtube/v3/videos', {'part': 'snippet,liveStreamingDetails,contentDetails', 'id': '{ids}', 'key': '***'}, '')]
    if fonte == 'redes':
        return [('YouTube — últimos vídeos (feed público, sem chave)', 'GET', 'https://www.youtube.com/feeds/videos.xml', {'channel_id': '{canal UC…}'}, ''),
                ('Instagram — últimas publicações', 'GET', 'https://graph.facebook.com/v21.0/{conta}/media', {'fields': 'caption,media_type,media_url,thumbnail_url,permalink,timestamp', 'limit': 6, 'access_token': '***'}, ''),
                ('Facebook — últimas publicações', 'GET', 'https://graph.facebook.com/v21.0/{página}/posts', {'fields': 'message,permalink_url,created_time,full_picture', 'limit': 6, 'access_token': '***'}, '')]
    if fonte == 'tempo':
        return [('Centro do município (uma vez)', 'GET', f'https://servicodados.ibge.gov.br/api/v3/malhas/municipios/{ib}/metadados', {}, ''),
                ('Previsão (agora e 4 dias)', 'GET', 'https://api.open-meteo.com/v1/forecast', {'latitude': p.get('lat') or '{centro}', 'longitude': p.get('lon') or '{centro}', 'timezone': 'America/Sao_Paulo', 'forecast_days': 4,
                 'current': 'temperature_2m,weather_code,relative_humidity_2m,wind_speed_10m,is_day', 'daily': 'temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max,precipitation_sum'}, '')]
    return []

# Campo da fonte → onde vai (lido do código dos coletores)
MAPEAMENTO = {
    'fiorilli': [('CODIGO, NOME, PREVISAO_INICIAL, PREVISAO_ATUALIZADA, ARRECADADO_TOTAL', 'Receitas (transparência)'),
                 ('CODIGO, DESCRICAO, DOTAC, DOTACAO_ATUALIZADA, EMPENHADO, LIQUIDADO, PAGO', 'Despesas por unidade'),
                 ('Empenho, fornecedor (CNPJ; pessoa física sem CPF), valores', 'Empenhos'), ('Beneficiário, destino, motivo, período, valor', 'Diárias'),
                 ('Licitação, modalidade, objeto, situação', 'Licitações'), ('Contrato, fornecedor, vigência, valor', 'Contratos'),
                 ('Servidor, cargo, vínculo, remuneração', 'Pessoal'), ('Arrecadado e pago acumulados', 'Indicadores de Dinheiro público')],
    'govbr': [('cada base, coluna por coluna, em “Como cada tela do portal é montada”', 'telas da transparência')],
    'financas': [('ARRECADADO_TOTAL e PAGO por mês', 'Série mensal do painel (receita × despesa)')],
    'financas_prefeitura': [('Siconfi RREO Anexo 1: receita realizada, previsão, dotação, empenhado e pago; Anexo 2: empenhado por função', 'Bloco “Dinheiro público da Prefeitura” do painel da Câmara'),
                            ('ou portal da Prefeitura: ARRECADADO_TOTAL, EMPENHADO e PAGO (ano e cada mês)', 'Mesmo bloco, mês a mês; nada vai para a transparência da Câmara')],
    'pncp': [('título, modalidade, valor, data, situação, item_url', 'Contratações publicadas no PNCP (indicadores de Contratações)')],
    'siconfi': [('RREO Anexo 14 / RGF Anexo 01 (conta, coluna, valor)', 'Relatórios fiscais (transparência)')],
    'tcesp': [('receitas mensais (ano fechado)', 'Receitas de anos anteriores')],
    'ibge': [('população estimada, PIB per capita, pessoal ocupado, salário médio, nascidos vivos, óbitos', 'Indicadores de Município e gestão / Saúde')],
    'cnes': [('estabelecimentos do município (contagem e lista)', 'Estabelecimentos de saúde no CNES')],
    'saude': [('plano, PAS, RDQA e RAG com o PDF', 'Transparência → Saúde → Planejamento da saúde'), ('unidades: tipo, endereço, telefone, horário', 'Unidades e serviços de saúde'), ('posição do estoque por unidade e medicamento', 'Estoque de medicamentos')],
    'inep': [('VL_OBSERVADO_{ano}, notas Saeb (Matemática, Língua Portuguesa) da rede pública', 'IDEB e Saeb por etapa')],
    'iegm': [('faixa e nota por índice (i-Educ, i-Saúde, i-Planejamento…)', 'IEG-M — resultado geral e por índice')],
    'mds': [('famílias no Bolsa Família, valor repassado, Cadastro Único, BPC', 'Assistência social')],
    'painel': [('RREO Anexo 14: % aplicado em saúde e em educação', 'Mínimos constitucionais'), ('dados já coletados', 'Dinheiro público, Contratações e Gestão')],
    'redes': [('título/legenda, link, data e miniatura (baixada para o portal)', 'Bloco “Nas redes” (suspenso no período eleitoral)')],
    'tempo': [('temperatura e condição atuais; máxima, mínima, condição e chance de chuva por dia', 'Quadro “Previsão do tempo” (página inicial e coluna das notícias e comunicados)')],
    'youtube': [('liveBroadcastContent, actualStartTime/EndTime, caption', 'Transmissões (ao vivo e gravações)')],
}

def periodicidade(fonte, f=None):
    """Quando a fonte roda: a agenda do órgão (se houver linha em `fontes`) ou o padrão do sistema."""
    from . import agenda as AG
    if fonte in AG.FIXAS:
        return AG.FIXAS[fonte]
    if fonte in AG.PADRAO:
        return AG.descrever(AG.da_fonte(dict(f or {}, fonte=fonte)))
    from .worker import FREQ
    if fonte not in FREQ:
        return '—'
    cada, horas = FREQ[fonte]
    t = f'a cada {cada} min' if cada < 60 else f'a cada {cada // 60} h' if cada < 24 * 60 else f'a cada {cada // (24 * 60)} dia(s)'
    return t + ('' if len(horas) == 24 else f', entre {horas[0]}h e {horas[-1] + 1}h')

# ---------- origem de cada indicador (sub-abas) ----------
def origem(ind):
    c, k = ind['coletor'], ind['chave']
    if not c or ind['modo'] == 'manual':
        return 'manual'
    if c == 'painel':
        if k.startswith('fin_'):
            return 'financas'
        if k.startswith('cont_'):
            return 'pncp'
        if k.startswith('gestao_'):
            return 'portal'
        return 'painel'
    return c

# ---------- parâmetros ----------
# 04/12/2026: um dado do órgão é informado num lugar só e as fontes o herdam (código IBGE do cadastro do órgão,
# CNPJ de Dados do órgão, endereço/entidade da Fiorilli na série mensal). Vazio na origem = o campo volta a ser editável na fonte.
def herdados(o, fonte):
    """{campo: (valor, de onde vem)} dos parâmetros desta fonte que vêm de outro cadastro."""
    nomes = {n for n, *_ in ESQUEMA.get(fonte, [])}
    h = {}
    if 'ibge' in nomes and re.fullmatch(r'\d{7}', str(o.get('ibge') or '')):
        h['ibge'] = (str(o['ibge']), 'cadastro do órgão na plataforma (fale com o suporte para corrigir)')
    if 'cnpj' in nomes and o.get('banco'):
        cnpj = str((db.cfg(o['banco'], 'identidade', {}) or {}).get('cnpj') or '').strip()
        if cnpj:
            h['cnpj'] = (cnpj, 'Administração → Dados do órgão')
    if fonte == 'financas':
        fp = (fonte_do(o, 'fiorilli') or {}).get('params') or {}
        for k in ('base', 'empresa'):
            if fp.get(k):
                h[k] = (str(fp[k]), 'fonte “Sistema contábil (Fiorilli)” nesta mesma tela')
    return h

def efetivos(o, fonte, p):
    """Parâmetros com os valores herdados por cima (o que a coleta usa de fato)."""
    p = dict(p or {})
    try:
        for k, (v, _) in herdados(o, fonte).items():
            p[k] = v
    except Exception:
        pass
    return p

def validar(fonte, form, atual, herd=None):
    """Lê do formulário os campos do esquema. Devolve (novo_params, erros). Campos fora do esquema são preservados.
    `herd` (de herdados()): esses campos não vêm do formulário, valem os da origem."""
    novo, erros = dict(atual or {}), []
    herd = herd or {}
    for nome, rot, tipo, _ in ESQUEMA.get(fonte, []):
        if nome in herd:
            novo[nome] = herd[nome][0]
            continue
        v = (form.get(f'p_{nome}') or '').strip() if tipo not in ('bases', 'sn', 'modos') else None
        if tipo == 'url_opc':
            if v and not re.match(r'^https://[\w.-]+(:\d+)?(/[\w./%-]*)?$', v):
                erros.append(f'{rot}: informe um endereço https:// válido ou deixe vazio.')
            novo[nome] = v
        elif tipo == 'modos':
            from .coletores.govbr import API, MODOS
            novo[nome] = {b: (form.get(f'p_modo_{b}') if form.get(f'p_modo_{b}') in MODOS else 'auto') for b in API}
        elif tipo == 'url':
            if not re.match(r'^https://[\w.-]+(:\d+)?(/[\w./%-]*)?$', v):
                erros.append(f'{rot}: informe um endereço https:// válido.')
            novo[nome] = v
        elif tipo == 'ibge':
            if not re.fullmatch(r'\d{7}', v):
                erros.append(f'{rot}: são 7 dígitos.')
            novo[nome] = v
        elif tipo == 'int':
            if not v.isdigit():
                erros.append(f'{rot}: só números.')
            elif nome == 'meses_recentes' and not 1 <= int(v) <= 3:
                erros.append(f'{rot}: de 1 a 3.')
            novo[nome] = int(v) if nome == 'meses_recentes' and v.isdigit() else v
        elif tipo == 'slug':
            if not re.fullmatch(r'[a-z0-9-]{2,60}', v):
                erros.append(f'{rot}: letras minúsculas, números e hífen.')
            novo[nome] = v
        elif tipo == 'poder':
            if v not in ('E', 'L'):
                erros.append(f'{rot}: E ou L.')
            novo[nome] = v
        elif tipo == 'anos':
            anos = [int(x) for x in re.split(r'[,\s]+', v) if x.isdigit()]
            if v and (not anos or any(a < 2000 or a > config.hoje().year for a in anos)):
                erros.append(f'{rot}: anos entre 2000 e {config.hoje().year}, separados por vírgula.')
            novo[nome] = anos
        elif tipo == 'sn':
            novo[nome] = form.get(f'p_{nome}') == '1'
        elif tipo == 'bases':
            sel = [b for b in form.getlist(f'p_{nome}') if b in OPCOES_BASES.get(fonte, FIORILLI_BASES)] if hasattr(form, 'getlist') else []
            if not sel:
                erros.append(f'{rot}: escolha ao menos uma.')
            novo[nome] = sel
        elif tipo == 'escolha':
            ops = ESCOLHAS.get(fonte, {}).get(nome, {})
            if v not in ops:
                erros.append(f'{rot}: escolha uma das opções.')
            novo[nome] = v if v in ops else next(iter(ops), '')
        elif tipo == 'texto':
            if fonte == 'govbr' and nome == 'pessoal' and v and not all(re.fullmatch(r'[A-Za-z0-9_]{3,40}', x.strip()) for x in v.split(',') if x.strip()):
                erros.append(f'{rot}: só códigos como DW_LC131_AP_3, separados por vírgula.')
            novo[nome] = v[:300] if fonte == 'govbr' else v[:120]
    if fonte in ('financas_prefeitura', 'financas_camara'):
        from urllib.parse import urlsplit
        for k in ('base', 'link'):
            h = (urlsplit(novo.get(k) or '').hostname or '') if novo.get(k) else ''
            if h and ('.' not in h or h.endswith(('.local', '.localhost', '.internal')) or re.fullmatch(r'[\d.]+', h)):
                erros.append(f'{k}: use o domínio público do portal da Prefeitura (sem IP nem endereço interno).')
        if novo.get('empresa') and not str(novo['empresa']).isdigit():
            erros.append('Código da entidade: só números.')
        if novo.get('modo') == 'portal' and not (novo.get('base') and novo.get('empresa')):
            erros.append('Modo portal: informe a API de dados abertos e o código da entidade.')
    return novo, erros

def hash_params(p):
    return hashlib.sha256(json.dumps(p, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]

def fonte_do(o, fonte):
    return db.um(db.LOCAL, 'SELECT * FROM fontes WHERE orgao_id=%s AND fonte=%s', (o['id'], fonte))

# ---------- ensaio ----------
def ensaiar(o, fonte, params, base=None):
    """Roda o coletor sem gravar. `base` (Fiorilli): testa só essa base. Devolve o relatório."""
    from .worker import MODULOS
    from .coletores import comum
    p = efetivos(o, fonte, params)
    if fonte == 'youtube':
        p['_forcar'] = True  # o teste consulta o canal mesmo fora da janela das transmissões (04/12/2026)
    if fonte in ('fiorilli', 'govbr') and base:
        p['bases'] = [base]
    rel = {'fonte': fonte, 'params': p, 'inicio': datetime.now(timezone.utc).isoformat()}
    tok = db.ENSAIO.set(rel); tok2 = comum.ORGAO.set(o['slug'])
    t0 = datetime.now()
    try:
        res = MODULOS[fonte].coletar(o, p)
        rel['resultado'] = [{'base': b, 'ok': ok, 'registros': n, 'mensagem': str(m)[:300]} for b, ok, n, m in (res or [])]
        rel['ok'] = bool(rel.get('requisicoes')) and all(r['status'] and r['status'] < 400 for r in rel['requisicoes']) and all(x['ok'] for x in rel['resultado'])
    except Exception as e:
        rel['resultado'] = [{'base': fonte, 'ok': False, 'registros': 0, 'mensagem': f'{type(e).__name__}: {str(e)[:200]}'}]
        rel['ok'] = False
    finally:
        db.ENSAIO.reset(tok); comum.ORGAO.reset(tok2)
    rel['segundos'] = round((datetime.now() - t0).total_seconds(), 1)
    if not rel.get('requisicoes'):
        pend = pendencias(o, fonte)
        rel['aviso'] = ('Nenhuma requisição foi feita. Falta: ' + '; '.join(pend) + '.') if pend else \
            'Nenhuma requisição foi feita (fonte desligada, sem credencial, sem módulo ou nada a consultar agora).'
    return rel

def bloqueios(o, fonte, f=None):
    """O que impede o "Coletar agora" (04/12/2026). Nas redes, basta uma rede coletável: o resto só é avisado."""
    pend = pendencias(o, fonte, f)
    if fonte == 'redes':
        from .coletores import redes as RS
        desl = [x for x in pend if 'desligada' in x]
        return desl or ([] if RS.coletaveis(o) else pend)
    return pend

def pendencias(o, fonte, f=None):
    """O que falta para a fonte consultar algo, em frases curtas (04/12/2026). Vazio = nada a acertar."""
    from .worker import MODULOS
    f = f if f is not None else fonte_do(o, fonte)
    out = ['a fonte está desligada para este órgão (console da gestão)'] if f and not f.get('ativo') else []
    m = MODULOS.get(fonte)
    if m is not None and hasattr(m, 'pendencias'):
        try:
            out += m.pendencias(o)
        except Exception:
            pass
    return out

def registrar_teste(o, fonte, params, rel, quem):
    db.exe(db.LOCAL, 'INSERT INTO consulta_testes (orgao_id, fonte, params_hash, ok, relatorio, quem) VALUES (%s,%s,%s,%s,%s,%s)',
           (o['id'], fonte, hash_params(params), rel['ok'], Jsonb(rel), quem))

def teste_valido(o, fonte, params):
    """Teste bem-sucedido com exatamente estes parâmetros nos últimos 30 minutos."""
    return bool(db.um(db.LOCAL, "SELECT 1 FROM consulta_testes WHERE orgao_id=%s AND fonte=%s AND params_hash=%s AND ok AND em > now() - interval '30 minutes'",
                      (o['id'], fonte, hash_params(params))))

def ultimo_teste(o, fonte):
    return db.um(db.LOCAL, 'SELECT * FROM consulta_testes WHERE orgao_id=%s AND fonte=%s ORDER BY id DESC LIMIT 1', (o['id'], fonte))

def salvar(o, fonte, antes, depois, quem):
    db.exe(db.LOCAL, 'UPDATE fontes SET params=%s WHERE orgao_id=%s AND fonte=%s', (Jsonb(depois), o['id'], fonte))
    db.exe(db.LOCAL, 'INSERT INTO fontes_historico (orgao_id, fonte, antes, depois, quem) VALUES (%s,%s,%s,%s,%s)', (o['id'], fonte, Jsonb(antes), Jsonb(depois), quem))

def painel(o, fonte):
    """Tudo o que a tela "Como a consulta é montada" mostra para uma fonte do órgão."""
    from . import credenciais as CR
    f = fonte_do(o, fonte)
    p = (f or {}).get('params') or {}
    herd = herdados(o, fonte)
    pe = efetivos(o, fonte, p)
    amostras = db.todos(db.LOCAL, "SELECT * FROM consulta_amostras WHERE fonte=%s AND orgao_slug=%s ORDER BY em DESC LIMIT 15",
                        ('fiorilli' if fonte == 'financas' else fonte, o['slug']))
    coletas = db.todos(db.LOCAL, "SELECT * FROM coletas WHERE orgao_slug=%s AND split_part(fonte, ':', 1)=%s ORDER BY id DESC LIMIT 8", (o['slug'], fonte))
    cred = CREDENCIAL.get(fonte)
    return {'fonte': fonte, 'nome': NOMES.get(fonte, fonte), 'cadastrada': bool(f), 'ativa': bool(f and f['ativo']), 'params': p,
            'esquema': [(n, r, t, de, pe.get(n)) for n, r, t, de in ESQUEMA.get(fonte, [])], 'endpoints': endpoints(fonte, pe), 'herdados': herd,
            'mapeamento': MAPEAMENTO.get(fonte, []), 'formato': FORMATO.get(fonte, 'JSON'), 'periodicidade': periodicidade(fonte, f),
            'credencial': (('configurada no console' if CR.situacao(cred) else 'NÃO configurada no console') if cred else
                           ', '.join(f"{CR.FONTES_ORGAO[c]['nome']}: {'cadastrada' if CR.situacao_orgao(o['banco'], c) else 'NÃO cadastrada'} pelo órgão (Credenciais de API)" for c in CREDENCIAL_ORGAO[fonte])
                           if fonte in CREDENCIAL_ORGAO else 'não usa'),
            'amostras': amostras, 'coletas': coletas, 'teste': ultimo_teste(o, fonte), 'pendencias': pendencias(o, fonte, f) if f else [], 'bloqueios': bloqueios(o, fonte, f) if f else [],
            'historico': db.todos(db.LOCAL, 'SELECT * FROM fontes_historico WHERE orgao_id=%s AND fonte=%s ORDER BY id DESC LIMIT 10', (o['id'], fonte)),
            'bases_opcoes': OPCOES_BASES.get(fonte, FIORILLI_BASES), 'escolhas': ESCOLHAS.get(fonte, {}),
            'telas': _govbr().telas(p) if fonte == 'govbr' else [], 'fora': _govbr().FORA if fonte == 'govbr' else [],
            'modos_bases': {b: GOVBR_BASES[b] for b in _govbr().API} if fonte == 'govbr' else {}, 'modos_opcoes': _govbr().MODOS if fonte == 'govbr' else {}}
