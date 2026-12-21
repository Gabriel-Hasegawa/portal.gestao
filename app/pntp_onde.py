"""Autoavaliação PNTP — onde preencher cada critério no painel (08/12/2026).

Para cada critério da matriz: o lugar do painel onde se cadastra o que o critério pede (um ou mais links), ou o aviso de que
o recurso já vem pronto no modelo do portal, ou o aviso de que o portal AINDA NÃO TEM onde publicar aquilo (lista "a
implementar" na tela da autoavaliação). Não muda menus nem telas: só leva ao lugar certo. Quem diz se o critério foi
atendido continua sendo a medição automática (pntp_auto.py) ou a marcação do controle interno (pntp.py)."""

PAINEL, PRONTO, FALTA = 'painel', 'pronto', 'falta'


def _p(txt):
    return (PRONTO, [], txt)


def _f(txt):
    return (FALTA, [], txt)


def _l(*links, nota=''):
    return (PAINEL, list(links), nota)


COLETA = ('/admin/integracoes', 'Integrações (coleta dos dados)')
SERIE = ('/admin/serie-historica', 'Série histórica (anos anteriores)')
LEG = ('/admin/legislacao/novo', 'Legislação → novo ato')
ATD = ('/admin/atendimento/configuracao', 'e-SIC e Ouvidoria → Configuração')
SICP = ('/admin/esic/pagina', 'e-SIC → Página do e-SIC')
CLAS = ('/admin/atendimento/classificadas', 'e-SIC → Informações classificadas')
IDENT = ('/admin/identidade', 'Dados do órgão')
LIC = ('/admin/licitacoes', 'Licitações')
CTR = ('/admin/licitacoes/contratos', 'Contratos')
DADOS = 'Os dados vêm da coleta automática; anos anteriores entram pela carga da série histórica.'
DOC = 'O portal ainda não tem área para publicar este documento.'

ONDE = {
    '1.1': _p('Vem pronto: o sítio próprio é o próprio portal.'),
    '1.2': _p('Vem pronto: o portal da transparência fica dentro do sítio.'),
    '1.3': _p('Vem pronto: link no menu e no rodapé de todas as páginas.'),
    '1.4': _p('Vem pronto: busca geral do portal (/busca).'),
    '2.1': _l(('/admin/estrutura/configuracao', 'Estrutura → Norma e organograma'), ('/admin/estrutura', 'Estrutura organizacional')),
    '2.2': _l(('/admin/estrutura', 'Estrutura organizacional (competências de cada unidade)')),
    '2.3': _l(('/admin/estrutura', 'Estrutura organizacional (responsável de cada unidade)')),
    '2.4': _l(IDENT, ('/admin/estrutura', 'Estrutura organizacional (contatos das unidades)')),
    '2.5': _l(IDENT, ('/admin/estrutura', 'Estrutura organizacional (horário das unidades)')),
    '2.6': _l(LEG, ('/admin/legislacao', 'Legislação'), nota='Decretos, portarias, resoluções e instruções normativas do órgão.'),
    '2.7': _l(('/admin/estrutura/perguntas', 'Estrutura → Perguntas frequentes')),
    '2.8': _l(('/admin/redes-sociais', 'Redes sociais')),
    '2.9': _p('Vem pronto: botão do Radar da Transparência no rodapé.'),
    '3.1': {'executivo': _l(COLETA, SERIE, nota=DADOS), 'legislativo': _l(COLETA, SERIE, nota='Duodécimos recebidos, da coleta automática.')},
    '3.2': _l(COLETA, SERIE, nota=DADOS),
    '3.3': _f('Lista da dívida ativa (nome do inscrito e valor).'),
    '4.1': _l(COLETA, SERIE, nota=DADOS),
    '4.2': _l(COLETA, SERIE, nota=DADOS + ' Subfunção e código da natureza vêm do Fiorilli desde 08/12/2026.'),
    '4.3': _l(COLETA, SERIE, nota=DADOS + ' O objeto (bem ou serviço) do empenho vem do Fiorilli desde 08/12/2026.'),
    '5.1': _l(('/admin/convenios/recebidos', 'Convênios e parcerias → Recebidos'), nota='Os recebidos do Transferegov e do Governo de SP entram sozinhos; anexe o inteiro teor e complete os valores. Ano sem convênio: declaração de inexistência.'),
    '5.2': _l(('/admin/convenios/concedidos', 'Convênios e parcerias → Concedidos'), nota='Cadastre os repasses a entidades e a outros entes, com o inteiro teor. Ano sem convênio: declaração de inexistência.'),
    '5.3': _l(('/admin/convenios/sem-repasse', 'Convênios e parcerias → Sem repasse'), nota='Cadastre os acordos sem repasse, com as obrigações e o inteiro teor. Ano sem acordo: declaração de inexistência.'),
    '6.1': _l(COLETA, SERIE, nota=DADOS + ' Carga horária e desligamento vêm do Fiorilli desde 08/12/2026.'),
    '6.2': _l(COLETA, SERIE, nota=DADOS),
    '6.3': {'executivo': _l(('/admin/pessoal/folha', 'Pessoal → Folha de pagamento'), COLETA, nota='Montado da folha: referência e valor inicial de cada cargo. Cargo sem valor inicial: complete o cadastro do cargo no sistema de folha.'),
            'legislativo': _f('Tabela do padrão remuneratório dos cargos e funções.')},
    '6.4': _l(('/admin/pessoal/estagiarios', 'Pessoal → Estagiários'), nota='Cadastre cada estagiário com as datas do contrato e confira a lista todo mês. Ano sem estagiários: declaração de inexistência.'),
    '6.5': _l(('/admin/pessoal/terceirizados', 'Pessoal → Terceirizados'), nota='Cadastre cada terceirizado com a função e a empresa e confira a lista todo mês. Ano sem terceirizados: declaração de inexistência.'),
    '6.6': _l(('/admin/concursos', 'Concursos e seleções'), nota='Cada concurso com o edital de abertura anexado (cadastro ou importação do site antigo).'),
    '6.7': _l(('/admin/concursos', 'Concursos e seleções'), nota='Atos “Resultado e classificação” ou “Homologação” e “Convocação e nomeação” de cada concurso.'),
    '7.1': {'executivo': _l(('/admin/diarias/pagamentos', 'Diárias → Pagamentos'), COLETA, SERIE, nota=DADOS + ' Quantidade, período, destino e motivo são lidos do histórico do empenho (modelo na tela) ou completados um a um.'),
            'legislativo': _l(('/admin/diarias', 'Diárias'))},
    '7.2': _l(('/admin/diarias/valores', 'Diárias → Tabela de valores'), nota='Cadastre a tabela com a vigência e ligue a lei ou o decreto da Legislação (ou anexe a norma).'),
    '8.1': _l(LIC, COLETA),
    '8.2': _l(LIC, nota='No cadastro de cada licitação, anexe o edital (ou use o link do PNCP).'),
    '8.3': _l(LIC, nota='No cadastro de cada licitação, anexe os documentos de cada fase.'),
    '8.4': _l(LIC, nota='Dispensas e inexigibilidades: cadastre o processo e anexe os documentos.'),
    '8.5': _l(LIC, nota='Atas de registro de preços (adesão): anexe no processo.'),
    '8.6': _l(('/admin/contratacoes', 'Plano de contratações e sanções → PCA'), nota='O portal busca o PCA no PNCP pelo CNPJ do órgão; anexe o documento ou publique a declaração de não elaboração.'),
    '8.7': _l(('/admin/contratacoes/sancoes', 'Plano de contratações e sanções → Sancionados'), nota='Cadastre cada sanção com a decisão; ano sem sanção: declaração de inexistência.'),
    '9.1': _l(CTR, COLETA),
    '9.2': _l(CTR, nota='No cadastro de cada contrato, anexe a íntegra e os aditivos.'),
    '9.3': _f('Fiscais de cada contrato.'),
    '9.4': _l(COLETA, SERIE, nota=DADOS),
    '10.1': _l(('/admin/obras', 'Obras')),
    '10.2': _l(('/admin/obras', 'Obras')),
    '10.3': _l(('/admin/obras', 'Obras')),
    '10.4': _l(('/admin/obras?aba=paralisadas', 'Obras')),
    '11.1': _f('Prestação de contas do ano anterior (Balanço Geral). ' + DOC),
    '11.2': _f('Relatório de gestão ou de atividades. ' + DOC),
    '11.3': {'executivo': _l(('/admin/julgamento-contas', 'Julgamento das contas')), 'legislativo': _f('Decisão do Tribunal de Contas sobre as contas. ' + DOC)},
    '11.4': {'executivo': _l(('/admin/julgamento-contas', 'Julgamento das contas')), 'legislativo': _l(('/admin/contas', 'Julgamento de contas'))},
    '11.5': _l(('/admin/planejamento/rgf', 'Planejamento e LRF → RGF'), COLETA, nota='Os números de todos os anexos vêm do Siconfi; junte o relatório completo em PDF, se quiser.'),
    '11.6': _l(('/admin/planejamento/rreo', 'Planejamento e LRF → RREO'), COLETA, nota='Os números de todos os anexos vêm do Siconfi; junte o relatório completo em PDF, se quiser.'),
    '11.7': _f('Plano estratégico institucional. ' + DOC),
    '11.8': _l(('/admin/planejamento/ppa', 'Planejamento e LRF → PPA'), nota='Cadastre o PPA com o período, a lei, as alterações e os anexos.'),
    '11.9': _l(('/admin/planejamento/ldo', 'Planejamento e LRF → LDO'), nota='Cadastre a LDO de cada exercício com a lei, as alterações e os anexos.'),
    '11.10': _l(('/admin/planejamento/loa', 'Planejamento e LRF → LOA'), nota='Cadastre a LOA de cada exercício com a lei, as alterações e os anexos.'),
    '12.1': _l(SICP),
    '12.2': _l(IDENT, SICP),
    '12.3': _p('Vem pronto: formulário eletrônico do e-SIC.'),
    '12.4': _l(('/admin/sistemas-terceiros', 'Sistemas de terceiros → e-SIC'), nota='No e-SIC do portal vem pronto (só nome e e-mail). Com e-SIC externo, confira o sistema e marque “o pedido não exige documentos, assinatura, declaração nem maioridade”.'),
    '12.5': _l(SICP, nota='Vincule o ato da Legislação do portal que regulamenta a LAI (ou escreva o nome e o endereço).'),
    '12.6': _l(SICP, nota='Autoridades de recurso (1ª e 2ª instância).'),
    '12.7': _p('Vem pronto: relatório estatístico calculado dos pedidos.'),
    '12.8': _l(CLAS, nota='Cadastre as classificadas ou publique a declaração de inexistência de cada ano; confira o rol todo mês.'),
    '12.9': _l(CLAS, nota='Sai junto com o 12.8: sem desclassificação no período, o portal publica o aviso.'),
    '13.1': _p('Vem pronto no modelo do portal.'),
    '13.2': _p('Vem pronto no modelo do portal.'),
    '13.3': _p('Vem pronto no modelo do portal.'),
    '13.4': _p('Vem pronto no modelo do portal.'),
    '13.5': _p('Vem pronto: mapa do site no rodapé.'),
    '14.1': _l(IDENT, ATD),
    '14.2': _p('Vem pronto: formulário eletrônico da Ouvidoria.'),
    '14.3': _l(('/admin/carta', 'Carta de Serviços')),
    '15.1': _l(('/admin/lgpd', 'LGPD e governo digital'), nota='Nome e e-mail do encarregado de dados.'),
    '15.2': _p('Vem pronto: política de privacidade.'),
    '15.3': _l(('/admin/sistemas-terceiros', 'Sistemas de terceiros'), ('/admin/carta', 'Carta de Serviços'), nota='Em Sistemas de terceiros, informe o endereço do Protocolo digital: ele ganha página própria (/protocolo), item no menu e botão no Fale conosco. Na Carta de Serviços, o link do atendimento digital de cada serviço.'),
    '15.4': _p('Vem pronto: dados abertos em CSV e JSON, com API.'),
    '15.5': _l(('/admin/lgpd', 'LGPD e governo digital'), LEG, nota='Vincule o ato da Legislação do portal que regulamenta a Lei 14.129/2021 (cadastre-o antes, se ainda não estiver lá).'),
    '15.6': _l(('/avaliacao', 'Página Avaliação do portal (pública)'), ('/admin/sistemas-terceiros', 'Sistemas de terceiros'), nota='A página pública /avaliacao reúne a avaliação das páginas, da Carta de Serviços, da Ouvidoria e do e-SIC; para sistemas de terceiros, cadastre o endereço da avaliação deles.'),
    '16.1': _l(('/admin/renuncias', 'Renúncia de receitas → Desonerações'), nota='Cada benefício com a lei que o autoriza (busca na Legislação). Ano sem renúncia: declaração de inexistência.'),
    '16.2': _l(('/admin/renuncias', 'Renúncia de receitas → Desonerações'), nota='Valores previsto e realizado de cada benefício; o portal soma por tributo e espécie. Confira a lista todo mês.'),
    '16.3': _l(('/admin/renuncias', 'Renúncia de receitas → Desonerações'), nota='Beneficiários de cada desoneração (CPF aparece mascarado).'),
    '16.4': _l(('/admin/renuncias/incentivos', 'Renúncia de receitas → Incentivo à cultura e ao esporte'), nota='Projeto, beneficiário e valor aprovado. Ano sem projetos: declaração de inexistência.'),
    '17.1': _l(('/admin/emendas', 'Emendas parlamentares')),
    '17.2': _l(('/admin/emendas', 'Emendas parlamentares')),
    '17.3': _l(('/admin/emendas', 'Emendas parlamentares')),
    '18.1': _p('Vem pronto: plano, PAS, RDQA e RAG lidos todo dia do DigiSUS Gestor (Transparência → Saúde → Planejamento da saúde).'),
    '18.2': _l(COLETA, nota='Unidades, endereço, telefone e horário vêm do CNES (Transparência → Saúde → Unidades). Profissionais e especialidades: ainda não há área própria; registre o serviço externo ou marque.'),
    '18.3': _f('Lista de espera da regulação (consultas e exames).'),
    '18.4': _f('Lista de medicamentos do SUS.'),
    '18.5': _p('Vem pronto quando o município envia o estoque à BNAFAR (Hórus ou WebService): Transparência → Saúde → Estoque de medicamentos.'),
    '18.6': _f('Conselho de Saúde (composição e funcionamento).'),
    '20.1': _l(('/admin/vereadores', 'Vereadores (perfis)'), nota='Foto oficial, partido e biografia de cada vereador da legislatura atual.'),
    '20.3': _l(('/admin/proposicoes', 'Proposições'), nota='Cada projeto com autor, relator, documentos e os eventos de tramitação.'),
    '20.8': _l(('/admin/contas', 'Julgamento de contas'), LEG, nota='Os decretos legislativos de julgamento publicados na Legislação já contam; para completar, cadastre cada exercício com o parecer do TCESP e a sessão (ou a ata) que votou as contas.'),
    '20.10': _l(('/admin/diarias', 'Diárias → Verba de gabinete (no fim da página)'), nota='Registre a norma e os valores da verba indenizatória ou cota parlamentar, ou declare que a Câmara não paga essa verba. Diárias não contam para este critério.'),
    '19.1': _l(('/admin/educacao?aba=documentos', 'Educação')),
    '19.2': _l(('/admin/educacao?aba=creches', 'Educação')),
    '19.3': _l(('/admin/educacao?aba=conselho', 'Educação')),
    '19.4': _f('Conselho de Assistência Social (composição e funcionamento).'),
}


def onde(cid, tipo):
    """{'tipo': painel|pronto|falta|'', 'links': [(url, rótulo)], 'nota': texto} do critério para o tipo de órgão."""
    v = ONDE.get(cid)
    if isinstance(v, dict):
        v = v.get(tipo)
    if not v:
        return dict(tipo='', links=[], nota='')
    t, links, nota = v
    return dict(tipo=t, links=links, nota=nota)


def faltam(linhas, tipo):
    """Critérios cujo conteúdo o portal ainda não tem onde publicar (para implementar), na ordem da matriz."""
    return [l for l in linhas if onde(l['c']['id'], tipo)['tipo'] == FALTA]
