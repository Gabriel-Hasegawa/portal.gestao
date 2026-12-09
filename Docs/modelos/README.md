# Modelos de importação (Fase 5)

Arquivos CSV em **UTF-8**, separador **ponto e vírgula**, datas **dd/mm/aaaa**, valores com vírgula decimal (`1.234,56`).
Cada arquivo traz só o cabeçalho: preencha com os dados **exportados do sistema legislativo do fornecedor** (Pronim/Cidade360) ou digitados a partir das atas e documentos oficiais. **Não raspar o portal antigo** (tem reCAPTCHA).

| Arquivo | Colunas | Regras |
|---|---|---|
| legislaturas.csv | numero;anos;prefeito;vice | anos no formato 2021–2024 |
| vereadores.csv | legislatura;nome;apelido;partido;votos | legislatura já cadastrada |
| mesas.csv | legislatura;bienio;cargo;nome | cargo: Presidente, Vice-presidente, 1º secretário, 2º secretário |
| proposicoes.csv | tipo;numero;ano;autores;relator;ementa;situacao | tipo: Projeto de Lei, Projeto de Lei Complementar, Projeto de Resolução, Projeto de Decreto Legislativo, Indicação, Requerimento, Moção, Emenda, Veto; autores separados por `|` |
| tramitacao.csv | tipo;numero;ano;data;fase;descricao | proposição já cadastrada |
| sessoes.csv | nome;data;hora;tipo | tipo: Ordinária, Extraordinária, Solene, Especial |
| presencas.csv | sessao_data;sessao_nome;vereador;situacao | situacao: presente, ausente, justificada |
| votos.csv | sessao_data;tipo;numero;ano;vereador;voto | voto: sim, nao, abstencao, ausente (cria o item de pauta e apura) |
| diarias.csv | beneficiario;cargo;destino;motivo;inicio;fim;valor | |

Ordem: legislaturas → vereadores → mesas → proposições → tramitação → sessões → presenças → votos → diárias.

Como importar:
- Painel da Câmara → **Controle → Importar dados antigos**: primeiro **Simular** (não grava; mostra o relatório de erros linha a linha), depois **Importar e gravar**. A gravação é tudo ou nada.
- Linha de comando na VPS: `docker compose exec app python -m app.importar MODELO /caminho/arquivo.csv --orgao cm-bora` (simulação) e o mesmo com `--gravar`.

LGPD: linhas com número no formato de CPF são recusadas. Votos, presenças e atas só entram quando vêm de registro oficial.

## legislacao.csv (Prefeitura, Fase 8 — opcional)

Acervo de leis, decretos e demais atos **anteriores ao Diário Oficial eletrônico**. Os atos publicados no Diário entram sozinhos na página Legislação; esta planilha só serve para o que veio antes. Painel → Legislação → Importar legislação antiga (simule antes de gravar).

| coluna | conteúdo |
|---|---|
| tipo | Lei, Lei Complementar, Decreto, Decreto Legislativo, Portaria ou Resolução |
| numero | só o número (ex.: 1234) |
| ano | ano do ato (4 dígitos) |
| data | dd/mm/aaaa (pode ficar vazia) |
| ementa | ementa oficial |
| link | endereço https:// do texto oficial (pode ficar vazio) |
| relacoes | ex.: `revoga:Lei 3/2001\|altera:Lei 5/2002` — o ato citado precisa estar em linha anterior ou já na lista |

A situação (vigente, alterada, revogada) é calculada pelas relações; não há coluna de situação. Fonte: os livros e arquivos oficiais da Prefeitura — **não raspar** o site atual.

## carta-servicos.csv (Carta de Serviços, Fase 10)

Inventário dos serviços de cada secretaria (etapa 1 do fluxo). Painel → Carta de Serviços → Importar inventário. Simule antes de gravar.
- Cada linha vira um **rascunho**. Nada é publicado pela importação: a ficha ainda é completada, enviada para validação, autorizada pelo responsável da secretaria e publicada pelo DTIC.
- Redator e validador só importam serviços da própria secretaria.

| coluna | conteúdo |
|---|---|
| secretaria | nome oficial **ou** sigla de uma secretaria já cadastrada no painel |
| nome | nome do serviço, como o cidadão procura (ex.: “Emitir 2ª via do IPTU”) |
| descricao | o que é, em linguagem simples |
| categoria | uma das categorias configuradas (ex.: Tributos e taxas) |
| publicos | cidadao, empresa, servidor, orgaos — separados por vírgula |
| requisitos, documentos | quem pode pedir; o que levar (pode usar quebras de linha) |
| etapas | uma etapa por linha |
| prazo | prazo máximo (ex.: “na hora”, “até 10 dias úteis”) |
| formas | online, presencial, telefone, whatsapp — separados por vírgula |
| locais | endereço, horário e forma de acesso |
| custo / custo_base_legal | “Gratuito” ou o valor; se houver custo, a lei que autoriza a cobrança |
| prioridades, tempo_espera, comunicacao, manifestacoes, acompanhamento | art. 7º, § 3º, da Lei 13.460/2017 |
| link_online | https:// (opcional) |
| legislacao, sinonimos | opcionais; sinônimos separados por vírgula ajudam a busca |

Não use CPF nem dados pessoais. Linhas com formato de CPF são recusadas.

## concursos.csv (Prefeitura e Câmara, 09/12/2026)

Concursos públicos, processos seletivos e outras seleções (PNTP 6.6 e 6.7). **Uma linha por ato**: as linhas com o mesmo tipo, número e ano formam um concurso. Painel → Dados antigos → Planilha (CSV), modelo `concursos`: simule antes de gravar. A gravação é tudo ou nada, e importar de novo não duplica nada.

| coluna | conteúdo |
|---|---|
| tipo | Concurso público, Processo seletivo ou Outra seleção pública |
| numero | número do concurso (vazio vale 1; em outra seleção pode ficar vazio) |
| ano | ano do concurso |
| titulo | opcional. Sem ele: "Concurso Público nº 01/2025". Obrigatório em outra seleção pública |
| situacao | opcional: Em andamento, Homologado, Encerrado, Suspenso, Anulado ou Revogado |
| ato_tipo | opcional (deduzido do título do ato): Edital de abertura, Retificação, Inscrições, Convocação para provas, Gabarito, Resultado e classificação, Homologação, Convocação e nomeação, Atribuição de aulas, Anexo ou Outro |
| ato_titulo | nome do ato (ex.: Edital de classificação final) |
| ato_data | dd/mm/aaaa ou dd/mm/aaaa hh:mm |
| link | https:// do documento. Ele é copiado para o portal, e o endereço de origem fica registrado |
| texto | texto do ato, quando não há documento |

Mesma chave da importação "direto do site antigo" (Concursos e seleções → Importar): as duas formas se completam sem duplicar o concurso.

## licitacoes.csv (Prefeitura e Câmara, 09/12/2026)

Licitações dos anos que o sistema de compras ou o PNCP não entregam (ex.: exercícios antigos). **Uma linha por documento**. As linhas com o mesmo ano, número e modalidade formam uma licitação; uma linha sem link registra só a licitação. Painel → Dados antigos → Planilha (CSV), modelo `licitacoes`: simule antes de gravar.

**Atenção:** ao gravar, todas as licitações já armazenadas **dos anos que estão na planilha** são descartadas, de qualquer fonte (sistema de compras, PNCP ou cadastro do painel), e substituídas pelas da planilha. Depois disso, as coletas automáticas deixam de gravar nesses anos. Os outros anos não mudam.

| coluna | conteúdo |
|---|---|
| ano | ano do processo |
| numero | número do processo ou da licitação (ex.: 766/2023) |
| modalidade | ex.: Pregão Eletrônico, Dispensa, Tomada de Preço. Concurso público e processo seletivo vão no modelo concursos |
| objeto | objeto da licitação (obrigatório na primeira linha de cada uma) |
| situacao | ex.: Concluído, Homologado, Revogado |
| data | dd/mm/aaaa (realização ou publicação) |
| valor | 1.234,56 (opcional) |
| documento_tipo | Aviso de licitação, Edital, Anexo do edital, Retificação / errata, Esclarecimento / impugnação, Ata da sessão, Adjudicação, Homologação, Ratificação, Ata de registro de preços, Contrato, Extrato do contrato, Aditivo, Revogação / anulação ou Outros |
| documento_titulo | nome do documento |
| documento_data | dd/mm/aaaa |
| link | https:// do documento. Ele é copiado para o portal, e a origem fica registrada |
