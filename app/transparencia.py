"""Transparência com dados próprios: central, páginas por base (filtros, paginação, totais), CSV/JSON e API /dados.

Cada base é descrita uma vez em BASES; as telas, a exportação e a API leem a mesma descrição."""
import csv, io, json
from datetime import date, datetime
from decimal import Decimal
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response, JSONResponse, RedirectResponse
from . import config, db, licitacoes as LIC, convenios as CV, pessoal as PS
from .web import templates, ctx_orgao, br

r = APIRouter(prefix='/_p')
LAI, LRF, L14133 = 'LAI (Lei 12.527/2011)', 'LRF (LC 101/2000)', 'Lei 14.133/2021'
POR_PAGINA = 50
MAX_EXPORT = 50000

# campo: (rótulo, formato)  — formatos: t (texto), m (moeda), d (data), n (número), mes, link
BASES = {
    # 11/12/2026 (PNTP 18.1, 18.2 e 18.5): saúde a partir do DigiSUS Gestor e da API de dados abertos do Ministério da Saúde (fonte "saude")
    'saude-planejamento': dict(titulo='Planejamento da saúde', icone='diario', tipos=('executivo',), tabela='saude_instrumentos',
        desc='Plano Municipal de Saúde, Programação Anual de Saúde (PAS), relatórios quadrimestrais (RDQA) e Relatório Anual de Gestão (RAG), com a íntegra de cada documento no DigiSUS Gestor.',
        legal=f'LC 141/2012, arts. 31 e 36; Lei 8.142/1990; {LAI}, art. 8º.', fontes={'digisus': 'DigiSUS Gestor — Módulo Planejamento (Ministério da Saúde)'}, coletas=['saude:digisus'],
        ordem='ano DESC, ordem, data DESC NULLS LAST, id', colunas=[('ano', 'Ano', 'n'), ('tipo', 'Instrumento', 't'), ('periodo', 'Plano (período)', 't'), ('documento', 'Documento', 't'),
                                                                   ('situacao', 'Situação no DigiSUS', 't'), ('data', 'Data', 'd'), ('url', 'Íntegra', 'url')], url_rotulo='Abrir PDF',
        mes=None, unidade='tipo', unidade_rotulo='Instrumento', credor=None, texto=['tipo', 'documento', 'situacao', 'periodo'], totais=[],
        perfil=dict(onde="url<>''", ordem='ano DESC, ordem, data DESC NULLS LAST', limite=6, colunas=[('ano', 'Ano', 'n'), ('tipo', 'Instrumento', 't'), ('documento', 'Documento', 't'), ('url', 'Íntegra', 'url')]),
        nota='Lido todo dia do DigiSUS Gestor (acesso público). A situação é a do próprio sistema (aprovado, avaliado, em análise no Conselho, não iniciado). A íntegra abre o PDF no DigiSUS.'),
    'saude-unidades': dict(titulo='Unidades e serviços de saúde', icone='users', tipos=('executivo',), tabela='saude_unidades',
        desc='Unidades de saúde do município no CNES, com tipo, endereço, telefone, e-mail e horário de atendimento.',
        legal=f'{LAI}, art. 8º; Lei 13.460/2017, art. 7º.', fontes={'cnes': 'CNES — Cadastro Nacional de Estabelecimentos de Saúde (Ministério da Saúde)'}, coletas=['saude:cnes'],
        ordem="(esfera ILIKE 'municipal') DESC, tipo, nome", colunas=[('nome', 'Unidade', 't'), ('tipo', 'Tipo', 't'), ('endereco', 'Endereço', 't'), ('telefone', 'Telefone', 't'), ('email', 'E-mail', 't'),
                                                                      ('turno', 'Horário de atendimento', 't'), ('esfera', 'Esfera', 't'), ('url', 'CNES', 'url')], url_rotulo='Ficha no CNES',
        mes=None, unidade='tipo', unidade_rotulo='Tipo', credor=None, texto=['nome', 'tipo', 'endereco', 'esfera', 'cnes'], totais=[],
        perfil=dict(onde='TRUE', ordem="(esfera ILIKE 'municipal') DESC, tipo, nome", limite=10, colunas=[('nome', 'Unidade', 't'), ('endereco', 'Endereço', 't'), ('telefone', 'Telefone', 't'), ('turno', 'Horário de atendimento', 't'), ('url', 'CNES', 'url')]),
        nota='Lido do CNES pela API de dados abertos do Ministério da Saúde. Os profissionais de cada unidade ficam na ficha do CNES.'),
    'saude-estoque': dict(titulo='Estoque de medicamentos', icone='lista', tipos=('executivo',), tabela='saude_estoque',
        desc='Posição do estoque de medicamentos das farmácias e unidades públicas de saúde, por medicamento, a partir da base nacional da assistência farmacêutica (BNAFAR).',
        legal=f'{LAI}, art. 8º; Lei 13.460/2017, art. 7º.', fontes={'bnafar': 'BNAFAR — Base Nacional da Assistência Farmacêutica (Ministério da Saúde)'}, coletas=['saude:estoque'],
        ordem='unidade, produto', colunas=[('posicao', 'Posição em', 'd'), ('unidade', 'Unidade / farmácia', 't'), ('produto', 'Medicamento ou produto', 't'), ('programa', 'Programa', 't'),
                                         ('quantidade', 'Quantidade', 'n'), ('validade', 'Validade mais próxima', 'd')],
        mes=None, unidade='unidade', unidade_rotulo='Unidade / farmácia', credor=None, texto=['produto', 'programa', 'unidade', 'catmat'], totais=[],
        perfil=dict(onde='TRUE', ordem='unidade, produto', limite=8, colunas=[('unidade', 'Unidade / farmácia', 't'), ('produto', 'Medicamento ou produto', 't'), ('quantidade', 'Quantidade', 'n'), ('posicao', 'Posição em', 'd')]),
        vazio_txt='O município ainda não envia a posição do estoque à Base Nacional da Assistência Farmacêutica (BNAFAR). Quando enviar, os dados aparecem aqui sozinhos, atualizados todo dia.',
        nota='Quantidade: soma dos lotes de cada medicamento na unidade; validade: a do lote que vence primeiro. Lido todo dia da API de dados abertos do Ministério da Saúde.'),
    'receitas': dict(titulo='Receitas', icone='grafico', desc='Previsão e arrecadação por natureza da receita.', tipos=('executivo',),
        legal=f'{LRF}, arts. 48 e 48-A, II; {LAI}, art. 8º, § 1º, II.', fontes={'govbr': 'Portal da transparência (GOVBR)', 'fiorilli': 'Sistema contábil da Prefeitura (Fiorilli)', 'tcesp': 'TCESP — Transparência Municipal (2025)'},
        coletas=['fiorilli:receitas', 'govbr:receitas', 'tcesp:receitas_2025'], ordem='ano DESC, mes, codigo, id',
        colunas=[('ano', 'Ano', 'n'), ('mes', 'Mês', 'mes'), ('codigo', 'Código', 't'), ('nome', 'Receita', 't'), ('fonte_recurso', 'Fonte de recurso', 't'),
                 ('previsto', 'Previsto', 'm'), ('atualizado', 'Previsão atualizada', 'm'), ('arrecadado', 'Arrecadado', 'm')],
        mes='mes', unidade=None, credor=None, texto=['nome', 'codigo', 'fonte_recurso'], totais=['arrecadado'], total_onde='soma',
        # 08/12/2026: sem mês escolhido, o ano que tem o acumulado mostra só ele (as linhas de cada mês aparecem no filtro Mês)
        sem_mes_sql='(mes=0 OR NOT EXISTS (SELECT 1 FROM receitas r0 WHERE r0.ano=receitas.ano AND r0.mes=0))',
        nota='Total arrecadado: soma das receitas correntes e de capital, menos as deduções (sem dupla contagem). Fiorilli: acumulado do ano (Mês = acumulado) e o arrecadado de cada mês no filtro Mês. 2025: TCESP, mês a mês, porque a API da Prefeitura devolve 2025 zerado.'),
    'despesas': dict(titulo='Despesas por unidade', icone='lista', desc='Dotação, empenhado, liquidado e pago por unidade orçamentária.', tipos=('executivo', 'legislativo'), tabela='despesas_unidade',
        legal=f'{LRF}, arts. 48 e 48-A, I; {LAI}, art. 8º, § 1º, III.', fontes={'govbr': 'Portal da transparência (GOVBR)', 'fiorilli': 'Sistema contábil da Prefeitura (Fiorilli)'}, coletas=['fiorilli:despesas_unidade', 'govbr:despesas_unidade'],
        ordem='ano DESC, codigo', colunas=[('codigo', 'Código', 't'), ('unidade', 'Unidade orçamentária', 't'), ('dotacao_atualizada', 'Dotação atualizada', 'm'),
                                          ('empenhado', 'Empenhado', 'm'), ('liquidado', 'Liquidado', 'm'), ('pago', 'Pago', 'm')],
        mes=None, unidade=None, credor=None, texto=['unidade'], totais=['dotacao_atualizada', 'empenhado', 'liquidado', 'pago']),
    'empenhos': dict(titulo='Despesas — empenhos', icone='lista', desc='Cada empenho com credor, unidade, ação, liquidado e pago.', tipos=('executivo', 'legislativo'),
        legal=f'{LRF}, art. 48-A, I; {LAI}, art. 8º, § 1º, III; Lei 4.320/1964, arts. 58 a 65.', fontes={'govbr': 'Portal da transparência (GOVBR)', 'fiorilli': 'Sistema contábil da Prefeitura (Fiorilli)'}, coletas=['fiorilli:empenhos', 'govbr:empenhos'],
        ordem='data DESC NULLS LAST, id DESC', colunas=[('data', 'Data', 'd'), ('numero', 'Empenho', 't'), ('tipo', 'Tipo', 't'), ('credor', 'Credor', 't'), ('credor_cnpj', 'CNPJ', 't'), ('objeto', 'Objeto', 't'),
                                                     ('unidade', 'Unidade', 't'), ('subfuncao', 'Subfunção', 't'), ('acao', 'Ação', 't'), ('natureza_codigo', 'Cód. natureza', 't'), ('natureza', 'Natureza', 't'), ('modalidade', 'Modalidade', 't'),
                                                     ('empenhado', 'Empenhado', 'm'), ('liquidado', 'Liquidado', 'm'), ('pago', 'Pago', 'm')],
        mes='data', unidade='unidade', credor='credor', texto=['credor', 'credor_cnpj', 'objeto', 'acao', 'programa', 'funcao', 'subfuncao', 'natureza', 'natureza_codigo', 'funcional', 'vinculo_nome', 'numero'], totais=['empenhado', 'liquidado', 'pago'],
        nota='Empenhado já líquido das anulações (linhas do tipo AN aparecem com valor negativo). Pessoa física aparece sem documento.'),
    'licitacoes': dict(titulo='Licitações', icone='proposicoes', desc='Processos licitatórios da Prefeitura. A página mostra todas as licitações; o filtro de situação separa as em aberto e as encerradas.', tipos=('executivo', 'legislativo'),
        legal=f'{L14133}, arts. 54, 94 e 174; {LAI}, art. 8º, § 1º, IV.', fontes={'manual': 'Cadastro da Prefeitura', 'govbr': 'Portal da transparência (GOVBR)', 'fiorilli': 'Sistema de compras da Prefeitura (Fiorilli)', 'pncp': 'Portal Nacional de Contratações Públicas (PNCP)'},
        coletas=['fiorilli:licitacoes', 'govbr:licitacoes', 'pncp:licitacoes_pncp'], ordem='data DESC NULLS LAST, id DESC',
        colunas=[('data', 'Data', 'd'), ('numero', 'Processo / nº PNCP', 't'), ('modalidade', 'Modalidade', 't'), ('objeto', 'Objeto', 't'), ('situacao', 'Situação', 't'), ('encerramento', 'Propostas até', 'd'),
                 ('valor', 'Valor', 'm'), ('fonte', 'Fonte', 'fonte'), ('link', 'Ver', 'link')],
        mes='data', unidade='modalidade', unidade_rotulo='Modalidade', credor=None, texto=['objeto', 'numero', 'situacao', 'unidade'], totais=['valor'],
        situacao_filtro=dict(opcoes=LIC.SITUACAO_FILTRO, padrao='todas', sql=LIC.ABERTA_SQL, vazio='Nenhuma licitação em aberto no momento', ver_todas='Ver todas as licitações',
                             contagem={'abertas': 'licitação(ões) em aberto', 'encerradas': 'licitação(ões) encerrada(s) e demais'}),
        ano_sql=LIC.ANO_SQL,
        nota='Em aberto: licitações com prazo de propostas ainda não vencido ou em andamento. Valor: estimado ou homologado, conforme a fonte.',
        relacionados=[('/transparencia/plano-de-contratacoes', 'Plano de contratações anual'), ('/transparencia/sancoes', 'Licitantes e contratados sancionados')]),
    'contratos': dict(titulo='Contratos', icone='diario', desc='Contratos da Prefeitura, com contratado, vigência e valor. A página abre nos contratos vigentes; os encerrados e os demais aparecem pelo filtro de situação.', tipos=('executivo', 'legislativo'),
        legal=f'{L14133}, arts. 94 e 174; {LAI}, art. 8º, § 1º, IV.', fontes={'manual': 'Cadastro da Prefeitura', 'govbr': 'Portal da transparência (GOVBR)', 'fiorilli': 'Sistema de compras da Prefeitura (Fiorilli)', 'pncp': 'Portal Nacional de Contratações Públicas (PNCP)'},
        coletas=['fiorilli:contratos', 'govbr:contratos', 'pncp:contratos_pncp'],
        ordem='assinatura DESC NULLS LAST, id DESC', colunas=[('assinatura', 'Assinatura', 'd'), ('numero', 'Contrato', 't'), ('fornecedor', 'Contratado', 't'), ('objeto', 'Objeto', 't'),
                                                              ('modalidade', 'Modalidade', 't'), ('inicio', 'Início', 'd'), ('fim', 'Fim', 'd'), ('valor', 'Valor', 'm'), ('fonte', 'Fonte', 'fonte'), ('link', 'Ver', 'link')],
        mes='assinatura', unidade='unidade', credor='fornecedor', texto=['objeto', 'fornecedor', 'numero', 'modalidade'], totais=['valor'],
        situacao_filtro=dict(opcoes=LIC.CONTRATO_FILTRO, padrao='vigentes', sql=LIC.VIGENTE_SQL, vazio='Nenhum contrato vigente no momento', ver_todas='Ver todos os contratos',
                             contagem={'vigentes': 'contrato(s) vigente(s)', 'encerrados': 'contrato(s) encerrado(s) e demais'}),
        ano_sql=LIC.ANO_CONTRATO_SQL, detalhe='contrato',
        nota='Vigentes: contratos não encerrados nem rescindidos, com o fim da vigência ainda por vir (ou não informado). Empenhado e documentos, na página de cada contrato.',
        relacionados=[('/transparencia/sancoes', 'Licitantes e contratados sancionados'), ('/transparencia/plano-de-contratacoes', 'Plano de contratações anual')]),
    'servidores': dict(titulo='Pessoal e remuneração', icone='users', desc='Servidores com cargo, vínculo, lotação e remuneração bruta do mês.', tipos=('executivo', 'legislativo'),
        legal=f'{LAI}, art. 8º; STF, ARE 652.777 (Tema 483); LGPD, art. 7º, II e III.', fontes={'govbr': 'Portal da transparência (GOVBR)', 'fiorilli': 'Folha de pagamento (Fiorilli)'}, coletas=['fiorilli:servidores', 'govbr:servidores'],
        ordem='ano DESC, mes DESC, nome', colunas=[('mes', 'Mês', 'mes'), ('nome', 'Nome', 't'), ('cargo', 'Cargo', 't'), ('vinculo', 'Vínculo', 't'), ('lotacao', 'Lotação', 't'),
                                                   ('admissao', 'Admissão', 'd'), ('carga_horaria', 'Carga horária (h/semana)', 'n'), ('provimento', 'Provimento', 't'),
                                                   ('desligamento', 'Desligamento', 'd'), ('proventos', 'Remuneração bruta', 'm')],
        mes='mes', unidade='lotacao', unidade_rotulo='Lotação', credor='nome', credor_rotulo='Nome', texto=['nome', 'cargo', 'vinculo', 'lotacao', 'provimento', 'local_trabalho'], totais=['proventos'],
        nota='LGPD: o portal não mostra CPF, descontos pessoais nem valor líquido. Quando houver nome social, ele é usado.'),
    'diarias': dict(titulo='Diárias', icone='relogio', desc='Diárias pagas, com favorecido, cargo, período, destino, motivo e valor.', tipos=('executivo',),
        legal=f'{LAI}, art. 8º; {LRF}, art. 48-A, I.', fontes={'govbr': 'Portal da transparência (GOVBR)', 'fiorilli': 'Sistema contábil da Prefeitura (Fiorilli)'}, coletas=['fiorilli:diarias', 'govbr:diarias'],
        ordem='data DESC NULLS LAST, id DESC', colunas=[('data', 'Pago em', 'd'), ('empenho', 'Empenho', 't'), ('favorecido', 'Favorecido', 't'), ('cargo', 'Cargo', 't'),
                                                       ('unidade', 'Unidade', 't'), ('destino', 'Destino', 't'), ('saida', 'Saída', 'd'), ('retorno', 'Retorno', 'd'),
                                                       ('quantidade', 'Diárias', 'n'), ('finalidade', 'Motivo', 't'), ('motivo', 'Histórico', 't'), ('valor', 'Valor', 'm')],
        mes='data', unidade='unidade', credor='favorecido', credor_rotulo='Favorecido', texto=['favorecido', 'motivo', 'cargo', 'destino', 'finalidade'], totais=['valor'],
        # 09/12/2026 (PNTP 7.1): quantidade, período, destino e motivo lidos do histórico ou completados no painel
        nota='Quantidade, período, destino e motivo: lidos do histórico de cada pagamento no sistema contábil ou completados pela Prefeitura.',
        # 09/12/2026: na tela, colunas agrupadas (sem barra de rolagem); o CSV e o JSON trazem todas as colunas separadas
        compacta=[('Pagamento', [('data', 'd', ''), ('empenho', 't', 'Empenho ')]), ('Favorecido', [('favorecido', 't', ''), ('cargo', 't', ''), ('unidade', 't', '')]),
                  ('Período', [('saida', 'd', ''), ('retorno', 'd', 'até '), ('quantidade', 'n', 'Diárias: ')]),
                  ('Destino e motivo', [('destino', 't', ''), ('finalidade', 't', ''), ('motivo', 't', 'Histórico: ')]), ('Valor', [('valor', 'm', '')])],
        valores_diarias=True),
    'transferencias': dict(titulo='Repasses e transferências', icone='integ', desc='Repasses entre órgãos (ex.: duodécimo da Câmara).', tipos=('executivo', 'legislativo'),
        legal=f'{LRF}, art. 48-A, I; Constituição, art. 168 (duodécimo).', fontes={'govbr': 'Portal da transparência (GOVBR)', 'fiorilli': 'Sistema contábil da Prefeitura (Fiorilli)'}, coletas=['fiorilli:transferencias', 'govbr:transferencias'],
        ordem='data DESC NULLS LAST, id DESC', colunas=[('data', 'Data', 'd'), ('mes', 'Mês', 'mes'), ('pagadora', 'Pagadora', 't'), ('recebedora', 'Recebedora', 't'),
                                                       ('previsto', 'Previsto', 'm'), ('repasse', 'Repasse', 'm'), ('devolucao', 'Devolução', 'm')],
        mes='mes', unidade=None, credor='recebedora', credor_rotulo='Recebedora', texto=['pagadora', 'recebedora'], totais=['repasse', 'devolucao']),
    'ordem-cronologica': dict(titulo='Ordem cronológica de pagamentos', icone='sessoes', desc='Pagamentos na ordem de exigibilidade, com justificativa quando há quebra.', tipos=('executivo',), tabela='ordem_cronologica',
        legal=f'{L14133}, art. 141; {LAI}, art. 8º.', fontes={'fiorilli': 'Sistema contábil da Prefeitura (Fiorilli)'}, coletas=['fiorilli:ordem_cronologica'],
        ordem='vencimento DESC NULLS LAST, id DESC', colunas=[('vencimento', 'Exigível em', 'd'), ('pagamento', 'Pago em', 'd'), ('empenho', 'Empenho', 't'), ('fornecedor', 'Fornecedor', 't'),
                                                             ('cnpj', 'CNPJ', 't'), ('lista', 'Lista', 't'), ('unidade', 'Unidade', 't'), ('valor', 'Valor', 'm'), ('justificativa', 'Justificativa', 't')],
        mes='pagamento', unidade='unidade', credor='fornecedor', credor_rotulo='Fornecedor', texto=['fornecedor', 'empenho', 'justificativa'], totais=['valor'],
        nota='Pessoas físicas ficam fora desta lista (LGPD).'),
    'restos-a-pagar': dict(titulo='Restos a pagar', icone='bases', desc='Despesas de anos anteriores ainda a pagar.', tipos=('executivo',), tabela='restos_pagar',
        legal=f'{LRF}, arts. 42 e 48-A; Lei 4.320/1964, art. 36.', fontes={'govbr': 'Portal da transparência (GOVBR)', 'fiorilli': 'Sistema contábil da Prefeitura (Fiorilli)'}, coletas=['fiorilli:restos_pagar', 'govbr:restos_pagar'],
        ordem='ano DESC, credor', colunas=[('codigo', 'Código', 't'), ('credor', 'Credor', 't'), ('empenhado', 'Inscrito', 'm'), ('liquidado', 'Liquidado', 'm'), ('pago', 'Pago', 'm')],
        mes=None, unidade=None, credor='credor', texto=['credor'], totais=['empenhado', 'liquidado', 'pago'], nota='Pessoas físicas ficam fora desta lista (LGPD).'),
    'diarias-camara': dict(titulo='Diárias e verbas dos vereadores', icone='relogio', desc='Diárias, adiantamentos e verbas pagos a vereadores e servidores da Câmara.', tipos=('legislativo',), tabela='diarias_legislativo',
        legal=f'PNTP 2026, critério 20.10; {LAI}, art. 8º; Constituição, art. 37, caput (publicidade).', fontes={'cadastro': 'Secretaria da Câmara (cadastro ou planilha importada)', 'govbr': 'Portal da transparência (GOVBR), empenhos de diária'}, coletas=['govbr:empenhos'],
        ordem='inicio DESC NULLS LAST, id DESC', colunas=[('inicio', 'Início', 'd'), ('fim', 'Fim', 'd'), ('beneficiario', 'Beneficiário', 't'), ('cargo', 'Cargo', 't'), ('destino', 'Destino', 't'),
                                                         ('motivo', 'Motivo', 't'), ('valor', 'Valor', 'm')],
        mes='inicio', unidade='cargo', unidade_rotulo='Cargo', credor='beneficiario', credor_rotulo='Beneficiário', texto=['beneficiario', 'destino', 'motivo'], totais=['valor'],
        valores_diarias=True),
    # 08/12/2026 (PNTP 5.1 a 5.3): cadastro em Painel → Convênios e parcerias; os recebidos também das fontes públicas
    'convenios': dict(titulo='Convênios e parcerias', icone='integ', desc='Convênios e transferências recebidos, parcerias concedidas e acordos sem repasse de recursos, com o inteiro teor e os aditivos.',
        tipos=('executivo', 'legislativo'), tabela='convenios',
        legal=f'{LAI}, art. 8º, § 1º, II; Lei 13.019/2014, arts. 10 e 11; Decreto 11.531/2023; {LRF}, art. 25.',
        fontes={'manual': 'Cadastro do órgão', 'transferegov': 'Transferegov (Governo Federal)', 'cgu': 'Portal da Transparência (CGU)', 'sp': 'Governo de SP (dados abertos)'},
        coletas=['convenios:transferegov', 'convenios:sp', 'convenios:cgu'],
        ordem='ano DESC, inicio DESC NULLS LAST, id DESC', colunas=[('tipo', 'Tipo', 't'), ('numero', 'Número', 't'), ('ano', 'Ano', 'n'), ('parte', 'Outra parte', 't'),
                                                                     ('objeto', 'Objeto', 't'), ('inicio', 'Início', 'd'), ('fim', 'Fim', 'd'), ('valor_previsto', 'Previsto', 'm'),
                                                                     ('valor_realizado', 'Recebido/repassado', 'm'), ('fonte', 'Fonte', 'fonte'), ('link', 'Ver', 'link')],
        mes=None, unidade='tipo', unidade_rotulo='Tipo', credor='parte', credor_rotulo='Outra parte', texto=['objeto', 'parte', 'numero', 'modalidade'], totais=['valor_previsto', 'valor_realizado'],
        situacao_filtro=dict(opcoes={'vigentes': 'Vigentes', 'encerrados': 'Encerrados e demais', 'todas': 'Todos'}, padrao='vigentes', sql=CV.VIGENTE_SQL,
                             vazio='Nenhum convênio vigente no momento', ver_todas='Ver todos os convênios', contagem={'vigentes': 'convênio(s) vigente(s)', 'encerrados': 'convênio(s) encerrado(s) e demais'}),
        so_fontes=('publicado', []), detalhe='convenio',
        nota='Inteiro teor e aditivos na página de cada convênio (Detalhes ou Documentos). Ano sem convênio: a declaração de inexistência fica na página de cada tipo.'),
    # 09/12/2026 (PNTP 6.4 e 6.5): cadastro em Painel → Pessoal; ano sem ninguém: declaração de inexistência no lugar da lista
    'estagiarios': dict(titulo='Estagiários', icone='users', desc='Estudantes em estágio no órgão, com instituição de ensino, curso, lotação e as datas de contratação e de término do contrato.',
        tipos=('executivo', 'legislativo'), legal=f'{LAI}, art. 8º; Lei 11.788/2008 (estágio).', fontes={'manual': 'Cadastro do órgão'}, coletas=[],
        ordem='inicio DESC, nome', colunas=[('nome', 'Nome', 't'), ('instituicao', 'Instituição de ensino', 't'), ('curso', 'Curso', 't'), ('lotacao', 'Lotação', 't'),
                                           ('inicio', 'Contratação', 'd'), ('fim', 'Término do contrato', 'd'), ('desligamento', 'Desligamento', 'd'),
                                           ('carga_horaria', 'Carga horária (h/semana)', 'n'), ('bolsa', 'Bolsa mensal', 'm')],
        mes=None, unidade='lotacao', unidade_rotulo='Lotação', credor='nome', credor_rotulo='Nome', texto=['nome', 'instituicao', 'curso', 'lotacao'], totais=[],
        periodo=True, declaracao='estagiarios', nota='Ano: estagiários com contrato em algum momento do ano escolhido. Ano sem estagiários: a declaração de inexistência aparece no lugar da lista.'),
    'terceirizados': dict(titulo='Terceirizados', icone='users', desc='Trabalhadores de empresas contratadas que prestam serviço ao órgão, com a função e a empresa empregadora.',
        tipos=('executivo', 'legislativo'), legal=f'{LAI}, art. 8º; {L14133}, art. 121.', fontes={'manual': 'Cadastro do órgão'}, coletas=[],
        ordem='inicio DESC, nome', colunas=[('nome', 'Nome completo', 't'), ('funcao', 'Função ou atividade', 't'), ('empresa', 'Empresa empregadora', 't'), ('empresa_cnpj', 'CNPJ', 't'),
                                           ('contrato', 'Contrato', 't'), ('lotacao', 'Local de trabalho', 't'), ('inicio', 'Início', 'd'), ('fim', 'Fim', 'd')],
        mes=None, unidade='empresa', unidade_rotulo='Empresa', credor='nome', credor_rotulo='Nome', texto=['nome', 'funcao', 'empresa', 'lotacao', 'contrato'], totais=[],
        periodo=True, declaracao='terceirizados', nota='Ano: terceirizados que prestaram serviço em algum momento do ano escolhido. Ano sem terceirizados: a declaração de inexistência aparece no lugar da lista.'),
    'relatorios-fiscais': dict(titulo='Relatórios fiscais (RREO e RGF)', icone='indicadores', desc='Demonstrativos entregues ao Tesouro Nacional (Siconfi).', tipos=('executivo', 'legislativo'), tabela='relatorios_fiscais',
        legal=f'{LRF}, arts. 48, 52 a 55; Constituição, art. 165, § 3º.', fontes={'siconfi': 'Siconfi — Tesouro Nacional'}, coletas=['siconfi:rreo_anexo14', 'siconfi:rgf_anexo01', 'siconfi:rreo', 'siconfi:rgf'],
        ordem='ano DESC, demonstrativo, periodo DESC, id', colunas=[('demonstrativo', 'Relatório', 't'), ('anexo', 'Anexo', 't'), ('ano', 'Ano', 'n'), ('periodo', 'Período', 'n'),
                                                                   ('conta', 'Conta', 't'), ('coluna', 'Coluna', 't'), ('valor', 'Valor', 'n')],
        mes=None, unidade='demonstrativo', unidade_rotulo='Relatório', credor=None, texto=['conta', 'coluna', 'rotulo'], totais=[]),
}
for k, v in BASES.items():
    v.setdefault('tabela', k)
MESES = ['acumulado', 'jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

SISTEMAS = ('fiorilli', 'govbr')  # sistemas da transparência: cada órgão usa um; o rótulo mostrado é o do sistema que ele usa

def _fontes_visiveis(fontes, do_orgao):
    vis = {k: v for k, v in fontes.items() if k not in SISTEMAS or k in do_orgao}
    return vis or {k: v for k, v in fontes.items() if k != 'govbr'}

def bases_do(o):
    do_orgao = {f['fonte'] for f in db.todos(db.LOCAL, 'SELECT fonte FROM fontes WHERE orgao_id=%s', (o['id'],))} if o.get('id') else set()
    out = {k: dict(v, fontes=_fontes_visiveis(v['fontes'], do_orgao)) for k, v in BASES.items() if o['tipo'] in v['tipos']}
    if o['tipo'] == 'legislativo':  # 09/12/2026: na Câmara, os mesmos textos falam da Câmara (os dados são só dela)
        tr = lambda t: t.replace('da Prefeitura', 'da Câmara').replace('Prefeitura', 'Câmara') if isinstance(t, str) else t
        for v in out.values():
            v['desc'] = tr(v.get('desc')); v['fontes'] = {f: tr(n) for f, n in v['fontes'].items()}
    if o.get('banco'):
        for nome, chave in (('licitacoes', LIC.CHAVE), ('contratos', LIC.CHAVE_CONTRATOS)):
            if nome in out:
                _escolhidas(o['banco'], out[nome], nome, chave)
    return out

def _escolhidas(banco, b, tabela, chave):
    """Licitações e contratos: só as fontes que o órgão escolheu publicar no painel, por modalidade; sem escolha, todas
    (o cadastro e o PNCP só aparecem como fonte se houver registro deles)."""
    pub = LIC.publicadas(banco, chave)
    if pub:  # fontes escolhidas por modalidade: (sql, params)
        b['so_fontes'] = LIC.onde(banco, pub, chave)  # 11/12/2026: com a chave (licitações têm regras próprias)
        usadas = LIC.fontes_usadas(pub)
        b['fontes'] = {k: v for k, v in BASES[tabela]['fontes'].items() if k in usadas}
    else:
        tem = {x['fonte'] for x in db.todos(banco, f"SELECT DISTINCT fonte FROM {tabela} WHERE fonte IN ('manual', 'pncp')")}
        b['fontes'] = {k: v for k, v in b['fontes'].items() if k not in ('manual', 'pncp') or k in tem or (tabela == 'licitacoes' and k == 'pncp')}

def _base(request, nome):
    o = request.state.orgao
    b = bases_do(o).get(nome)
    if not b:
        raise HTTPException(404, 'Base não disponível neste portal.')
    return o, b

def filtros(b, q):
    """Monta o WHERE a partir dos filtros da URL (ano, mes, unidade, credor, texto). Tudo parametrizado."""
    w, p, f = [], [], {}
    try:
        f['ano'] = int(q.get('ano')) if q.get('ano') else None
    except ValueError:
        f['ano'] = None
    if f['ano'] and b.get('periodo'):  # 09/12/2026: cadastro com início e fim vale em todos os anos do período
        w.append(PS.ATIVO_SQL); p += [f['ano'], f['ano']]
    elif f['ano']:
        w.append(f"{b.get('ano_sql', 'ano')}=%s"); p.append(f['ano'])
    try:
        f['mes'] = int(q.get('mes')) if q.get('mes') not in (None, '') else None
    except ValueError:
        f['mes'] = None
    if f['mes'] is not None and b.get('mes'):
        if b['mes'] == 'mes':
            w.append('mes=%s')
        else:
            w.append(f"extract(month from {b['mes']})=%s")
        p.append(f['mes'])
    elif f['mes'] is None and b.get('sem_mes_sql'):
        w.append(b['sem_mes_sql'])
    for chave_, col in (('unidade', b.get('unidade')), ('credor', b.get('credor'))):
        v = (q.get(chave_) or '').strip()[:120]
        f[chave_] = v
        if v and col:
            w.append(f'{col} ILIKE %s'); p.append(f'%{v}%')
    if b.get('so_fontes'):
        w.append(b['so_fontes'][0]); p += b['so_fontes'][1]
    sf = b.get('situacao_filtro')
    if sf:  # licitações abrem nas em aberto, contratos nos vigentes; os demais pelo filtro
        ks = list(sf['opcoes'])
        s_ = q.get('situacao') or sf['padrao']
        f['situacao'] = s_ if s_ in sf['opcoes'] else sf['padrao']
        if f['situacao'] == ks[0]:
            w.append(sf['sql'])
        elif f['situacao'] == ks[1]:
            w.append(f"NOT coalesce({sf['sql']}, false)")
        fo = q.get('fonte') or ''
        f['fonte'] = fo if fo in b['fontes'] else ''
        if f['fonte']:
            w.append('fonte=%s'); p.append(f['fonte'])
    t = (q.get('q') or '').strip()[:120]
    f['q'] = t
    if t and b['texto']:
        w.append('(' + ' OR '.join(f"coalesce({c}::text,'') ILIKE %s" for c in b['texto']) + ')'); p += [f'%{t}%'] * len(b['texto'])
    return (' WHERE ' + ' AND '.join(w)) if w else '', p, f

def situacao(o, b):
    """Data da última coleta válida e, se a última tentativa falhou, o aviso."""
    tab = b['tabela']
    atualizado = db.um(o['banco'], f'SELECT max(coletado_em) t, count(*) n FROM {tab}')
    ult = db.um(db.LOCAL, 'SELECT * FROM coletas WHERE orgao_slug=%s AND fonte = ANY(%s) ORDER BY id DESC LIMIT 1', (o['slug'], b['coletas'])) if b['coletas'] else None
    return {'atualizado': atualizado['t'], 'n': atualizado['n'], 'falhou': ult if ult and not ult['ok'] else None}

def consulta(o, b, q, limite=POR_PAGINA, pagina=1):
    tab = b['tabela']
    where, p, f = filtros(b, q)
    cols = [c[0] for c in b['colunas']] + (['fonte'] if 'fonte' not in [c[0] for c in b['colunas']] else [])
    n = db.um(o['banco'], f'SELECT count(*) n FROM {tab}{where}', p)['n']
    tot = {}
    if b['totais']:
        cond = where + ((' AND ' if where else ' WHERE ') + b['total_onde'] if b.get('total_onde') else '')
        tot = db.um(o['banco'], f"SELECT {', '.join(f'sum({c}) {c}' for c in b['totais'])} FROM {tab}{cond}", p)
    linhas = db.todos(o['banco'], f"SELECT {', '.join(dict.fromkeys(cols + (['id'] if b.get('situacao_filtro') else [])))}, coletado_em FROM {tab}{where} ORDER BY {b['ordem']} LIMIT %s OFFSET %s", p + [limite, (pagina - 1) * limite])
    return linhas, n, tot, f

def opcoes(o, b):
    w, p = (' AND ' + b['so_fontes'][0], list(b['so_fontes'][1])) if b.get('so_fontes') else ('', [])
    anos = [x['ano'] for x in db.todos(o['banco'], f"SELECT DISTINCT {b.get('ano_sql', 'ano')} ano FROM {b['tabela']} WHERE TRUE{w} ORDER BY 1 DESC", p)]
    if b.get('periodo'):  # 09/12/2026: todos os anos em que algum cadastro valeu, os anos com declaração e o ano corrente
        anos = sorted({x['a'] for x in db.todos(o['banco'], f"SELECT DISTINCT generate_series(extract(year from inicio)::int, extract(year from coalesce(desligamento, fim, now()))::int) a FROM {b['tabela']}")}
                      | {int(a) for a in PS.declaracoes(o['banco'], b['declaracao'])} | {config.hoje().year}, reverse=True)
    uni = [x['v'] for x in db.todos(o['banco'], f"SELECT DISTINCT {b['unidade']} v FROM {b['tabela']} WHERE coalesce({b['unidade']},'')<>''{w} ORDER BY 1 LIMIT 200", p)] if b.get('unidade') else []
    return anos, uni

# ---------- telas ----------
# Cartões da central (07/12/2026): um abaixo do outro, cada um com fundo do tema. Fundo de EXEMPLO em /static/img/transp;
# o órgão troca por foto própria em Painel → Transparência → Cartões da Transparência (config 'transparencia_cartoes').
TEMA_CARTAO = {'metricas': 'metricas', 'receitas': 'receitas', 'despesas': 'despesas', 'empenhos': 'despesas', 'licitacoes': 'licitacoes',
               'contratos': 'contratos', 'servidores': 'pessoal', 'diarias': 'diarias', 'diarias-camara': 'diarias', 'transferencias': 'repasses',
               'ordem-cronologica': 'pagamentos', 'restos-a-pagar': 'pagamentos', 'relatorios-fiscais': 'relatorios', 'painel': 'metricas',
               'emendas': 'emendas', 'dados-abertos': 'dados', 'planejamento': 'relatorios', 'convenios': 'repasses',
               'estagiarios': 'pessoal', 'terceirizados': 'pessoal', 'padrao-remuneratorio': 'pessoal', 'diarias-valores': 'diarias', 'concursos': 'pessoal'}
# 10/12/2026: cartões agrupados por assunto. Cada tema vira um cartão só na central, que abre um painel do assunto com os
# números do período, o acesso a cada base (tela, CSV e JSON) e ao sistema de terceiros. As páginas de cada base continuam
# no mesmo endereço (os links do PNTP não mudam). Um tema com uma área só não é agrupado.
TEMAS = [
    ('pessoal', 'Pessoal', 'pessoal', 'Servidores e remuneração, padrão remuneratório, concursos e seleções, estagiários e terceirizados.',
     ['servidores', 'padrao-remuneratorio', 'concursos', 'estagiarios', 'terceirizados']),
    ('compras', 'Licitações e contratos', 'licitacoes', 'Licitações, contratos, plano de contratações anual e licitantes e contratados sancionados.',
     ['licitacoes', 'contratos', 'plano-de-contratacoes', 'sancoes']),
    ('diarias', 'Diárias', 'diarias', 'Diárias pagas e a tabela de valores das diárias, com a norma que a fixa.',
     ['diarias-valores', 'diarias', 'diarias-camara']),
    ('despesas', 'Despesas', 'despesas', 'Empenhos, despesas por unidade, ordem cronológica de pagamentos e restos a pagar.',
     ['empenhos', 'despesas', 'ordem-cronologica', 'restos-a-pagar']),
    ('receitas', 'Receitas', 'receitas', 'Receitas arrecadadas e renúncia de receitas (benefícios e incentivos fiscais).',
     ['receitas', 'renuncia-de-receitas']),
    ('repasses', 'Repasses, convênios e emendas', 'repasses', 'Repasses entre órgãos, convênios e parcerias e emendas parlamentares.',
     ['transferencias', 'convenios', 'emendas']),
    ('planejamento', 'Planejamento e prestação de contas', 'relatorios', 'PPA, LDO e LOA e os relatórios fiscais (RREO e RGF).',
     ['planejamento', 'relatorios-fiscais', 'julgamento-das-contas']),
    ('saude', 'Saúde', 'dados', 'Planejamento da saúde (plano, PAS, RDQA e RAG), unidades de saúde e estoque de medicamentos.',
     ['saude-planejamento', 'saude-unidades', 'saude-estoque']),
    ('educacao', 'Educação', 'dados', 'Plano de educação, lista de espera das creches, Conselho do Fundeb e recursos recebidos.', ['educacao']),
    ('obras', 'Obras', 'dados', 'Obras no mapa, com situação, empresa, prazos, percentual, planilha contratada, medições e obras paralisadas.', ['obras']),
]
TEMA_DE = {m: t[0] for t in TEMAS for m in t[4]}
NOMES_MES = ['', 'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']

def fundo(o, chave, cfg=None):
    """(url, exemplo?) do fundo do cartão: a imagem escolhida pelo órgão ou o exemplo do tema."""
    cfg = cfg if cfg is not None else (db.cfg(o['banco'], 'transparencia_cartoes', {}) or {})
    img = (cfg.get(chave) or {}).get('imagem')
    tema = next((t[2] for t in TEMAS if 'tema-' + t[0] == chave), None)
    return (img, False) if img else (f"/static/img/transp/{tema or TEMA_CARTAO.get(chave, 'dados')}.svg", True)

def cartoes_extras(o, mods):
    """Cartões da central que não são bases: métricas, painel de indicadores, emendas e dados abertos."""
    leg = o['tipo'] == 'legislativo'
    x = [dict(chave='metricas', href='/transparencia/metricas', titulo='Métricas e série histórica', icone='indicadores', rot='Ano a ano e mês a mês', filtra=True,
              desc='Receitas, despesas, contratos, licitações, diárias e pessoal comparados com os anos anteriores.')]
    if mods.get('bi'):
        x.append(dict(chave='painel', href='/painel', titulo='Painel de indicadores', icone='indicadores', rot='Gráficos e séries', filtra=False,
                      desc='Os principais números do município em gráficos, com a fonte de cada um.'))
    if leg and mods.get('emend'):
        x.append(dict(chave='emendas', href='/emendas', titulo='Emendas impositivas', icone='emendas', rot='Prefeitura → Câmara', filtra=False,
                      desc='Empenho, liquidação e pagamento de cada emenda, lidos da Prefeitura.'))
    elif not leg and db.um(o['banco'], 'SELECT 1 x FROM emendas LIMIT 1'):  # 08/12/2026: emendas recebidas pela Prefeitura (PNTP 17)
        x.append(dict(chave='emendas', href='/emendas', titulo='Emendas parlamentares', icone='emendas', rot='Federais, estaduais e municipais', filtra=False,
                      desc='Emendas recebidas pelo município: autor, objeto, valor e execução de cada uma.'))
    if not leg:  # 08/12/2026: PPA, LDO e LOA (PNTP 11.8 a 11.10)
        x.append(dict(chave='planejamento', href='/transparencia/planejamento', titulo='Planejamento orçamentário', icone='indicadores', rot='PPA · LDO · LOA', filtra=False,
                      desc='Plano Plurianual, Lei de Diretrizes Orçamentárias e Lei Orçamentária Anual de cada período, com os anexos e as alterações.'))
    try:  # 16/12/2026: Obras (PNTP 10.1 a 10.4), Prefeitura e Câmara, quando há obra ou declaração
        from . import obras as _OB
        if _OB.tem_dados(o['banco']):
            x.append(dict(chave='obras', href='/transparencia/obras', titulo='Obras', icone='dados', rot='Mapa, medições e paralisadas', filtra=False,
                          desc='Obras no mapa, com situação, empresa, prazos, percentual concluído, planilha contratada, medições e obras paralisadas.'))
    except Exception:
        pass
    if not leg:  # 16/12/2026: Educação (PNTP 19.1 a 19.3)
        x.append(dict(chave='educacao', href='/transparencia/educacao', titulo='Educação', icone='dados', rot='Plano, creches e Fundeb', filtra=False,
                      desc='Plano Municipal de Educação, lista de espera das creches, Conselho do Fundeb e recursos do FNDE e do Fundeb.'))
    if not leg:  # 16/12/2026: julgamento das contas do Prefeito (PNTP 11.3 e 11.4)
        x.append(dict(chave='julgamento-das-contas', href='/transparencia/julgamento-das-contas', titulo='Julgamento das contas', icone='proposicoes', rot='TCESP e Câmara', filtra=False,
                      desc='Parecer do Tribunal de Contas e julgamento pela Câmara das contas de cada exercício, com o prefeito da época.'))
    if not leg:  # 09/12/2026: padrão remuneratório dos cargos (PNTP 6.3), montado da folha
        x.append(dict(chave='padrao-remuneratorio', href='/transparencia/padrao-remuneratorio', titulo='Padrão remuneratório', icone='users', rot='Cargos e valores iniciais', filtra=False,
                      desc='Cargos e funções da folha de pagamento com a referência salarial, o valor inicial e a carga horária.'))
    if not leg:  # 09/12/2026: renúncia de receitas (PNTP 16), cadastro do órgão
        x.append(dict(chave='renuncia-de-receitas', href='/transparencia/renuncia-de-receitas', titulo='Renúncia de receitas', icone='indicadores', rot='Benefícios e incentivos fiscais', filtra=False,
                      desc='Isenções, anistias e outros benefícios tributários, com a lei, os valores e os beneficiários; projetos de incentivo à cultura e ao esporte.'))
    # 09/12/2026: concursos e seleções (PNTP 6.6 e 6.7), cadastro do órgão e importação do site antigo
    x.append(dict(chave='concursos', href='/transparencia/concursos', titulo='Concursos e seleções', icone='users', rot='Editais, resultados e nomeações', filtra=False,
                  desc='Concursos públicos e processos seletivos com a íntegra dos editais, a classificação dos aprovados e as convocações.'))
    x.append(dict(chave='plano-de-contratacoes', href='/transparencia/plano-de-contratacoes', titulo='Plano de contratações anual', icone='proposicoes', rot='PCA do ano e anteriores', filtra=False,
                  desc='Compras, serviços e obras planejados para o ano, publicados no PNCP.'))
    x.append(dict(chave='sancoes', href='/transparencia/sancoes', titulo='Sancionados', icone='proposicoes', rot='Licitantes e contratados', filtra=False,
                  desc='Empresas e pessoas que receberam sanção do órgão em licitação ou contrato, com a decisão.'))
    x.append(dict(chave='diarias-valores', href='/transparencia/diarias-valores', titulo='Valores das diárias', icone='relogio', rot='Conforme a legislação', filtra=False,
                  desc='Valor da diária dentro do Estado, fora do Estado e fora do país, com a norma que o fixa.'))
    x.append(dict(chave='dados-abertos', href='/dados-abertos', titulo='Dados abertos', icone='bases', rot='CSV · JSON · API', filtra=False,
                  desc='Todas as bases em formato aberto, com a mesma filtragem das telas.'))
    return x

def funil(request, o):
    """Exercício e mês escolhidos no funil da central (validados contra os anos que existem)."""
    from . import serie_historica as SH
    anos = set(SH.anos_da_serie(o['banco']))
    for k, b in bases_do(o).items():
        anos |= {x['ano'] for x in db.todos(o['banco'], f"SELECT DISTINCT ano FROM {b['tabela']}")}
    anos = sorted(anos, reverse=True)
    q = request.query_params
    try:
        ano = int(q.get('ano') or 0)
    except ValueError:
        ano = 0
    try:
        mes = int(q.get('mes') or 0)
    except ValueError:
        mes = 0
    if not ano and 1 <= mes <= 12 and anos:  # mês sem exercício: vale para o mais recente
        ano = anos[0]
    ano = ano if ano in anos else None
    mes = mes if (ano and 1 <= mes <= 12) else None
    return anos, ano, mes

def resumo_periodo(o, ano, mes):
    """Números do período escolhido no funil, lidos da série histórica, com o mesmo período do ano anterior."""
    from . import serie_historica as SH
    b, hoje, mets = o['banco'], config.hoje(), SH.do_orgao(o)
    chaves = ['receita_arrecadada', 'despesa_empenhada', 'despesa_paga', 'contratos_assinados', 'licitacoes', 'diarias'] if o['tipo'] == 'executivo' \
        else ['duodecimo', 'diarias_camara', 'pessoal_rcl']
    ano = ano or (SH.anos_da_serie(b) or [hoje.year])[0]
    out = []
    for k in chaves:
        m = mets.get(k)
        if not m:
            continue
        c = SH.comparacao_mes(b, m, ano, mes) if mes else SH.comparacao(b, m, ano, hoje)
        out.append(dict(m=m, c=c, valor=SH.fmt(m, c['valor'], curto=True) if c else '—', completo=SH.fmt(m, c['valor']) if c else '', ant=SH.fmt(m, c['ant']) if c and c['ant'] is not None else None,
                        var=SH.fmt_var(c['var']) if c else ''))
    return ano, out

def contagem(o, b, ano, mes):
    if not ano:
        return situacao(o, b)['n']
    q = {'ano': str(ano)}
    if mes and b.get('mes'):
        q['mes'] = str(mes)
    where, p, _ = filtros(b, q)
    return db.um(o['banco'], f"SELECT count(*) n FROM {b['tabela']}{where}", p)['n']

def todos_cartoes(o, mods, ano=None, mes=None, cfg_fundos=None):
    """Todos os cartões (bases e demais áreas), na ordem da central, sem agrupar."""
    cfg_fundos = cfg_fundos if cfg_fundos is not None else (db.cfg(o['banco'], 'transparencia_cartoes', {}) or {})
    qs = f'?ano={ano}' + (f'&mes={mes}' if mes else '') if ano else ''
    cards = []
    for x in cartoes_extras(o, mods):
        url, ex = fundo(o, x['chave'], cfg_fundos)
        cards.append(dict(x, href=x['href'] + (qs if x['filtra'] else ''), fundo=url, exemplo=ex, n=None, base=False))
    for k, b in bases_do(o).items():
        st = situacao(o, b)
        url, ex = fundo(o, k, cfg_fundos)
        n = contagem(o, b, ano, mes)
        sem_mes = bool(mes and not b.get('mes'))
        cards.insert(len(cards) - 1, dict(chave=k, href=f'/transparencia/{k}' + (f'?ano={ano}' + ('' if sem_mes or not mes else f'&mes={mes}') if ano else ''),
                                          titulo=b['titulo'], icone=b['icone'], desc=b['desc'], fundo=url, exemplo=ex, n=n, sem_mes=sem_mes, base=True,
                                          **{k2: st[k2] for k2 in ('atualizado', 'falhou')}))
    return cards

def agrupar(o, cards, ano=None, mes=None, cfg_fundos=None):
    """Troca as áreas de cada tema (2 ou mais presentes) por um cartão do tema, no lugar da primeira delas."""
    cfg_fundos = cfg_fundos if cfg_fundos is not None else (db.cfg(o['banco'], 'transparencia_cartoes', {}) or {})
    por = {c['chave']: c for c in cards}
    qs = f'?ano={ano}' + (f'&mes={mes}' if mes else '') if ano else ''
    troca = {}
    for slug, titulo, img, desc, membros in TEMAS:
        ms = [por[m] for m in membros if m in por]
        if len(ms) < 2:
            continue
        url, ex = fundo(o, 'tema-' + slug, cfg_fundos)
        primeiro = min(cards.index(c) for c in ms)
        troca[primeiro] = dict(chave='tema-' + slug, href=f'/transparencia/tema/{slug}' + qs, titulo=titulo, icone=ms[0]['icone'], desc=desc, fundo=url, exemplo=ex,
                               n=None, rot=' · '.join(c['titulo'] for c in ms), tema=True)
        for c in ms:
            troca.setdefault(cards.index(c), None)
    out = []
    for n_, c in enumerate(cards):
        if n_ in troca:
            if troca[n_]:
                out.append(troca[n_])
        else:
            out.append(c)
    return out

def _externa(request):
    """14/12/2026: com a opção 'só o portal externo' (Sistemas de terceiros), a transparência própria não é publicada."""
    from . import sistemas as SIS
    p = request.url.path
    ext = SIS.conf(request.state.orgao['banco'])
    if SIS.excecao(p[3:] if p.startswith('/_p/') else p, ext):  # concursos, relatórios fiscais, licitações, contratos e as escolhidas pelo órgão
        return None
    x = SIS.so_externo(ext)
    return RedirectResponse(x['url'], 302) if x else None

@r.get('/transparencia')
def central(request: Request):
    if (ext := _externa(request)):
        return ext
    ctx = ctx_orgao(request); o = ctx['orgao']
    anos, ano, mes = funil(request, o)
    cfg_fundos = db.cfg(o['banco'], 'transparencia_cartoes', {}) or {}
    cards = agrupar(o, todos_cartoes(o, ctx['mods'], ano, mes, cfg_fundos), ano, mes, cfg_fundos)
    ano_res, resumo = resumo_periodo(o, ano, mes)
    fin = db.cfg(o['banco'], 'financas', {}) if o['tipo'] == 'legislativo' else None
    return templates.TemplateResponse(request, 'portal/transparencia.html', dict(ctx, cards=cards, fin=fin, legal='transparencia', anos=anos, ano=ano, mes=mes,
        ano_res=ano_res, resumo=resumo, nomes_mes=NOMES_MES, algum_exemplo=any(c['exemplo'] for c in cards)))

@r.get('/transparencia/complementares')
def complementares(request: Request):
    """16/12/2026: com a transparência só no portal externo, reúne o que continua publicado aqui (botão "Informações complementares")."""
    from . import sistemas as SIS
    ctx = ctx_orgao(request)
    ext = SIS.conf(ctx['orgao']['banco'])
    x = SIS.so_externo(ext)
    if not x:
        return RedirectResponse('/transparencia', 302)
    itens = [(rot, cam, SIS.DESC_EXCECOES.get(cam) or (SIS.DESC_EXCECOES['diarias-link'] if cam.startswith('http') else '')) for rot, cam in SIS.excecoes_do(ext, ctx['orgao']['banco'])]
    return templates.TemplateResponse(request, 'portal/transp_complementares.html', dict(ctx, x=x, itens=itens))

@r.get('/transparencia/educacao')
def transp_educacao(request: Request, ano: int = 0):
    """16/12/2026: plano de educação, creches, Conselho do Fundeb e recursos recebidos (PNTP 19.1 a 19.3)."""
    from . import educacao as ED
    ctx = ctx_orgao(request)
    if ctx['orgao']['tipo'] == 'legislativo':
        raise HTTPException(404)
    b = ctx['orgao']['banco']; anos = ED.repasses_anos(b); ano = ano if ano in anos else (anos[0] if anos else 0)
    d, cr = ED.creche_atual(b)
    return templates.TemplateResponse(request, 'portal/transp_educacao.html', dict(ctx, docs=ED.documentos(b), creche_d=d, creche=cr, membros=ED.conselho(b),
        anos=anos, ano=ano, resumo=ED.resumo(b, ano) if ano else [], repasses=ED.repasses(b, ano) if ano else [], FONTES=ED.FONTES))


@r.get('/transparencia/obras')
def transp_obras(request: Request, situacao: str = '', ano: int = 0, q: str = '', formato: str = ''):
    """16/12/2026: obras com mapa, situação, empresa, prazos, percentual, planilha, medições e paralisadas (PNTP 10.1 a 10.4)."""
    from . import obras as OB
    ctx = ctx_orgao(request); b = ctx['orgao']['banco']
    xs = OB.listar(b, so_publicadas=True, situacao=situacao, ano=ano, q=q.strip()[:80])
    if formato == 'csv':
        import csv as _csv, io as _io
        buf = _io.StringIO(); w = _csv.writer(buf, delimiter=';')
        w.writerow(['obra', 'objeto', 'tipo', 'situacao', 'percentual', 'empresa', 'cnpj', 'contrato', 'valor_contratado', 'valor_pago', 'inicio',
                    'previsao_conclusao', 'conclusao', 'endereco', 'bairro', 'latitude', 'longitude', 'paralisacao_motivo', 'paralisacao_responsavel', 'reinicio_previsto'])
        for x in xs:
            w.writerow([x['titulo'], x['objeto'], x['tipo'], x['situacao_txt'], x['percentual'], x['empresa'], x['empresa_cnpj'], x['contrato_numero'],
                        x['valor'] if x['valor'] is not None else '', x['pago'], x['inicio'] or '', x['previsao'] or '', x['conclusao'] or '', x['endereco'], x['bairro'],
                        x['lat'] if x['lat'] is not None else '', x['lon'] if x['lon'] is not None else '', x['par_motivo'], x['par_responsavel'], x['par_reinicio'] or ''])
        return Response(buf.getvalue().encode('utf-8-sig'), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': 'attachment; filename="obras.csv"'})
    todas = OB.listar(b, so_publicadas=True) if (situacao or ano or q) else xs
    pontos = [dict(id=x['id'], nome=x['titulo'], lat=x['lat'], lon=x['lon'], sit=x['situacao_txt'], cor=x['cor'], pc=float(x['percentual']),
                   local=x['bairro'] or x['endereco'], url=f"/transparencia/obras/{x['id']}") for x in xs if x['lat'] is not None]
    centro = None
    try:
        from . import vitrine as VT
        centro = VT.centro(ctx['orgao'].get('ibge'))
    except Exception:
        pass
    par = [x for x in todas if x['situacao'] == 'paralisada']
    return templates.TemplateResponse(request, 'portal/transp_obras.html', dict(ctx, obras=xs, n_total=len(todas), anos=OB.anos(b), ano=ano, situacao=situacao, q=q,
        SIT=OB.SITUACOES, CORES=OB.CORES, mapa=dict(centro=centro or (dict(lat=pontos[0]['lat'], lon=pontos[0]['lon']) if pontos else None), pontos=pontos),
        paralisadas=par, declaracao=None if par else OB.declaracao_vigente(b), declaracoes=OB.declaracoes(b),
        resumo={k: sum(1 for x in todas if x['situacao'] == k) for k in OB.SITUACOES}))


@r.get('/transparencia/obras/declaracao/{did}.pdf')
def transp_obras_declaracao(request: Request, did: int):
    from . import obras as OB
    ctx = ctx_orgao(request); o = ctx['orgao']
    d = db.um(o['banco'], 'SELECT * FROM obra_declaracoes WHERE id=%s', (did,))
    if not d:
        raise HTTPException(404)
    return Response(OB.pdf_declaracao(d, o['nome'], o.get('municipio') or ''), media_type='application/pdf',
                    headers={'Content-Disposition': f'inline; filename="declaracao-obras-paralisadas-{d["data_ref"]}.pdf"'})


@r.get('/transparencia/obras/{oid}')
def transp_obra(request: Request, oid: int):
    from . import obras as OB
    ctx = ctx_orgao(request); b = ctx['orgao']['banco']
    x = OB.uma(b, oid)
    if not x or not x['publicado']:
        raise HTTPException(404)
    meds = OB.medicoes(b, oid); arqs = OB.arquivos(b, oid)
    return templates.TemplateResponse(request, 'portal/obra.html', dict(ctx, x=x, itens=OB.itens(b, oid), medicoes=meds,
        fotos=[a for a in arqs if a['tipo'] == 'foto'], docs=[a for a in arqs if a['tipo'] != 'foto'],
        pago=sum(m['valor_pago'] for m in meds), medido=sum(m['valor_medido'] for m in meds)))


@r.get('/transparencia/julgamento-das-contas')
def julgamento_contas(request: Request):
    """16/12/2026: parecer do TCESP e julgamento pela Câmara das contas de cada exercício, com o prefeito da época (PNTP 11.3 e 11.4)."""
    from . import contas_julgamento as CJ
    ctx = ctx_orgao(request)
    if ctx['orgao']['tipo'] == 'legislativo':
        raise HTTPException(404)
    return templates.TemplateResponse(request, 'portal/julgamento_contas.html', dict(ctx, itens=CJ.listar(ctx['orgao']['banco'])))

@r.get('/transparencia/tema/{slug}')
def tema(request: Request, slug: str):
    if (ext := _externa(request)):
        return ext
    """Painel do assunto (10/12/2026): números do período de cada base, acesso à tela, ao CSV e ao JSON e ao sistema de terceiros."""
    ctx = ctx_orgao(request); o = ctx['orgao']
    t = next((x for x in TEMAS if x[0] == slug), None)
    if not t:
        raise HTTPException(404, 'Assunto não encontrado.')
    anos, ano, mes = funil(request, o)
    hoje_a = config.hoje().year
    if 'ano' not in request.query_params:  # 10/12/2026: abre no exercício corrente (ou no mais recente com dados)
        ano = next((a for a in anos if a <= hoje_a), None)
    por = {c['chave']: c for c in todos_cartoes(o, ctx['mods'], ano, mes)}
    bs = bases_do(o)
    itens = []
    for m in t[4]:
        if m not in por:
            continue
        c = dict(por[m])
        if c.get('base'):
            b = bs[m]
            q = {}
            if ano:
                q['ano'] = str(ano)
                if mes and b.get('mes'):
                    q['mes'] = str(mes)
            _, n, tot, _f = consulta(o, b, q, limite=1)
            c['n'] = n
            c['totais'] = [((next((x[1] for x in b['colunas'] if x[0] == k), k)), v) for k, v in (tot or {}).items() if v is not None]
            from urllib.parse import urlencode
            qq = ('?' + urlencode(q)) if q else ''
            c['csv'], c['json'] = f'/transparencia/{m}.csv{qq}', f'/transparencia/{m}.json{qq}'
            c['fontes'] = list(b['fontes'].values())
        itens.append(c)
    if not itens:
        raise HTTPException(404, 'Assunto sem áreas neste portal.')
    # 10/12/2026: série histórica — um exercício por linha (até 5, até o corrente), total ou quantidade de cada base
    anos_s = sorted([a for a in anos if a <= hoje_a][:5])  # 10/12/2026: últimos 5 exercícios
    cols = []
    for c in itens:
        if not c.get('base'):
            continue
        b = bs[c['chave']]
        vals = {}
        for a in anos_s:
            _, n, tot, _f = consulta(o, b, {'ano': str(a)}, limite=1)
            v = (tot or {}).get(b['totais'][0]) if b['totais'] else None
            vals[a] = (float(v) if v is not None else None, n)
        if not any(n for _, n in vals.values()):
            continue
        rot = next((x[1] for x in b['colunas'] if x[0] == b['totais'][0]), 'Total') if b['totais'] else 'Registros'
        maior = max((v if b['totais'] else n) or 0 for v, n in vals.values()) or 1
        cols.append(dict(titulo=c['titulo'], href=f"/transparencia/{c['chave']}", rot=rot, moeda=bool(b['totais']), vals=vals, maior=maior))
    serie = dict(anos=anos_s, cols=cols) if cols and len(anos_s) > 1 else None
    outros = [dict(slug=x[0], titulo=x[1]) for x in TEMAS if x[0] != slug and sum(1 for m in x[4] if m in por) >= 1]
    return templates.TemplateResponse(request, 'portal/transparencia_tema.html', dict(ctx, t=dict(slug=t[0], titulo=t[1], desc=t[3]), itens=itens, anos=anos, ano=ano, mes=mes,
        nomes_mes=NOMES_MES, outros=outros, legal='transparencia', serie=serie))

def _export_resp(o, b, nome, q, formato):
    linhas, n, tot, f = consulta(o, b, q, limite=MAX_EXPORT)
    st = situacao(o, b)
    campos = [c[0] for c in b['colunas'] if c[2] != 'link'] + (['link'] if any(c[2] == 'link' for c in b['colunas']) else [])
    if 'fonte' not in campos:
        campos.append('fonte')
    def val(v):
        if isinstance(v, Decimal):
            return float(v)
        if isinstance(v, (date, datetime)):
            return v.isoformat()
        return v
    regs = [{c: val(l.get(c)) for c in campos} for l in linhas]
    if formato == 'json':
        corpo = {'base': nome, 'titulo': b['titulo'], 'orgao': o['nome'], 'fontes': b['fontes'], 'base_legal': b['legal'],
                 'atualizado_em': val(st['atualizado']), 'filtros': {k: v for k, v in f.items() if v not in (None, '')},
                 'total_registros': n, 'registros_nesta_resposta': len(regs), 'limite': MAX_EXPORT,
                 'totais': {k: val(v) for k, v in (tot or {}).items()}, 'campos': {c[0]: c[1] for c in b['colunas']}, 'registros': regs}
        return JSONResponse(corpo, headers={'Access-Control-Allow-Origin': '*', 'Cache-Control': 'public, max-age=300'})
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(campos)
    for x in regs:
        w.writerow(['' if x[c] is None else x[c] for c in campos])
    return Response('﻿' + buf.getvalue(), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{o["slug"]}-{nome}.csv"', 'Cache-Control': 'public, max-age=300'})

@r.get('/transparencia/{nome}.csv')
def exportar_csv(request: Request, nome: str):
    if (ext := _externa(request)):
        return ext
    o, b = _base(request, nome)
    return _export_resp(o, b, nome, request.query_params, 'csv')

@r.get('/transparencia/{nome}.json')
def exportar_json(request: Request, nome: str):
    if (ext := _externa(request)):
        return ext
    o, b = _base(request, nome)
    return _export_resp(o, b, nome, request.query_params, 'json')

@r.get('/dados/{nome}.json')
def api(request: Request, nome: str):
    if (ext := _externa(request)):
        return ext
    o, b = _base(request, nome)
    return _export_resp(o, b, nome, request.query_params, 'json')

@r.get('/transparencia/{nome}')
def pagina(request: Request, nome: str, pagina: int = 1):
    if (ext := _externa(request)):
        return ext
    ctx = ctx_orgao(request); o, b = _base(request, nome)
    pagina = max(1, min(pagina, 10000))
    linhas, n, tot, f = consulta(o, b, request.query_params, pagina=pagina)
    anos, uni = opcoes(o, b)
    from urllib.parse import urlencode
    qs = urlencode({k: v for k, v in request.query_params.items() if k != 'pagina' and v})
    qs_sit = urlencode({k: v for k, v in request.query_params.items() if k not in ('pagina', 'situacao') and v})
    decl = PS.declaracao(o['banco'], b['declaracao'], f['ano'] or config.hoje().year) if b.get('declaracao') and not n else ''
    vd = None
    if b.get('valores_diarias'):  # 09/12/2026 (PNTP 7.2): a tabela de valores aparece antes da relação das diárias pagas
        from . import diarias as DI
        xs = DI.tabelas(o['banco'])
        hj = config.hoje()
        vd = (next((x for x in xs if DI.cobre_ano([x], f['ano'])), None) if f['ano'] and f['ano'] != hj.year else None) or DI.vigente_em(xs, hj) or (xs[0] if xs else None)
    tm = next(({'slug': x[0], 'titulo': x[1]} for x in TEMAS if x[0] == TEMA_DE.get(nome)), None)
    return templates.TemplateResponse(request, 'portal/base_dados.html', dict(ctx, nome=nome, b=b, linhas=linhas, n=n, tot=tot or {}, f=f, anos=anos, uni=uni, decl=decl, vd=vd, tema_m=tm, hoje_d=config.hoje(),
        pagina=pagina, paginas=max(1, -(-n // POR_PAGINA)), qs=qs, qs_sit=qs_sit, sit_filtro=(b.get('situacao_filtro') or {}).get('opcoes', {}), st=situacao(o, b), meses=MESES, legal_txt=b['legal']))

@r.get('/dados-abertos')
def dados_abertos(request: Request):
    if (ext := _externa(request)):
        return ext
    ctx = ctx_orgao(request); o = ctx['orgao']
    bs = [dict(chave=k, **b, **situacao(o, b)) for k, b in bases_do(o).items()]
    from .portal_painel import blocos_dados_abertos
    inds = blocos_dados_abertos(o) if ctx['mods'].get('bi') else []
    return templates.TemplateResponse(request, 'portal/dados_abertos.html', dict(ctx, bases=bs, inds=inds, legal_txt=f'{LAI}, art. 8º, § 3º, II e III; Decreto 8.777/2016 (Política de Dados Abertos).'))
