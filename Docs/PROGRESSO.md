# PROGRESSO — Portais de Borá · Fase 1 (diagnóstico somente leitura)

Data: 2026-11-06 (UTC) · Host: `srv1598950` · IP público: `76.13.167.181` / `2a02:4780:6e:eab3::1`

> **Observação de ambiente:** a sessão do Claude Code roda **diretamente na VPS** (como `root`), não no Windows.
> Os arquivos da pasta do Windows foram copiados para `/opt/portal_web/Docs`; o `CLAUDE.md` foi lido e seguido.
> Por isso o SSH (regra 2) não se aplicou: o `diag-vps.sh` foi revisado (somente leitura) e executado localmente.
> Arquivos nesta pasta:
> - `diagnostico-vps.txt` — saída do `diag-vps.sh` (469 linhas, sem erros; permissão 600).
> - `diagnostico-complementar.txt` — comandos extras de leitura (containers, nginx, certificados, DNS externo, saída).

## 1. Resumo da VPS
| Item | Valor |
|---|---|
| Sistema | Ubuntu 24.04.4 LTS, kernel 6.8.0-147, uptime 14 dias |
| CPU | **1 vCPU** (AMD EPYC 9355P) — load 1,71 / 0,90 / 0,53 no momento |
| Memória | **3,8 GiB** total · 1,8 GiB usada · ~2,0 GiB disponível |
| Swap | 4 GiB (`/swapfile`) · **1,2 GiB já em uso** |
| Disco | `/` 48 GB · 31 GB usados (65%) · **18 GB livres**; Docker: 14,7 GB em imagens (6,6 GB recuperáveis) |
| Fuso | **Etc/UTC**, NTP ativo e sincronizado |

## 2. Portas em uso
| Porta | Quem ocupa |
|---|---|
| **80/tcp, 443/tcp** (v4+v6) | container **`nginx`** (projeto Compose `hotspot`) — proxy reverso de todos os sites atuais |
| 22/tcp | sshd |
| 8088/tcp | `mei-nginx` (rede host; liberado só p/ redes Docker internas) |
| 127.0.0.1:3050 | `mei-firebird` |
| 172.17.0.1:18080 | `pmunix-central-caddy` (atrás do nginx) |
| 51820/udp | wg-easy (WireGuard) |
| 1812-1813/udp | freeradius |
| 53 (local) / 5353 udp | systemd-resolved / avahi |

Sites já atendidos pelo nginx: conectatech.tech, hotspot, casemaster.hotspot, controle-hotspot, evolution, api-hotspot,
evo.vendasgov, vendasgov, mei, pmunix, wg-hotspot (todos `*.conectatech.tech`). Certificados via container `certbot` (webroot).
`default.conf` atende `listen 80 default_server` com ACME challenge.

## 3. Firewall e SSH
- **UFW ativo**: entrada negada por padrão; liberados 22, 80, 443, 51820/udp, 1812-1813/udp; 8088 só de 172.17/16 e 172.22/16. (Regra 22/tcp duplicada — inofensiva.)
- **SSH**: porta 22, `PermitRootLogin yes`, **`PasswordAuthentication yes`**, chave pública habilitada (1 chave em `/root/.ssh/authorized_keys`). Usuário extra: `deploy`.
- **fail2ban ativo**: jails `sshd`, `nginx-http-auth`, `hotspot-auth`.

## 4. O que já está instalado/rodando
- **Docker 29.5.1 + Compose v5.1.3** · 29 containers, todos rodando · 5 projetos Compose:
  `conectatech` (/opt/conectatech), `hotspot` (/opt/hotspot, 11 containers, dono do nginx 80/443), `pmunix-central`
  (/opt/conectatech/pmunix-central), `sistemamei` (/opt/sistemamei), `vendasgov` (/opt/vendasgov).
- **Proxy web**: nginx 1.26 (container), Caddy 2.8 interno do pmunix-central. **Nada** de nginx/apache/caddy/traefik instalado no host.
- **Bancos (todos em container, sem porta pública)**: 3× PostgreSQL 16, 2× MySQL 8.0, 3× Redis 7, Firebird 5, Meilisearch.
- **Outros**: 3× Evolution API (WhatsApp), wg-easy, freeradius, **autoheal** (reinicia containers com label `autoheal`), certbot.
- **No host**: Node 22.23.1, npm 10.9.8, Python 3.12.3. Sem PostgreSQL/Redis/PHP/Java/Go no host.
- Serviços do host relevantes: docker, containerd, fail2ban, cron, unattended-upgrades, qemu-guest-agent. **Nenhum serviço com falha.**
- Usuários com shell: `root` e `deploy` (este no grupo `sudo`).
- Cron: sem crontab do root; em `/etc/cron.d`: docker-builder-prune, e2scrub_all, hotspot-radius, sysstat.
- **74 pacotes com atualização pendente**; sem reinício pendente. `vm.swappiness=60`, limite de arquivos abertos 1.048.576.

## 5. /opt e /opt/portal_web
- `/opt/portal_web` existe, dono `root:root`, 755. Contém apenas `Docs/` (arquivos do projeto + estes relatórios); ainda sem código.
- ⚠️ `Docs/` está com permissão `drwsrwsrwt` (gravável por qualquer usuário). Recomenda-se corrigir para 755 — **não alterado**, aguarda aprovação.
- Demais em /opt: conectatech 249M, hotspot 502M (dono `deploy`), pmunix 1,1M, pmunix-src 522M, sistemamei 229M, vendasgov 899M.
- Atenção: `/opt/pmunix` e `/opt/sistemamei` têm permissão `drwsrwsrwt` (gravável por todos) — não é do nosso projeto, só registro.

## 6. Saída para a internet
| Destino | Resultado |
|---|---|
| Siconfi (apidatalake.tesouro.gov.br) | 200 OK |
| IBGE (servicodados.ibge.gov.br) | 200 OK |
| PNCP API (pncp.gov.br/api/...) | 200 OK (a raiz `https://pncp.gov.br` dá erro de conexão — "falhou" no script —, mas a API responde) |
| npm registry | 200 OK |
| Docker Hub | 401 (normal, sem login = acessível) |
| Fiorilli Borá (`borasp.dcfiorilli.com.br:879`) | raiz 403 (IIS), mas **`/Transparencia/` responde 200** — acessível |

## 7. DNS (consultado em 1.1.1.1)
- `gestao`, `pmbora`, `cmbora` `.conectatech.tech` → **A = 76.13.167.181** ✅ (IP desta VPS). Sem AAAA, sem CAA.
- Não há wildcard (subdomínio aleatório não resolve). NS: Hostinger (dns-parking.com).

## 8. Riscos e conflitos para o Docker Compose em /opt/portal_web
1. **80/443 ocupadas pelo nginx do `hotspot`** — conflita com a decisão do CLAUDE.md ("proxy Caddy com SSL automático para os 3 domínios"); **precisa da sua decisão**. O Caddy do projeto **não pode** publicar 80/443. Opções:
   (a) adicionar 3 vhosts no nginx existente apontando para o app via rede Docker compartilhada + certificados pelo certbot existente (**recomendado**, mesmo padrão dos outros sites); ou
   (b) manter o Caddy do projeto sem TLS numa porta interna (ex.: `172.17.0.1:18081`), com o nginx na frente — igual ao `pmunix-central`.
   Qualquer opção exige **mexer na config do nginx do hotspot** e recarregá-lo — afeta todos os sites.
2. **Memória/CPU apertadas**: 1 vCPU, 3,8 GiB, swap já com 1,2 GiB em uso e 29 containers. Somar app + worker + agendador + PostgreSQL (2 bancos) + Redis pode gerar lentidão/OOM afetando os outros sistemas. Recomenda-se **limites de memória** por container (`mem_limit`), Postgres com `shared_buffers` baixo, Redis com `maxmemory` — ou **upgrade do plano** (ex.: 2 vCPU / 8 GB).
3. **Disco**: 18 GB livres é suficiente para o piloto, mas sem folga para backups locais grandes. 6,6 GB de imagens recuperáveis (limpeza só com aprovação — são de outros projetos).
4. **Nomes de containers**: já existem `nginx`, `redis`, `mysql`, `evolution`, `certbot`. Não usar `container_name` genérico; prefixar (`portal-…`) ou deixar o Compose nomear pelo projeto `portal_web`.
5. **Redes**: faixas 172.17–172.24 usadas; deixar o Docker escolher a sub-rede ou fixar uma livre (ex.: 172.30.0.0/24).
6. **Fuso**: host em UTC. Definir `TZ=America/Sao_Paulo` nos containers (agendador!), **não** mudar o fuso do host (afeta os outros projetos).
7. **Bancos sem porta pública**: manter PostgreSQL/Redis só na rede interna (não publicar 5432/6379) — padrão já seguido na VPS.
8. **autoheal**: só atua em containers com label `autoheal=true`; pode ser aproveitado de propósito.
9. **Segurança do SSH**: root com senha liberado na internet (mitigado pelo fail2ban). Não bloqueia a instalação, mas é risco.
10. **unattended-upgrades** ativo: pode reiniciar serviços/Docker em atualizações — monitorar.
11. **Variáveis no nginx** (`${DOMAIN_HOTSPOT}` etc.): a config do nginx usa templates; editar errado pode derrubar o hotspot. Testar com `nginx -t` antes de recarregar.

## 9. O que fazer ANTES da instalação (em ordem)
1. 🔒 **[Aprovação]** Confirmar **snapshot recente da VPS** no painel da Hostinger (regra 4 do CLAUDE.md) antes de qualquer mudança.
2. 🔒 **[Aprovação]** Decidir estratégia de proxy (muda a decisão "Caddy com SSL" do CLAUDE.md): vhosts no nginx do hotspot (recomendado) **ou** Caddy interno sem TLS atrás do nginx.
3. 🔒 **[Aprovação]** Decidir capacidade: seguir com limites de memória no plano atual **ou** fazer upgrade da VPS.
4. 🔒 **[Aprovação]** Fazer backup da pasta `/opt/hotspot/nginx/conf.d` antes de qualquer mudança no nginx.
5. (Opcional) Confirmar quais endpoints do Fiorilli o coletor usa — `/Transparencia/` já responde 200.
6. 🔒 **[Aprovação]** Ajustar dono/permissão de `/opt/portal_web` e corrigir `Docs/` (hoje gravável por todos) e copiar o código do projeto.
7. Preparar o `.env` de produção (senhas fortes, bancos `bd_pm_bora` e `bd_cm_bora` + usuário somente leitura para o serviço de dados públicos) — fora do repositório, `chmod 600`.
8. Ajustar o `docker-compose.yml`: sem portas 80/443, sem `container_name` genéricos, `TZ=America/Sao_Paulo`, `mem_limit`, rede compartilhada com o nginx.
9. 🔒 **[Aprovação]** Emitir certificados para `gestao`, `pmbora`, `cmbora` via certbot existente e adicionar os vhosts (`nginx -t` + reload).
10. Definir rotina de backup do PostgreSQL (pg_dump diário por banco + cópia externa).
11. 🔒 **[Aprovação — opcional]** Aplicar as 74 atualizações pendentes (com snapshot antes; pode reiniciar Docker e afetar os outros sistemas).
12. 🔒 **[Aprovação — opcional]** Endurecer SSH (desativar senha / root por senha) depois de garantir acesso por chave — afeta todos os acessos à VPS.

## Encerramento da Fase 1
- **Nada foi alterado na VPS**: só comandos de leitura (`ss`, `ufw status`, `sshd -T`, `docker ps/inspect/stats`, `dig`, `curl` de saída). Nenhum serviço instalado, alterado ou reiniciado. Nenhum `.env`, senha ou chave foi lido ou exibido.
- Os únicos arquivos criados na VPS são este `PROGRESSO.md`, `diagnostico-vps.txt` e `diagnostico-complementar.txt` (ambos 600), em `/opt/portal_web/Docs`, com sua autorização.
- **Onde parou:** Fase 1 concluída.

## Decisões e ações de 2026-11-06 (após a Fase 1)
- ✅ **Item 1 — snapshot:** usuário confirmou que existe snapshot recente da VPS na Hostinger.
- ✅ **Item 2 — proxy:** decidido usar o **nginx existente** (vhosts + certbot existente). Caddy próprio descartado; CLAUDE.md atualizado.
- ✅ **Item 6 (parcial) — permissão:** `/opt/portal_web/Docs` corrigida de `7777` (`drwsrwsrwt`) para `755` com aprovação do usuário. Única alteração feita na VPS além destes relatórios.
- ✅ **Item 3 — capacidade:** decidido **limitar memória** (sem upgrade por ora). Orçamento abaixo.
- ✅ **Item 4 — backup do nginx:** `/opt/hotspot/nginx/conf.d` (15 arquivos) salvo em
  `/opt/portal_web/backups/nginx-conf.d-hotspot-20261106-234149.tar.gz` (pasta 700, arquivo 600; sha256 começa com `cba0a03a9acf754e`).
  Restaurar: `tar -xzpf <arquivo> -C /opt/hotspot/nginx` e depois `docker exec nginx nginx -t && docker exec nginx nginx -s reload`.
  Nada no nginx foi alterado.
- ⏳ **Pendente:** código do projeto em `/opt/portal_web` e itens 5 a 12.

### Orçamento de memória (piloto)
Medido agora: ~2,0 GiB disponíveis na RAM, swap com 1,2 GiB de 4 GiB em uso. Meta: o projeto inteiro ≤ 1,3 GiB.

| Container | `mem_limit` | Ajustes |
|---|---|---|
| PostgreSQL (`bd_pm_bora` + `bd_cm_bora`) | 384m | `shared_buffers=96MB`, `work_mem=4MB`, `max_connections=40`, `effective_cache_size=256MB` |
| Redis | 96m | `maxmemory 64mb`, `maxmemory-policy allkeys-lru` (se for só cache/fila sem persistência crítica) |
| app | 384m | 1 processo/worker web; Node: `NODE_OPTIONS=--max-old-space-size=288` |
| worker | 256m | concorrência 1–2 |
| agendador | 128m | só dispara tarefas; o trabalho pesado vai para o worker |
| **Total** | **~1,25 GiB** | |

Outras regras: `memswap_limit` igual ao `mem_limit` (evitar empurrar mais coisas para a swap), `restart: unless-stopped`,
label `autoheal=true` com healthcheck, `cpus` ≤ 0,5 por serviço pesado. Rever os números depois de uma semana de uso (`docker stats`).
- Fase 2 **não iniciada** — aguardando seu pedido.

---

# Fase 2 — Implantação do piloto (iniciada em 2026-11-07)

## Passo 0 — Leitura (concluído, nada alterado)
- O código veio como `Docs/portal_web.tgz` (88 itens: `portal_web/` + `PEDIDO-FASE2.md`). Foi extraído **só para leitura** numa pasta temporária da sessão.
- Stack real: FastAPI/uvicorn (Python 3.12) + PostgreSQL 16. Compose original: `caddy`, `app`, `worker`, `db`. **Não há Redis nem agendador separado** (o `worker` faz o agendamento).
- Pré-requisitos rechecados: DNS dos 3 domínios = 76.13.167.181 ✅; UFW libera 80/443 ✅; Docker 29.5.1 + Compose v5.1.3 ✅;
  80/443 **ocupadas pelo nginx do hotspot** (esperado — decisão: usar esse nginx); certbot existente tem conta ACME registrada ✅.

### Desvios necessários no compose (decisões já aprovadas: nginx + limite de memória)
1. Remover o serviço `caddy` (ele tentaria publicar 80/443 e falharia).
2. Ligar o `app` à rede externa `hotspot_shared-net` com o alias único `portal-web-app` (mesmo padrão do vendasgov); `db` e `worker` ficam só na rede interna do projeto.
3. `mem_limit`/`memswap_limit`: db 384m, app 384m, worker 256m (total ≈ 1 GiB); Postgres com `shared_buffers=96MB`, `max_connections=40`.
4. Healthcheck do app em `/saude` + label `autoheal=true`.
5. HTTPS: 3 certificados pelo certbot existente (webroot) + 3 vhosts no nginx (`portal-bora.conf`), com `nginx -t` antes do reload.

## Passo 1 — Código em /opt/portal_web (concluído, aprovado em 2026-11-07)
- `tar -xzf Docs/portal_web.tgz -C /opt/portal_web --strip-components=1 portal_web/` → 74 arquivos, incluindo `.env.example` e `.gitignore`. `Docs/` e `backups/` intactas. Dono mantido `root:root`.

## Compose adaptado (concluído, aprovado em 2026-11-07)
- Original guardado em `docker-compose.original.yml`; `docker-compose.yml` agora sem Caddy, `app` na rede `hotspot_shared-net` (alias `portal-web-app`), limites app 384m / worker 256m / db 384m, `cpus: 0.5`, healthcheck `/saude` + `autoheal=true`. Validado com `docker compose config`.

## Passo 2 — Pré-requisitos (2026-11-07)
- ✅ Snapshot reconfirmado pelo usuário em 2026-11-07. ✅ DNS, firewall, Docker (ver Passo 0). 80/443 com o nginx do hotspot (decisão aprovada).
- `EMAIL_SSL` informado pelo usuário.

## Passo 3 — .env (concluído, aprovado em 2026-11-07)
- `/opt/portal_web/.env` criado a partir de `.env.example`, permissão 600 (root). Gerados com `openssl rand`: PG_PASSWORD (hex 24), SECRET_KEY (hex 32), SENHA_INICIAL_GESTOR e SENHA_INICIAL_ADMIN (base64 18). EMAIL_SSL preenchido. Domínios conferidos. Valores não exibidos.
- Ler senhas iniciais na VPS: `grep SENHA_INICIAL /opt/portal_web/.env`

## Passo 4a — docker compose up -d --build (executado, aprovado em 2026-11-07 00:28 UTC)
- Imagens `portal_web-app`/`portal_web-worker` construídas; volumes novos `portal_web_pg` e `portal_web_dados` (criados neste comando).
- `db` healthy (46 MiB/384), `app` healthy (49 MiB/384, `/saude` 200).
- ⚠️ `worker` em loop de reinício: `relation "coletas" / "dados_publicos" does not exist` — esperado, as tabelas só existem depois do `provision init`. Não foi corrigido nada; aguardando aprovação.

## Passo 4b — provision init (concluído, aprovado em 2026-11-07)
- Bancos: `plataforma`, `bd_pm_bora`, `bd_cm_bora`. Usuários iniciais: gestor@gestao.conectatech.tech, admin@pmbora.conectatech.tech, admin@cmbora.conectatech.tech (senhas no `.env`; troca obrigatória no 1º acesso). Conteúdos de exemplo da Prefeitura (marcados) e dados reais da Câmara carregados.
- `worker` estabilizou após o provision (11 reinícios antes, todos por tabela inexistente). 1ª coleta automática: `OK Siconfi: RGF do Legislativo 0 — 26 entregas do município; 0 de RGF`. Fiorilli só roda 7h–20h (horário de Brasília).
- Teste ACME (leitura): `http://<domínio>/.well-known/acme-challenge/...` → 404 do `default_server` do nginx, sem redirecionamento ✅ — certbot webroot vai funcionar.

## Passo 4c — Certificados (concluído, aprovado em 2026-11-07)
- `certbot certonly --webroot` para gestao, pmbora e cmbora (conta ACME existente). Válidos até **04/02/2027**; renovação automática pelo loop do container `certbot` (12h).
- ⚠️ Pendência pré-existente (afeta TODOS os sites da VPS): após renovar, nada recarrega o nginx (sem deploy-hook nem cron). Sugestão futura: cron diário `docker exec nginx nginx -s reload`. Não alterado.

## Passo 4d — vhost nginx (concluído, aprovado em 2026-11-07)
- Instalados `/opt/hotspot/nginx/conf.d/portal-bora.conf` (80→301 + 3 blocos 443) e `portal-bora.inc` (proxy para `portal-web-app:8000`, cabeçalhos de segurança, 25M). `nginx -t` ok (só avisos de `http2` obsoleto, iguais aos dos outros sites) → `nginx -s reload`.
- Para desfazer: remover os 2 arquivos e `docker exec nginx nginx -s reload`.

## Passo 5 — Testes (2026-11-07)
| URL | Resultado |
|---|---|
| https://gestao.conectatech.tech | 303 → /login ("Console do gestor") ✅ |
| https://pmbora.conectatech.tech | 200 ("Prefeitura Municipal de Borá") ✅ |
| https://cmbora.conectatech.tech | 200 ("Câmara Municipal de Borá") ✅ |
| https://pmbora.conectatech.tech/admin/login e cmbora .../admin/login | 200 ✅ |
| http://pmbora.conectatech.tech | 301 → https ✅ |
- Certificados Let's Encrypt (YE2) válidos, verificação SSL ok; HSTS, nosniff e Referrer-Policy presentes.
- Sites existentes conferidos após o reload: conectatech, hotspot, vendasgov, pmunix, mei, controle-hotspot, evolution → todos 200 ✅.
- Logs: app sem erros; nginx sem erros para os novos domínios; IP real do visitante chega ao app.
- ⚠️ Observação: `curl -I` (HEAD) retorna **405** — o app (FastAPI) só aceita GET nessas rotas. Com GET está 200/303. Afeta só monitores que usem HEAD.
- ⚠️ `deploy/backup.sh`: a linha `tar ... -C /var/lib/docker/volumes . --wildcards '*_dados'` não funciona como esperado na criação de arquivo e o erro é escondido (`2>/dev/null || true`) — o backup de arquivos enviados sairia vazio sem aviso. Correção proposta, aguardando aprovação.

### Coleta manual (aprovada)
`docker compose exec -T app python -m app.worker uma-vez`:
- `OK Fiorilli: emendas impositivas — 2 linhas guardadas em dados_publicos (mapeamento para a tabela emendas a validar)`
- `OK Siconfi: RGF do Legislativo — 26 entregas do município; 0 de RGF`

## Passo 6 — Backup (concluído, aprovado em 2026-11-07)
- `deploy/backup.sh` corrigido (original em `deploy/backup.sh.original`): o arquivo do volume agora é `tar -czf ... -C /var/lib/docker/volumes/portal_web_dados _data`, sem esconder erro.
- Teste: `plataforma`, `bd_pm_bora`, `bd_cm_bora` (.dump, legíveis por `pg_restore --list`: 9/16/16 tabelas com dados) + `dados-2026-11-07.tgz` (volume ainda vazio). Log em `backups/backup.log`.
- Crontab do root: `0 5 * * * /opt/portal_web/deploy/backup.sh >> /opt/portal_web/backups/backup.log 2>&1` (05:00 UTC = **02:00 de Brasília**). Guarda 14 dias.

## Resumo da implantação
| Endereço | Uso | Usuário inicial |
|---|---|---|
| https://gestao.conectatech.tech | Console do gestor | gestor@gestao.conectatech.tech |
| https://pmbora.conectatech.tech (+ /admin) | Prefeitura | admin@pmbora.conectatech.tech |
| https://cmbora.conectatech.tech (+ /admin) | Câmara | admin@cmbora.conectatech.tech |
Senhas iniciais: `grep SENHA_INICIAL /opt/portal_web/.env` (na VPS). Troca obrigatória no 1º acesso.

O que foi alterado na VPS (tudo aprovado): código em `/opt/portal_web` (+ `.env` 600, compose adaptado, backup.sh corrigido); containers `portal_web-{app,worker,db}` e volumes `portal_web_pg`/`portal_web_dados`; 3 certificados no certbot existente; `portal-bora.conf` + `portal-bora.inc` no nginx do hotspot (reload); 1 linha no crontab do root; permissão de `Docs/`.

## Pendências
1. **Trocar as senhas iniciais** nos 3 painéis (1º acesso).
2. **Reload do nginx após renovação de certificado** — não existe para nenhum site da VPS (pré-existente). Sugestão: cron diário `docker exec nginx nginx -s reload`. Prazo: antes de ~05/01/2027 (1ª renovação dos novos).
3. **Cópia externa dos backups** — hoje ficam só na própria VPS.
4. Fiorilli: validar o mapeamento das linhas coletadas para a tabela `emendas` (2 linhas em `dados_publicos`).
5. Siconfi: 0 RGF encontrados entre 26 entregas — verificar filtro do coletor.
6. HEAD retorna 405 (só afeta monitores que usem HEAD).
7. Rever `mem_limit` após 1 semana (`docker stats`).
8. Opcionais já listados na Fase 1: SSH (root/senha), 74 atualizações de pacotes.

## Onde parou
**Fase 2 concluída em 2026-11-07.** Piloto no ar. Nenhuma ação em andamento.


---

# Fase 3 — Identidade visual (iniciada em 2026-11-07)

## Feito (sem alterar a VPS em produção)
- Referência `Docs/fase34.tgz` extraída em `Docs/` (PEDIDO-FASE3/4, ESPEC-VISUAL, FONTES-DADOS, 4 protótipos, 13 imagens).
- **Git**: `/opt/portal_web` virou repositório. `main` = commit "piloto fase 2" + tag **`fase-2`** (estado em produção). `.gitignore` exclui `.env`, `backups/`, `Docs/diagnostico-*.txt`, `Docs/*.tgz` e os `.webp` gerados.
- Branch **`fase-3`** com commits pequenos:
  1. imagens em `app/static/img` (+ `.webp` ≤ 250 KB geradas no build com Pillow), migração `003_orgao_identidade.sql`, `python -m app.provision atualizar`;
  2. base do portal (barra de acessibilidade, barra utilitária, cabeçalho com brasão, menu, busca, rodapé em 4 faixas, Public Sans, tokens de cor), página inicial em blocos, páginas da Câmara (galeria, perfil, caminho da emenda), privacidade/acessibilidade/mapa do site, rota `/midia/`;
  3. painel e console com menu de ícones; identidade com upload de imagens; vereadores no /admin; foto de tema no conteúdo;
  4. testes de ponta a ponta (recusam rodar fora do banco de teste).
- Os 45 modelos Jinja compilam sem erro (checagem no host).
- Observação: instalar Pillow numa pasta temporária do host foi bloqueado pela política de segurança; por isso as `.webp` são geradas dentro do build da imagem.

## Decisões de implementação
- `provision atualizar`: aplica todas as migrações (idempotentes) em todos os bancos, completa a identidade **sem sobrescrever** o que o órgão definiu e acrescenta blocos novos. Se o layout ainda é exatamente o padrão da Fase 2, aplica o novo padrão inteiro (para a Câmara ficar com contas 55% × emendas 45%).
- Cor da Prefeitura: troca `#1D4E89` (padrão da Fase 2) por `#0E4D64` (protótipo) só se ainda estiver no padrão.
- Câmara: o destaque usa `paco-municipal.jpg` (conforme ESPEC-VISUAL) com texto alternativo honesto ("Fachada do Paço Municipal"); a Câmara deve enviar a foto do próprio prédio em /admin/identidade.
- "Borá em números" fica oculto até a Fase 4 gravar `config.numeros`.

## Implantação (aprovada em 2026-11-07)
1. `docker compose build app worker` → 13 `.webp` geradas (15–206 KB, todas ≤ 250 KB).
2. Testes em PostgreSQL descartável (rede `portal-teste`, removidos ao fim). 1ª rodada: 1 falha real — a aprovação de conteúdo gravava `publicar_em` com o `CURRENT_DATE` do banco (UTC) e o portal compara com a data do app (Brasília): perto da meia-noite o conteúdo ficava "para amanhã". **Corrigido** (usa `config.hoje()`), rebuild, 2ª rodada: **ERROS: 0**.
   Comando de teste: `docker network create portal-teste && docker run -d --name portal-teste-db --network portal-teste --memory 256m -e POSTGRES_USER=portal -e POSTGRES_PASSWORD=teste -e POSTGRES_DB=plataforma postgres:16`, aguardar `pg_isready`, depois `docker run --rm --network portal-teste -v /opt/portal_web/tests:/srv/tests:ro -e TESTE=1 -e PG_HOST=portal-teste-db -e PG_USER=portal -e PG_PASSWORD=teste -e DOMINIO_GESTAO=gestao.localhost -e DOMINIO_PM=pmbora.localhost -e DOMINIO_CM=cmbora.localhost -e SENHA_INICIAL_GESTOR=gestor123 -e SENHA_INICIAL_ADMIN=admin123 -e SECRET_KEY=teste -e COOKIE_SEGURO=0 -e DADOS_DIR=/tmp/dados portal_web-app sh -c 'python -m app.provision init && python -m app.provision atualizar && PYTHONPATH=. python tests/teste_fluxos.py'` e remover `portal-teste-db` e a rede.
3. Backup antes (`plataforma`, `bd_pm_bora`, `bd_cm_bora` ok) → `docker compose up -d app worker` → `provision atualizar`: identidade completada e layout novo aplicado nos dois órgãos.

## Conferência (2026-11-07)
- 3 domínios, `/admin/login`, vereadores, perfil, caminho da emenda, Diário, e-SIC, privacidade e `.webp`: todos 200. Cores aplicadas: Prefeitura `#0E4D64`, Câmara `#2F5233`.
- Página inicial da Prefeitura: hero, Acesso direto, Serviços, Conheça Borá, Paço Municipal, rodapé com Radar. Câmara: Próxima sessão, Presidente 2×2, Mesa, Quanto custa a Câmara × Emendas, Últimas sessões, Projetos.
- Critérios: todas as `<img>` com `alt` (testado em 18 páginas); contraste AA dos 16 pares de cor do tema (testado ≥ 4,5:1); foco visível amarelo; blocos novos no /admin e no editor de regiões (testado); sem regressão em e-SIC, Diário (PDF + verificação), período eleitoral, login e console (testado).
- Logs do app sem erro; worker estável; demais sites da VPS 200.
- ⚠️ **Não verificado visualmente em 375 px**: a extensão do navegador não estava conectada. Revisão do CSS: grades com `min(100%, …)`, blocos lado a lado quebram de linha, tabelas com rolagem própria. **Pendente: conferir no celular.**

## Pendências da Fase 3
- Conferir no celular (375 px) as duas páginas iniciais.
- Câmara: enviar foto do prédio da Câmara (hoje o destaque usa a foto do Paço, com alt honesto) e as fotos oficiais dos vereadores.
- Prefeitura: cadastrar os serviços reais (hoje só 1 serviço de exemplo publicado) escolhendo a foto de tema.
- Redes sociais oficiais e WhatsApp: preencher em /admin/identidade (o rodapé só mostra o que estiver cadastrado).
- e-SIC: `recebido`/`respondido` ainda usam `CURRENT_DATE` do banco (o banco de produção está em America/Sao_Paulo, então está correto; revisar se o banco mudar de fuso).

## Como desfazer a Fase 3
`cd /opt/portal_web && git checkout fase-2 -- . && docker compose build app worker && docker compose up -d app worker` (a migração 003 só acrescenta colunas/tabela; pode ficar). Restaurar layout/identidade: `pg_restore` dos dumps de `backups/*-2026-11-07.dump`.

## Onde parou
Fase 3 concluída e implantada; merge em `main` + tag `fase-3`. Próximo: Fase 4, passo 1 (descoberta, só leitura).

---

# Fase 4 — Transparência com dados reais (iniciada em 2026-11-07)

## Passo 1 — Descoberta (só leitura; nenhuma tabela criada)
Roteiro `app/coletores/descoberta.py` executado dentro do container `app` (1 req/s por fonte, timeout 60 s, 3 tentativas). Amostras **sem CPF** em `/srv/dados/amostras/` (volume `portal_web_dados`): campos com "CPF" no nome removidos e qualquer sequência no formato de CPF (inclusive mascarada `000.XXX.XXX-00`) trocada por `[removido]`; conferido: nenhuma amostra com CPF.

| Endpoint (ano 2026, até 06/11) | HTTP | Registros | Campos principais |
|---|---|---|---|
| Fiorilli Receitas `ReceitaOrcamentaria` | 200 | 244 | CODIGO, NOME, PREVISAO_INICIAL/ATUALIZADA, ARRECADADO_TOTAL (receitas correntes 2026: R$ 26.574.852,37) |
| Fiorilli Receitas 2025 | 200 | 244 | idem — **tudo zerado** (confirma uso do TCESP para 2025) |
| Fiorilli `DespesasPorUnidade` | 200 | 22 | CODIGO, DESCRICAO, DOTACAO_ATUALIZADA, EMPENHADO, LIQUIDADO, PAGO |
| Fiorilli `DespesasGerais` (empenhos) | 200 | 4.735 | PKEMP, CODIGO, TPEM, DATAE, NOMEFOR, órgão/unidade/função/programa/ação, NATUREZA, FONGRUPO, LICIT, EMPENHADO, ANULADO, LIQUIDADO, PAGO, VINGRUPO_VINCODIGO, VINCODIGONOME (CPFFORMATADO descartado). Só responde com `UFParaFiltroCOVID=` (vazio) e `ApenasIDEmpenho=False`; sem eles: HTTP 500; com `UFParaFiltroCOVID=SP`: vazio |
| Fiorilli `Diarias` | 200 | 675 | NEMPG, DATA, VALOR, VALORANULADO, FAVORECIDO, CARGO, NOMEORGAO, NOMEUNIDADE, DESCRICAO |
| Fiorilli `DespesasRestosPagar` | 200 | 58 | CODIGO, DESCRICAO (credor), EMPENHADO, LIQUIDADO, PAGO |
| Fiorilli `DespesasporExigibilidade` tipo 1 / tipo 2 | 200 | 1.851 / 1.505 | TIPOLISTA (1 = até o limite do art. 75, II; 2 = acima), EMPENHO, FORNECEDOR, CGC, VADEM, VAPAG, VENCI, DTPAG, JUSTIFICATIVA, FONTE_NOME, UNIDADE_NOME, CONTRATO |
| Fiorilli `Licitacoes` | 200 | 786 | PROCLIC, LICIT (modalidade), DISCR (objeto), SITUACAO, DATAE, VALOR, CODTCE |
| Fiorilli `Contratos` | 200 | 133 | CODIGO, FORNECEDOR, OBJETO_COMPLETO, VALCON, DTASSI, VIGENI, VIGENF, MODALI, PROCLIC, EMPENHADO, LIQUIDADO |
| Fiorilli `Transf` | 200 | 11 | MES, ENTIDADE_PAGADORA/RECEBEDORA, PREVISTO, REPASSE, DEVOLUCAO, DTLAN (duodécimo da Câmara) |
| Fiorilli `EmendasImpositivasArt166A` | 200 | 2 | TIPOTRANSF, EMPENHADO, LIQUIDADO, PAGO — só totais de transferências estadual/federal, **não serve por emenda** |
| Fiorilli `CadEmendasImpositivas` (em `Transferencias/`) | 200 | 30 (29 municipais 2026) | NUMERO_EMENDA, ANO, AUTOR, OBJETO, RESUMO, VALOR_TOTAL, EMPENHADO, LIQUIDADO, PAGO, ESFERA_ORIGEM, ATO_NORMATIVO |
| Fiorilli `CadEmendasImpositivas` (em `Despesas/`) | 200 | 0 | página HTML (caminho errado) |
| Fiorilli `Servidores` (out/2026) | 200 | 159 | REGISTRO, NOME, NOME_SOCIAL, CARGO, VINCULO, DIVISAO/UNIDADE (lotação), DATAADMISSAO, PROVENTOS (CPF, DESCONTOS e líquido descartados) |
| Fiorilli detalhes por empenho (`intNumeroEmpenho`, `strTipoEmpenho`) | 200 | 1 cada | Detalhes (órgão, programa, ação, natureza, fonte, licitação, contrato), Empenhado, Liquidado, Pago e Pago com ordem de pagamento — datas e valores |
| PNCP `api/search` (município 3507209) | 200 | 50/página, total 1.460 | numero_controle_pncp, title, modalidade_licitacao_nome, situacao_nome, valor_global, data_publicacao_pncp, unidade_nome, item_url |
| Siconfi `extrato_entregas` 2026 | 200 | 26 | entregavel, periodo, status_relatorio, data_status, instituicao |
| Siconfi RREO Anexo 14 (2025, 6º bim.) | 200 | 46 | rotulo, conta, coluna, valor — **saúde 20,36%** (mín. 15%), **MDE 31,23%** (mín. 25%), FUNDEB 70%: 97,73% |
| Siconfi RREO Anexo 14 (2026, 4º bim.) | 200 | 33 | idem, mas sem as linhas de saúde/MDE neste período |
| Siconfi RGF Anexo 01 (2026, 2º quadr.) Legislativo / Executivo | 200 | 64 / 112 | despesa com pessoal × RCL |
| TCESP receitas 2025 (jan / dez) | 200 | 40 / 49 | mes, ds_fonte_recurso, ds_alinea, ds_subalinea, vl_arrecadacao |

### Emendas: listagem correta
- **Cadastro por emenda: `Transferencias/?Listagem=CadEmendasImpositivas`.** Traz as 29 emendas municipais de 2026 com autor, objeto, valor e empenhado/liquidado/pago **do cadastro** (total: R$ 408.240,00 indicados; R$ 5.985,00 pagos).
- **Execução pelos empenhos: `Despesas/?Listagem=DespesasGerais`**, linhas com `VINCODIGONOME = "Emenda Ver. <nome>"` (fonte 08). O código de vínculo `804.0NN` identifica o **vereador**, não a emenda. Hoje há 3 vereadores com execução e cada um tem só 1 emenda em execução, então a ligação é inequívoca: 12/2026 (empenho 111), 13/2026 (empenho 83) e 22/2026 (empenho 426). As datas de liquidação e pagamento vêm das consultas por número de empenho.
- `EmendasImpositivasArt166A`: só totais de transferências, descartada para emendas.
- Na leitura de hoje, o pago do cadastro **bate** com o pago dos empenhos nas emendas 12 e 13, que divergiam em 05/11. A conferência passará a ser recalculada a cada coleta.

✅ **Mapeamento aprovado pelo usuário em 2026-11-07.**

## Passos 2 a 7 — implementação (branch `fase-4`)
- Migrações: `004_plataforma_fontes.sql` (tabela `fontes` por órgão) e `005_orgao_transparencia.sql` (receitas, despesas_unidade, empenhos, licitacoes, contratos, servidores, diarias, transferencias, ordem_cronologica, restos_pagar, relatorios_fiscais; colunas novas em emendas). Idempotentes, aplicadas por `provision atualizar`, que também cadastra as fontes padrão.
- Coletores: `fiorilli.py` (11 bases + emendas), `pncp.py`, `siconfi.py` (RREO 14, RGF 01, entregas; atualiza a despesa com pessoal da Câmara), `tcesp.py` (receitas 2025 mês a mês), `numeros.py` ("Borá em números"), `comum.py` (1 req/s, timeout, novas tentativas, upsert, LGPD).
- Worker por fonte: Fiorilli de hora em hora das 7h às 19h, PNCP a cada 6 h, Siconfi diária, TCESP no dia 20 ou enquanto faltar 2025.
- Telas: `/transparencia` (central com cartões e data de cada base), `/transparencia/<base>` (filtros de ano, mês, unidade, credor e texto; paginação; totais; fonte e data de atualização; "Base legal:"; aviso quando a última coleta falhou), `.csv`/`.json`, API `/dados/<base>.json`, página `/dados-abertos`.
- Console: "Registro e coletas" com a situação de cada fonte e as falhas em destaque.
- Testes offline (`tests/teste_transparencia.py`) com as amostras e linhas sintéticas com CPF. Amostras completas do RGF Legislativo (64 linhas) e do RREO 14 (46 linhas) salvas para os testes.

## Passo 8 — Implantação (aprovada em 2026-11-07)
- Build ok. Testes em bancos descartáveis: `teste_fluxos` **ERROS: 0**; `teste_transparencia` **ERROS: 0** (1ª tentativa tinha limite de teste errado: 90 = 3 amostras × 30, corrigido).
- Backup → `up -d` → `provision atualizar` (fontes: 4 da Prefeitura, 2 da Câmara; migrações 004/005) → `worker uma-vez` (1 min 42 s).
- Resultado da 1ª coleta: Fiorilli 10/10 bases OK (receitas 244, despesas 22, empenhos 4.738, diárias 675, restos 58, ordem cronológica 3.356, licitações 786, contratos 133, transferências 11, servidores 159); Siconfi OK (RREO 14 de 2026/4º bim., RGF E 2026/2º quadr., RGF L); TCESP 2025 OK (571 linhas, 12 meses); Câmara: 29 emendas e 11 repasses. "Borá em números": receita R$ 22.565.789,79, empenhado R$ 22.424.024,18.
- ⚠️ **PNCP falhou**: a API derruba conexões (teste manual: das páginas 1, 2 e 5, só a 2 respondeu). Corrigido no código: 6 tentativas e aproveitamento das páginas já lidas (coleta parcial registrada).
- ⚠️ RREO de 2026/4º bim. vem sem as linhas de saúde/MDE: o coletor passa a guardar também o último período que as tem (2025, 6º bim.: saúde 20,36%, MDE 31,23%).

## Conferência de 3 registros por base contra a fonte oficial (2026-11-07)
Registros sorteados do portal público (`/dados/<base>.json`) comparados com nova consulta à fonte; empenhos conferidos na consulta de **detalhe** por número (independente da listagem).
| Base | Registros conferidos | Resultado |
|---|---|---|
| Receitas 2026 (Fiorilli) | 1311.01.1.3, 1114.51.1.2 (R$ 812,23), 1323.00 (R$ 19.457,95) | 3/3 OK |
| Receitas 2025 (TCESP) | fev/11210100 (R$ 317,46), fev/17215200, dez/17135100 (R$ 22.994,62) | 3/3 OK — a fonte tem duas linhas para fev/17215200 (R$ 3.278,56 e dedução −R$ 655,72); o portal mostra as duas |
| Despesas por unidade | 020201, 020502, 020803 (pago) | 3/3 OK |
| Empenhos | 4359/2026, 237/2026, 2904/2026 (valor e credor) | 3/3 OK |
| Diárias | 4514, 4192, 1920 | 3/3 OK |
| Restos a pagar | 2797, 6739, 5368 | 3/3 OK |
| Licitações (Fiorilli) | 000404/26, 000131/25, 000060/26 | 3/3 OK |
| Contratos | 0035/26, 0020/26, 0003/26 | 3/3 OK |
| Transferências | jan (2 lançamentos: R$ 25.000 + R$ 70.800 = R$ 95.800), out (R$ 95.800) | 3/3 OK (a conferência somou o mês) |
| Servidores | 2 nomes OK; **1 sem nome** | ❌ **defeito**: 103 de 159 sem nome (NOME_SOCIAL vem com espaço). Corrigido no código e no teste; precisa de rebuild + nova coleta |
| Ordem cronológica | 2006, 608, 92 (valor pago) | 3/3 OK |
| Relatórios fiscais (Siconfi) | RREO 2026/4 total, RGF 2026/2 vencimentos, ACS | 3/3 OK |
| Câmara: repasses | 3 meses, todos para a Câmara | 3/3 OK |
| Câmara: emendas | 22, 12, 13: pago no cadastro = pago nos empenhos (R$ 1.160, R$ 1.225, R$ 3.600) | 3/3 OK — a divergência de 05/11 nas 12 e 13 não existe mais na fonte |
| Licitações (PNCP) | — | não conferido: coleta falhou (fonte instável) |

## Correção e reimplantação (aprovada em 2026-11-07)
- Rebuild; testes: `teste_fluxos` **ERROS: 0**, `teste_transparencia` **ERROS: 0** (agora reproduz o nome social em branco).
- `up -d` + `worker uma-vez fiorilli pncp siconfi`: Fiorilli 10/10 OK; **PNCP parcial: 600 publicações (12 páginas), parou na 13ª por queda da API** — as próximas coletas (a cada 6 h) completam, sem apagar o que já entrou; Siconfi OK, com os mínimos de saúde/educação do 3º bimestre de 2026.
- Reconferência: **servidores 0 de 159 sem nome**; 3 sorteados (Neide Albertini, Mayra G. M. Nunes, Ricardo de B. Pereira): cargo e remuneração = fonte ✅. **PNCP** 3 sorteados (000273/2026, 000279/2026, 000483/2025) contra a consulta individual da API do PNCP: modalidade e situação ✅; o **valor não vem na busca** do PNCP (só na consulta individual) → coluna vazia (pendência).
- "Borá em números" no ar: receita R$ 22.565.789,79 · empenhado R$ 22.424.024,18 · pago R$ 19.999.531,48 · saúde 16,95% · educação 32,81% (RREO 3º bim. 2026).
- Produção: 16 páginas/exportações conferidas (200, < 0,2 s), nenhum CPF na tela, app sem erros, memória app 56 MiB / worker 42 MiB / db 100 MiB; demais sites da VPS 200.

## Pendências da Fase 4
1. PNCP: completar as 1.460 publicações (automático a cada 6 h) e trazer o valor estimado pela consulta individual de cada compra (~1 req/s).
2. Licitações em duas fontes (Fiorilli e PNCP) aparecem na mesma lista, marcadas pela fonte; ainda não há ligação entre o processo da Fiorilli e o número de controle do PNCP.
3. Emendas: se um vereador tiver mais de uma emenda em execução, o empenho fica "não atribuível" até a Prefeitura indicar a emenda (hoje nenhum caso).
4. Câmara: o portal atual dela não tem dados abertos (reCAPTCHA); despesas próprias da Câmara dependem de exportação do fornecedor (Pronim/Cidade360).
5. Coletores não incluídos nesta fase: CNES, IBGE SIDRA/Cidades, IEG-M, MDS (fora do ar), vacinação, YouTube.
6. Pendências da Fase 3 continuam (conferência em 375 px no celular, fotos oficiais, serviços reais).

## Como desfazer
- Fase 4: `git checkout fase-3 -- . && docker compose build app worker && docker compose up -d app worker` (as tabelas novas ficam sem uso; a tabela `fontes` pode ser desativada com `UPDATE fontes SET ativo=false`).
- Fase 3: tag `fase-2` (ver seção da Fase 3). Dumps dos bancos antes de cada implantação: `backups/*-2026-11-07.dump`.

## Onde parou
**Fases 3 e 4 concluídas e implantadas em 2026-11-07.** `main` com merge de `fase-4` e tag **`fase-4`**. Nenhuma ação em andamento.

---

# Fase 5 — Câmara completa (iniciada em 2026-11-07)

## Passo 0 — Conferência (só leitura)
`Docs/fase56.tgz` extraído (PEDIDO-FASE5, PEDIDO-FASE6, modelos/README). Fases 3 e 4 conferidas: tags `fase-3`/`fase-4`, `main` no merge da Fase 4; pmbora `/transparencia` 200 com "Atualizado em" e CSV/JSON; cmbora com "Próxima sessão", card do presidente 2×2 (`vcard pres`) e faixa 55/45 (`l55`/`l45`). Nada faltando.

## Implementação (branch `fase-5`)
- Migração `006_orgao_legislativo.sql`: Mesa por biênio (eleição, posse, ato), autoria estruturada, tramitação, documentos PDF, comissões (membros, reuniões, pareceres), pauta, votos nominais, contas do Prefeito, diárias da Câmara, transmissões, Tribuna Livre, opiniões, avaliações, histórico de importações.
- `app/legislativo.py`: numeração automática por tipo/ano; votação nominal com quórum simples/absoluta/2/3; Presidente só vota no desempate (maioria simples), computado nos quóruns qualificados; resultado atualiza tramitação e situação; estatísticas do vereador só de sessões publicadas; autoavaliação PNTP 20.1–20.11 (critérios do protótipo).
- `app/admin_leg.py` (painel): Legislaturas e Mesas, Proposições (autores, relator, tramitação, PDFs com descrição obrigatória), Comissões, Sessões (pauta → presença → votação → ata → publicação separada; presença e votos só no dia da sessão ou depois; votação publicada não muda), Contas do Prefeito (parecer TCESP, comissão, pauta com 2/3, decreto), Diárias (lançamento, importação, declaração "sem diárias"), Transmissões (canal, agenda, iniciar/encerrar, capítulos, legendas/Libras), Participação (Tribuna Livre, moderação de opiniões com detecção de dado pessoal/ofensa, avaliação por página), Importar dados antigos (CSV), Autoavaliação PNTP.
- `app/portal_leg.py` (portal): proposições com filtros e página com linha do tempo, documentos, pareceres, votações nominais e opiniões; sessões com pauta/presença/votação/ata/vídeo publicados; comissões; contas; transmissões com player youtube-nocookie; Tribuna Livre; "Avalie esta página"; PDFs em `/documento/`.
- Faixa "● Ao vivo" + aviso uma vez por dia em todos os portais com transmissão; módulo novo `audiencias` (opcional, Prefeitura).
- Base "Diárias e verbas dos vereadores" (`/transparencia/diarias-camara`, CSV/JSON).
- `app/importar.py` + `Docs/modelos/*.csv`: 9 modelos, simulação, relatório por linha, tudo ou nada, recusa CPF. CLI: `python -m app.importar MODELO arquivo.csv --orgao cm-bora [--gravar]`.
- Testes `tests/teste_legislativo.py`: legislatura e pessoas FICTÍCIAS (16ª, 2029–2032), data simulada 10/03/2029.

## Implantação (aprovada em 2026-11-07)
- Build; testes em bancos descartáveis: `teste_fluxos` **ERROS: 0**, `teste_transparencia` **ERROS: 0**, `teste_legislativo` **ERROS: 0** (antes: 1 erro do próprio teste — token da tela errada; 1 expectativa de votos calculada no momento errado; 1 falha real corrigida: o texto do parecer não aparecia na página de comissões).
- Backup → `up -d` → `provision atualizar` (migração 006 nos dois bancos).
- Conferência: 16 páginas novas e antigas 200 (< 0,25 s); Prefeitura `/transmissoes` 404 (módulo de audiências não contratado, correto); logs sem erro; demais sites da VPS 200.
- **Produção sem nenhum voto, presença, item de pauta, ata ou transmissão inventados** (todos 0): entram quando a Secretaria registrar ou importar.

## Autoavaliação PNTP real da Câmara (07/11/2026)
20.1 parcial (9 vereadores, 0 com foto e biografia) · 20.2 a 20.11 pendentes, exceto 20.4.
⚠️ O 20.4 aparecia **atendido** sem merecer: as 8 sessões importadas do portal antigo vieram marcadas "pauta publicada", mas sem o conteúdo aqui. **Corrigido** (só conta pauta com texto ou itens) e as proposições antigas passam a ter a autoria vinculada aos vereadores pelo nome exato. Commit no branch `fase-5`, **aguardando aprovação para rebuild → testes → reimplantação**.

## Reimplantação da correção (aprovada em 2026-11-07)
- Rebuild; 3 suítes **ERROS: 0**; backup → `up -d` → `provision atualizar`: **40 proposições antigas com autoria vinculada** (41 vínculos, todos a vereadores cadastrados, pelo nome exato).
- PNTP real da Câmara agora: **20.1 parcial; 20.2 a 20.11 pendentes** (20.4: 0 de 8 sessões com pauta no portal). Logs sem erro; domínios 200.

## Pendências da Fase 5
1. Câmara: fotos oficiais e biografias (20.1), cadastro das comissões e membros (20.5), e passar a registrar pauta, presença, votação nominal e ata de cada sessão (20.4, 20.6, 20.7) — o painel está pronto.
2. Importar o histórico (proposições, tramitação, sessões, presenças, votos) a partir da exportação do fornecedor (Pronim/Cidade360) com os modelos de `Docs/modelos/`.
3. Cadastrar o canal oficial do YouTube e vincular as gravações às sessões (20.9); lançar ou declarar diárias (20.10); cadastrar o julgamento das contas (20.8).
4. Prefeitura: contratar/ligar o módulo `audiencias` no console se quiser transmitir audiências.

## Como desfazer a Fase 5
`git checkout fase-4 -- . && docker compose build app worker && docker compose up -d app worker` (as tabelas da migração 006 ficam sem uso). Dumps antes da implantação: `backups/*-2026-11-07.dump`.

## Onde parou
**Fase 5 concluída e implantada em 2026-11-07**; `main` com merge de `fase-5` e tag **`fase-5`**. Aguardando o "ok" do usuário para a Fase 6 (modo teste).

---

# Fase 6 — Diário assinado, remessa da Câmara e login gov.br (MODO TESTE, iniciada em 2026-11-07)

## Implementação (branch `fase-6`)
- **Assinatura** (`app/assinatura.py`, pyHanko 0.37.0): PAdES com carimbo do tempo RFC 3161 e LTV quando a cadeia permite; provedores **A1** (PKCS#12 em `segredos/a1`, senha em variável do .env indicada na designação), **nuvem** (interface pronta; sem endpoint inventado — falta o provedor fornecer API/credenciais), **A3** (download do PDF, assinatura no computador do signatário, upload validado: preserva o documento, exatamente 1 assinatura nova, todas íntegras, signatário designado); **MODO TESTE** com AC raiz, signatários e ACT de TESTE gerados localmente (`python -m app.assinatura gerar-teste`) e marca “SEM VALOR OFICIAL — TESTE”.
- **Diário** (`app/diario.py`, `app/diario_servico.py`): capa (Lei 910, art. 6º), página de cada ato, PDF/A-2b (Ghostscript) antes de assinar, assinaturas por caderno (Executivo, Legislativo, final), publicação só com edição totalmente assinada, edição de teste nunca oficial; calendário (feriado/sem expediente sem edição; ponto facultativo é dia útil), corte das 16h, edição “sem atos” automática às 16h (assinada por A1 ou teste), alerta às 16h30, publicação às 17h, extra com letra, retificação apontando o ato original, invalidação por ato do Prefeito com comunicado e prorrogação de prazos; verificação pública com signatários, carimbo, SHA-256 e link ao validar.iti.gov.br.
- **Remessa Câmara → Prefeitura** (`app/remessa.py`): API interna com token por par de órgãos (banco de controle), assinatura HMAC, janela de 5 min e registro; retorno com situação, número da edição e página. A Câmara não acessa o banco da Prefeitura.
- **Acesso** (`app/acesso.py`): segundo fator TOTP obrigatório (painéis e console) com QR code e 10 códigos de recuperação (só hash); segredo cifrado (Fernet); bloqueio após 5 falhas (15 min) por conta e por origem; sessão expira após 30 min sem uso; Login Único gov.br (OIDC + PKCE, id_token validado pela JWKS, nível prata/ouro) com vínculo pelo HMAC do CPF + 2 últimos dígitos (CPF completo nunca gravado); cabeçalhos CSP (`frame-ancestors 'none'`), X-Frame-Options, Referrer-Policy, Permissions-Policy, no-store nos painéis.
- Migrações `007_orgao_diario_seguranca.sql` e `008_plataforma_seguranca.sql`.
- Testes: suítes anteriores adaptadas ao 2º fator (`tests/apoio.py`) e nova `tests/teste_diario_seguranca.py`.

## Implantação (aprovada em 2026-11-07)
- Build (pyHanko 0.37.0, pyhanko-certvalidator 0.32.1, qrcode 8.2, requests 2.32.3, Ghostscript 10.05.1).
- Testes em bancos descartáveis: **4 suítes ERROS: 0** (`teste_diario_seguranca`, `teste_fluxos`, `teste_transparencia`, `teste_legislativo`). Falhas reais encontradas e corrigidas antes: (1) assinatura chamada dentro do laço de eventos (pyHanko usa `asyncio.run`) → movida para thread; (2) `no-store` dos painéis não saía (caminho reescrito pelo roteador) → corrigido; (3) arquivos da cadeia de teste saíam 644 → 600 e teste passou a verificar.
- `segredos/` criada (700, dono 1001; `a1/`, `icp/`, `act/`, `teste/`), cadeia de TESTE gerada (arquivos 600), montada **só leitura** nos containers (conferido: escrita recusada).
- `.env` (600): acrescentadas sem exibir valores `DIARIO_MODO=teste`, `TOTP_CHAVE`, `CPF_HMAC_CHAVE` (gerados) e, em branco para o órgão, `ACT_URL`, `ACT_USUARIO`, `ACT_SENHA`, `GOVBR_CLIENT_ID`, `GOVBR_CLIENT_SECRET`, `GOVBR_AMBIENTE=staging`.
- Backup → `up -d` → `provision atualizar`: migrações 007/008 e 1 integração Câmara → Prefeitura (token no banco de controle).
- Conferência em produção: domínios 200; `/admin/2fa` sem login → volta ao login; `/admin/govbr` 404 (sem credenciais, correto); CSP com `frame-ancestors 'none'`, X-Frame-Options DENY, `no-store` no painel; cadeia de teste carregando; logs sem erro; demais sites 200; **0 edições do Diário em produção**.
- ⚠️ Achado na conferência: em modo teste, o worker geraria a edição “sem atos” a partir de segunda (16h) e gastaria a numeração oficial com edições de teste. **Corrigido no código** (`DIARIO_AUTOMATICO_TESTE=0` por padrão + comando `limpar-teste`), **aguardando reimplantação** (precisa ser antes de segunda, 09/11, 16h).

## Variáveis do .env que o órgão (você) preenche
- `A1_SENHA_<NOME>` — senha de cada certificado A1 (uma variável por signatário; o nome é informado na designação).
- `ACT_URL`, `ACT_USUARIO`, `ACT_SENHA` — dados do contrato com a ACT.
- `GOVBR_CLIENT_ID`, `GOVBR_CLIENT_SECRET`, `GOVBR_AMBIENTE` (staging → producao), opcional `GOVBR_NIVEL_MINIMO` (prata|ouro).
- `DIARIO_MODO=oficial` — só depois de certificado, AC Raiz e ACT prontos.
- Já preenchidas (não alterar): `TOTP_CHAVE`, `CPF_HMAC_CHAVE`.
Comando para editar na VPS: `nano /opt/portal_web/.env` (depois `docker compose up -d app worker`).

## O que o órgão precisa providenciar para sair do modo teste
1. Certificado ICP-Brasil **A1** do responsável pela edição (assinatura final automática) e certificados dos signatários dos cadernos (A1, em nuvem ou A3/token).
2. **Contrato com uma ACT credenciada** (ex.: Serpro, Prodesp) com URL RFC 3161 e credenciais.
3. **Atos de designação** dos signatários (Prefeito e Presidente da Câmara, ou servidores designados) e do setor responsável pela edição.
4. **Solicitação de integração ao Login Único gov.br** com as 3 URLs de retorno (README, Fase 6).
5. AC Raiz ICP-Brasil em `segredos/icp/` (download no ITI) e, se usar certificado em nuvem, a API e as credenciais do provedor.

## Pendências da Fase 6
- Reimplantar a correção da rotina automática em modo teste (antes de 09/11, 16h).
- Login: na próxima entrada, os administradores da Prefeitura, da Câmara e o gestor cadastram o autenticador e guardam os códigos de recuperação.
- Conformidade PDF/A-2b não validada com veraPDF (não instalado); a conversão é feita pelo Ghostscript com perfil sRGB e metadados PDF/A.
- Integração real com ACT, certificado em nuvem e gov.br só testável com os contratos (o fluxo gov.br foi testado com servidor simulado).

## Como desfazer a Fase 6
`git checkout fase-5 -- . && docker compose build app worker && docker compose up -d app worker` (tabelas das migrações 007/008 ficam sem uso; `segredos/` pode ser mantida). Dumps de antes: `backups/*-2026-11-07.dump`.

## Onde parou
**Fase 6 concluída em MODO TESTE (07/11/2026).** Correção da rotina automática reimplantada (backup antes; 4 suítes com ERROS: 0 na imagem nova): em modo teste o worker não cria/publica edições sozinho (`DIARIO_AUTOMATICO_TESTE=0`); produção com 0 edições do Diário em pm-bora e cm-bora; branch `fase-6` mesclada em `main` com tag `fase-6`.

Para passar a OFICIAL falta (com o órgão): certificados A1/A3 ICP-Brasil reais em `segredos/a1` e raízes em `segredos/icp`, contrato com ACT (preencher `ACT_*`), credenciais gov.br (`GOVBR_CLIENT_ID`/`GOVBR_CLIENT_SECRET`), lei municipal do Diário e designações; depois `DIARIO_MODO=oficial` e `python -m app.diario_servico limpar-teste` — cada passo com aprovação.

## Fase 7 — Painel de indicadores (módulo "bi")

### ETAPA 0 — Descoberta (07/11/2026, só leitura, a partir da VPS)
- Fase 6 conferida: tag `fase-6` contida em `main`. **`Docs/fase7.tgz` não existe na VPS**; `Docs/PEDIDO-FASE7.md` e as referências (FONTES-DADOS.md de 05/11, protótipos) já estavam presentes e foram usados.
- Respondem: Fiorilli (receitas/despesas 2026 até 06/11), PNCP (falhou na 1ª tentativa, respondeu na 2ª), TCESP receitas (último mês com dados: set/2026; out/2026 vazio), Siconfi RREO Anexo 14 (último com saúde/MDE/FUNDEB: 2026 3º bim; 1º, 2º e 4º bim. vêm sem essas linhas), CNES (2 estabelecimentos), SIDRA 2612/2654 (até 2024), SIDRA 6449 (até 2021), IBGE agregados v3 (população estimada 2026, Censo 2022, PIB até 2023), IBGE pesquisas v1 (PIB per capita, IDEB 40, CEMPRE 19 até 2024, Censo 2022 alfabetização e esgotamento).
- Não respondem / bloqueados: TCESP IEG-M Pentaho (401 — exige autenticação, não contornado), MDS MI Social (302 para aviso de manutenção), INEP download.inep.gov.br (conexão TLS encerrada pelo servidor a partir da VPS — não contornado), QEdu (robots.txt 403 — descartado).
- Vacinação PNI: responde, mas devolve microdados individuais e sem filtro por município → mantém desligado; a amostra de 1 registro foi apagada na hora.
- e-SIC/Ouvidoria do portal: tabela `esic` (tipo pedido/manifestação) com 0 registros em pm-bora e cm-bora.
- Arquivos temporários da descoberta apagados. Lista de fontes **aprovada pelo usuário em 07/11/2026** ("Aprovo a lista").

### Implementação (branch `fase-7`, 07/11/2026)
- **Migrações** `009_plataforma_indicadores` (fontes novas `ibge`, `cnes`, `mds`, `pni`, `painel`; tabela `indicadores_publicos` por código IBGE, para servir a outros municípios) e `010_orgao_indicadores` (`indicadores` = catálogo; `indicador_valores` = série com período, data de referência, valor, nota, parcial, origem coletor/manual, usuário e motivo; `indicador_historico`). Idempotentes, via `provision atualizar`.
- **Catálogo** (`app/painel.py`): 42 indicadores em 6 áreas, sendo 8 do IEG-M (resultado geral e 7 dimensões). Textos neutros (classe transparência). Até 4 destaques na página inicial (padrão: receita do ano, saúde 15%, educação 25%, população). O código atualiza fonte, link e unidade; texto explicativo, meta, visibilidade, ordem e destaque são do administrador e nunca são sobrescritos.
- **Coletores** (`app/coletores/indicadores.py`, no worker, só com o módulo "bi" ligado):
  - IBGE (população 6579 + Censo 4709, PIB per capita 38/47001, CEMPRE 19 pela última versão, Censo 2022 10101, IDEB 40, SIDRA 2612/2654): semanal.
  - CNES por tipo: semanal.
  - `painel` (receita/despesa Fiorilli, TCESP para anos fechados, PNCP, e-SIC/Ouvidoria e mínimos do Siconfi): a cada hora das 7h às 19h; o Siconfi, no máximo 1 vez por dia, e anos fechados só uma vez.
  - MDS e PNI ficam prontos e **desligados**.
- **Correção da Fase 4:** a busca do PNCP traz `valor_global` sempre vazio; o coletor agora grava o homologado ou, se não houver, o estimado.
- **Siconfi:** em 2022 e 2023 o Anexo 14 de Borá não traz as linhas dos mínimos, então esses anos ficam sem valor (nada inventado). Em 2026, o FUNDEB ainda não aparece em nenhum bimestre.
- **LGPD:**
  - Contagens de pessoas abaixo de 5 aparecem como "menos de 5" em telas, gráficos, CSV, JSON, ODS e API (valor vazio).
  - Percentual e prazo médio do e-SIC só são calculados com 5 ou mais pedidos respondidos.
  - Nunca nome de solicitante; nunca a lista de profissionais do CNES; vacinação desligada (microdados).
- **Portal:**
  - `/painel` com abas, cartões (número, unidade, referência, variação em texto, situação da meta em texto, mini gráfico decorativo, fonte e atualização, aviso "dado de <data>" se a última coleta falhou).
  - `/painel/<indicador>` com gráfico SVG gerado no servidor (paleta Okabe-Ito, rótulos em todas as barras, meta tracejada, barra tracejada para "menos de 5", `role=img` com título e descrição), tabela equivalente, ficha (fonte com link, periodicidade, referência, atualização) e "Base legal:".
  - Downloads CSV/JSON/ODS por indicador e do painel inteiro, também listados em `/dados-abertos`.
  - API pública `/painel/api/indicadores.json` e `/painel/api/<indicador>.json`; a Câmara deve ler por aqui, se precisar.
- **Página inicial:** o bloco "Indicadores em números" mostra os destaques do catálogo quando o módulo está ligado; sem o módulo, volta ao conteúdo da Fase 4.
- **Painel administrativo** `/admin/indicadores` (só perfil admin, só com "bi"):
  - situação da última coleta, ativar/ocultar, ordem e meta (exige base legal);
  - texto explicativo, recusado se tiver tom de propaganda;
  - destaque (máximo 4);
  - lançamento manual só para indicadores sem fonte automática (IEG-M e Saeb), com motivo obrigatório, histórico e auditoria; exclusão com motivo;
  - botão "Coletar agora".
- **Testes** (`tests/teste_painel.py`, respostas gravadas em `tests/fixtures/painel_respostas.json`, sem internet, banco de TESTE): coleta e série, falha mantendo o último valor com aviso, "menos de 5", lançamento manual com auditoria e histórico, CSV/JSON/ODS, módulo desligado esconde tudo, acessibilidade (gráfico com título/descrição e tabela equivalente). Resultado: **ERROS: 0**; as 4 suítes anteriores também com **ERROS: 0** (código novo montado na imagem atual, sem build).
- **Conferência só de leitura dos coletores contra as fontes reais** (sem gravar): população 2026 = 935; IDEB anos iniciais (municipal) 2025 = 6,6; saúde 2025 = 20,36%; MDE 2025 = 31,23%; FUNDEB 2025 = 97,73%; CNES = 2 estabelecimentos. Tudo bate com a ETAPA 0.

### Onde parou
Código pronto e testado na branch `fase-7` (sem build nem implantação). **Aguardando aprovação** para:
1. snapshot;
2. build;
3. backup e `up -d`;
4. `provision atualizar`;
5. ligar o módulo "bi" da Prefeitura no console;
6. primeira coleta real;
7. conferência de 5 indicadores com a fonte;
8. merge e tag `fase-7`.

### Implantação (07/11/2026, aprovada: "Aprovo os 6 passos" + "Snapshot ok")
- Build feito; as 5 suítes com a imagem nova deram ERROS: 0. Backup feito, `up -d` de app e worker (app saudável) e `provision atualizar` (42 indicadores e 5 fontes do painel em pm-bora; migração 010 também no banco da Câmara, sem catálogo).
- Módulo "bi" contratado para pm-bora (UPDATE em `orgao_modulos` + registro em `log_console`). `/painel` responde 200.
- Primeira coleta: CNES ok (2), IBGE ok (67 valores de 11 indicadores), Siconfi ok (11 valores), dados próprios ok.
- **Problema encontrado:** o PNCP derrubou a conexão nas páginas 7 e 11, então a coleta foi parcial. Os registros de 2025 no banco vão só de 07/08 a 18/12/2025, mas o painel publicou 2025 como "ano completo" (184 contratações). Decisão do usuário: "Aprovo os dois".
- **Correção (aprovada):**
  - Os 3 indicadores de contratações foram ocultados de imediato.
  - Código: um ano do PNCP só é publicado se o banco já tem publicações do ano anterior (a busca vem da mais recente para a mais antiga), e valores de anos incompletos são apagados. Há teste novo para isso.
  - As 5 suítes deram ERROS: 0. Depois: build, backup, `up -d` e a coleta do painel.
  - Hoje o painel publica só 2026 (466 contratações, parcial, até 07/11). Os 3 indicadores voltaram a ficar visíveis.
  - Pendente: o PNCP derruba a conexão por volta da página 7 a 11. Os anos anteriores entram quando uma coleta de 6 em 6 horas conseguir ler mais páginas. Uma melhoria futura é retomar a paginação de onde parou.
- **Conferência de 5 indicadores no domínio × fonte original** (07/11/2026, 13h54 de Brasília; valor do domínio lido em `/painel/api/<indicador>.json`, valor da fonte lido direto da API oficial):

| Indicador | Domínio (pmbora.conectatech.tech) | Fonte original | Resposta da fonte | Confere |
|---|---|---|---|---|
| População estimada 2026 | 935 | IBGE agregados v3, tabela 6579, variável 9324, N6[3507209] | `{'2026': '935'}` | sim |
| PIB per capita 2023 | R$ 133.365,32 | IBGE pesquisas v1, 38/47001/3507209 | `{'2023': '133365.32'}` | sim |
| IDEB anos iniciais, rede municipal, 2025 | 6,6 | IBGE pesquisas v1, 40/78188/3507209 (INEP) | `{'2025': '6.6'}` | sim |
| Aplicação em saúde 2025 | 20,36% | Siconfi RREO 2025, 6º bimestre, Anexo 14, id_ente 3507209 | "% Aplicado Até o Bimestre" = 20.36 | sim |
| Estabelecimentos de saúde (nov/2026) | 2 | CNES, `estabelecimentos?codigo_municipio=350720` | 2 (tipos 2 e 68) | sim |

- Verificação final:
  - pmbora: `/`, `/painel`, `/painel/saude_minimo`, `/dados-abertos`, download ODS e `/admin/login` respondem 200; a página inicial mostra o bloco de destaques.
  - cmbora responde 200, e `/painel` da Câmara responde 404 (sem painel próprio, como pedido).
  - Worker sem erros; demais sites da VPS no ar.

### Onde parou
Fase 7 concluída (07/11/2026): implantada, conferida, `fase-7` mesclada em `main` com tag `fase-7` (aprovado: "Aprovo o merge"). Pendências fora do código: PNCP instável (anos anteriores entram quando uma coleta ler mais páginas), MDS fora do ar (ligar a fonte `mds` quando voltar), IEG-M e Saeb por lançamento manual, `Docs/fase7.tgz` nunca chegou à VPS.

## Fase 7 — fontes IEG-M e Saeb/IDEB (branch `fase-7-fontes`)

### Revisão (07/11/2026, só leitura)
- IEG-M (Pentaho do TCESP): 401 `Basic realm="Pentaho Realm"` nos anos-base 2021 a 2024, também com User-Agent de navegador + Referer. O endereço público `iegm.tce.sp.gov.br` redireciona para o painel com credencial anônima publicada pelo próprio Tribunal; não foi usada.
- INEP: planilhas oficiais `https://download.inep.gov.br/ideb/resultados/divulgacao_{anos_iniciais|anos_finais|ensino_medio}_municipios_{ANO}.zip` (edição 2025 publicada em 05/08/2026). O servidor não envia o certificado intermediário "RNP ICPEdu GR46 OV TLS CA 2025" (GlobalSign); com ele (obtido do endereço oficial AIA do próprio certificado e conferido contra a raiz GlobalSign R46), a verificação TLS passa normalmente. Linhas de Borá conferidas (IDEB igual ao do IBGE).

### Decisões do usuário (07/11/2026)
- **IEG-M: o usuário (DTIC da Prefeitura de Borá) AUTORIZOU, por decisão própria em 07/11/2026, o uso do usuário/senha anônimos publicados pelo TCESP no redirecionamento de iegm.tce.sp.gov.br.** O Claude não lê, não copia e não mostra essa credencial: variáveis `IEGM_USUARIO` e `IEGM_SENHA` no `.env.example` (vazias); o próprio usuário preenche no `.env` da VPS. Sem elas, a coleta fica desligada sem erro.
- IEG-M com modo de atualização automático (acesso anônimo do TCESP) ou manual em /admin/indicadores, com auditoria; lançamento manual como reserva.
- Saeb/IDEB pelas planilhas do INEP: 3 etapas; cartão pela rede Pública com o nome da rede responsável; Matemática e Língua Portuguesa como indicadores; rendimento na página do indicador; metas projetadas (até 2021) só como referência histórica no gráfico; ND = "não divulgado pelo INEP", nunca zero; certificado intermediário em `deploy/certs/` com aviso 60 dias antes do vencimento.

### Implementação (branch `fase-7-fontes`, 07/11/2026)
- **INEP (fonte `inep`, verificada a cada 30 dias):**
  - Baixa a edição mais recente de cada etapa (anos iniciais, anos finais, ensino médio); a planilha traz a série inteira.
  - Filtra o código IBGE do órgão (nada fixo de Borá) e grava em `indicadores_publicos`.
  - Arquivo com a mesma data de modificação não é baixado de novo.
  - Leitura do `.xlsx` em fluxo (`app/coletores/planilha.py`), sem biblioteca nova: pico de 91 MB no container com limite de 256 MB.
  - O servidor do INEP derruba conexões às vezes: 4 tentativas com espera.
- **Indicadores do INEP:**
  - IDEB, Saeb de Matemática e Saeb de Língua Portuguesa por etapa, da rede **Pública**.
  - Cada valor diz a rede responsável: anos iniciais = "rede municipal (responsabilidade da Prefeitura)"; anos finais e ensino médio = "rede estadual (responsabilidade do Governo do Estado)".
  - O rendimento (P) fica na página do IDEB (coluna da tabela e downloads), sem cartão próprio.
  - As metas projetadas do INEP (até 2021) aparecem só como referência histórica no gráfico (losangos verdes com legenda), nunca como meta atual.
  - "ND" e "-" viram "não divulgado pelo INEP": nunca zero; no gráfico, sem barra.
  - Os indicadores de IDEB que vinham do IBGE (`edu_ideb_*_mun/est`) e o `edu_saeb` manual foram **retirados**: ficam ocultos, sem coletor e com a série guardada.
- **Certificado:** `deploy/certs/rnp-icpedu-gr46-ov-tls-ca-2025.pem`, válido até **19/11/2030**, com origem e SHA-256 em `deploy/certs/LEIAME.md`.
  - Ele é usado junto com as raízes do certifi: a verificação TLS e a do nome continuam ligadas.
  - Aviso no painel administrativo e na mensagem da coleta 60 dias antes do vencimento.
- **IEG-M (fonte `iegm`, verificada a cada 30 dias):**
  - Consulta `faixaTodosMunicipiosPeriodo` por ano-base (2014 até o ano anterior), com Basic auth usando `IEGM_USUARIO` e `IEGM_SENHA` do `.env`.
  - Sem credencial ou com o IEG-M em modo manual, não consulta e não registra erro.
  - As colunas são mapeadas por `metadata[].colName` (tabela larga ou longa), com filtro pelo código IBGE. O mapeamento pode ser fixado no parâmetro `colunas` da fonte.
  - Se as colunas não forem reconhecidas, a coleta falha com a lista dos **nomes** das colunas recebidas, sem valores e sem credencial.
  - Grava a faixa (texto) e a nota (valor) do resultado geral e das 7 dimensões, por edição: período = ano-base, nota "edição N+1".
  - Falha: mantém o último valor válido, mostra o aviso "dado de <data>" no portal e registra a coleta com falha no console.
- **Admin:**
  - No IEG-M: "Modo de atualização: automático (acesso anônimo do TCESP) / manual", com a explicação de que a consulta não tem documentação oficial e pode mudar sem aviso. A troca vale para os 8 indicadores e fica na auditoria e no histórico.
  - Mostra se a credencial está preenchida (sem mostrar o valor), a situação da última coleta e o botão "Coletar agora" da fonte.
  - Lançamento manual de reserva no IEG-M e nos indicadores do INEP; a coleta nunca sobrescreve um período lançado à mão.
- **Testes:** `tests/teste_painel_fontes.py`, com planilhas reduzidas no formato real do INEP e respostas do CDA com **valores fictícios**, sem internet. ERROS: 0, e as outras 6 suítes também deram ERROS: 0.
- **Ressalva:** os nomes reais das colunas do CDA do IEG-M só serão confirmados na primeira coleta com a credencial preenchida.

### Onde parou
Código pronto e testado na branch `fase-7-fontes`, ainda não implantado. Aguardando aprovação para:
1. build;
2. testes com a imagem nova;
3. backup e `up -d`;
4. `provision atualizar`;
5. coleta do INEP.

Depois disso, o usuário preenche `IEGM_USUARIO` e `IEGM_SENHA` no `.env` da VPS. Em seguida vêm: `up -d` para carregar o `.env`, IEG-M em modo automático, primeira coleta e conferência das colunas.

### Implantação (07/11/2026, aprovada: "Aprovo os 5 passos")
- Build; 6 suítes com a imagem nova: ERROS: 0. Backup; `up -d` de app e worker (saudáveis); `provision atualizar`: migração 011, 9 indicadores novos e as fontes `inep` e `iegm`; os 6 indicadores antigos foram retirados (ocultos, sem coletor; `/painel/edu_ideb_ai_mun` responde 404).
- Coleta do INEP (edição 2025, 3 etapas, worker com 47 MB): anos iniciais com 30 valores (redes Municipal e Pública), anos finais com 21 (Estadual e Pública), ensino médio com 15 (Estadual e Pública).
- Conferência no domínio (`/painel/api/...`) com as linhas da planilha do INEP mostradas antes:

| Indicador | No portal | Na planilha |
|---|---|---|
| IDEB anos iniciais 2025 | 6,6 | 6.6 |
| Saeb Matemática, anos iniciais 2025 | 240,82 | 240.82 |
| IDEB anos finais 2025 | 5,3 | 5.3 |
| Saeb Língua Portuguesa, anos finais 2025 | 267,26 | 267.26 |
| IDEB ensino médio 2025 | "não divulgado pelo INEP" | "-" |

  Rendimento e meta projetada aparecem na tabela e nos downloads; a rede responsável é mostrada nos cartões; "não divulgado" no gráfico, sem barra.

### Onde parou
INEP no ar e conferido. **Aguardando o usuário preencher `IEGM_USUARIO` e `IEGM_SENHA` no `.env` da VPS.** Depois, com aprovação:
1. `up -d` para carregar o `.env`;
2. IEG-M em modo automático;
3. primeira coleta e conferência das colunas;
4. merge de `fase-7-fontes` e tag;
5. ETAPA 1 do `Docs/PEDIDO-FASE7-LAYOUT.md`.

### Mudança pedida pelo usuário (07/11/2026): credencial do IEG-M pelo console, não pelo .env
- **Console → Integrações → Credenciais de fontes**, só para o gestor da plataforma; o domínio do órgão responde 404 e o console sem login redireciona.
  - Por fonte, começando pelo `iegm`: usuário e senha só de gravação. A tela mostra "configurada em <data> por <usuário>", com os botões Trocar, Apagar e "Testar conexão".
  - O teste mostra só o código HTTP e se veio JSON válido; em erro, só o tipo do erro.
- **Gravação:** tabela `credenciais_fontes` (migração 012), cifrada com Fernet usando `CHAVE_CREDENCIAIS` do `.env`. Sem a chave, o cadastro fica desligado; com chave errada, a credencial aparece como "ilegível: recadastre".
- **Ordem de leitura no coletor:** console, depois reserva `IEGM_USUARIO`/`IEGM_SENHA` do `.env`, depois nenhuma (desligado, sem erro).
- **Admin do órgão:** continua só "automático/manual". Em automático sem credencial, aparece "aguardando configuração da plataforma" na tela do IEG-M e na lista.
- **Auditoria:** cadastrar, trocar, apagar e testar vão para o `log_console`, sem valores. O teste confere que nenhum valor aparece em `log_console`, `coletas`, `auditoria`, `indicador_historico`, no resultado do teste nem na saída do processo.
- **Backup:** `deploy/backup.sh` passa a copiar o `.env` (com `CHAVE_CREDENCIAIS`) para `backups/env-AAAA-MM-DD`, com permissão 600 e retenção de 14 dias. O README avisa que perder a chave obriga a recadastrar.
- **Testes:** `teste_painel_fontes` e as outras 5 suítes deram ERROS: 0 (código montado na imagem atual).

### Onde parou
Aguardando aprovação para:
1. build;
2. 6 suítes com a imagem nova;
3. backup;
4. gerar `CHAVE_CREDENCIAIS` direto no `.env`, sem exibir;
5. `up -d`;
6. `provision atualizar` (migração 012).

Depois, o usuário cadastra a credencial pela tela. Em seguida vêm: modo automático do IEG-M, primeira coleta, merge e tag, e a ETAPA 1 do layout.

### Implantação das credenciais (07/11/2026, aprovada: "Aprovo os 6 passos")
- Build feito; as 6 suítes com a imagem nova deram ERROS: 0; backup feito (agora inclui `backups/env-2026-11-07`, permissão 600).
- `CHAVE_CREDENCIAIS` gerada direto no `.env`, sem exibir: 1 linha, `.env` com permissão 600 e dono root. A cópia do `.env` no backup de hoje foi atualizada para conter a chave.
- `up -d` de app e worker (saudáveis; a chave carregou e é válida); `provision atualizar` aplicou a migração 012 (`credenciais_fontes` vazia).
- Verificação: `gestao.../credenciais` sem login redireciona para `/login`; `pmbora.../credenciais` responde 404; `/painel` responde 200.

### Onde parou
**Aguardando o usuário cadastrar a credencial do IEG-M** em gestao.conectatech.tech → Integrações → Credenciais de fontes. Depois, com aprovação: modo automático do IEG-M, primeira coleta e conferência das colunas, merge de `fase-7-fontes` e tag, e ETAPA 1 do layout.

### Incidente: IEG-M com o resultado geral trocado pela dimensão de TI (07/11/2026)
- **O que houve:** na primeira coleta real (15h13), a consulta do TCESP veio com 12 colunas: `exercicio_ref, ano_apuracao, codigo_municipio, nome, iegm, iplanejamento, ifiscal, ieduc, isaude, iamb, icidade, igov`.
  - O mapeamento não reconhecia `igov` como governança de TI e, sem regra, encaixou essa coluna como "resultado geral", sobrescrevendo a coluna `iegm`.
  - Ficaram publicados por cerca de 10 minutos: o resultado geral com a faixa de TI (ex.: "A" em 2024 em vez de "C+") e a dimensão de TI sem dado. As outras 6 dimensões estavam corretas.
- **Contenção (aprovada: "Aprovo os 4 passos"):** os 8 indicadores foram ocultados.
  - Conferido que sumiram de `/painel` (todas as abas), da página inicial, dos downloads CSV/JSON/ODS (do painel inteiro e de cada indicador: 404), de `/dados-abertos` e da API pública (lista e por indicador: 404), também sem o parâmetro anti-cache.
  - Não há cache no proxy (sem `proxy_cache` no nginx); só o navegador guarda a API e os downloads por até 5 minutos.
- **Correção do código:**
  - Só nomes conhecidos são aceitos: `iegm` = geral, `ieduc`, `isaude`, `iplanejamento`, `ifiscal`, `iamb`, `icidade`, `igov` = TI.
  - As colunas de identificação (`exercicio_ref`, `ano_apuracao`, `codigo_municipio`, `nome`) ficam fora do mapeamento.
  - Coluna desconhecida é ignorada e aparece como "AVISO: colunas desconhecidas ignoradas" na coleta e no console; nunca é encaixada por falta de regra.
  - Duas colunas para o mesmo indicador fazem a coleta ser recusada sem gravar nada.
  - O rótulo vem da própria resposta: período = `exercicio_ref` (ano-base) e "edição `ano_apuracao`"; ano-base divergente ou edição repetida é recusado.
  - Teste com exatamente as 12 colunas reais (valores fictícios). As 6 suítes deram ERROS: 0; depois vieram build, backup e `up -d`.
- **Dados:** os valores errados (77 no órgão e 77 em `indicadores_publicos`) foram exportados para `backups/iegm-valores-errados-2026-11-07.csv` (permissão 600) e apagados. Não havia lançamento manual.
  - A nova coleta trouxe 88 valores: 11 edições × 8 indicadores, sem colunas ignoradas e sem edição repetida. O TCESP não envia nota numérica, só a faixa.
  - Os 8 indicadores receberam no histórico a nota "valores corrigidos em 07/11/2026 por erro de importação", e a correção foi registrada na auditoria.
- **Situação:** os indicadores continuam **ocultos** até o ok do usuário, depois da comparação com o painel do TCESP.
- **Reexibição (07/11/2026, ok do usuário: "Confere, reexibir"):** a série foi conferida pelo usuário com o painel do TCESP. Os 8 indicadores voltaram a ficar visíveis, com histórico e auditoria. API: resultado geral 2024 = C+ e i-Gov TI 2024 = A; o CSV do painel tem 88 linhas do IEG-M.
- `fase-7-fontes` mesclada em `main` com a tag `fase-7-fontes`.

### Onde parou
Fontes da Fase 7 concluídas: INEP e IEG-M no ar, credencial pelo console. Próximo passo: ETAPA 1 do `Docs/PEDIDO-FASE7-LAYOUT.md` (avaliação só leitura), numa branch própria.

## Fase 7 — layout do /painel (branch `fase-7-layout`)
### ETAPA 1 — Avaliação (07/11/2026, só leitura)
- **Capturas:** feitas com o Playwright 1.49, num container descartável da imagem `mcr.microsoft.com/playwright:v1.49.0-jammy`, que já existia na VPS. O `playwright-core` foi instalado só dentro desse container, que foi removido; nada foi instalado na VPS.
  - 14 capturas de página inteira (7 abas × 1280 px e 390 px) e 2 do foco das abas, em `Docs/avaliacao-painel/`, com as medidas em `medidas.json`.
- **Tabela comparativa:** está em `Docs/avaliacao-painel/AVALIACAO.md`.
  - **O que está igual:** fonte e cores, nenhuma rolagem horizontal em 390 px, aba guardada na URL.
  - **Divergências principais:**
    - abas em caixas em vez de pílulas, e sem o selo da data das finanças;
    - faltam os gráficos de finanças (mês a mês, para onde vai, de onde vem, execução);
    - as seções por tema estão em cartões genéricos;
    - o IEG-M está sem o bloco próprio e sem a distribuição dos municípios;
    - falta a lista "Ainda não disponíveis";
    - o foco amarelo tem contraste baixo sobre fundo branco.
- **Parado aguardando aprovação das correções** e de 5 decisões: cálculo por habitante, coletor mensal da Fiorilli, semântica das abas, comparação do IDEB com SP e Brasil, e novos dados agregados do CNES e do IEG-M.

### ETAPA 2 — Correção (07/11/2026, aprovada com as 5 decisões do usuário)
- **Abas e selo:** links com `aria-current`, em pílula (44 px, raio 999 px), `?tema=` (o `?aba=` antigo redireciona com 301). Selo "Finanças lidas do sistema contábil em <data/hora>" com a última coleta Fiorilli ok; o ponto pulsante desliga com `prefers-reduced-motion`.
- **Dinheiro público:**
  - KPIs no padrão do protótipo. Os valores por habitante mostram o ano da estimativa do IBGE e "cálculo do portal: valor oficial ÷ população estimada".
  - "Receita e despesa paga, mês a mês" (SVG + tabela) vem da nova fonte `financas` (Fiorilli por mês, diária de madrugada, tabela `fin_mensal`, migrações 013/014). A API devolve o movimento do período; janeiro + fevereiro = acumulado, conferido.
  - "Para onde vai o dinheiro" usa o agrupamento editável das unidades por área (`areas_unidades`): a sugestão é a função de governo predominante nos empenhos, e o administrador troca em /admin/indicadores, com auditoria.
  - "De onde vem o dinheiro": repasses 1700 + 2400 sobre a receita bruta, e as 5 maiores origens.
  - "Execução do orçamento": 3 barras e a linha do ritmo do ano.
  - Sem dado do ano, cada bloco não aparece.
- **Contratações:** barras por modalidade.
- **Saúde, Educação e Assistência social:** KPIs; mínimos legais com linha tracejada; CNES com nome, tipo e endereço (dado institucional, tabela compartilhada `dados_publicos/cnes_lista`); nascimentos e óbitos, com "menos de 5"; orçamento da área por unidade; benefícios com o aviso do MDS.
- **IDEB:** comparação com SP e Brasil só na mesma etapa e na rede pública, pelas planilhas `divulgacao_regioes_ufs_ideb_{ANO}` e `divulgacao_brasil_ideb_{ANO}` do INEP; sem linha equivalente, não aparece. Em 2025 a planilha de SP não tem rede pública no ensino médio, então essa comparação fica fora.
- **IEG-M:** faixa em destaque, dimensões, "Como os municípios paulistas ficaram" (contagem agregada por faixa em `dados_publicos/iegm_distribuicao`) e evolução em `details`.
- **Demais blocos:** "O município"; "Acesso à informação"; "Ainda não disponíveis", gerado do catálogo (indicadores visíveis sem dado, com o motivo).
- **Acessibilidade e datas:**
  - Foco em anel duplo (amarelo + escuro) no portal, no admin e no console; ESPEC-VISUAL.md atualizado.
  - O filtro de datas passa a converter para o horário local.
- **Testes:** `tests/teste_painel_layout.py` (dados fictícios) e as 6 suítes anteriores: todas com ERROS: 0.
- **Capturas "depois":**
  - Feitas numa prévia descartável: PostgreSQL de teste com cópia dos bancos atuais (`pg_dump`, só leitura), app com o código novo e as coletas novas rodando contra a cópia. A prévia foi desligada e a cópia apagada.
  - Arquivos em `Docs/avaliacao-painel/depois/` e, lado a lado com as atuais, em `Docs/avaliacao-painel/lado-a-lado/`.
  - Sem rolagem horizontal em 390 px; pílulas com 44 px.
  - O brasão quebrado aparece só na prévia: as imagens `.webp` são geradas no build.
- **Onde parou:** aguardando aprovação para implantar (build, testes, backup, `up -d`, `provision atualizar`, primeiras coletas `financas`, `cnes`, `inep` e `iegm`), merge e tag.

### Implantação do layout (07/11/2026, aprovada: "Aprovo os 6 passos")
- Build; as 7 suítes com a imagem nova deram ERROS: 0. Backup; `up -d` de app e worker (saudáveis). `provision atualizar` aplicou as migrações 013 e 014 e cadastrou a fonte `financas`, que herda `base` e `empresa` da `fiorilli`.
- **Primeiras coletas:**
  - `financas`: 11 meses de 2026 e 22 unidades no agrupamento por área.
  - `cnes`: lista com 2 estabelecimentos.
  - `iegm`: distribuição dos 644 municípios.
  - `inep`: comparação com UF e Brasil, ok.
- **Conferência no domínio:**
  - Todos os blocos presentes; o selo mostra "07/11/2026 19:05" (horário local).
  - `?aba=saude` redireciona com 301 para `?tema=saude`.
  - A **soma dos meses é igual ao acumulado**: receita R$ 22.565.789,79 e despesa paga R$ 19.999.531,48.
  - Comparação do IDEB: SP 6,5 e Brasil 6,1 (rede pública, anos iniciais, 2025). IEG-M: C+, a mesma faixa de 261 dos 644 municípios.
  - Capturas da página no ar em `Docs/avaliacao-painel/implantado/`: nenhuma rolagem horizontal em 390 px, pílulas com 44 px e selo em todas as abas.
- `fase-7-layout` mesclada em `main` com a tag `fase-7-layout`.

### Onde parou
Fase 7 (painel, fontes e layout) concluída e no ar. Pendências fora do código:
- PNCP instável: os anos anteriores entram quando uma coleta conseguir ler mais páginas.
- MDS fora do ar.
- Vacinação aguardando uma fonte estável.

## Fase 8 — ajustes do portal da Prefeitura (branch `fase-8`)
### Antes de implementar (09/11/2026, só leitura)
- Pedidos das Fases 8, 9 e 10 versionados.
- **`Docs/referencia/prototipos/Main.dc.html` não foi atualizado na VPS:** data 07/11 e conteúdo idêntico ao da Fase 2.
- **Capturas atuais:** em `Docs/avaliacao-fase8/antes/` (início, /painel, receitas e Diário; 1280 e 390 px).
- **Esboço da nova página inicial:** protótipo HTML local, com capturas em `Docs/avaliacao-fase8/esboco/`.
- **Inventário e proposta:** em `Docs/avaliacao-fase8/PROPOSTA.md`.
  - Destinos repetidos hoje no cabeçalho: `/transparencia`, `/diario` e `/acesso` (e-SIC = Fale conosco).
- **Parado aguardando aprovação** do esboço e de 7 decisões.
- **Revisão v2 (09/11/2026):**
  - **Recebido:** `Main.dc.html` atualizado e `PEDIDO-FASE8.md` revisado, com o cabeçalho novo e os itens G (Transmissões), H (VLibras, eMAG, DOSVOX, MOTRIX) e I. O item J citado pelo usuário **não está no arquivo**.
  - **Feito:** esboço refeito na ordem do protótipo, com as capturas da v1 guardadas. Diagnóstico das Transmissões: na Prefeitura falta o módulo contratado e o canal; na Câmara não há canal nem vídeos; não existe integração com a API do YouTube.
  - **Parado aguardando:** o item J e mais 3 decisões (Publicações oficiais, YouTube e módulo, VLibras na CSP).
- **Decisões recebidas (09/11/2026):** item I (Legislação) acrescentado ao pedido; "Aprovo os 3" — bloco Publicações oficiais, integração com o YouTube (chave no console, canal por órgão, ao vivo a cada 2 min só na janela da agenda, gravações uma vez por dia) e VLibras liberado na CSP.

### Implementação (09/11/2026, branch `fase-8`, sem tocar a VPS de produção)
- **Banco:** migração `015_orgao_fase8.sql` (menus, atalhos, comunicados, perfis do Conheça com fotos e vídeos, legislação e relações; campos novos em conteúdos, atos do Diário, indicadores e transmissões) e `016_plataforma_fontes_youtube.sql` (fonte `youtube`). Idempotentes.
- **A) Cabeçalho:** barra de acessibilidade (com Câmara/Prefeitura, Área restrita e botão Libras), barra institucional na cor primária e barra do portal, vindas da tabela `menus`. A tela **Menus e atalhos** recusa destino repetido entre barras. Menu do celular em painel com seções, foco preso e Esc. Faixa de aviso configurável. Itens com classe vedada somem no defeso.
- **B) Cartões de indicador:** título curto (até 32 caracteres, obrigatório no painel e travado no banco), valor + unidade, contexto; fonte e datas no ⓘ (toggletip acessível; painel inferior no celular; sem JS, link para a página do indicador).
- **C) Botões:** "ver mais" da página inicial viraram o componente `.btn` (primário/secundário, 44 px).
- **D) Conheça:** perfis `/conheca/<slug>` com galeria (ampliação em `<dialog>`, setas, Esc, foco devolvido) e vídeos por youtube-nocookie; `/conheca` com filtro e busca; texto alternativo obrigatório; foto com pessoas só publica com autorização registrada; até 3 destaques; categoria Eventos = publicidade. As 3 fotos atuais viram perfis com descrição vazia.
- **E) Comunicados:** tipos editáveis (notícia recusada aqui; tipos de comunicado recusados em Conteúdos); validade; até 5 na página inicial; `/comunicados` com filtros por tipo e ano. À direita, "Serviços mais acessados" (contagem mensal de acessos, sem dado pessoal).
- **F) Notícias:** destaque (16:9, data e hora "08/11/2026, 09h44", resumo), 3 secundárias, lista de 5 e botão; capa com alt obrigatório, ponto focal, data/hora e agendamento. Some no defeso sem deixar espaço.
- **G) Transmissões:** coletor `coletores/youtube.py` (2 unidades de cota por consulta; só dentro da janela da agenda ou com transmissão ao vivo; varredura diária registra só vídeos que foram transmissões — vídeo comum do canal não entra). Erros só com código HTTP: a chave nunca vai para log. Chave cadastrada no console (campo único "Chave da API"). ID do canal validado (UC…) e aviso "Configure o canal" no painel.
- **H) Acessibilidade:** VLibras em todas as páginas (liga/desliga no painel). Achado: `vlibras.gov.br/app` redireciona para a pasta oficial no jsDelivr (`cdn.jsdelivr.net/gh/spbgovbr-vlibras/…`), então a CSP libera **só esse caminho**, além de `*.vlibras.gov.br`. Página Acessibilidade com VLibras, NVDA, DOSVOX e MOTRIX (endereços conferidos: respondem 200).
- **I) Legislação:** `/legislacao` montada sozinha com os atos (Lei, Lei Complementar, Decreto, Decreto Legislativo, Portaria, Resolução) das edições **oficiais** publicadas do Diário — edição de teste não entra. Relações (altera/revoga/regulamenta) informadas no envio do ato definem a situação. Página do ato, CSV/JSON com base legal. Importação opcional do acervo antigo por planilha (`Docs/modelos/legislacao.csv`, com simulação, tudo ou nada). A Câmara lê pela API pública da Prefeitura. **Limitação:** a proposição da Câmara não tem campo "norma gerada", então o vínculo lei ↔ proposição não é feito (nada inventado); fica para quando houver o campo.
- **J) Testes:** `tests/teste_fase8.py` novo, tudo ok. Cobre:
  - barras sem destino repetido e recusa no painel;
  - `/acesso` → 301;
  - comunicado recusa notícia, e conteúdo recusa tipo de comunicado;
  - foto com pessoas sem autorização não publica;
  - ordem do bloco de notícias e defeso;
  - legislação (Diário oficial × teste, relações, filtros, CSV/JSON, importação, Câmara pela API);
  - YouTube com dados simulados;
  - VLibras e CSP.
  - Suítes existentes atualizadas onde a Fase 8 mudou o esperado (bloco de serviços, título curto obrigatório, canal UC…) e **todas passam**: fluxos, painel, painel_layout, painel_fontes, diario_seguranca, transparencia e legislativo.
- **Prévia (cópia dos bancos, nada na produção):** a migração rodou limpa sobre os dados reais. Itens criados na cópia:
  - Prefeitura: 15 itens de menu; as 3 fotos atuais viraram perfis.
  - Câmara: 14 itens de menu.
  - Nas duas: fonte `youtube`.
- **Verificações no navegador (`Docs/avaliacao-fase8/depois/verificacoes.json`):**
  - axe sem violações em 12 páginas;
  - teclado ok (menu do celular, ⓘ);
  - CSP sem violação com o VLibras carregado e aberto;
  - sem rolagem horizontal;
  - cartões com a mesma altura.
  - Relatório em `Docs/avaliacao-fase8/EMAG.md`. **Teste com NVDA real não feito:** o NVDA só roda no Windows; o roteiro está no arquivo.
- **Corrigido durante a verificação:**
  - `.ic`/`.info` dos cartões colidiam com o ícone SVG e o cartão de vereador; renomeados para `.icard`/`.ic-info`.
  - Listas dentro de `role="img"` no painel (herança da Fase 7).
  - Na Câmara (6 itens + nome longo), a busca caía para a 2ª linha; agora vira o item "Buscar", como no protótipo.
  - Relações da legislação: coluna `tipo` sobrescrita no JOIN.
- **Capturas antes × depois:** `Docs/avaliacao-fase8/comparacao.html`, com as páginas novas e os estados (menu aberto, ⓘ, VLibras, busca aberta).

### Onde parou (Fase 8)
Código pronto e testado no branch `fase-8`. **Nada foi aplicado na VPS de produção.** Aguardando:
1. Aprovação do deploy (backup, build, testes, up -d, `provision atualizar`).
2. Quem contrata o módulo "audiencias" para a Prefeitura.
3. O endereço do acervo antigo de legislação.
4. A chave da YouTube Data API cadastrada no console e os IDs dos canais.

### Implantação da Fase 8 (09/11/2026, aprovada: "Aprovo os 6 passos" + "Snapshot ok")
- Snapshot da VPS confirmado pelo usuário. Backup com `deploy/backup.sh`: 3 bancos, mídia e `.env` (permissão 600).
- Build de app e worker. As **8 suítes** com a imagem nova (sem montar código) deram ERROS: 0 / tudo ok.
- `up -d` de app e worker: app saudável. `provision atualizar` aplicou as migrações 015 e 016:
  - Prefeitura: 15 itens de menu e 3 perfis do Conheça (das fotos atuais, descrição vazia);
  - Câmara: 14 itens de menu;
  - fonte `youtube` nas duas (inativa na prática até haver chave e canal).
- **Conferência no domínio** (`Docs/avaliacao-fase8/implantado/`): mesmo resultado da prévia.
  - axe sem violações em 12 páginas;
  - teclado ok (menu do celular, ⓘ);
  - VLibras carregado sem violação de CSP;
  - sem rolagem horizontal e sem destino repetido entre as barras.
  - `/acesso` responde 301 para `/fale-conosco`; `/legislacao.json` responde 200; a Câmara lê `/legislacao`.
  - Logs de app e worker sem erro.
- `fase-8` mesclada em `main` com a tag `fase-8`.

### Pendências da Fase 8 (dependem do usuário)
- Quem contrata o módulo "audiencias" da Prefeitura.
- O endereço do acervo antigo de legislação (Painel → Menus e atalhos → Legislação).
- A chave da YouTube Data API (console → Credenciais de fontes) e os IDs dos canais (Painel → Transmissões).
- O teste com NVDA real (roteiro em `Docs/avaliacao-fase8/EMAG.md`).

## Fase 9 — painel administrativo (branch `fase-9`)
### Antes de implementar (09/11/2026)
- Capturas "antes" em `Docs/avaliacao-fase9/antes/`, feitas em ambiente de teste descartável (removido depois).
- Esboço em `Docs/avaliacao-fase9/esboco/` e proposta em `Docs/avaliacao-fase9/PROPOSTA.md`.
- **Diagnóstico da avaliação:** o envio é gravado; a mensagem de agradecimento fica fora de vista (topo × âncora no rodapé).
- **Parado aguardando** aprovação do esboço e 5 decisões.

### Implementação (09/11/2026, branch `fase-9`, nada aplicado na VPS)
- Aprovado: o esboço e as decisões (registradas em `avaliacao-fase9/PROPOSTA.md`): `nh3`; "esqueci a senha" via administrador; redes: links + YouTube/Meta com credencial; álbuns separados do Conheça; tabelas do painel no celular.
- **Migrações:** `017_orgao_fase9.sql` (avaliação com hash de IP e moderação; álbuns, fotos e categorias; HTML do editor em conteúdos, comunicados e perfis; cópia do texto nas versões) e `018_plataforma_consultas.sql` (amostras das respostas, testes de consulta, histórico de parâmetros, configuração do console). Fonte `redes` acrescentada à lista completa de fontes (009/011/014/016).
- **1) Mapa do layout:** cartão "Onde fica no portal" fixo ao lado da lista. Destaque nos dois sentidos, bloco desligado tracejado. Ordem e liga/desliga mudam o mapa antes de salvar, com um botão "Salvar". No celular vira o botão "Ver mapa do layout". Sem JS, cada botão salva na hora. A reordenação entre regiões é recusada no servidor.
- **2) Avaliação:** causa corrigida (a resposta aparece no próprio bloco; com JS, sem recarregar).
  - Cookie próprio `aval` (código da página + dia) com prazo configurável (padrão 30 dias).
  - Limite de 5 avaliações por hora por conexão, com IP guardado só como hash com sal diário e apagado em 2 dias.
  - Abas Por página, Por mês, Comentários (moderação) e Regras. Política de privacidade atualizada.
- **3) Consultas:**
  - **Modo ensaio na camada de dados:** o coletor real roda, mas escritas são puladas e a conexão fica somente leitura. Cada requisição é anotada (método, URL sem segredo, HTTP, tempo, registros, trecho com CPF mascarado). Fora do ensaio, guarda a última resposta de cada consulta.
  - **Tela Integrações:** todas as fontes do órgão, inclusive os 11 endpoints do Fiorilli com o GET montado. Mostra parâmetros com a origem de cada valor, credencial ("configurada no console"), formato, periodicidade e mapeamento campo → destino.
  - **Teste e salvamento:** "Testar consulta" não grava. "Salvar e coletar agora" só com teste ok dos mesmos parâmetros nos últimos 30 minutos; a mudança exige confirmação e vai para o histórico e a auditoria.
  - **Indicadores:** abas por área e sub-abas por fonte, com a mesma tela de consulta. O lançamento manual agora fica liberado quando a coleta automática falha e exige a fonte informada.
- **4) Identidade em 7 abas:**
  - **Dados e textos:** inclui o título da tela de login.
  - **Tema e cores:** seletor visual + hexadecimal, contraste calculado na hora e prévia ao vivo; o servidor recusa cor abaixo de 4,5:1.
  - **Brasão, mascote e fundos:** destaque, login e sede com ponto focal e prévia dos recortes. O recorte é feito pelo ponto focal, não com ferramenta de corte livre.
  - **Favicon:** PNG gerando 16/32/180/512; SVG opcional, filtrado e servido com CSP própria.
  - **Redes sociais:** ícones, ordem, validação do domínio de cada rede. A sincronização (fonte `redes`, a cada 6 h) usa só YouTube (chave do console) e Meta (token "meta" no console); as miniaturas são servidas pelo portal e o bloco "Nas redes" some no defeso.
  - **Dados do município:** IBGE automático (população, área — pesquisa 33 —, PIB per capita, salário médio). Distância e IDHM ficam manuais e marcados (a API do IBGE não traz IDHM por município).
  - **Fotos e álbuns:** licença obrigatória e autorização de uso de imagem; categoria "suspender no período eleitoral"; foto principal do álbum e destaque do portal; páginas `/fotos` e `/fotos/<id>`.
- **5) Editor:** próprio, com formatação limitada (títulos, negrito, itálico, listas, links, citação, tabela, imagem). Ao colar do Word, os estilos são limpos no navegador e de novo no servidor (`nh3`, lista fechada). Imagem no corpo do texto só do próprio portal e com texto alternativo obrigatório. Prévia no bloco de notícias. Versões com cópia do texto, para comparar (diferenças marcadas em texto, não só por cor) e restaurar como rascunho. Vale para conteúdos, comunicados e perfis.
- **6) Login:** moldura comum (órgão e console) com brasão, título configurável, fundo com camada de contraste e etapas "1 · E-mail e senha / 2 · Código". "Esqueci minha senha" orienta a pedir a redefinição; o administrador ganhou "senha provisória" na tela de usuários. O console tem a tela "Aparência do login".
- **Testes:** `tests/teste_fase9.py` (tudo ok). Usa APIs simuladas (PNCP, YouTube/Meta, IBGE), sem rede. Os testes rodam com `nh3` instalado só dentro do contêiner de teste; na imagem ele entra pelo `requirements.txt` no próximo build, que depende de aprovação.
- **Verificação "depois"** (ambiente de teste, `Docs/avaliacao-fase9/depois/` e `comparacao.html`):
  - axe sem violações em todas as telas do painel, do console e de login;
  - sem rolagem horizontal em 390 px (corrigido: grade da consulta, `.grade2` e editor no celular — item 5);
  - foco num bloco destaca o mapa, e "descer" muda o mapa antes de salvar;
  - prévia de cor avisa "2,2:1 abaixo de 4,5:1";
  - editor ativo;
  - "Obrigado" visível na tela depois de avaliar.
- **Corrigido durante a verificação:** seções "Agrupamento" e "Histórico" que tinham sumido da tela de indicadores ao dividir em abas; selo "travado" esticado; fonte da tela de login.
- **Suítes:** as 10 deram ERROS: 0 / tudo ok (fluxos, painel_layout, painel, painel_fontes, diario_seguranca, transparencia, legislativo, fase8, fase9). As suítes antigas foram ajustadas só para abrir a aba nova onde o conteúdo foi parar.

### Onde parou (Fase 9)
Código pronto e testado no branch `fase-9`. **Nada aplicado na VPS.** Aguardando aprovação do deploy: snapshot, backup, build (instala `nh3`), 10 suítes com a imagem nova, `up -d`, `provision atualizar` (migrações 017 e 018, fonte `redes`, layout com "Nas redes"), conferência no domínio, merge e tag `fase-9`.
Depois: credenciais opcionais no console (token "meta" para Instagram/Facebook) e conta de cada rede em Identidade → Redes sociais.

### Implantação da Fase 9 (09/11/2026, aprovada: "Aprovo os 6 passos" + "Snapshot ok")
- Snapshot confirmado pelo usuário. Backup com `deploy/backup.sh` (substituiu o backup das 17h18 de hoje; ficam os de 07 e 08/11).
- **Build:** instalou o `nh3` 0.2.18. Como o `requirements.txt` mudou, as dependências indiretas sem versão fixada foram atualizadas (ex.: cryptography 50, pydantic 2.14). As **9 suítes** com a imagem nova deram ERROS: 0 / tudo ok; o traceback do `teste_painel` é a falha simulada de propósito. Correção: antes eu tinha escrito "10 suítes", mas são 9.
- **Subida:** `up -d` de app e worker, app saudável. `provision atualizar` aplicou as migrações 017 e 018; cadastrou a fonte `redes` nos dois órgãos; o layout, que estava no padrão da Fase 8, recebeu o padrão com "Nas redes" (o bloco só aparece com credencial e conta); os números manuais de distância e IDHM foram para "Dados do município".
- **Conferência no domínio** (`Docs/avaliacao-fase9/implantado/`):
  - axe sem violações e sem violação de CSP;
  - sem rolagem horizontal e sem destino repetido;
  - login com etapas e "Esqueci minha senha" (órgão e console);
  - `/fotos` e `/privacidade` (cookie `aval`) respondem;
  - formulário de avaliação novo na página inicial;
  - logs sem erro.
  - Nada foi enviado ao portal real (nenhuma avaliação nem formulário).
- **Bloco do município:** IBGE automático (população 935, estimativa de 2026; PIB per capita; salário médio) + distância e IDHM marcados como informados pela Prefeitura. A área territorial entra na próxima coleta semanal do IBGE (2h–6h).
- `fase-9` mesclada em `main` com a tag `fase-9`.

### Pendências (dependem do usuário)
- Token da Meta (console → Credenciais → "Meta Graph API") e IDs das contas em Identidade → Redes sociais, se quiser as publicações no portal.
- Continuam da Fase 8: módulo de audiências, endereço do acervo de legislação, chave do YouTube e canais, teste com NVDA.

## Fase 10 — Carta de Serviços (branch `fase-10`)
### ETAPA 0 (09/11/2026, só leitura na VPS)
- Capturas "antes" do portal real em `Docs/avaliacao-fase10/antes/`. Diagnóstico: os serviços são conteúdos genéricos sem os campos do art. 7º (2, ambos exemplo; um do tipo "Aviso"); `/servicos` sem "Base legal:"; busca por "iptu" sem resultado; sem secretarias nem fluxo de validação.
- Proposta (modelo de dados, fluxo com publicação impossível sem autorização da versão atual, telas, ficha padronizada, documentos) em `Docs/avaliacao-fase10/PROPOSTA.md`; esboço em `Docs/avaliacao-fase10/esboco/` (6 telas, 1280 e 390 px).
- **Parado aguardando** aprovação e 5 decisões: lista oficial de secretarias e responsáveis; avaliação 1–5 ou sim/não; Carta também na Câmara; destino dos 2 conteúdos-exemplo de Serviços; prazo de revisão.
- **Decisões (09/11/2026):** proposta aprovada.
  - Secretarias e responsáveis cadastrados pelo administrador no painel.
  - Avaliação com nota 1–5 + "conseguiu?".
  - Carta na Prefeitura e na Câmara.
  - Conteúdos-exemplo fora de `/servicos`.
  - Revisão a cada 12 meses.

### Implementação (09/11/2026, branch `fase-10`, nada aplicado na VPS)
- **Migração `019_orgao_carta.sql`:** secretarias; designações (ato tipo/número/data/vigência); fichas; versões; avaliações; acessos; manifestação ↔ serviço (`esic.servico_id`); perfis `redator` e `validador` incluídos na lista fechada de perfis.
- **Regras (`app/carta.py`):**
  - envio para validação só com os campos do art. 7º preenchidos;
  - avisos de linguagem (frase > 30 palavras, sigla sem explicação, termos difíceis) que não bloqueiam;
  - só o responsável ou o designado com ato vigente autoriza; devolver exige comentário;
  - **publicar exige autorização da versão atual** (hash do conteúdo); mudança depois da autorização volta a rascunho;
  - o DTIC só ajusta categoria, sinônimos e ordem;
  - o portal lê uma **cópia congelada** do que foi publicado, então editar a ficha não muda o público até nova validação;
  - ficha vencida ganha o aviso "em revisão" e alerta no painel.
- **Painel:**
  - Fichas em abas: Rascunhos/devolvidas, Em validação, Autorizadas, Publicadas, A revisar, Todas.
  - Ficha em seções, com a situação em etapas.
  - Secretarias e responsáveis: designação por ato, vínculo de redatores.
  - Monitoramento: totais por situação e secretaria, vencidas, notas, manifestações da Ouvidoria por serviço, moderação de comentários, prazo de revisão e categorias.
  - Importação do inventário por planilha: vira rascunho, com simulação; redator só importa para a própria secretaria.
- **Portal:**
  - `/servicos` com busca por sinônimos (sem acento), públicos, filtros por categoria/público/secretaria, mais acessados, A–Z e "Base legal".
  - `/servicos/<slug>` com a ficha em seções, "Solicitar online", data de atualização e próxima revisão, e "Avalie este serviço" (nota 1–5, conseguiu?, comentário; cookie e limite por hash de IP da Fase 9).
  - Exportação da Carta inteira em PDF, CSV e JSON, com data e base legal.
  - Ouvidoria com "Sobre qual serviço?".
  - Bloco "Serviços mais acessados" e busca do cabeçalho usando as fichas; Câmara com "Serviços" na barra institucional.
- **Documentos:** `Docs/modelos/carta-servicos.csv` + instruções; `Docs/MINUTA-DECRETO-CARTA-SERVICOS.md` (minuta para a Procuradoria, com pontos a decidir); manual curto no `README.md`.
- **Testes:** `tests/teste_fase10.py` deu tudo ok. Cobre o fluxo completo (rascunho → validação → devolução → nova validação → autorização → publicação), publicação bloqueada sem autorização, escopo por secretaria, administrador que não é responsável não autoriza, designado com ato, revisão vencida, busca por sinônimo, avaliação, manifestação vinculada, exportações, importação e Câmara.
- **Suítes:** as 10 dão ERROS: 0 / tudo ok. Na `teste_fluxos`, só mudou a expectativa de "Serviços mais acessados", que agora vem das fichas da Carta (os conteúdos-exemplo saíram, por decisão).
- **Verificação "depois"** (ambiente de teste com 2 fichas marcadas "exemplo"; `Docs/avaliacao-fase10/depois/` e `comparacao.html`): axe sem violações em 12 telas (portal, painel e Câmara); sem rolagem horizontal em 390 px. Corrigido durante a verificação: lista de colunas da importação e asterisco de obrigatório no rótulo.

### Onde parou (Fase 10)
Código pronto e testado no branch `fase-10`. **Nada aplicado na VPS.** Aguardando aprovação do deploy: snapshot, backup, build, 10 suítes, `up -d`, `provision atualizar` (migração 019; item "Serviços" na barra da Câmara), conferência, merge e tag `fase-10`.
Depois do deploy: o administrador cadastra as secretarias e os responsáveis; as secretarias fazem o inventário. A minuta do decreto vai para a Procuradoria.

### Implantação da Fase 10 (09/11/2026, aprovada: "Aprovo os 6 passos" + "Snapshot ok")
- Snapshot confirmado pelo usuário. Backup com `deploy/backup.sh` às 23h47 (substituiu o das 22h17; ficam os de 07 e 08/11).
- **Build:** as **10 suítes** com a imagem nova deram ERROS: 0 / tudo ok.
- **Subida:** `up -d` de app e worker, app saudável. `provision atualizar` aplicou a migração 019 nos dois órgãos e criou o item "Serviços" na barra institucional da Câmara.
- **Conferência no domínio** (`Docs/avaliacao-fase10/implantado/`):
  - axe sem violações, sem violação de CSP, sem rolagem horizontal e sem destino repetido;
  - `/servicos` (Prefeitura e Câmara) mostra "A Carta de Serviços está sendo organizada pelas secretarias" e a base legal;
  - exportações JSON e PDF respondem;
  - `/admin/carta` exige login;
  - logs sem erro.
  - Nenhum dado foi gravado no portal real.
- `fase-10` mesclada em `main` com a tag `fase-10`.

### Onde parou (fases 8, 9 e 10 concluídas e no ar)
Próximos passos dependem das pessoas:
- **Carta de Serviços:** o administrador de cada órgão cadastra secretarias, responsáveis, designações e redatores; as secretarias fazem o inventário; a minuta do decreto vai para a Procuradoria.
- **Pendências anteriores:** módulo de audiências (Prefeitura), endereço do acervo de legislação, chave do YouTube e canais, token da Meta (opcional) e teste com NVDA.

## Ajustes da Fase 8 — portal × protótipo (branch `fase-8-ajustes`)
### Conferência "antes" (10/11/2026, só leitura)
- `Docs/PEDIDO-FASE8-AJUSTES.md` versionado. O `Main.dc.html` da VPS é de 09/11 às 14h26 (BRT), a versão certa.
- Capturas e medidas do portal real em `Docs/avaliacao-fase8/conferencia/antes/`. Confirmação item a item em `Docs/avaliacao-fase8/CONFERENCIA-ANTES.md`:
  - **Confirmados:** itens 1, 2, 5, 6, 7, 8 e 9.
  - **Item 3:** transmissões ausentes por falta de módulo, canal e chave.
  - **Item 4:** já está OK.
  - **Diferenças com o pedido:** /fale-conosco não tem introdução; /acessibilidade e a página da notícia não têm base legal; não existem páginas de secretaria; o "Voltar" do protótipo é link.
- **Parado aguardando** aprovação e as decisões D1 a D5.

### INCIDENTE — disco cheio e portal fora do ar (10/11/2026)
- **O que aconteceu:**
  - O disco da VPS (48 GB) encheu (0 MB livres). O contêiner do app do portal parou, e o portal respondeu **502** nos três domínios.
  - Dois contêineres do sistema **hotspot** (`hotspot-backend` e `hotspot-backend-casemaster`) também pararam, às 10h11 UTC, com código 127.
- **Causa (minha):** cada execução das suítes de teste e das prévias criava um PostgreSQL descartável, removido com `docker rm -f`, que **não apaga o volume anônimo**. Acumularam **199 volumes de ~74 MB (~14 GB)** entre 07 e 10/11, mais as imagens antigas dos builds e o cache de build.
- **Correção, com aprovação do usuário a cada passo:**
  1. Limpeza segura: `docker builder prune -f`, `docker image prune -f` e remoção dos contêineres de teste que sobraram.
  2. Remoção **só** dos 199 volumes anônimos de teste criados entre 07 e 10/11. Os 9 volumes nomeados de outros sistemas (`pmuinix-central_*`, `wg-config`) foram preservados.
  3. Disco de 99% para 69% (15 GB livres).
  4. O app não voltava com `up -d` ("unable to find user portal": a camada de escrita do contêiner se corrompeu com o disco cheio). Foi recriado com `docker compose up -d --force-recreate app`, a mesma imagem, sem build. Depois disso, os três domínios responderam 200.
  5. Hotspot: os dois serviços foram recriados com `docker compose up -d --no-build --no-deps --force-recreate` e ficaram saudáveis.
  6. Banco e worker do portal não registraram erro de escrita.
- **Prevenção:** os scripts de teste e prévia passaram a usar `docker rm -fv` (apaga o volume junto). Antes de cada rodada de testes, conferir `df -h`.

### Ajustes da Fase 8 — implementação (10/11/2026, branch `fase-8-ajustes`, nada aplicado na VPS)
- **Decisões do usuário:**
  - D1: exemplos para Comunicados.
  - D2/D3: editoria e /governo a partir das secretarias da Carta (com campo "resumo" e ícone); organograma enviado pelo painel.
  - D4: "Voltar" como botão secundário.
  - D5: o usuário contrata o módulo "audiências" no console.
- **Migração `020_orgao_ajustes8.sql`:** editoria da notícia (`conteudos.secretaria_id`), resumo e ícone das secretarias.
- **Dados (D1):** feito pelo `provision atualizar`, uma vez só; mexe só em exemplos.
- **Implementado:**
  - casco único de todas as páginas internas, com a "Base legal" logo abaixo da introdução;
  - início com a fileira Notícias + Paço e o cartão do Conheça com mosaico;
  - /noticias só com notícias, com filtro por secretaria e cartões horizontais;
  - página da notícia em cartão com imagem 21:9;
  - Ouvidoria/e-SIC com pílulas e "Outros canais" (contatos reais);
  - /governo com cartões das secretarias, mais Legislação, Carta e Organograma;
  - imagem neutra por editoria (cor AA + ícone, nunca foto de banco);
  - avisos "Transmissões: o que falta" na Visão geral e em Integrações.
- **Testes:**
  - `tests/teste_ajustes8.py` deu tudo ok.
  - As 10 suítes anteriores passam. Ajustes nos testes antigos: o conteúdo 1 virou comunicado (D1), e a estrutura do bloco de notícias mudou.
- **Conferência:** `Docs/avaliacao-fase8/conferencia/index.html` (portal × reconstrução do protótipo, 10 páginas, 1280/390 px) e `Docs/avaliacao-fase8/CONFERENCIA.md` (tabela item | estava | ficou | ok?). axe sem violações em 12 páginas; sem rolagem horizontal.
- **Onde parou:** aguardando aprovação do deploy: snapshot, backup, build, 11 suítes, `up -d`, `provision atualizar` (migração 020 e D1), conferência no domínio, merge e tag `fase-8-ajustes`.

### Implantação dos ajustes da Fase 8 (10/11/2026, aprovada: "Aprovo os 6 passos" + "Snapshot ok")
- Snapshot confirmado pelo usuário. Disco antes: 69%. Backup às 11h02 UTC.
- **Build e testes:** as **11 suítes** com a imagem nova deram ERROS: 0 / tudo ok, sem nenhum volume solto.
- **Subida:** `up -d` de app e worker, app saudável. `provision atualizar` aplicou a migração 020; o D1 transformou 2 conteúdos-exemplo em comunicados-exemplo.
- **Limpeza:** imagem antiga removida (`docker image prune -f`). Disco depois: 70%.
- **Conferência no domínio** (`Docs/avaliacao-fase8/conferencia/implantado/`):
  - axe sem violações; sem violação de CSP; sem rolagem horizontal; sem destino repetido;
  - todas as páginas internas com trilha e com a base legal logo abaixo da introdução;
  - página inicial com o Conheça em cartão e mosaico (fotos reais) e a fileira Notícias + Paço;
  - /noticias só com notícias; comunicados-exemplo em /comunicados e na página inicial;
  - Ouvidoria/e-SIC com pílulas e "Outros canais";
  - /governo mostra "ainda não foi publicada" até as secretarias serem cadastradas;
  - logs sem erro.
- `fase-8-ajustes` mesclada em `main` com a tag `fase-8-ajustes`.

## Largura do portal: 1200 → 1320 px (10/11/2026, branch `largura-portal`, nada aplicado na VPS)
- **Pedido:** largura máxima 1320 px em todo o portal, com variável `--largura`; configurável em Identidade > Tema (1200, 1320 ou 1440 px; padrão 1320); larguras de leitura mantidas; margem lateral de 24 px.
- **Levantamento:**
  - Só dois containers tinham 1200 px: `main` e `.int`. O `.int` é usado no cabeçalho, nas barras, no destaque e no rodapé.
  - A margem lateral real era **20 px** (não 24); passou a 24 px (`--margem`), como no protótipo e no pedido.
- **Feito:**
  - `:root{--largura:1320px;--margem:24px}`; `main` e `.int` com `max-width:var(--largura)`.
  - O valor do órgão vai no estilo inline do `base.html` (`tokens.largura`, validado em 1200/1320/1440).
  - Painel → Identidade → Tema e cores: grupo "Largura máxima do conteúdo"; o salvamento entra no histórico e na auditoria.
  - Mantidos: `.intro` 70ch, base legal 110ch, `.materia` 820 px.
- **Dois defeitos achados nas capturas "antes" (já estavam em produção) e corrigidos:**
  1. Em `/painel`, as barras do cabeçalho apareciam **vazias**: a macro `barras` do painel (gráficos da Fase 7) tinha o mesmo nome da variável do cabeçalho. Renomeada para `grafico_barras`. Teste novo em `teste_painel` e `teste_ajustes8`.
  2. Em `/painel`, a "Base legal" **sobrepunha** a última linha da introdução, porque a introdução tinha margem inline. A base legal passou a ter margem própria (`.intro:has(+ .legal-topo)`).
- **Capturas** antes/depois em 1920, 1366 e 390 px: `Docs/avaliacao-largura/index.html`, com a tabela de medidas.
  - Depois: conteúdo de 1320 px em 1920 e 1366, margem de 24 px e sem rolagem horizontal.
- **Testes:** as 11 suítes deram ERROS: 0 / tudo ok; `teste_fase9` agora testa a largura (padrão, 1440 aplicada, valor inválido volta a 1320).
- **Onde parou:** aguardando aprovação para implantar.

### Implantação da largura do portal (10/11/2026, aprovada: "Aprovo os 6 passos" + "Snapshot ok")
- Snapshot confirmado pelo usuário. Backup às 11h28 UTC.
- **Build e testes:** as **11 suítes** com a imagem nova deram ERROS: 0 / tudo ok, sem volume solto.
- **Subida:** `up -d` de app e worker, app saudável. Imagem antiga removida. Disco em 70%. Sem migração de banco.
- **Conferência no domínio** (`Docs/avaliacao-largura/implantado/`):
  - conteúdo de 1320 px em 1920 e 1366; margem de 24 px; sem rolagem horizontal;
  - axe sem violações; sem violação de CSP; sem destino repetido;
  - `/painel` com as barras do cabeçalho preenchidas (9 itens na institucional);
  - Câmara e console respondem 200; logs sem erro.
- `largura-portal` mesclado em `main` com a tag `largura-portal`.

## Largura fluida: até 1760 px (10/11/2026, branch `largura-fluida`, nada aplicado na VPS)
- **Pedido (chat):** largura fluida em todo o portal; `--largura-max: 1760px` e `--margem: clamp(16px, 3.5vw, 64px)` no `:root`; larguras de leitura mantidas; grades da página inicial aproveitando a largura, com no máximo 4 a 5 colunas; Identidade > Tema com 1320, 1600, 1760 ou "tela toda" (padrão 1760). Substitui o pedido de 1320 px.
- **Feito:**
  - `main` e `.int` (cabeçalho, barras, destaque e rodapé): `width:100%; max-width:var(--largura-max); margin:0 auto; box-sizing:border-box`, com padding lateral `var(--margem)`.
  - O valor do órgão vai no estilo inline do `base.html` (`tokens.largura_css`; "tela toda" vira `none`). Valor inválido volta a 1760.
  - Painel → Identidade → Tema: grupo "Largura máxima do conteúdo" com 4 opções; o salvamento entra na auditoria.
  - Corpo de texto limitado a 70ch (`.texto`, `.texto-rico`, ficha de serviço, matéria, páginas de texto); `.intro` 70ch, base legal 110ch e `.materia` 820 px mantidos.
  - Limite de colunas na página inicial, com `auto-fill` e `minmax(max(mín., (100% − espaços)/N), 1fr)`:
    - atalhos 4, indicadores 5, serviços 4, publicações 4, atos 4;
    - gravações e redes 3, trilho 4;
    - vereadores 6 trilhas (o cartão da presidência ocupa 2, então são 5 cartões por fileira).
  - As páginas internas crescem livremente (ex.: indicadores do /painel chegam a 6 colunas em 1920).
  - Defeito que já existia: a caixa "Mesa Diretora" da Câmara usava só uma faixa no meio do cartão. Agora usa a largura toda, com os biênios lado a lado.
- **Capturas** antes/depois em 1920, 1366 e 390 px: `Docs/avaliacao-largura-fluida/index.html`.
  - Fonte: prévia com cópia dos bancos, removida com `rm -fv`.
  - Depois: conteúdo de 1760 px em 1920 (margem 64), 1366 em 1366 (margem ≈ 48) e 390 em 390 (margem 16); sem rolagem horizontal.
- **Observação:** no celular a margem passa de 24 para 16 px (mínimo do clamp pedido).
- **Testes:** as 11 suítes (código montado, banco de TESTE) deram ERROS: 0 / tudo ok; nenhum volume solto criado pelos testes. `teste_fase9` testa a largura: padrão 1760, "tela toda" → none, 1600 aplicada, inválida → 1760.
- **Onde parou:** aguardando aprovação para implantar (sem migração de banco).
- **Encontrado depois:** `Docs/PEDIDO-LARGURA-E-CARDS.md` (11h44). O usuário confirmou que esse é o pedido (ver a seção seguinte).

## Fileiras de cartões (10/11/2026, `Docs/PEDIDO-LARGURA-E-CARDS.md`, mesma branch `largura-fluida`, nada aplicado na VPS)
- **Parte 1, largura fluida:** já feita (seção anterior).
- **Parte 2, componente único `fileira_cartoes`** (`app/templates/partials/fileira.html` + CSS + `portal.js`):
  - 1 a 5 cartões: N colunas iguais em 100% (`grid-auto-columns`), sem sobra e com a mesma altura.
  - 6 ou mais: carrossel de 5 por vez, com scroll-snap e setas (`aria-label` + `aria-controls`). As setas só aparecem quando o trilho transborda.
  - Contagem "1–5 de 8" (aria-live). Setas do teclado só com o foco num cartão (não em campos). Sem rolagem automática; com "reduzir movimento", sem animação.
  - Sem JavaScript: o trilho continua rolável e as setas ficam ocultas.
  - Responsivo: mínimo de 220 px por cartão, por container query (1920 e 1366 → 5; 768 → 3; abaixo de 454 px → 1 e meio, com o próximo aparecendo pela metade).
- **Inventário — onde o componente passou a ser usado:**
  - **Início:** atalhos, publicações, indicadores, números, atos/edições do Diário, transmissões, serviços, redes e vereadores (Câmara).
  - **Páginas internas:** hub da Transparência (dois órgãos), cada grupo do Painel e secretarias em Governo.
- **Ficaram fora:**
  - mosaico do Conheça (aprovado nos ajustes 8);
  - listas completas com filtro (/conheca, /fotos, /vereadores, /noticias);
  - números dentro de cartões (Quanto custa a Câmara, Emendas);
  - listas de Comunicados e Serviços.
- **Mudanças de layout que vieram junto:**
  - **Vereadores:** carrossel de 5 por vez; o cartão da presidência ocupa uma posição. A Mesa Diretora virou caixa própria abaixo da fileira.
  - **Hub da Transparência:** 13 cartões, então mostra 5 por vez em carrossel.
  - **Balão ⓘ:** dentro do trilho fica fixo na tela (senão seria cortado) e fecha ao rolar.
- **Acessibilidade:**
  - Os limites de colunas da etapa anterior foram removidos; o componente os substitui.
  - Corrigido no /painel: o gráfico rolável (`.prola`) não era focável. A falha já existia em 390 px na produção e, com a largura nova, aparecia também em 1920. Agora tem `tabindex`, `role=region` e rótulo.
  - axe sem violações nas 8 combinações (início, transparência e painel da Prefeitura, mais o início da Câmara, em 1920 e 390).
- **Testes:**
  - `tests/teste_fileira.py`: HTML do componente com 1, 2, 3, 5 e 8 cartões; uso nos templates.
  - `tests/fileira_navegador.js`: larguras e alturas iguais, sem sobra, setas só quando transborda, "4–8 de 8" depois de "Próximos" e seta do teclado em 1920, 1366, 768 e 390. Ambos deram tudo ok.
- **Capturas** antes (produção) e depois (prévia com cópia dos bancos, removida com `rm -fv`) em 1920, 1366, 768 e 390 px: `Docs/avaliacao-largura-cards/index.html`, com a tabela de medidas e o inventário.

### Implantação da largura fluida e das fileiras de cartões (10/11/2026, aprovada: "Aprovo os 6 passos" + "sim existe e pode prosseguir")
- Snapshot confirmado pelo usuário. Backup às 12h21 UTC.
- **Build e testes:** as **12 suítes** com a imagem nova deram ERROS: 0 / tudo ok (11 de antes + `teste_fileira`). Nenhum volume solto.
- **Subida:** `up -d` de app e worker; app saudável. Sem migração de banco. Disco em 71%.
- **Conferência no domínio** (`Docs/avaliacao-largura-cards/implantado/`, 1920, 1366, 768 e 390 px):
  - conteúdo de 1760 px em 1920; sem rolagem horizontal da página;
  - fileiras de até 5 sem sobra; carrosséis com "1–5 de 13" (Transparência), "1–5 de 6" (Painel) e "1–5 de 9" (vereadores);
  - axe sem violações em 8 combinações;
  - CSS v=20 e JS v=6 servidos; Câmara 200, console 303 (login); logs sem erro.
- `largura-fluida` mesclada em `main` com a tag `largura-fluida`.

## Atalhos do topo e escala tipográfica (10/11/2026, `Docs/PEDIDO-ATALHOS-E-FONTES.md`, branch `atalhos-fontes`, nada aplicado na VPS)
- **1) Atalhos do topo (feito, exceção à fileira):**
  - Saíram do componente de fileira.
  - Grupo centralizado até 1200 px; cada cartão entre 230 e 280 px (`repeat(auto-fit, minmax(230px, 280px))`, `justify-content: center`, espaço de 14 px).
  - Cerca de 55% do cartão fica sobre a foto: `margin-top` −72 px no computador e −48 px no celular; padding inferior do hero de 96 px.
  - No celular, empilhados na largura do conteúdo.
  - Câmara: mesmo grupo centralizado, abaixo da foto, como antes, porque o hero dela tem o cartão da próxima sessão.
  - Medido na prévia: 4 × 280 px em 1920 e 1366 (grupo de 1162 px centralizado); 55% sobre a foto em 1920, 1366 e 390; sem rolagem horizontal.
- **2) Fontes:** a tabela foi aprovada ("Aprovo a escala"); ver a seção seguinte.
- **Fontes (histórico): PARADO para aprovação.**
  - Tabela "elemento | atual | protótipo" do painel e do console (e do portal, para referência) em `Docs/avaliacao-atalhos-fontes/TABELA-FONTES.md`.
  - Medição em ambiente de TESTE (removido com `rm -fv`). Capturas "antes" em `Docs/avaliacao-atalhos-fontes/antes/`.

### Escala tipográfica aplicada (10/11/2026, aprovada: "Aprovo a escala"; mesma branch, nada aplicado na VPS)
- **Portal (`portal.css`):**
  - escala em variáveis no `:root` (`--fs-base` 17/1,55, `--fs-h2` 26, `--fs-h2-gestao` 28, `--fs-h2-destaque` 30, `--fs-h2-cartao` 22, `--fs-desc` 15, `--fs-meta` 13, `--fs-etq` 12, `--fs-exemplo` 11, `--fs-btn` 17, `--fs-num` 28 …);
  - os 191 `font-size` da folha e os 31 inline dos templates passaram a usar as variáveis.
- **Correções do pedido no portal:**
  - títulos de seção da página inicial: 22 → 26 px (Acompanhe a gestão 28; Conheça 30; Notícias e Paço continuam 22, como no protótipo);
  - descrições e subtítulos: 13–14 → 15 px;
  - menu da barra do brasão: 17 → 16 px;
  - etiquetas: no mínimo 12 px;
  - botões com peso 600; `.btn.mini` com 16 px e 44 px de altura;
  - cargo da Mesa Diretora: 11,7 → 12 px.
- **Painel e console (`admin.css`):**
  - escala no `:root` (título da tela 23, seção 18, rótulo 14, campo 15, tabela 14 com cabeçalho 13, nota 12, botão 15/600, altura 40);
  - os campos deixaram de herdar os 13 px do rótulo;
  - os `<small>` não ficam mais abaixo de 12 px;
  - os 5 `font-size` inline viraram classes.
- **Conferência:**
  - menor texto visível de 12 px em todas as telas medidas (portal 1920/1366/390, painel e console 1366); sem rolagem horizontal;
  - atalhos com 55% sobre a foto nas três larguras;
  - axe sem violações em 8 combinações;
  - a tela de Indicadores do painel deu 404 no banco de teste (módulo de BI não contratado lá) e usa a mesma folha.
- **Teste novo:** `tests/teste_escala.py` acusa `font-size` em px nos templates e nas folhas, e variáveis abaixo de 12 px (exceto "exemplo").
- **Capturas** antes/depois: `Docs/avaliacao-atalhos-fontes/index.html`.
- **Testes:** as 13 suítes (11 de antes + `teste_fileira` + `teste_escala`) deram ERROS: 0 / tudo ok no banco de TESTE; nenhum volume solto.
- **Onde parou:** aguardando aprovação para implantar (sem migração de banco).

### Implantação dos atalhos do topo e da escala tipográfica (10/11/2026, aprovada: "Aprovo os 6 passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 15h15 UTC.
- **Build e testes:** as **13 suítes** com a imagem nova deram ERROS: 0 / tudo ok. Nenhum volume solto.
- **Subida:** `up -d` de app e worker; app saudável. Sem migração de banco. Disco em 72%.
- **Conferência no domínio** (`Docs/avaliacao-atalhos-fontes/implantado/`, 1920, 1366 e 390 px):
  - menor texto visível de 12 px; sem rolagem horizontal;
  - atalhos de 280 px com 55% sobre a foto (no celular, 358 px empilhados);
  - títulos de seção com 26 px, descrições com 15, menu com 16;
  - axe sem violações em 8 combinações;
  - portal.css v=22, portal.js v=6 e admin.css v=8 servidos; Câmara 200, console 303 (login); logs sem erro.
- `atalhos-fontes` mesclado em `main` com a tag `atalhos-fontes`.

## Painel administrativo reorganizado (10/11/2026, branch `painel-admin`, nada aplicado na VPS)
- **Pedido:** painel limpo, padronizado e fácil de achar, sem quebrar nada, incluindo o login.
  - Queixas: lista ora acima, ora abaixo do formulário; fontes pequenas; "Conheça" espalhado.
- **Diagnóstico e decisões:** `Docs/avaliacao-painel-admin/DIAGNOSTICO-E-PROPOSTA.md`. Decisões do usuário:
  - padrão "lista → tela de edição";
  - menu por tarefa aprovado;
  - **manter a escala de fontes** aprovada hoje;
  - entrega única.
- **Feito:**
  - **Menu por tarefa**, mesmo código para os dois órgãos, conforme o tipo de órgão e os módulos contratados:
    - grupos: Publicar, Legislativo, Cidade, Atendimento, Transparência, Aparência do portal e Administração;
    - nome dos grupos em 13 px, sem caixa alta; o menu lembra quais grupos estavam abertos;
    - no celular, botão "Menu" com o menu por cima da tela (foco preso, Esc fecha);
    - topo de cada tela com título e "Ver portal"; domínio e banco foram para a Visão geral.
  - **Padrão lista → tela de edição** (só nos templates; as rotas e os envios POST não mudaram). Lista primeiro com "+ Novo …"; criar e editar por `?novo=1` / `?id=` com "← Voltar", rótulo em cima e barra de ações no rodapé:
    - Comunicados, com os tipos numa aba;
    - Conheça, Usuários ("Gerenciar") e Secretarias da Carta, com o organograma numa aba;
    - Diário (Enviar ato) e Fotos e álbuns, com as categorias numa aba;
    - Câmara: Sessões, Remessas, Diárias, Contas, Transmissões (canal numa aba) e Legislaturas.
  - **Abas:**
    - Menus e atalhos: 6 abas, no lugar de uma tela de 3.760 px;
    - Diário: edições | signatários e calendário;
    - Carta: fichas | secretarias | monitoramento;
    - Vereadores e Mesas: perfis | legislaturas.
  - **Identidade dividida** (o POST só grava os campos enviados, então nada é apagado):
    - Identidade visual: tema, imagens e favicon; as imagens viraram grade de miniaturas, e cada imagem abre a própria edição;
    - Dados do órgão: campos em grupos (órgão, atendimento, LGPD, textos do portal) e redes sociais;
    - Fotos e álbuns: item próprio no menu.
  - **Conheça reunido:** perfis, bloco da página inicial (texto e as fotos que estavam em "Brasão, mascote e fundos") e números do município.
  - **Retorno seguro:** campo `volta` só aceito se for uma tela `/admin/…` (`volta_segura`). Os redirecionamentos de Menus e do organograma levam à aba certa.
  - **Login:** brasão centralizado, nome do órgão uma vez só, "Área restrita" como rótulo, título "Entrar no painel", ajuda em 14 px e "← Voltar ao portal". Sem foto cadastrada, o fundo usa a cor do tema. Segurança sem mudança.
  - **Defeitos encontrados e corrigidos:**
    - **Formulário dentro de formulário no editor de texto (desde a Fase 9):** no navegador, datas, "Publicado/Destaque" e o botão Salvar de Comunicados, Conheça e Conteúdos ficavam fora do formulário. Agora a caixa de imagem é um `<div>`. Teste ponta a ponta no navegador: salvar comunicado e perfil funciona.
    - O quadro do Organograma estava dentro do título (`h1`) da tela de Secretarias.
    - Os ícones `cor` e `estrutura` não existiam (Comissões mostrava o ícone genérico).
- **Conferência** (ambiente de TESTE, removido com `rm -fv`):
  - 74 telas e modos sem erro;
  - telas com formulário de cadastro acima da lista: de 13 para 4 (tabelas editáveis e a edição em andamento do Diário);
  - axe sem violações em 24 combinações;
  - capturas em `Docs/avaliacao-painel-admin/index.html`.
- **Testes:** novo `tests/teste_painel_admin.py`. Ajustadas 2 verificações que dependiam do HTML antigo (`teste_fluxos`: grade de imagens; `teste_fase10`: designação na tela da secretaria).
- **Onde parou:** aguardando aprovação para implantar (sem migração de banco).

### Implantação do painel reorganizado (10/11/2026, aprovada: "Aprovo os 6 passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 16h16 UTC.
- **Build e testes:** as **14 suítes** com a imagem nova deram ERROS: 0 / tudo ok. Nenhum volume solto.
- **Subida:** `up -d` de app e worker; app saudável. Sem migração de banco. Disco em 72%.
- **Conferência no domínio**, só leitura, sem entrar no painel (`Docs/avaliacao-painel-admin/implantado/`):
  - login novo da Prefeitura, da Câmara e do console ("Entrar no painel", "Área restrita", "Voltar ao portal");
  - admin.css v=9 e admin.js v=4 servidos, com o menu do celular e a correção do editor;
  - axe sem violações nos 3 logins em 1366 e 390 px;
  - portais 200, console 303 (login); logs sem erro.
- **Pendente do lado do usuário:** entrar no painel e conferir as telas no uso real, em especial salvar um comunicado e um perfil do Conheça pelo botão Salvar. Essas telas tinham o defeito do formulário aninhado no ar desde 09/11.
- `painel-admin` mesclado em `main` com a tag `painel-admin`.

## Ajuste: formulários do painel na largura toda (10/11/2026, branch `form-largura`, nada aplicado na VPS)
- **Pedido:** o formulário "Dados do órgão" não ocupava a largura toda como os demais quadros.
- **Causa:** a classe `.form-tela` limitava as telas de edição a 860 px, enquanto título, abas e listas usam a largura toda.
- **Feito:** `.form-tela{max-width:none}` (vale para todas as telas de edição); admin.css v=10.
- **Conferência** em ambiente de TESTE: o cartão do formulário tem a mesma largura das abas e das listas (1062 px em 1366, 1616 em 1920, 342 no celular), sem rolagem horizontal. Capturas em `Docs/avaliacao-painel-admin/form-largura/`.
- **Onde parou:** aguardando aprovação para implantar (sem migração de banco).

### Implantação do ajuste de largura dos formulários (10/11/2026, aprovada: "Aprovo os 6 passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 17h26 UTC.
- **Build e testes:** as 14 suítes com a imagem nova deram ERROS: 0 / tudo ok. Nenhum volume solto.
- **Subida:** `up -d` de app e worker; app saudável. Sem migração de banco. Disco em 72%.
- **Conferência no domínio:** admin.css v=10 servido, com `.form-tela{max-width:none}`; portais 200, console 303 (login); logs sem erro.
- `form-largura` mesclado em `main` com a tag `form-largura`.

## Agenda das integrações no painel (10/11/2026, branch `agenda-integracoes`, nada aplicado na VPS)
- **Pedido:** o próprio órgão configura no painel, para cada integração, os dias, o horário e quantas vezes ela roda, sem mexer no código.
- **Antes:** o agendamento era fixo no código (`FREQ` no `worker.py`), igual para todos os órgãos.
- **Feito:**
  - **Migração `021_plataforma_agenda.sql`:** coluna `fontes.agenda` (JSONB). Vazia = padrão do sistema, idêntico ao agendamento de antes (o teste confere fonte por fonte). Nada muda até alguém configurar.
  - **`app/agenda.py`:**
    - dois modos: horários fixos ("06:00, 18:00") ou "repetir a cada N minutos/horas/dias, das X às Y h";
    - em ambos, os dias da semana;
    - mostra as próximas execuções e quantas vezes por dia;
    - horário fixo perdido é recuperado só até 60 min depois.
  - **Proteção das fontes externas:** intervalo mínimo por fonte. Fiorilli 30 min; Painel 15 min; PNCP e redes 1 h; Siconfi, TCESP e série mensal 6 h; IBGE, CNES, MDS, PNI, INEP e IEG-M 1 dia (um horário por dia).
  - **YouTube:** continua com a agenda automática (só dentro da janela de cada transmissão), sem edição.
  - **Worker:** lê a agenda de cada órgão a cada minuto (`pronta()`). As regras do TCESP (dia 20 ou ano faltante) e do módulo de BI continuam valendo.
  - **Painel → Integrações → cada fonte:** quadro "Agenda de execução" com:
    - a agenda em vigor ("padrão do sistema" ou a do órgão), as próximas 5 execuções e as vezes por dia;
    - o formulário e o botão "Voltar ao padrão".
    Só o perfil com permissão de configuração altera; toda mudança vai para a auditoria ("antes → depois").
  - A "Periodicidade" na descrição da consulta passou a mostrar a agenda do órgão.
- **Conferência** (ambiente de TESTE, removido com `rm -fv`):
  - salvar uma agenda pelo navegador funciona; horários a menos do mínimo são recusados com explicação;
  - axe sem violações no quadro; sem rolagem horizontal em 390 px;
  - capturas em `Docs/avaliacao-agenda-integracoes/`.
- **Teste novo:** `tests/teste_agenda.py` (lógica, limites, painel, auditoria, worker obedecendo a agenda, volta ao padrão, acesso sem login).
- **Testes:** as 15 suítes (14 de antes + `teste_agenda`) deram ERROS: 0 / tudo ok no banco de TESTE; nenhum volume solto.
- **Onde parou:** aguardando aprovação para implantar. **Tem migração** (021): no passo 5 roda também `python -m app.provision atualizar`.

### Implantação da agenda das integrações (10/11/2026, aprovada: "Aprovo os 6 passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 17h58 UTC.
- **Build e testes:** as 15 suítes com a imagem nova deram ERROS: 0 / tudo ok. Nenhum volume solto.
- **Subida:** `up -d` de app e worker, e `provision atualizar` aplicou a `021_plataforma_agenda.sql`. Disco em 72%.
- **Ocorrência:** o worker subiu segundos antes da migração e registrou "column f.agenda does not exist" no laço. O laço é tolerante a falhas, então só tentou de novo no minuto seguinte, sem perda nem efeito no portal. Reiniciado depois da migração: 0 erros desde então, e coletas de 15:05 (horário de Brasília) com sucesso.
  - **Lição:** quando houver migração, aplicar `provision atualizar` ANTES de subir o worker (ou reiniciar o worker logo depois).
- **Conferência:**
  - 18 fontes, nenhuma com agenda própria (todas no padrão, igual a antes);
  - admin.css v=11 servido; portais 200, console 303 (login).
- `agenda-integracoes` mesclada em `main` com a tag `agenda-integracoes`.
- **Para o usuário:** em Painel → Integrações → cada fonte → "Agenda de execução", escolher os dias e os horários de cada integração.

## Visual da Prefeitura igual ao da Câmara (10/11/2026, branch `visual-prefeitura`, nada aplicado na VPS)
- **Pedido:** a letra e o visual do portal da Prefeitura devem ser iguais aos da Câmara, que é o padrão. Esclarecido: "visual geral (letras e cartões)".
- **Medição no ar** (26 elementos, 1920 e 390 px): mesma família (Public Sans), mesmos tamanhos e pesos. Só duas coisas diferiam:
  1. o nome no cabeçalho em tela grande: Prefeitura 25 px, Câmara 22 px (regra do cabeçalho "cheio");
  2. os cartões de atalho: na Câmara, ícone em cima, borda superior na cor do órgão e sem sombra; na Prefeitura, ícone ao lado e sombra.
- **Feito:**
  - nome do cabeçalho com 22 px em tela grande para os dois órgãos (21 px até 1366 e 25 px no celular, como já era);
  - cartões de atalho no padrão da Câmara para os dois;
  - na Prefeitura os cartões continuam sobre a foto: sobreposição ajustada para −94 px no computador e −80 px no celular (55% do cartão sobre a foto, como aprovado antes);
  - portal.css v=23.
- **Conferência** na prévia com cópia dos bancos (removida com `rm -fv`):
  - nome e cartões idênticos nos dois portais em 1920, 1366 e 390;
  - sem rolagem horizontal; axe sem violações em 8 combinações.
  - Capturas em `Docs/avaliacao-visual-prefeitura/`.
- **Testes:** as 15 suítes deram ERROS: 0 / tudo ok no banco de TESTE; nenhum volume solto.
- **Onde parou:** aguardando aprovação para implantar (sem migração de banco).

### Implantação do visual da Prefeitura no padrão da Câmara (10/11/2026, aprovada: "Aprovo os 6 passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 19h36 UTC.
- **Build e testes:** as 15 suítes com a imagem nova deram ERROS: 0 / tudo ok. Nenhum volume solto.
- **Subida:** `up -d` de app e worker; app saudável. Sem migração. Disco em 72%.
- **Conferência no domínio** (`Docs/avaliacao-visual-prefeitura/implantado/`):
  - Prefeitura e Câmara idênticas no nome do cabeçalho (22 px em 1920, 21 em 1366, 25 no celular) e nos cartões de atalho (280×171 px, ícone em cima, borda superior de 4 px, sem sombra);
  - na Prefeitura, 55% do cartão sobre a foto; sem rolagem horizontal;
  - portal.css v=23 servido; portais 200, console 303 (login); logs sem erro.
- `visual-prefeitura` mesclado em `main` com a tag `visual-prefeitura`.

## Anexos nos comunicados (10/11/2026, branch `anexos-comunicados`, nada aplicado na VPS)
- **Pedido:** poder anexar arquivos (PNG, JPG, PDF etc.) a editais, comunicados, avisos e convites.
- **Feito:**
  - **Migração `022_orgao_anexos.sql`** (banco de cada órgão): tabela `comunicado_anexos`, ligada ao comunicado; se o comunicado for apagado, os anexos vão junto.
  - **`app/anexos.py`:**
    - formatos aceitos: PDF, PNG, JPG, WEBP, DOCX, XLSX, ODT, ODS e CSV;
    - tipo conferido pelo CONTEÚDO (um PDF disfarçado de .png é gravado como PDF; um executável com extensão .pdf é recusado);
    - recusados com explicação: Office com macro, .doc/.xls antigos, ZIP, executável, HTML disfarçado de CSV, arquivo vazio e acima de 20 MB;
    - no máximo 15 anexos por comunicado;
    - arquivos em `DADOS_DIR/<órgão>/anexos/` com nome interno aleatório (o nome original fica guardado);
    - cada anexo exige uma descrição curta ("o que é o arquivo"), usada no link e como texto alternativo da imagem.
  - **Painel → Comunicados → editar:** quadro "Arquivos anexos" com lista (miniatura das imagens, tipo, tamanho, quem enviou, Remover) e formulário "Anexar arquivo".
    - Na tela de novo comunicado, aviso para salvar antes.
    - A lista do painel ganhou a coluna "Anexos".
    - Envio e remoção vão para a auditoria. Aviso de LGPD (não anexar CPF completo nem dados pessoais).
  - **Portal:**
    - página do comunicado com a seção "Arquivos (N)": imagens em miniatura com texto alternativo, e todos os arquivos em lista com tipo e tamanho;
    - PDF e imagem abrem no navegador; documentos e planilhas são baixados com nome legível;
    - a lista de comunicados mostra "N arquivo(s)".
  - **Rota `/anexo/<arquivo>`:**
    - só entrega anexo de comunicado publicado e visível (no período eleitoral segue a mesma regra do comunicado); no painel do próprio órgão, permite a pré-visualização do rascunho;
    - nome validado (sem truques de caminho), cabeçalho `nosniff`.
- **Conferência** (ambiente de TESTE, removido com `rm -fv`):
  - comunicado-exemplo com PDF, imagem e planilha enviados pelo painel e publicados;
  - axe sem violações no painel e no portal; sem rolagem horizontal em 390 px.
  - Capturas em `Docs/avaliacao-anexos-comunicados/`.
- **Teste novo:** `tests/teste_anexos.py` (detecção e recusas, envio, auditoria, rascunho × publicado, tipo e nome do download, caminhos inválidos, remoção do arquivo, remoção só do próprio comunicado, sem login).
- **Testes:** as 16 suítes (15 de antes + `teste_anexos`) deram ERROS: 0 / tudo ok no banco de TESTE; nenhum volume solto.
- **Onde parou:** aguardando aprovação para implantar. **Tem migração** (022, banco de cada órgão): aplicar `provision atualizar` logo depois de subir o app e antes de reiniciar o worker (lição da implantação da agenda).

### Implantação dos anexos nos comunicados (10/11/2026, aprovada: "Aprovo os 6 passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 21h13 UTC.
- **Build e testes:** as 16 suítes com a imagem nova deram ERROS: 0 / tudo ok. Nenhum volume solto.
- **Subida na ordem certa** (lição da implantação anterior): `up -d app` → `provision atualizar` (aplicou a `022_orgao_anexos.sql` em bd_pm_bora e bd_cm_bora) → `up -d worker`. Worker sem nenhum erro. Disco em 75%.
- **Conferência no domínio:**
  - tabela `comunicado_anexos` criada nos dois órgãos (vazia);
  - /comunicados 200; `/anexo/` inexistente 404; caminho malicioso recusado (400);
  - portal.css v=24 servido; portais 200, console 303 (login); logs sem erro.
- `anexos-comunicados` mesclado em `main` com a tag `anexos-comunicados`.
- **Para o usuário:** em Painel → Comunicados → editar, usar o quadro "Arquivos anexos". Os arquivos aparecem no portal quando o comunicado é publicado.

## Modelo multi-órgão — etapa 1: modelo neutro e cadastro completo (10/11/2026, branch `modelo-neutro`, nada aplicado na VPS)
- **Pedido:** usar o piloto como modelo para outros órgãos. O cadastro no console monta portal e painel a partir dos dados do órgão (IBGE, sistema da transparência), sem nada de órgão fixo no código. Análise e etapas aprovadas: começar pela etapa 1.
- **Feito:**
  - **Dados do piloto fora do código:** `app/seeds/piloto_bora.json` (identidade, imagens, textos do Conheça, integrações, conteúdos-exemplo, lei do Diário), lido só por `provision init/atualizar` para os órgãos do piloto.
    - Removidos do código: `IBGE_BORA`, `DOMINIO_PM/CM`, a URL do Fiorilli, o CNPJ, o "Portais de Borá" e o User-Agent "PortaisBora".
    - Nome da plataforma e User-Agent configuráveis (`NOME_PLATAFORMA`, `USER_AGENT`), com padrão neutro ("Portais Municipais").
    - A descoberta de fontes agora recebe o órgão (`python -m app.coletores.descoberta SLUG`).
    - A lei do Diário (Lei 910/2026) saiu dos textos: vem da configuração do Diário do órgão. O piloto continua com ela pelo arquivo de dados; um órgão novo vê texto genérico até informar a lei.
  - **Cadastro completo no console (`Órgãos → Cadastrar órgão`):**
    - tipo; código IBGE com "Buscar no IBGE", que preenche município e UF e sugere nome, identificador e município no TCESP;
    - CNPJ (com dígitos verificadores); cor; domínio; e-mail do administrador; contatos;
    - sistema da transparência: Fiorilli (endereço da API e código da entidade; recebedora, para a Câmara) ou "ainda sem integração";
    - módulos opcionais.
    - O IBGE confirma município e UF ao cadastrar; sem resposta, valem os digitados.
  - **Montagem automática** (`app/cadastro.py`):
    - identidade (nome, nome curto, "Estado de …", cor, contatos, "Conheça <município>");
    - integrações: Siconfi pelo IBGE (poder E/L); PNCP pelo CNPJ (Prefeitura); TCESP (Prefeitura de SP); Fiorilli conforme o cadastro; painel de indicadores (IBGE, CNES, INEP, IEG-M);
    - menus, página inicial e ligação Câmara ↔ Prefeitura pelo mesmo IBGE.
  - **Senha inicial única por órgão:**
    - aleatória, com 16 caracteres;
    - mostrada UMA vez na tela "Órgão criado" (sem cache), sem ir para o registro do console; só o hash fica guardado;
    - troca obrigatória e segundo fator no primeiro acesso.
  - **Ajustes para órgão recém-criado:** bloco "Conheça" oculto enquanto não tiver conteúdo; contato da sede sem separador sobrando; cabeçalho `Cache-Control` sem duplicar.
- **Conferência:**
  - Ambiente de TESTE: cadastro pelo navegador de uma Prefeitura fictícia, com portal no ar sem "Borá" e sem "910", axe sem violações e sem rolagem em 390 px.
  - Prévia com cópia dos bancos: o piloto ficou igual ao do ar em 12 páginas. A única mudança é a redação da lei do Diário ("Lei Municipal nº 910/2026").
  - Capturas em `Docs/avaliacao-modelo-neutro/`.
- **Teste novo:** `tests/teste_cadastro_orgao.py`:
  - código sem dados do piloto;
  - validações;
  - Prefeitura e Câmara fictícias de SP e Prefeitura fictícia de MG sem sistema;
  - integrações, identidade, senha única, login e troca de senha do administrador;
  - portal sem Borá; piloto intacto.
- **Implantação:** sem migração de banco, mas é preciso rodar `provision atualizar` (grava a lei do Diário do piloto na configuração) logo depois de subir o app, antes do worker.
- **Testes:** as 17 suítes (16 de antes + `teste_cadastro_orgao`) deram ERROS: 0 / tudo ok no banco de TESTE; nenhum volume solto. O `teste_fluxos` cadastrava com o formulário antigo (sem o e-mail do administrador): atualizado para o cadastro completo.
- **Onde parou:** aguardando aprovação para implantar. Na subida: `up -d app` → `provision atualizar` → `up -d worker`.

### Implantação da etapa 1 do modelo multi-órgão (10/11/2026, aprovada: "Aprovo os 6 passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 23h20 UTC.
- **Build e testes:** as 17 suítes com a imagem nova deram ERROS: 0 / tudo ok. Nenhum volume solto.
- **Subida na ordem certa:** `up -d app` → `provision atualizar` (gravou a lei e a base legal do Diário do piloto na configuração do bd_pm_bora) → `up -d worker`. Worker sem erros. Disco em 75%.
- **Conferência no domínio:**
  - /diario de Borá com "Lei Municipal nº 910/2026" e a base legal completa;
  - console com o formulário novo (console.js 200); o login do console mostra "Portais Municipais — plataforma" (antes "Portais de Borá"; ajustável por `NOME_PLATAFORMA` no .env);
  - portais 200, console 303 (login); logs sem erro.
- `modelo-neutro` mesclado em `main` com a tag `modelo-neutro`.
- **Próximas etapas (a combinar):**
  - 2: ativar domínio, certificado e nginx pelo console;
  - 3: Diário configurável por órgão (decreto e horários);
  - 4: adaptadores de outros sistemas da transparência.

## Modelo multi-órgão — etapa 2: publicar domínio pelo console (10/11/2026, branch `ativacao-dominio`, nada aplicado na VPS)
- **Desenho e decisões:** `Docs/ETAPA2-ATIVACAO-DOMINIO.md`. D1–D4 aprovadas:
  - gravar `portal-orgaos.conf` e `portal-comum.inc` na pasta do nginx do hotspot e recarregá-lo;
  - instalar o timer do systemd;
  - corrigir a recarga depois da renovação;
  - teste real com o registro A `teste-ativacao.conectatech.tech`, criado pelo usuário.
- **Achado (já existia):** ninguém recarregava o nginx depois da renovação automática dos certificados. Vale para todos os sites da VPS; os do piloto vencem ~05/02/2027.
- **Feito:**
  - **Migração `023_plataforma_ativacoes.sql`:** fila `ativacoes` e `orgaos.vhost_ativo`.
  - **`app/ativacao.py`:**
    - verificação de DNS (o domínio precisa apontar só para a VPS);
    - fila de pedidos;
    - geração do `portal-orgaos.conf` (um par de blocos 80/443 por órgão publicado);
    - comandos para o ativador: `pendentes`, `validar`, `vhost`, `passo`, `concluir`.
  - **`deploy/ativador.sh`** (root, a cada minuto via `portal-ativador.timer`). Lista fechada de ações, para cada pedido:
    1. revalida o pedido e o DNS;
    2. recusa domínio que já esteja em outro site da VPS;
    3. pede o certificado (certbot webroot, `--keep-until-expiring`);
    4. gera o arquivo de forma atômica;
    5. roda `nginx -t` (se recusar, volta o anterior e não recarrega) e recarrega;
    6. confere o HTTPS; se não responder, retira de novo.
    - "Tirar do ar" retira o domínio e guarda o certificado.
    - Recarrega o nginx quando algum certificado foi renovado.
    - Trava contra execução dupla; registro em `logs/ativador.log`.
    - Modo `--teste DOMINIO` (com `DRY_RUN=1` só ensaia o certificado).
  - **Console → órgão → "Domínio e publicação":**
    - DNS ao vivo e instrução do registro A;
    - botão "Publicar domínio" (só com o DNS certo) e "Tirar do ar";
    - passos do pedido e resultado.
    - Os domínios do piloto ficam fora: continuam no `portal-bora.conf`.
  - A tela "Órgão criado" passou a orientar o uso do botão.
- **Testes novos:**
  - `tests/teste_ativacao.py` (DNS simulado): console, fila, vhost, recusas, piloto fora, sem login;
  - `tests/teste_ativador.sh`: o ativador real com docker, certbot, nginx e curl simulados, em 23 verificações (sucesso, domínio de outro sistema, nginx -t recusado com volta do anterior, sem certificado, HTTPS mudo, DNS revalidado, retirada, renovação, modo de teste, ensaio e trava).
- **DNS de teste:** em 10/11 à noite, `teste-ativacao.conectatech.tech` ainda não resolvia; o usuário vai criar o registro.
- **Testes:** as 18 suítes (17 de antes + `teste_ativacao`) deram ERROS: 0 / tudo ok no banco de TESTE, e `teste_ativador.sh` deu tudo ok; nenhum volume solto.
- **Onde parou:** aguardando aprovação para implantar. **Tem migração** (023) e **instalação no sistema** (timer do systemd). Ordem:
  1. `up -d app` → `provision atualizar` → `up -d worker`;
  2. copiar as unidades para `/etc/systemd/system`, `daemon-reload`, `enable --now portal-ativador.timer`;
  3. com o DNS de teste no ar: `DRY_RUN=1 ativador.sh --teste teste-ativacao.conectatech.tech` e depois o teste real.

### Implantação da etapa 2 (10/11/2026, aprovada: "Aprovo a implantação" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 23h45 UTC.
- **Build e testes:** as 18 suítes com a imagem nova deram ERROS: 0 / tudo ok; `teste_ativador.sh` tudo ok; nenhum volume solto.
- **Subida:** `up -d app` → `provision atualizar` (aplicou a `023_plataforma_ativacoes.sql`) → `up -d worker`. Worker sem erros.
- **Instalação no sistema** (comandos mostrados antes):
  - `install` das unidades em `/etc/systemd/system`;
  - `systemctl daemon-reload`;
  - `systemctl enable --now portal-ativador.timer`.
- **Conferência:**
  - timer ativo, a cada minuto;
  - primeira execução com sucesso: só criou a marca de renovação em `/var/lib/portal-ativador`; **nenhum arquivo do nginx criado nem recarga** (fila vazia);
  - portais do piloto e sites do hotspot respondendo normalmente; logs sem erro.
- **Pendente:** teste real de certificado com `teste-ativacao.conectatech.tech`. Em 10/11 às 23h55 UTC o DNS ainda não resolvia. Quando resolver:
  1. `DRY_RUN=1 deploy/ativador.sh --teste teste-ativacao.conectatech.tech` (ensaio);
  2. o teste real (publica, confere o HTTPS e retira).
- `ativacao-dominio` mesclado em `main` com a tag `ativacao-dominio`.

### Teste real da etapa 2 e ajuste do ativador (10–11/11/2026)
- DNS de teste criado pelo usuário: `teste-ativacao.conectatech.tech` → 76.13.167.181 (confirmado no 8.8.8.8 e no 1.1.1.1).
- **Ensaio** (`DRY_RUN=1 ativador.sh --teste …`): Let's Encrypt validou o domínio; nada publicado.
- **1º teste real:**
  - certificado emitido (válido até 08/02/2027);
  - domínio publicado com `nginx -t` aceito;
  - **conferência do HTTPS falhou**: o curl recebeu o certificado de outro site. O ativador retirou o domínio, como previsto. Os outros sites não foram afetados.
  - **Causa:** a recarga do nginx é gradual; a conferência foi feita no mesmo instante e caiu num processo antigo.
- **Ajuste (aprovado: "Sim, ajustar e repetir"):** a conferência do HTTPS tenta até 5 vezes, a cada 2 segundos (`TENTATIVAS`/`ESPERA`). Ensaio simulado com dois casos novos: HTTPS lento (publica na 3ª tentativa) e HTTPS que nunca responde (retira).
- **2º teste real:** 1ª tentativa sem sucesso, 2ª com certificado válido. Domínio de teste retirado no fim (`portal-orgaos.conf` só com o cabeçalho). Portais e sites do hotspot normais.
- O certificado de teste ficou guardado; o registro DNS de teste pode ser apagado quando quiser.
- `ajuste-ativador` mesclado em `main` com a tag `ativacao-dominio-ok`.

## Modelo multi-órgão — etapa 3: Diário Oficial configurável por órgão (11/11/2026, branch `diario-configuravel`, nada aplicado na VPS)
- **Antes:** os horários do Diário (corte 16h, alerta 16h30, publicação automática 17h) eram globais (.env) e os textos repetiam "16h" fixo. O decreto de Borá só aparecia na base legal.
- **Feito:**
  - **Regras por órgão** (`diario.regras`), na configuração `diario` do órgão:
    - lei, decreto, base legal (vazia = montada com a lei e o decreto) e os três horários;
    - sem horários próprios, valem os do .env (16h, 16h30 e 17h), os mesmos de antes.
  - **Usam as regras do órgão:**
    - a rotina do worker (edição "sem atos" no corte, alerta, publicação automática);
    - a data prevista do ato (`data_alvo`);
    - a tela do Diário e a mensagem de envio;
    - a base legal;
    - o portal (/diario);
    - a tela de remessas da Câmara, que usa o corte da Prefeitura de destino.
  - **Painel → Diário → "Signatários, calendário e lei" → "Lei, decreto e horários":**
    - campos de lei, decreto, base legal e horários (corte, alerta, publicação), com validação: ordem corte → alerta → publicação, entre 6h e 23h;
    - opção "usar os horários padrão";
    - mudança registrada na auditoria (antes → depois).
  - **Piloto:** o decreto ("Decreto de 25/03/2026") entrou no arquivo de dados e é gravado pelo `provision atualizar`, sem mudar os horários.
- **Conferência:**
  - ambiente de TESTE: horários 14h/14h30/15h salvos pelo navegador; ordem errada recusada; portal com "a partir das 14h"; axe sem violações;
  - prévia com cópia dos bancos: as 12 páginas do piloto **idênticas** ao ar; Borá segue com 16h, 16h30 e 17h, a lei e o decreto.
  - Capturas em `Docs/avaliacao-diario-regras/`.
- **Teste novo:** `tests/teste_diario_regras.py`:
  - padrão e piloto; recusas; horários próprios; auditoria; data da edição antes e depois do corte;
  - base legal montada; textos do painel, do portal e da Câmara;
  - rotina do worker gerando a edição "sem atos" às 14h01 e publicando às 15h01;
  - volta ao padrão; sem login.
- **Testes:** as 19 suítes (18 de antes + `teste_diario_regras`) deram ERROS: 0 / tudo ok no banco de TESTE, e `teste_ativador.sh` deu tudo ok; nenhum volume solto.
- **Onde parou:** aguardando aprovação para implantar. Sem migração de banco; precisa de `provision atualizar` (grava o decreto do piloto). Ordem: `up -d app` → `provision atualizar` → `up -d worker`.

### Implantação da etapa 3 (11/11/2026, aprovada: "Aprovo os 6 passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 00h34 UTC.
- **Build e testes:** as 19 suítes com a imagem nova deram ERROS: 0 / tudo ok; nenhum volume solto.
- **Subida:** `up -d app` → `provision atualizar` (gravou o decreto do piloto) → `up -d worker`. Worker sem erros.
- **Conferência:**
  - Borá com 16h, 16h30 e 17h (sem horários próprios), "Lei Municipal nº 910/2026" e "Decreto de 25/03/2026";
  - /diario com "a partir das 16h" e a base legal de sempre;
  - portais 200, console 303 (login); timer do ativador ativo; logs sem erro.
- `diario-configuravel` mesclado em `main` com a tag `diario-configuravel`.
- **Próxima etapa do modelo:** 4, adaptadores de outros sistemas da transparência. Depende de saber quais sistemas os próximos órgãos usam.

### Etapa 4 do modelo multi-órgão: coletor GOVBR (11/11/2026, ramo `govbr-coletor`)
- **Pedido:** coletor para a GOVBR, tendo a Prefeitura de Regente Feijó (TransparênciaBR / Pronim TB) como exemplo. No painel, mostrar os parâmetros da consulta, a periodicidade e como cada tela é montada. Lutécia usa Fiorilli, que já é atendida.
- **Análise (só leitura, sem login, sem captcha):**
  - a GOVBR não tem API JSON pública (`/pronimtb/api/` responde 404; a API citada no JS é um servidor interno);
  - a saída em formato de máquina é "Exportar Dados": `geraxml.asp?item=N&banco=…&exercicio=…&dataInicial=AAAAMMDD&dataFinal=AAAAMMDD&unidadeGestora=-1` devolve o link de um ZIP com XML (ISO-8859-1);
  - o código do banco muda a cada ano e é lido na própria tela;
  - Prefeitura, Câmara e fundo vêm no mesmo arquivo; cada órgão filtra pela unidade gestora;
  - "Salários por colaborador" tem reCAPTCHA e fica de fora; ordem cronológica não tem exportação; o lançamento das receitas não tem dados.
- **Feito:**
  - `app/coletores/govbr.py`: cada base é descrita uma vez (item, arquivo, filtro, período e coluna ← campo do XML); o coletor executa essa descrição e a tela mostra a mesma.
    - Bases: receitas, despesas por unidade, empenhos, diárias, restos a pagar, licitações, contratos, pessoal e transferências.
  - Execução completa (ano inteiro) uma vez a cada 24 h; nas demais, só os últimos meses (parâmetro de 1 a 3). Empenhos/diárias e licitações/contratos baixam o arquivo uma vez só.
  - Regras confirmadas no ensaio real:
    - dotação inicial vem em janeiro e "DotacaoAtualizada" é a variação do mês;
    - restos a pagar vêm em movimentos e são somados por empenho;
    - a folha vale para a competência mais recente que todas as entidades já publicaram;
    - concessão e recebimento do mesmo repasse contam uma vez.
  - LGPD:
    - CPF nunca é gravado;
    - na folha, descontos e líquido não são lidos;
    - pessoa física fica fora dos restos a pagar;
    - a amostra da tela não traz descontos, líquido nem documentos.
  - Segurança: limite de tamanho do ZIP e do XML; XML com DOCTYPE/ENTITY recusado; arquivo de outro exercício recusado.
  - Painel → Integrações → "Portal da transparência (GOVBR)":
    - agenda (padrão a cada 3 h, entre 6h e 22h; mínimo de 1 h);
    - "Como a consulta é montada", com endereço, parâmetros e arquivo;
    - parâmetros editáveis: endereço, unidade gestora, bases, meses relidos, entidades de pessoal e recebedora;
    - novo bloco **"Como cada tela do portal é montada"**: rota, tabela, arquivo, período, filtro, regra e a tabela coluna no portal ← campo do XML ← regra;
    - lista do que fica de fora e por quê.
  - Console: opção GOVBR no cadastro de órgão. Prefeitura: todas as bases, unidade "PREFEITURA". Câmara: transferências, recebedora "PODER LEGISLATIVO".
  - Transparência: "Fonte:" mostra só o sistema que o órgão usa. O piloto continua com "Fiorilli".
  - "Em números" da página inicial aceita receita da GOVBR.
  - Migração `024_plataforma_fontes_govbr.sql` (fonte `govbr` na lista permitida).
- **Ensaio real (modo de teste, nada gravado) no portal de Regente Feijó:**
  - todos os pedidos com HTTP 200;
  - dotação atualizada R$ 277,4 mi ≥ empenhado R$ 216,0 mi;
  - folha de 09/2026 com as 3 entidades;
  - transferências do duodécimo lidas.
- **Testes:**
  - `tests/teste_govbr.py` usa um portal simulado com dados fictícios marcados como exemplo;
  - as 20 suítes e `teste_ativador.sh` passaram com o código montado;
  - capturas em `Docs/avaliacao-govbr/` (1366 e 390 px, axe sem violações, sem rolagem lateral).
- **Onde parou:** aguardando aprovação para implantar. Tem migração; ordem: `up -d app` → `provision atualizar` → `up -d worker`.

### Implantação da etapa 4 (11/11/2026, aprovada: "Aprovo os 6 passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 10h43 UTC.
- **Build e testes:** as 20 suítes e `teste_ativador.sh` passaram com a imagem nova. Os volumes soltos são de outros projetos da VPS, de junho/2026; não foram tocados.
- **Subida:** `up -d app` → `provision atualizar` (migração `024_plataforma_fontes_govbr.sql` aplicada; `govbr` na lista de fontes) → `up -d worker` (sem reinícios nem erros) → `image prune`.
- **Conferência:**
  - portais 200; console 303 (login); timer do ativador ativo;
  - o piloto continua com "Fonte: Sistema contábil da Prefeitura (Fiorilli)", sem GOVBR.
- `govbr-coletor` mesclado em `main` com a tag `govbr-coletor`.
- **Para usar:** cadastrar o órgão no console com o sistema "GOVBR" e o endereço do portal (…/pronimtb/). Depois, em Integrações → GOVBR, conferir a unidade gestora e as entidades de pessoal, e "Testar consulta".

### GOVBR: API de dados abertos ou XML, escolhido por base (11/11/2026, ramo `govbr-api`)
- **Pedido:** Pato Branco/PR usa GOVBR e tem API registrada. Manter os dois procedimentos: sem API, XML; com API, API. A escolha fica no gestor/admin.
- **Análise (só leitura):**
  - a API de dados abertos fica em `https://<municipio>.cidade360.cloud/dadosabertos/`, com Swagger em `/dadosabertos/swagger`, pública, sem chave;
  - cobre só **receitas**, **despesas**, **folha** e **servidores**;
  - Regente Feijó não tem a API (404).
- **Situação da API de Pato Branco hoje:**
  - receitas funcionam e trazem a previsão (o XML não traz), mas em algumas descrições a letra “o” some (“Imp st s”) — defeito do lado da GOVBR;
  - despesas respondem HTTP 200 com erro do banco deles (“Invalid column name 'nr_CGCCPF'”);
  - folha funciona (traz CPF, que é descartado);
  - o XML de Pato Branco também funciona.
- **Feito:**
  - Integrações → GOVBR ganhou:
    - “Endereço da API de dados abertos (opcional)”, “Entidade na API” e “Entidades de pessoal na API”;
    - **“Como buscar cada base”** para receitas, empenhos, diárias e pessoal, com as opções **Automático** (API; se falhar, XML), **Só API** e **Só XML**;
    - as demais bases vêm sempre do XML, e a tela explica por quê.
  - No automático, se a API falhar (inclusive com erro disfarçado de HTTP 200 ou formato desconhecido), a base vem do XML nessa execução, relendo o ano inteiro para não misturar os dois caminhos. A “Última execução” diz o caminho: “via API”, “via XML” ou “API falhou (…); usado o XML”.
  - “Só API” sem resposta registra a falha e mantém os dados anteriores.
  - Unidade gestora que não existe na API: o erro lista as que a API oferece.
  - “Como cada tela do portal é montada” mostra, por base:
    - o caminho escolhido;
    - a rota da API;
    - a coluna “Campo da API” ao lado do “Campo do XML”.
  - LGPD: CPF, descontos e líquido da API de pessoal são descartados antes de qualquer gravação e não aparecem nas amostras; a matrícula passa a ser guardada.
  - Console: campo opcional “GOVBR: API de dados abertos” no cadastro de órgão.
  - **Correção encontrada no ensaio:** em Pato Branco, todos os empenhos vêm com `QuantidadeDiasDiarias = 0.0000`, e todos viravam diárias. Agora só contam empenhos com dias > 0, objetivo de viagem ou natureza de diária (3.3.90.14/15). Em 11/2026 ficaram 15 diárias de 345 empenhos.
- **Ensaio real em Pato Branco (modo de teste, nada gravado):**
  - receitas pela API (previsão R$ 656,9 mi);
  - despesas: a API falhou e o automático usou o XML;
  - folha de 10/2026 pela API, com 200 servidores, matrícula e sem CPF;
  - licitações pelo XML;
  - todas as requisições com HTTP 200.
- **Testes:**
  - `tests/teste_govbr.py` ganhou a parte da API simulada: JSON dentro de string, erro com HTTP 200, paginação, só API, só XML, unidade inexistente, LGPD da folha e tela;
  - as 20 suítes e `teste_ativador.sh` passaram com o código montado.
- **Capturas** em `Docs/avaliacao-govbr-api/` (1366 e 390 px, axe sem violações).
- **Onde parou:** aguardando aprovação para implantar. Sem migração; não precisa de `provision atualizar`.

### Implantação da escolha API/XML da GOVBR (11/11/2026, aprovada: "Aprovo os passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 12h01 UTC.
- **Build e testes:** as 20 suítes e `teste_ativador.sh` passaram com a imagem nova.
- **Subida:** `up -d app` → `up -d worker` → `image prune`. Sem migração. App e worker sem reinícios nem erros no log.
- **Conferência:** portais 200; console 303 (login); timer do ativador ativo; o piloto continua com "Fonte: Sistema contábil da Prefeitura (Fiorilli)".
- `govbr-api` mesclado em `main` com a tag `govbr-api`.
- **Para usar em Pato Branco:**
  - cadastrar o órgão no console com sistema "GOVBR", portal `…/pronimtb/` e API `…/dadosabertos/`;
  - em Integrações → GOVBR, usar a unidade gestora "MUNICIPIO DE PATO BRANCO" (é o nome que a API e o XML usam);
  - deixar no automático ou escolher por base, e clicar em "Testar consulta".
- **Avisar a GOVBR:**
  - a rota de despesas da API de Pato Branco devolve erro do banco deles;
  - as descrições das receitas perdem a letra "o".

### Separação gestão × portais — análise e etapa A1: licença assinada (11/11/2026, ramo `separacao-a1-licenca`)
- **Análise** em `Docs/ANALISE-SEPARACAO-VPS.md`. A gestão fica na VPS atual; portais e painéis vão para uma VPS nova (o "nó"). O nó busca licenças assinadas na gestão; a gestão nunca acessa o nó.
  - O plano muda três decisões do `Docs/CLAUDE.md` (dois PostgreSQL, nginx próprio no nó, uma VPS a mais) e depende da confirmação do usuário antes das etapas B a E.
- **Usuário:** "inicie, é somente piloto pode reiniciar a qualquer momento" (etapa A aceita).
- **A1 feito:**
  - `PAPEL` no .env: `tudo` (padrão, igual a antes), `gestao` ou `no`.
  - `app/licenca.py`:
    - par Ed25519 da gestão, com a privada cifrada no banco de controle (chave derivada da SECRET_KEY);
    - documento por órgão: domínio, banco, tipo, módulos contratados, contrato e "válida até" (15 dias, `LICENCA_VALIDADE_DIAS`).
  - **Papel `tudo`:** o documento é montado na hora, sem cache, e o resultado é idêntico ao de antes.
  - **Papel `no`:** vale só a licença do cache com assinatura conferida.
    - licença vencida → carência (só o obrigatório; portal e transparência seguem no ar);
    - licença adulterada → recusada.
  - `modulos_do_orgao` e Funcionalidades leem a licença.
  - O roteamento por domínio no nó usa as licenças.
  - O nó não serve o console, e a gestão sozinha não serve portais.
  - Worker do nó: busca as licenças a cada 5 min, e a falha fica registrada.
  - Console:
    - "Nós e licenças": chave pública e impressão digital; cadastro de nó com o token mostrado uma vez (a gestão guarda o hash); troca de token com confirmação;
    - página do órgão: "Hospedagem e licença" (onde está hospedado, quando o nó buscou, o que está contratado).
  - API `GET /api/no/licencas` (gestão; só com o token do nó).
  - Migração `025_plataforma_licencas.sql` (`licenca_chaves`, `nos`, `orgaos.no_id`, `licencas_emitidas`, `licencas_cache`). O `provision atualizar` cria o par de chaves e mostra só a impressão digital.
- **Testes:**
  - `tests/teste_licenca.py`: papel "tudo" igual ao código antigo (inclusive mudança direta no banco); assinatura e adulteração; token uma vez; API 401; nó simulado (busca, gestão fora do ar, vencida → carência, adulterada, licença antiga não sobrescreve); papel "gestao";
  - as 21 suítes e `teste_ativador.sh` passaram com o código montado;
  - prévia com cópia dos bancos: as 12 páginas do piloto **idênticas** ao ar.
- **Onde parou:** aguardando aprovação para implantar A1. Tem migração. Ordem: `up -d app` → `provision atualizar` → `up -d worker`.

### Implantação da etapa A1 — licença assinada (11/11/2026, aprovada: "Aprovo os passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 14h47 UTC.
- **Build e testes:** as 21 suítes e `teste_ativador.sh` passaram com a imagem nova.
- **Subida:** `up -d app` → `provision atualizar` (migração 025 aplicada; par de chaves da gestão criado, impressão `fd7846e9e9f4a934`) → `up -d worker` → `image prune`. Sem reinícios nem erros no log.
- **Conferência:**
  - portais, transparência, Diário e login do painel 200; console 303 (login);
  - `/api/no/licencas` sem token: 401;
  - módulos do piloto iguais (Prefeitura com Diário e Painel; Câmara com integração e emendas);
  - nenhum nó cadastrado; timer do ativador ativo.
- `separacao-a1-licenca` mesclado em `main` com a tag `separacao-a1`.
- **Próximo:** A2 — banco local do nó (tabelas operacionais saem do banco de controle).

### Separação gestão × portais — etapa A2: banco local do nó (11/11/2026, ramo `separacao-a2-local`)
- **Usuário:** "Sim, etapa A2".
- **Feito:**
  - `db.LOCAL`: banco das tabelas operacionais. No papel `tudo`/`gestao` é o próprio banco de controle (como sempre); no papel `no` é o banco local do nó (`NO_BANCO`, padrão `no_local`).
    - Tabelas: fontes, coletas, consultas (amostras, testes, histórico), credenciais, dados públicos, indicadores públicos, pares e registro de remessas, tentativas de login, cache de licenças e aparência do login.
    - 58 consultas passaram a usar `db.LOCAL`; as que tocam o cadastro de órgãos, contratos e módulos continuam no controle.
  - `app/orgaos.py`: o portal, o painel e o worker leem os órgãos por ele — no controle (papel `tudo`) ou nas licenças assinadas (papel `no`). Foram trocadas as 11 leituras diretas da tabela `orgaos` fora do console (worker, remessas, painel, Diário, importação, legislação da Câmara).
  - A licença leva também o plano e a cor do órgão.
  - `app/migrations_local/001_local.sql`: esquema do banco local, igual ao do controle e sem chave estrangeira para `orgaos`. O teste confere coluna por coluna.
  - `provision atualizar` no papel `no`: cria e atualiza o banco local e os bancos dos órgãos das licenças, sem tocar no controle.
  - Tentativas de login: as do painel dos órgãos vão para o banco local; as do console, para o controle.
  - `app/no_local.py`, ferramenta da virada:
    - `exportar NOME_DO_NO arquivo.zip` (gestão), só com as linhas dos órgãos do nó e permissão 600;
    - `importar arquivo.zip` (nó), numa transação só, conferindo SHA-256 de cada tabela, colunas e contagem — qualquer diferença desfaz tudo;
    - `conferir arquivo.zip`.
- **Testes:**
  - `tests/teste_no_local.py`:
    - esquema igual nas 13 tabelas;
    - exportação só do nó;
    - arquivo alterado e contagem errada recusados, com nada gravado;
    - nó simulado com banco local real: portal, transparência, Diário, dados abertos, Câmara, painel com login 2FA e integrações, worker com as mesmas fontes, coleta e tentativa de login gravadas no banco local, remessa Câmara → Prefeitura e provision do nó;
  - as 22 suítes e `teste_ativador.sh` passaram com o código montado;
  - prévia com cópia dos bancos: as 12 páginas do piloto **idênticas** ao ar, e o worker vê as mesmas 16 fontes ativas.
- **Implantação:** sem migração no banco de controle e sem `provision atualizar` (o banco local só nasce no nó). Ordem: `up -d app` → `up -d worker`.
- **Onde parou:** aguardando aprovação para implantar A2.

### Implantação da etapa A2 — banco local do nó (11/11/2026, aprovada: "Aprovo os passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 15h36 UTC.
- **Build e testes:** as 22 suítes e `teste_ativador.sh` passaram com a imagem nova.
- **Subida:** `up -d app` → `up -d worker` → `image prune` (sem migração no controle). Sem reinícios nem erros no log.
- **Conferência:**
  - portais, transparência, Diário e login dos dois painéis 200; console 303 (login); API de licenças sem token 401;
  - worker com as mesmas 16 fontes ativas; banco local = `plataforma` (papel "tudo"), órgãos pm-bora e cm-bora;
  - timer do ativador ativo.
- `separacao-a2-local` mesclado em `main` com a tag `separacao-a2`.
- **Próximo:** A3 — fila de ordens (o console deixa de escrever direto nos bancos dos órgãos).

### Separação gestão × portais — etapa A3: fila de ordens (11/11/2026, ramo `separacao-a3-ordens`)
- **Usuário:** "Sim, etapa A3".
- **Feito:**
  - `app/ordens.py`: o console não escreve mais direto nos bancos dos órgãos; registra uma **ordem** de uma lista fechada:
    - `criar_orgao`: banco do órgão, esquema, identidade, integrações, menus, layout e administrador. Leva só o **hash** da senha inicial; a senha em claro aparece uma vez no console;
    - `credencial`: gravar ou apagar credencial de fonte, sempre **cifrada** (mesma `CHAVE_CREDENCIAIS` na gestão e no nó).
  - **Órgão nesta VPS (papel "tudo"):** a ordem é executada na hora, no mesmo pedido, como antes.
  - **Órgão num nó:** a ordem fica na fila.
    - o nó busca em `GET /api/no/ordens` (token), confere a **assinatura** da gestão (cobre id, nó, tipo e conteúdo) e executa **uma vez só** (`ordens_feitas` no banco local);
    - o nó devolve o resultado em `POST /api/no/ordens/{id}`; se a gestão estiver fora do ar, informa depois sem executar de novo;
    - ordem adulterada e tipo fora da lista são recusados.
  - `provision.registrar_orgao` foi separado em `registrar_controle` (gestão: órgão, contrato, módulos) e `preparar_orgao` (quem hospeda). O piloto continua pelo caminho de sempre.
  - **Console:**
    - cadastro de órgão com "Hospedagem" (esta VPS ou um nó), mostrada só quando há nós cadastrados;
    - página do órgão com as últimas ordens;
    - "Nós e licenças" com as ordens na fila e com erro;
    - credencial gravada ou apagada vai, cifrada, para cada nó;
    - o editor de layout do console recusa órgão hospedado em nó (o ajuste é no painel do órgão).
  - Worker do nó: busca as ordens a cada minuto, depois das licenças.
  - Migrações: `026_plataforma_ordens.sql` (controle) e `migrations_local/002_local_ordens.sql` (nó).
- **Ficou para a A4, com o relatório do nó:** publicar o domínio de órgão hospedado em nó, porque precisa que os passos do ativador voltem para o console.
- **Testes:**
  - `tests/teste_ordens.py`:
    - cadastro igual ao de antes nesta VPS, com o login do administrador;
    - órgão no nó: ordem na fila, banco não criado na gestão, API 401 e isolamento entre nós;
    - nó simulado: executa, devolve, não repete, informa depois de queda da gestão, recusa ordem adulterada e tipo fora da lista, serve o portal e aceita o login com a senha mostrada no console;
    - credencial cifrada gravada, decifrada e apagada no nó;
  - as 23 suítes e `teste_ativador.sh` passaram com o código montado;
  - prévia com cópia dos bancos: as 12 páginas do piloto **idênticas** ao ar; 16 fontes ativas; migração 026 aplicada sem erro.
- **Implantação:** tem migração (026). Ordem: `up -d app` → `provision atualizar` → `up -d worker`.
- **Onde parou:** aguardando aprovação para implantar A3.

### Implantação da etapa A3 — fila de ordens (11/11/2026, aprovada: "Aprovo os passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 16h13 UTC.
- **Build e testes:** as 23 suítes e `teste_ativador.sh` passaram com a imagem nova.
- **Subida:** `up -d app` → `provision atualizar` (migração 026 aplicada) → `up -d worker` → `image prune`. O `provision atualizar` rodou uma segunda vez só para conferir a migração na saída; é idempotente e não mudou nada. Sem reinícios nem erros no log.
- **Conferência:**
  - portais, transparência, Diário e login dos dois painéis 200; console 303 (login); API de ordens sem token 401;
  - 16 fontes ativas; tabela de ordens vazia; nenhum nó; timer do ativador ativo.
- `separacao-a3-ordens` mesclado em `main` com a tag `separacao-a3`.
- **Próximo:** A4 — relatório do nó (saúde, coletas e espaço) e publicação de domínio de órgão hospedado em nó, com os passos voltando para o console.

### Separação gestão × portais — etapa A4: relatório do nó e domínio em nó (11/11/2026, ramo `separacao-a4-relatorio`)
- **Usuário:** "Sim, etapa A4".
- **Feito:**
  - `app/relatorio.py`: o nó envia à gestão (`POST /api/no/relatorio`, token), a cada 5 min ou a cada minuto com publicação de domínio em andamento:
    - versão, IP público (`VPS_IP` do .env do nó) e espaço em disco;
    - licença por órgão (válida/até quando), última execução de cada coleta e falhas em 24 h;
    - ordens com erro, domínios publicados e passos das ativações.

    **Sem dados pessoais**; limite de 256 KB.
  - **Domínio de órgão hospedado em nó:**
    - o console confere o DNS contra o **IP do nó** (do relatório), registra o pedido e manda a ordem `dominio`;
    - o nó põe o pedido na fila local, e o mesmo `deploy/ativador.sh` do nó publica: certificado, vhost a partir de `dominios_publicados`, `nginx -t`, recarga e conferência do HTTPS;
    - os passos voltam pelo relatório e atualizam o pedido no console ("no ar", `vhost_ativo`, registro "ativador do nó …");
    - relatório de outro nó não mexe no pedido.
  - **Ativador desta VPS (papel "tudo"):** o vhost e a lista de pendentes só levam órgãos hospedados aqui. Nada muda para o piloto (o vhost gerado é igual ao do ar).
  - **Console:**
    - "Nós e licenças": último relatório, IP, GB livres, versão, falhas de coleta e licença vencida;
    - página do órgão do nó: licença no nó e a tabela das coletas no nó.
  - Migrações: `027_plataforma_relatorio.sql` (controle) e `migrations_local/003_local_ativacoes.sql` (nó).
- **Testes:**
  - `tests/teste_relatorio.py`:
    - sem relatório não há IP do nó (pedido recusado);
    - relatório sem dados pessoais;
    - console mostra relatório e coletas;
    - DNS na gestão recusado e no IP do nó aceito;
    - ativador desta VPS ignora o pedido;
    - nó valida, publica e retira, com os passos no console;
    - relatório de outro nó ignorado; API 401, 413 e 400;
  - as 24 suítes e `teste_ativador.sh` passaram com o código montado;
  - prévia com cópia dos bancos: as 12 páginas **idênticas**; 16 fontes; vhost igual ao do ar.
- **Com a A4, a etapa A (código) fica completa.** As etapas B a E (VPS nova, ensaio, virada) dependem das decisões listadas em `Docs/ANALISE-SEPARACAO-VPS.md` (plano da VPS, validade da licença, nome do nó, janela) e da confirmação das três mudanças de decisão do `Docs/CLAUDE.md`.
- **Implantação:** tem migração (027). Ordem: `up -d app` → `provision atualizar` → `up -d worker`.
- **Onde parou:** aguardando aprovação para implantar A4.

### Implantação da etapa A4 — relatório do nó e domínio em nó (11/11/2026, aprovada: "Aprovo os passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 17h19 UTC.
- **Build e testes:** as 24 suítes e `teste_ativador.sh` passaram com a imagem nova.
- **Subida:** `up -d app` → `provision atualizar` (migração 027 aplicada) → `up -d worker` → `image prune`. Sem reinícios nem erros no log.
- **Conferência:**
  - portais, transparência, Diário e login dos dois painéis 200; console 303 (login);
  - APIs de licenças e de relatório sem token: 401;
  - 16 fontes ativas; vhost gerado pelo ativador sem blocos, igual ao do ar;
  - o timer do ativador rodou com o código novo às 17h30 UTC e saiu com sucesso.
- `separacao-a4-relatorio` mesclado em `main` com a tag `separacao-a4`.
- **Etapa A (código) completa:** licença assinada (A1), banco local do nó (A2), fila de ordens (A3), relatório e domínio em nó (A4). Tudo no papel "tudo", sem mudança para o piloto.
- **Próximo (B a E):** depende do usuário:
  - confirmar as três mudanças de decisão do `Docs/CLAUDE.md`;
  - plano e região da VPS nova;
  - validade da licença sem contato (sugestão: 15 dias);
  - nome do nó;
  - janela da virada;
  - cópia dos segredos (`.env`, chave do nó, certificado do Diário) feita por ele.

### Separação gestão × portais — fase 1: preparo desta VPS antes da VPS nova (11/11/2026, ramo `separacao-f1-preparo`)
- **Usuário:** "finalize o que necessita nessa vps sem derrubar os pilotos instalados, em outro momento vou iniciar a nova vps e informo aki".
- **Feito:**
  - **Domínios do piloto:** nesta VPS, pmbora e cmbora continuam no `portal-bora.conf` (fora do ativador), como antes. Quando estiverem hospedados num nó, o console libera a publicação pelo ativador do nó, como qualquer órgão (necessário na virada).
  - **Backup** (`deploy/backup.sh`): a lista de bancos passa a ser a do próprio servidor PostgreSQL, sem depender do banco de controle, que o nó não tem. Nesta VPS a lista é a mesma de hoje (plataforma, bd_pm_bora, bd_cm_bora); no nó, banco local e bancos dos órgãos. Sem nenhum banco: erro e saída.
- **Testes:** `tests/teste_relatorio.py` ganhou o caso do piloto (bloqueado aqui; liberado e enviado ao nó quando hospedado lá). As 24 suítes e `teste_ativador.sh` passaram com o código montado. Prévia com cópia dos bancos: as 12 páginas **idênticas**.
- **Implantação:** sem migração. O backup do primeiro passo já usa o script novo e serve de conferência. Ordem: `up -d app` → `up -d worker`.
- **Onde parou:** aguardando aprovação para implantar a fase 1. Depois disso, **nada mais falta nesta VPS antes da VPS nova**. O resto (cadastrar o nó, exportar, virada) acontece junto com as fases 2 a 4.

### Implantação da fase 1 — preparo desta VPS (11/11/2026, aprovada: "Aprovo os passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 18h36 UTC, já com o `backup.sh` novo: plataforma, bd_pm_bora, bd_cm_bora, dados e .env, como antes.
- **Build e testes:** as 24 suítes e `teste_ativador.sh` passaram com a imagem nova.
- **Subida:** às 15h47 (Brasília, antes do horário do Diário) `up -d app` → `up -d worker` → `image prune`. Sem migração, sem reinícios nem erros no log.
- **Conferência:** portais, transparência, Diário e login dos dois painéis 200; console 303 (login); 16 fontes ativas; timer do ativador ativo.
- `separacao-f1-preparo` mesclado em `main` com a tag `separacao-f1`.
- **Nesta VPS não falta mais nada antes da VPS nova.**
- **Próximo:** o usuário vai contratar a VPS nova e avisar. Então seguem as decisões pendentes e as fases 2 (montar o nó), 3 (ensaio), 4 (virada) e 5 (depois). Ver `Docs/ANALISE-SEPARACAO-VPS.md`.

### Instalador do nó de portais (12/11/2026, ramo `separacao-instalador-no`)
- **Usuário:** "ao invés de você fazer, tem como montar um script para rodar e já ir solicitando as informações faltantes, lembrando que uma VPS pode ter mais de um portal rodando nele".
- **Feito (`deploy/no/`):**
  - `instalar.sh` (roda na VPS nova, como root): guiado, idempotente, confirma cada etapa que altera o servidor e nunca mostra segredos (leitura sem eco; `.env` com permissão 600; registro em `logs/instalar-no.log` sem segredos).
    - Etapas: conferência, atualizações/fuso/NTP, Docker oficial, firewall, segredos da gestão, configuração do nó, nginx/certbot, portal, ativador/backup, conferência com a gestão.
    - `--verificar` só confere.
    - **Vários órgãos por nó:** nada por órgão no instalador; cada órgão chega pela licença, ordem e ativador.
    - **VPS compartilhada:** com 80/443 ocupadas por outro sistema, usa o nginx existente (pergunta container, pastas e rede).
  - `exportar_segredos.sh` (VPS da gestão): pacote 600 com o `.env` e `segredos/`, sem exibir nada.
    - **Descoberta:** `SECRET_KEY`, `TOTP_CHAVE`, `CPF_HMAC_CHAVE` e `CHAVE_CREDENCIAIS` precisam ser **iguais** no nó; a `SECRET_KEY` também valida os códigos de recuperação do 2FA e os códigos das edições do Diário. Isso corrige a sugestão anterior de trocar a `SECRET_KEY` no nó.
  - `empacotar.sh` (VPS da gestão): pacote de código de uma tag do git (sem `.env`, segredos, backups nem dados). **Não há repositório remoto**, por isso o pacote.
  - `docker-compose.no.yml`: sobreposição usada pelo nó via `COMPOSE_FILE` no `.env` (rede do nginx do nó; banco inicial `no_local`).
  - `proxy/docker-compose.yml` e `proxy/00-acme.conf`: nginx 1.26 e certbot próprios do nó; porta 80 padrão responde ao desafio do Let's Encrypt de qualquer domínio; renovação a cada 12 h.
  - `LEIA-ME.md`: o passo a passo.
  - `python -m app.relatorio enviar|ver` (usado na conferência do instalador).
  - `.gitignore`: pacotes, `.env.origem`, `.env.anterior-*` e o `conf.d` local do nginx do nó.
- **Testes:**
  - `tests/teste_instalador_no.sh`: instalador num contêiner descartável e sem rede, com docker/apt/systemd simulados e respostas automáticas. Confere:
    - o `.env` (31 itens);
    - segredos fora da tela e do log;
    - a pasta `segredos/` só para root;
    - conf.d, ativador, backup, firewall;
    - segunda rodada mantendo senha do banco e token;
    - VPS compartilhada;
    - recusas de token e chave inválidos.

    A cópia do teste exclui `.env`, segredos e backups da VPS.
  - `docker compose config` do nó (em pasta temporária, `.env` fictício): banco `no_local`, rede `portal-proxy`, alias `portal-web-app`.
  - `nginx -t` com `00-acme.conf`, o trecho comum e um domínio no formato do ativador (certificado de teste): ok.
  - `teste_relatorio` ok.
- **Sem mudança no que está no ar:** os scripts só rodam na VPS nova ou quando chamados; o app não precisa ser reimplantado.

### Console: formulários na largura toda (12/11/2026, ramo `console-largura`)
- **Usuário:** "dentro do gestao os formularios nao estao ocupando 100% do espaco".
- **Causa:** todo formulário `.campos` tem largura máxima de 760 px; no painel dos órgãos isso foi resolvido com `.form-tela`, mas no console não. O cadastro de órgão até tinha `.cadastro-orgao{max-width:none}`, mas a regra `form.campos` vencia; a troca de senha tinha 420 px fixos.
- **Feito:**
  - `main.console` na moldura do console e `.console form.campos{max-width:none}`: os formulários ocupam a caixa toda (1366 px: de 760 para 1028–1062 px).
  - Senha sem os 420 px fixos.
  - "Hospedagem e licença" e "Cadastrar nó": botões em linha comum (`.acoes`), porque a barra fixa cobria a escolha do nó.
  - Chave pública e códigos longos quebram a linha. A lista `dados-senha` vira uma coluna em telas de até 640 px: "Nós e licenças" no celular não rola mais para o lado.
  - CSS `v=15`.
- **Conferência:** medição no ambiente de teste em 1366 e 390 px das telas do órgão, cadastro, nós, credenciais, aparência e senha — nenhuma rolagem lateral. Capturas antes/depois em `Docs/avaliacao-console-largura/`. Testes do console (licença, cadastro, painel admin, ativação) ok.
- **Implantação:** só templates e CSS; sem migração. `up -d app` (o worker não muda).

### Implantação: console com formulários na largura toda (12/11/2026, aprovada: "Aprovo os passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 11h41 UTC.
- **Build e testes:** as 24 suítes e `teste_ativador.sh` passaram com a imagem nova.
- **Subida:** só o app (`up -d --no-deps app`), às 08h50 de Brasília; o worker não mudou e seguiu rodando. Sem reinícios nem erros no log.
- **Conferência:** portais e painéis 200; console 303 (login) e tela de login 200 com `admin.css?v=15`, com a regra nova servida.
- `console-largura` mesclado em `main` com a tag `console-largura`.

### Convite de primeiro acesso por e-mail e e-mail de saída no console (12/11/2026, ramo `convite-email`)
- **Usuário:**
  - "não deve ser gerado em tela e sim enviado via e-mail cadastrado, pois nem sempre o responsável está junto ao gestor na hora do cadastro";
  - "ao invés de inserir a configuração do e-mail direto no .env crie uma sessão dentro do gestor para configurar o e-mail de saída".
- **Feito:**
  - **Console → E-mail de saída** (`app/email_saida.py`):
    - servidor, porta, segurança (SSL, STARTTLS ou nenhuma), usuário, senha, remetente e nome;
    - a senha fica **cifrada** com a `CHAVE_CREDENCIAIS`, nunca volta para a tela nem para o registro, e vazio mantém a atual;
    - botão "Enviar teste", com o resultado sem segredos;
    - só a gestão envia; os nós não precisam de SMTP.
  - **Cadastro de órgão sem senha na tela** (`app/convites.py`):
    - o administrador recebe um **link de primeiro acesso** (uso único, 7 dias) e, ao abrir, cria a própria senha (12+ caracteres, não previsível) e cadastra o segundo fator no fluxo de sempre;
    - o banco do órgão guarda só o **hash** do link (vai nas ordens `criar_orgao`/`convite`);
    - a gestão guarda o link **cifrado** só até o e-mail sair;
    - o e-mail sai quando a ordem foi executada **e** o domínio do órgão responde. Enquanto isso, a página do órgão mostra o motivo: servidor do órgão, domínio fora do ar, e-mail de saída não configurado ou falha do SMTP (com nova tentativa a cada minuto pelo worker).
  - **Página do órgão → Acesso do administrador:**
    - situação do convite (aguardando, enviado, usado, vencido);
    - "Enviar/Reenviar convite" com confirmação: o link e a senha anteriores deixam de valer;
    - "usado" vem do banco do órgão (nesta VPS) ou do relatório do nó, que leva só **códigos** dos e-mails, sem dado pessoal.
  - **Painel do órgão:** `/admin/primeiro-acesso` (sem cache, sem referer; link inválido, usado ou vencido explicado; registro na auditoria).
  - Migrações `028_plataforma_email.sql` (controle) e `029_orgao_convite.sql` (órgãos).
- **Testes:**
  - `tests/teste_convite.py`:
    - e-mail de saída: validação, senha cifrada e nunca exibida, teste e falha de autenticação;
    - convite: espera o domínio, falha do SMTP e nova tentativa, e-mail com link sem senha;
    - primeiro acesso: senha fraca recusada, segundo fator, link usado e vencido recusados;
    - reenviar invalida a senha anterior; sem e-mail de saída fica aguardando; sem login não reenvia.
  - `apoio.py` com e-mail simulado; cadastro, GOVBR e ordens passaram a entrar pelo convite. O relatório continua sem dado pessoal (corrigido para levar só os códigos).
  - As 25 suítes e `teste_ativador.sh` passaram com o código montado.
  - Capturas em `Docs/avaliacao-convite/` (1366 e 390 px; axe sem violações; sem rolagem lateral).
- **Ainda não feito:** os usuários que o administrador do órgão cria dentro do painel continuam com senha provisória mostrada na tela; pode ser o próximo passo.
- **Implantação:** tem migração (028 e 029). Ordem: `up -d app` → `provision atualizar` → `up -d worker`. Depois, o usuário configura o e-mail de saída no console.
- **Ajuste pedido pelo usuário (12/11/2026):** "o email deve ser enviado mesmo com o dominio nao publicado ainda, e ao tentar fazer a senha e o 2fa, fazer somente se o dominio ja estiver publicado e o painel admin do portal no ar".
  - O e-mail sai **na hora** (só depende do e-mail de saída configurado).
  - O link aponta para a **gestão** (`https://<gestão>/convite?t=…`), que está sempre no ar. A gestão confere:
    - link inválido, substituído, usado ou vencido → explica;
    - convite ainda não gravado por quem hospeda → "ainda está sendo preparado", nada feito;
    - painel do órgão não publicado → "ainda não foi publicado", nada feito, volte depois (mostra até quando o convite vale);
    - painel no ar → encaminha para `https://<órgão>/admin/primeiro-acesso`, onde a senha e o 2º fator são criados.
  - A gestão guarda o hash do link para reconhecê-lo (`convites.token_hash`, na mesma migração 028 ainda não implantada).
  - O e-mail avisa que o painel pode ainda não estar publicado.
  - As 25 suítes e `teste_ativador.sh` passaram de novo com o código montado.

### Implantação: convite por e-mail e e-mail de saída (12/11/2026, aprovada: "Aprovo os passos" + snapshot "existe")
- Snapshot confirmado pelo usuário. Backup às 13h03 UTC.
- **Build e testes:** as 25 suítes e `teste_ativador.sh` passaram com a imagem nova.
- **Subida:** `up -d app` → `provision atualizar` (migrações 028 no controle e 029 nos dois órgãos) → `up -d worker` → `image prune`. Sem reinícios nem erros no log.
- **Conferência:**
  - portais e logins dos dois painéis 200; login do console 200;
  - `/convite` na gestão e `/admin/primeiro-acesso` no pmbora respondem e explicam o link inválido;
  - tabelas `email_saida` e `convites` criadas (nenhum convite ainda);
  - colunas do convite nos dois órgãos.
- `convite-email` mesclado em `main` com a tag `convite-email`.
- **Falta (usuário):** configurar a conta de envio em Console → E-mail de saída e mandar um teste. Até lá, convites de órgãos novos ficam "aguardando" com o motivo na página do órgão.

### Cadastro de órgão: campos da Câmara e de outro sistema aparecendo para Prefeitura (12/11/2026, ramo `cadastro-campos`)
- **Usuário:** "estou cadastrando um órgão prefeitura e aparece uma indagação de campos relacionados à Câmara, o que são e como preencher".
- **Causa:** o `console.js` esconde os campos com o atributo `hidden`, mas o CSS dos rótulos (`display:flex`) e das grades (`display:grid`) vencia o `hidden`. Por isso apareciam sempre: os campos "Câmara: … recebedor nas transferências" e os blocos Fiorilli e GOVBR, independentemente do tipo e do sistema escolhidos.
- **Correção:** `.cadastro-orgao [hidden]{display:none!important}` (só no formulário de cadastro); CSS `v=16`; `console.js?v=3`.
- **Conferência no navegador** (ambiente de teste), campos que aparecem em cada caso:

  | Tipo | Sistema | UF | Aparece |
  |---|---|---|---|
  | Prefeitura | nenhum | SP | só o TCESP |
  | Prefeitura | Fiorilli | SP | bloco Fiorilli, sem o campo da Câmara |
  | Prefeitura | GOVBR | PR | bloco GOVBR, sem o campo da Câmara e sem o TCESP |
  | Câmara | Fiorilli | SP | bloco Fiorilli com "recebedor nas transferências" |
  | Câmara | GOVBR | SP | bloco GOVBR com "recebedor" |

- **Implantação:** só CSS e telas; reiniciar o app.
- **Ajuste pedido pelo usuário:** "deveria ter um seletor solicitando qual a integração usa e mostrar somente os campos daquela integração… se tivéssemos 10 tipos de integração iria ficar muito poluído".
  - Cada sistema da transparência passa a ter **um bloco** marcado com `data-sistema="<valor do seletor>"`, e o script mostra só o bloco escolhido. Campos só de Câmara: `data-so-tipo="legislativo"`.
  - Sistema novo = opção em `cadastro.SISTEMAS` + um bloco com `data-sistema`; o script não muda.
  - `console.js?v=4`.
  - O teste da GOVBR deixou de depender do número da versão do script (foi o que parou a primeira tentativa de implantação).
  - Conferência no navegador: as cinco combinações iguais à tabela acima. `teste_govbr` ok.

### Implantação: cadastro de órgão com um bloco por sistema (12/11/2026, aprovada: "Aprovo os passos" + snapshot "existe"; depois "ajuste e publique")
- Snapshot confirmado pelo usuário. Backup às 13h37 UTC.
- **Primeira tentativa parada antes do reinício:** `teste_govbr` exigia `console.js?v=2`. Explicado ao usuário, que pediu "ajuste e publique" junto com o bloco por sistema.
- **Build e testes:** as 25 suítes e `teste_ativador.sh` passaram com a imagem nova.
- **Subida:** só o app (`up -d --no-deps app`), às 11h03 de Brasília. Sem reinícios nem erros no log.
- **Conferência:** portais e logins 200; o console serve `admin.css?v=16` (regra do `hidden` no cadastro) e `console.js?v=4` (blocos por `data-sistema`).
- `cadastro-campos` mesclado em `main` com a tag `cadastro-campos`.

### Órgão novo hospedado em nó: correção do worker da gestão (12/11/2026, ramo `orgao-no-local`)
- **Usuário:** cadastrou o órgão `prefbora` (domínio `pmbora.prefbora.cloud`, banco `bd_prefbora`) hospedado no nó `726025036.conectatech.tech`; "o e-mail não chegou".
- **Diagnóstico (só leitura):**
  - o nó nunca contatou a gestão (instalador não rodado ou não concluído) → ordem `criar_orgao` na fila; `bd_prefbora` ainda não existe;
  - o DNS do domínio já aponta para 72.60.250.36;
  - o convite saiu às 11h55 pelo SMTP `mail.bora.sp.gov.br` (aceito pelo servidor; a entrega depende dele: spam, quarentena ou fila).
  - Nome com erro de digitação ("Borã").
  - Perguntado se a ideia é um órgão novo (vazio) ou levar o piloto `pm-bora` com os dados (virada).
- **Problema encontrado:** o worker desta VPS tentava a cada minuto abrir `bd_prefbora` (rotina do Diário), com erro no log.
- **Correção:** no papel `tudo`/`gestao`, `orgaos.todos()` e o roteamento por domínio só consideram órgãos sem nó (`no_id IS NULL`). Os órgãos do nó são tratados pelo próprio nó.
- **Testes:**
  - `teste_ordens`: esta VPS não serve nem trata o órgão do nó; a rotina do Diário não tenta abrir o banco dele;
  - `teste_no_local`: as fontes são lidas antes de os órgãos irem para o nó;
  - as 25 suítes e `teste_ativador.sh` passaram com o código montado.
- **Implantação:** sem migração; reiniciar o app e o worker (o worker reiniciado também descarta a conexão presa ao banco inexistente).

### Instalação de nó pelo console, sem terminal na gestão (12/11/2026, ramo `instalacao-console`, sobre `orgao-no-local`)
- **Usuário:** "preciso que pelo gestão consiga gerar e baixar os pacotes e demais arquivos/componentes necessários a subir o novo portal na outra VPS, sem precisar fazer por código" (e "onde pego esses códigos no gestão, tem algum lugar para backup").
- **Feito (`app/instalacao.py`):** Console → Nós e licenças → **Preparar instalação** (por nó).
  - **Pacote de código:** a versão em produção (a imagem passa a levar `Dockerfile`, `docker-compose.yml`, `requirements.txt` e `deploy/` em `/srv/fonte`); sem segredos; versão em `app/VERSAO` (escrita na implantação, fora do git).
  - **Pacote de segredos:**
    - chaves que precisam ser iguais (lidas do ambiente do app, sem a senha do banco nem as senhas iniciais) e `segredos/`;
    - opcionalmente um **token novo** do nó com o endereço da gestão e a chave pública;
    - **cifrado** (AES-256-CBC, PBKDF2 600 mil iterações, formato `openssl enc`) com a **senha do pacote**, que não é guardada.
  - Para gerar: senha do pacote (2×, 12+ caracteres) + **senha e código do 2FA do gestor** (contam como tentativas de login).
  - **Links de uso único** (60 min) em `https://<gestão>/instalar/<token>`: a VPS nova baixa com `curl`. O pacote de segredos fica no disco só cifrado e é apagado no download ou ao vencer (limpeza pelo worker).
  - A tela mostra os 3 comandos para colar na VPS nova. Tudo vai para o registro do console, sem senha, token ou link.
  - **Instalador:** aceita o pacote `.enc` (pede a senha do pacote e decifra com `openssl`) e usa token, nó, gestão e chave que vierem no pacote, sem perguntar.
  - Migração `030_plataforma_instalacao.sql`.
- **Backup (resposta ao usuário):** esta VPS já faz backup diário às 5h em `/opt/portal_web/backups` (14 dias), mas ele fica dentro da própria VPS. Cópia externa sugerida.
- **Testes:**
  - `tests/teste_instalacao.py`: recusas (senha do pacote curta, senha e 2FA do gestor errados); token novo; registro limpo; código sem `.env` nem segredos; uso único; `openssl` abre com a senha certa e não abre com a errada; conteúdo; vencido e limpeza; sem login; sem fontes;
  - `teste_instalador_no.sh`: pacote cifrado com senha errada e certa, instalador preenchido, senha e token fora da tela e do log;
  - as 26 suítes, `teste_ativador.sh` e o ensaio do instalador passaram com o código montado; tela sem violações no axe.
- **Implantação (junto com `orgao-no-local`):** `app/VERSAO` → build → suítes → conferir o pacote de código na imagem nova → `up -d app` → `provision atualizar` (030) → `up -d worker`.
- **Implantado em 12/11/2026, 12:34–12:50 (Brasília), com aprovação do usuário e snapshot confirmado:**
  - backup às 12:34;
  - `app/VERSAO` = `instalacao-console (e7671e0)`;
  - na imagem nova: o pacote de código sai com 268 arquivos (~2,3 MB), com instalador, `Dockerfile` e `docker-compose.yml`, e sem `.env`, segredos nem backups;
  - as 28 linhas de teste com a imagem: tudo ok;
  - migração 030 aplicada;
  - conferências:
    - gestão → login; pm e cm: 200;
    - `/instalar/x`: 404;
    - `/nos/1/instalar` pede login;
    - `instalacao_links` criada (vazia);
    - worker sem erros do `bd_prefbora`;
    - app e worker sem reinícios.
- **Decisão do usuário (12/11/2026):** o órgão `prefbora` (`pmbora.prefbora.cloud`, `bd_prefbora`, nó 72.60.250.36) é um **órgão novo e vazio**. Não é a mudança do piloto: `pm-bora` e `cm-bora` continuam nesta VPS com os dados, e não há virada para agendar por causa dele.

### Correção do cadastro do órgão pelo console (12/11/2026, ramo `orgao-editar`)
- **Usuário:** "não tem opção de edição do cadastro no órgão, nem no contrato" (para corrigir o nome "Borã" do prefbora).
- **Contrato:** a edição já existia no quadro "Licença" da tela do órgão (número, processo, início, fim e carência → "Salvar dados").
- **Feito:** quadro **Dados do cadastro** na tela do órgão (`POST /orgao/{id}/cadastro`).
  - Nome e cor: valem na gestão (console, e-mails do convite, licença).
  - Enquanto a ordem `criar_orgao` estiver **na fila do nó**, também é possível corrigir a identidade inicial (nome, cor, CNPJ, endereço, telefone, e-mail e horário), que vai junto na ordem. A ordem só é assinada na entrega, então não há conflito. O CNPJ corrigido atualiza também a integração com o PNCP.
  - Depois que o órgão é criado, o que aparece no portal fica com o administrador do órgão (painel → Identidade).
  - Identificador, tipo, município, domínio e banco não mudam por aqui.
  - Validações (nome com 3 a 160 caracteres, cor `#RRGGBB`, CNPJ); "Nada mudou"; registro no console.
- **Testes:** `teste_ordens` cobre as recusas, a correção na gestão e na ordem pendente, o nó criando o órgão já com o nome corrigido e o órgão já criado (sem os campos de identidade). As 26 suítes, `teste_ativador.sh` e o ensaio do instalador passaram com o código montado.
- **Implantação:** sem migração; build → suítes → `up -d app` (o worker não muda, mas a imagem é a mesma: `up -d worker`).
- **Implantado em 12/11/2026, 13:04–13:18 (Brasília), com aprovação do usuário e snapshot confirmado:**
  - backup às 13:04;
  - `app/VERSAO` = `orgao-editar (e0cca30)`;
  - 28 linhas de teste com a imagem: tudo ok;
  - `up -d app` e `up -d worker`;
  - conferências:
    - pm e cm: 200;
    - gestão, `/orgao/3` e `POST /orgao/3/cadastro` sem login → login;
    - sem erros no log;
    - sem reinícios.
  - O prefbora segue com a criação na fila do nó (nome ainda "Borã"), à espera da correção pelo usuário na tela.

### Instalação de nó: rever a tela dos comandos e botão (12/11/2026, ramo `instalacao-revisitar`)
- **Usuário:** "depois de preparada a tela para instalação, se você sair dela não tem mais acesso, tem que gerar novamente; deve ter opção para revisitá-la, e a opção Preparar instalação deve ser um botão e não um link".
- **Feito:**
  - Enquanto os links valem (60 min), a tela **Preparar instalação** do nó mostra de novo os **Pacotes preparados**: comandos, situação de cada pacote (aguardando ou baixado, com hora e IP) e validade.
  - O link fica guardado **cifrado** (chave derivada da `SECRET_KEY`, como no convite), só até ser baixado, vencer ou ser cancelado.
  - A senha do pacote continua sem ser guardada.
  - Gerar redireciona para a tela (atualizar a página não gera de novo).
  - Gerar de novo encerra os links anteriores; o botão **Cancelar estes links** faz o mesmo, apaga o pacote do disco e fica no registro.
  - Para gerar de novo com links válidos, o formulário fica em "Gerar novos pacotes".
  - Em Nós e licenças, **Preparar instalação** virou botão.
  - Migração `031_plataforma_instalacao_rever.sql`: colunas `token_cifrado`, `lote`, `token_novo` e `cancelado_em`.
- **Testes (as 26 suítes, `teste_ativador.sh` e o ensaio do instalador passaram com o código montado).** `teste_instalacao` cobre:
  - tela revista com os mesmos links;
  - link guardado só cifrado;
  - sem login não vê;
  - código baixado e segredos ainda disponíveis;
  - os dois baixados: só o passo do instalador;
  - gerar de novo cancela os anteriores;
  - cancelar: links 404, arquivo e link apagados, registro;
  - botão em Nós e licenças.
- **Implantação:** migração 031; build → suítes → `up -d app` → `provision atualizar` → `up -d worker`.
- **Implantado em 12/11/2026, 13:56–14:10 (Brasília), com aprovação do usuário e snapshot confirmado:**
  - backup às 13:56;
  - `app/VERSAO` = `instalacao-revisitar (e7c69f8)`;
  - 28 linhas de teste com a imagem: tudo ok;
  - migração 031 aplicada (4 colunas);
  - conferências:
    - pm e cm: 200;
    - gestão, `/nos`, `/nos/1/instalar` e cancelar sem login → login;
    - `/instalar/x`: 404;
    - sem erros no log;
    - sem reinícios.

### Cabeçalho da Prefeitura no padrão da Câmara (12/11/2026, ramo `cabecalho-padrao-camara`)
- **Usuário:** "as fontes dos portais da Câmara com o da Prefeitura ainda estão diferentes, quero que utilize o mesmo padrão da Câmara no da Prefeitura, já solicitei isso e não foi aplicado" (pedido de 10/11).
- **Medição dos portais no ar (1366 px):** família, tamanhos e pesos já iguais em todos os elementos comuns (Public Sans, 17 px de base, título do destaque 50 px, títulos de seção 26 px etc.); isso foi feito em `visual-prefeitura`. O que continuava diferente era a **composição do nome no cabeçalho**:
  - Prefeitura: "Prefeitura Municipal de" pequeno e só **"Borá"** em destaque;
  - Câmara: "Poder Legislativo" pequeno e o **nome completo** em destaque.
- **Feito (para todos os órgãos, sem código por órgão):**
  - o cabeçalho usa sempre o padrão da Câmara: linha pequena = prefixo, destaque = nome completo;
  - prefixo padrão da Prefeitura passa a ser **"Poder Executivo"**;
  - `provision atualizar` troca o prefixo antigo padrão ("Prefeitura Municipal de") por "Poder Executivo"; prefixo escolhido pelo órgão não muda;
  - o nome curto (município) continua nos menus e títulos ("Conheça Borá", "Borá em números", Diário);
  - textos de ajuda do painel → Identidade atualizados.
- **Conferência na prévia (cópia dos bancos):** nas 3 larguras, Prefeitura e Câmara com o mesmo padrão e tamanhos:
  - 1920 px: 13/22 px;
  - 1366 px: 13/21 px;
  - 390 px: 13/25 px, nome em duas linhas nos dois;
  - sem rolagem horizontal.
  Capturas em `Docs/avaliacao-cabecalho/`.
- **Testes:**
  - `teste_cadastro_orgao`: cabeçalho de órgão novo; troca do prefixo antigo; prefixo escolhido mantido;
  - as 28 linhas passaram com o código montado.
- **Implantação:** sem migração SQL; build → suítes → `up -d app` → `provision atualizar` (troca o prefixo do pm-bora) → `up -d worker`.
## 12/11/2026 20:35 — Instalador do nó mais legível (ramo `instalador-no-legivel`, só código; nada alterado na VPS)
Pedido: o script estava complicado e sem comentários; era preciso parar no meio para descobrir os diretórios do nginx; a tela parecia travada nas atualizações.
- `deploy/no/instalar.sh`:
  - comentários em blocos: o que cada etapa faz e por quê; etapas numeradas "N/10";
  - **descoberta do nginx existente pelo Docker** (`descobrir_nginx`):
    - o container que publica 443/80;
    - as pastas montadas em `/etc/nginx/conf.d` e `/etc/letsencrypt`;
    - a rede;
    - o certbot que monta a mesma pasta de certificados.

    Mostra o que encontrou e pede só Enter. Pergunta apenas o que faltar (ex.: nginx fora do Docker). Confere se nginx e certbot compartilham `/var/www/certbot`;
  - **andamento** (`rodar` / `esperar`): nos passos demorados (apt, Docker, imagem, banco, app, provision, worker, nginx próprio), mostra na mesma linha o indicador girando, o tempo decorrido e a última linha do registro; também indica `tail -f logs/instalar-no.log` e o tempo total no fim;
  - esperas de banco e app agora param com mensagem clara depois de 2 minutos (antes seguiam em silêncio).
- Conferido, só leitura, nesta VPS: a descoberta achou `nginx`, `/opt/hotspot/nginx/conf.d`, o volume `hotspot_nginx-certs`, a rede `hotspot_shared-net` e o certbot `certbot` (os mesmos valores usados pelo ativador daqui).
- `tests/teste_instalador_no.sh`: o caso de VPS compartilhada agora confirma os dados descobertos com Enter; novo caso sem descoberta (pergunta um a um). Ensaio: tudo ok.
- `deploy/no/LEIA-ME.md` atualizado.
- Publicação: o instalador é baixado no pacote de código gerado pelo console a partir da imagem em produção; vale para novos pacotes depois do deploy.

## 12/11/2026 21:03 — Publicados juntos: cabeçalho padrão Câmara + instalador do nó legível (aprovado; snapshot confirmado pelo usuário)
- Backup antes: bd_cm_bora, bd_pm_bora, plataforma ok.
- Imagem `cabecalho-padrao-camara+instalador-no-legivel (e042f9f)`. Suítes contra a imagem: 28 linhas, todas sem erro.
- app → `provision atualizar` (pm-bora: identidade completada, prefixo "Poder Executivo"; cm-bora sem mudança) → worker; prune.
- Conferido, só leitura:
  - pmbora 200 com `Poder Executivo` + **Prefeitura Municipal de Borá**;
  - cmbora 200 com `Poder Legislativo` + **Câmara Municipal de Borá**;
  - gestão 303 (login);
  - versão certa; reinícios 0; sem erros no log;
  - o instalador novo está na imagem (`/srv/fonte`), então os pacotes gerados a partir de agora já saem com ele (links gerados antes deste deploy levam o script antigo: gere de novo).

## 12/11/2026 21:40 — Nó em VPS com Dokploy/Traefik e proteções de VPS compartilhada (ramo `proxy-traefik`, só código; nada alterado na VPS)
Pedido: a VPS nova não tem nginx, só o Traefik do Dokploy, e já tem outros serviços no ar. O usuário aprovou o modo Traefik com as proteções.
- **Ativador** (`deploy/ativador.sh`), com `PROXY_MODO=traefik`:
  - grava só `portal-orgaos.yml` na pasta de rotas dinâmicas do Traefik;
  - não usa certbot nem nginx e não faz reload (o Traefik emite e renova o certificado);
  - recusa domínio que já esteja em outra rota (arquivos da pasta e rótulos de containers e serviços);
  - confere o HTTPS por até ~2 min e retira o domínio se falhar.

  O temporário fica fora da pasta do proxy. O modo nginx não mudou.
- **App** (`app/ativacao.py`): `vhost --formato traefik` gera o arquivo em JSON, que também é YAML válido e por isso nunca sai malformado.
  - Tudo leva o prefixo `portal-orgaos-`.
  - Mesmas proteções do `portal-comum.inc`: nosniff, Referrer-Policy, HSTS, envio até 25 MB, compressão e http → https.
- **Instalador** (`deploy/no/instalar.sh`):
  - detecta VPS compartilhada;
  - etapa 2 desligada por padrão; se pedida, segura os pacotes do Docker (`apt-mark hold`), `NEEDRESTART_MODE=l` e não muda o fuso;
  - etapa 4 não liga o ufw por padrão;
  - etapa 7 descobre o Traefik: container, pasta dinâmica (lida do `traefik.yml` ou dos argumentos), rede (exige overlay attachable), entradas 80/443, resolvedor e `watch`. Mostra tudo e pede Enter;
  - drop-in do ativador com `PROXY_MODO` e `TRAEFIK_*`;
  - backup às 02h00 de Brasília também com o servidor em UTC.
- **IP do visitante**: `config.ip_cliente` usa X-Real-IP (nginx e Traefik), senão o último X-Forwarded-For. Antes era o primeiro, que o visitante podia inventar. Vale para login, avaliação, console e licenças.
- Testes:
  - `teste_ativador.sh`: cenários Traefik;
  - `teste_instalador_no.sh`: VPS com Dokploy simulada (descoberta, nada gravado na pasta do Traefik, nenhum reinício, Docker segurado), também sem PyYAML;
  - `teste_ativacao.py`: rotas Traefik e IP.

  Todas as suítes: 28 linhas ok.
- Falta: confirmar os nomes reais na VPS nova (container, pasta, rede, resolvedor), com as 4 saídas só de leitura pedidas. O instalador mostra o que descobriu antes de usar.

## 12/11/2026 21:45 — Publicado `proxy-traefik` (aprovado; snapshot confirmado pelo usuário)
- Backup antes: bd_cm_bora, bd_pm_bora e plataforma ok.
- Imagem `proxy-traefik (32ce6ee)`. Suítes contra a imagem: 28 linhas, todas sem erro.
- Sequência: app → `provision atualizar` (sem mudanças nos órgãos) → worker → prune.
- Conferido, só leitura:
  - pm e cm respondem 200; a gestão responde 303 (login);
  - versão certa; 0 reinícios; sem erros no log;
  - o ativador desta VPS segue no modo nginx (timer ativo, última execução com status 0);
  - o instalador novo (com Traefik) está no pacote de código (`/srv/fonte`).
- Para a VPS nova com Dokploy: gerar os pacotes de novo no console (os links anteriores levam o instalador antigo) e rodar o instalador. Nas etapas 2 e 4, Enter pula. Na etapa 7, escolher o Traefik e conferir os dados descobertos.

## 14/11/2026 15:41 — Nó: certificados do INEP e credenciais de fontes (ramo `credenciais-e-certs-no`, código)
Problemas vistos no nó do prefbora (VPS com Dokploy):
- **INEP:** todas as consultas falhavam com `CERTIFICATE_VERIFY_FAILED`. O instalador gravava `CERTS_DIR` (pasta de certificados do proxy, vazia no modo Traefik) no `.env` do nó. O app lê o `.env` e usava esse mesmo nome para a pasta dos certificados intermediários do INEP (`deploy/certs`), por isso não os encontrava.
- **IEG-M (TCESP):** o teste falhava porque a credencial foi cadastrada em 07/11, antes de o nó existir. O console só a enviava aos nós no momento da gravação, então o nó nunca a recebeu.

Correções:
- **App:** a pasta dos intermediários passa a se chamar `CERTS_INTERMEDIARIOS`, e valor vazio usa o padrão da imagem. `CERTS_DIR` não afeta mais o app.
- **Instalador:** grava `PROXY_CERTS_DIR` no `.env`, lê o nome antigo como reserva e remove `CERTS_DIR` do `.env`. O drop-in do ativador não muda.
- **Console, envio de credenciais:**
  - na consulta de ordens, o nó recebe sozinho, cifradas, as credenciais que ainda não tinha (uma vez por gravação, sem repetir);
  - "Preparar instalação" com token novo põe todas na fila;
  - novo botão "Reenviar aos nós" em Credenciais de fontes.
- **Testes:**
  - `teste_ordens`: nó tardio recebe, não repete, reenvio cifrado;
  - `teste_painel_fontes`: `CERTS_DIR` vazio não esconde os intermediários;
  - `teste_instalador_no`: `.env` sem `CERTS_DIR`;
  - 28 suítes, ativador e instalador ok.
- **Ainda não implantado** (aguarda aprovação). O nó do prefbora só recebe as correções com pacote novo. Até lá, os contornos:
  - no nó: `sed -i '/^CERTS_DIR=/d' .env && docker compose up -d app worker`;
  - na gestão: gravar de novo a credencial do IEG-M.

## 14/11/2026 17:01 — Implantação: credenciais-e-certs-no (b2eb825)
- Aprovação do usuário ("Aprovo, existe snapshot").
- Executado: backup (bd_pm_bora, bd_cm_bora e plataforma ok), imagem gerada e 28 suítes ok contra a imagem.
- Reinício adiado para 17h01, depois da janela do Diário; em seguida, `provision atualizar` (sem migração nova) e subida do worker.
- Conferido:
  - pm e cm respondem 200 e a gestão 303;
  - versão certa;
  - o app acha 1 certificado intermediário do INEP;
  - sem erros nos logs.
- prefbora (nó):
  - a credencial do IEG-M chegou ao nó (ordem 8 feita às 13h34), e o diagnóstico no nó deu legível com HTTP 200;
  - o teste do painel não fazia requisição porque, no órgão novo, o IEG-M começa em modo **manual**, o padrão do catálogo; o administrador liga em Painel de indicadores → Município e gestão → IEG-M → Modo de atualização;
  - o INEP no nó continua dependendo do pacote novo ou do contorno no `.env`.

## 15/11/2026 — Ajustes pedidos pelo órgão: notícias, comunicados, álbuns, Conheça e portal oculto (ramo `ajustes-noticias-albuns`, código)
- **Data da notícia e do comunicado:** dois campos opcionais (data e hora) no lugar do `datetime-local`, que o navegador bloqueava quando ficava meio preenchido. Data em branco = momento da aprovação/publicação; hora em branco = 08h00.
- **Texto alternativo opcional** em todas as imagens do painel:
  - capa da notícia, álbuns, perfis do Conheça, vereadores, imagens da identidade e imagens no corpo do texto;
  - vazio = imagem decorativa (`alt=""`); na galeria, usa o título da foto ou "Foto N do álbum …";
  - a migração 032 remove a trava de 5 caracteres no banco (`album_fotos` e `perfil_fotos`).
- **Ponto focal:** no lugar dos dois números, clique na imagem (ou setas do teclado). As prévias dos recortes acompanham na hora, inclusive para a imagem recém-escolhida.
- **Arquivados:** "Todos" deixa de mostrar o que está arquivado em notícias/páginas, comunicados (nova aba "Arquivados") e Carta de Serviços (nova aba "Arquivadas").
- **Tipos de comunicado e categorias de álbum:** lista editável (adicionar, renomear, remover) no lugar do texto separado por vírgulas.
  - Renomear um tipo atualiza os comunicados que o usam; um comunicado antigo mantém o tipo removido.
  - Remover uma categoria deixa os álbuns dela sem categoria.
- **Comunicados no portal:** título à esquerda e etiqueta do tipo à direita.
- **Conheça:**
  - sai do painel a seção "Fotos do bloco", que o portal não usava mais (as fotos ao lado são as dos perfis em destaque);
  - gentílico e fundação/emancipação voltam a aparecer (o bloco mostrava só 6 números; agora até 8);
  - botão "Galeria de fotos" quando há álbum publicado e o bloco da galeria está desligado.
- **Álbuns:**
  - no painel, grade de miniaturas paginada (48 por página), edição de uma foto por vez e envio de até 20 fotos de uma vez;
  - no portal, álbum paginado (40 por página).
- **Bloco novo "Galeria de fotos"** na página inicial. Entra oculto; o órgão liga e posiciona em Página inicial.
- **Portal oculto enquanto é configurado** (Funcionalidades → Visibilidade do portal):
  - quem não entrou no painel do órgão vê "Portal em preparação" (HTTP 503, `noindex`);
  - a equipe vê o portal com uma faixa de aviso;
  - a API pública e o login seguem abertos;
  - o ativador passou a conferir o domínio por `/admin/login`, para não retirar o domínio de um portal oculto.
- **Testes:**
  - nova suíte `tests/teste_ajustes_portal.py`;
  - as suítes antigas que exigiam texto alternativo e "Fotos do bloco" foram atualizadas para a regra nova.
- **Não implantado** (aguarda aprovação).

## 15/11/2026 21:40 — Implantação: ajustes-noticias-albuns (cbfd56f)
- Aprovação do usuário ("Aprovo, existe snapshot").
- Executado: backup (bd_pm_bora, bd_cm_bora e plataforma ok), imagem gerada e 29 suítes ok contra ela.
- Subida às 21h39, fora da janela do Diário, com `provision atualizar`.
- Conferido:
  - migração 032 aplicada nos dois órgãos (sem trava de texto alternativo);
  - bloco "Galeria de fotos" acrescentado oculto;
  - os dois portais continuam publicados (sem `portal_oculto`);
  - pm e cm respondem 200 em / e em /admin/login;
  - a gestão responde 303;
  - versão certa;
  - sem erros nos logs;
  - timer do ativador ativo (agora confere os domínios em /admin/login).

## 15/11/2026 — Vitrine de notícias e comunicados, coluna à direita, previsão do tempo e editor ampliado (código; branch vitrine-tempo-editor)
Pedido do usuário: Comunicados e Notícias no modelo da imagem enviada; telas do admin e páginas de notícias e comunicados em 100% da largura; editor de texto com mais formatação; coluna com as 5 últimas notícias e os 5 últimos comunicados; previsão do tempo no portal.
- **Vitrine na página inicial** (o mesmo desenho para Notícias e Comunicados):
  - destaque com imagem e texto lado a lado;
  - 3 cartões com imagem, data, título e "Continue lendo";
  - lista de títulos e o botão "Todos";
  - cada cartão é um link só;
  - o desenho se ajusta à largura disponível (container query);
  - Comunicados passa a ocupar a largura toda, com "Serviços mais acessados" logo abaixo.
- **Miniatura do comunicado:** vem do 1º anexo em PDF (1ª página, gerada pelo Ghostscript em modo seguro, com tempo-limite) ou imagem.
  - Sem anexo assim, mostra o quadro neutro na cor do portal.
  - A miniatura (`/anexo/<arquivo>/capa`) segue a mesma regra de visibilidade do anexo.
  - Não houve mudança de esquema.
- **Notícias e comunicados em largura total** (página da notícia, página do comunicado e as duas listas), com coluna à direita:
  - previsão do tempo;
  - últimas 5 notícias (some no período eleitoral);
  - últimos 5 comunicados.
  - No celular, a coluna vai para o fim.
- **Previsão do tempo:**
  - nova fonte `tempo` (Open-Meteo, dados abertos CC BY 4.0, sem chave), pelo centro do município informado pelo IBGE (código IBGE do órgão; nada específico de Borá);
  - roda de hora em hora, e Prefeitura e Câmara do mesmo município compartilham a coleta;
  - previsão com mais de 6 h não aparece;
  - novo bloco da página inicial "Previsão do tempo", que entra logo antes de Comunicados;
  - testado o acesso a partir da VPS: o Open-Meteo responde e o INMET não.
  - Migrações:
    - 033 (controle) e `migrations_local/004` (nó) incluem `tempo` na lista de fontes;
    - as migrações 009, 011, 014, 016 e 024 passaram a ter a lista completa, porque são reaplicadas em ordem. Antes faltava `govbr` nelas, o que quebraria a atualização de um nó com fonte GOVBR.
- **Editor de texto** (notícias, comunicados, páginas, Conheça):
  - estilo do parágrafo (Título de seção, Subtítulo, Título menor, Citação);
  - desfazer/refazer;
  - sublinhado, tachado, marca-texto, sobrescrito e subscrito;
  - alinhamento (por classe, nunca `style`);
  - recuo de lista;
  - link com diálogo próprio (Ctrl+K) e botão para remover link;
  - linha divisória;
  - tabela com acrescentar/apagar linha e coluna;
  - imagem centralizada;
  - vídeo do YouTube (vira player youtube-nocookie no portal);
  - ver o código HTML;
  - tela cheia;
  - contagem de palavras.
  - O servidor continua limpando tudo por lista fechada (nh3).
- **Admin em largura total:** as telas com editor (notícia, comunicado etc.) saem do limite de 760 px, com os campos curtos em colunas.
- **Testes:**
  - nova suíte `tests/teste_vitrine_tempo.py` (dados fictícios; a previsão de teste é gravada à mão, sem consulta real);
  - `teste_ajustes8` e `teste_fase8` foram atualizados para a marcação nova;
  - nas capturas (ambiente de teste), o axe (WCAG 2.1 AA) não apontou nada na página inicial, na notícia, no comunicado, nas listas e no editor, e não há rolagem horizontal em 1366 e 390 px.
- **Implantado na gestão em 15/11/2026, 12h31 (Brasília)**, com aprovação do usuário ("Aprovo, existe snapshot"):
  - mescla `acdb02f` no main; backup `deploy/backup.sh` ok (plataforma, bd_pm_bora, bd_cm_bora); versão `vitrine-tempo-editor (acdb02f)`;
  - as 30 suítes passaram contra a imagem nova;
  - `provision atualizar` aplicou a 033 e acrescentou, em pm-bora e cm-bora, a fonte `tempo` e o bloco `tempo` antes de Comunicados;
  - primeira coleta real: pm-bora 25,9 °C agora, 4 dias de previsão; cm-bora reaproveitou a mesma previsão (mesmo município);
  - conferido: as páginas iniciais, /noticias e /comunicados respondem 200 com portal.css v=26, a previsão do tempo e a coluna à direita. A Câmara ainda não tem comunicados cadastrados, por isso o bloco aparece vazio.
- **Falta:** atualizar o nó do prefbora (pacote novo do console e o instalador; na etapa 8, `s`, para a migração local 004).

## 15/11/2026 — Ajuste da vitrine de Comunicados e da faixa do tempo (código; branch ajuste-vitrine-tempo)
Pedido do usuário (após ver no ar): Comunicados no mesmo tamanho e posição de antes, mudando só os alinhamentos como na referência; previsão do tempo em faixa de largura total, mais discreta.
- **Comunicados** volta para a metade da largura, ao lado de "Serviços mais acessados", como era antes. O desenho da referência (destaque com imagem ao lado do texto, 3 cartões, lista) se ajusta à largura da coluna:
  - em coluna estreita, títulos e botões ficam menores e a lista mostra título e data um embaixo do outro;
  - no celular, os cartões viram linhas com miniatura à esquerda.
- **Previsão do tempo:** faixa de uma linha em largura total, sem quadros, com ícones e textos em cinza: agora (temperatura, condição, umidade, vento), os 4 dias (máxima/mínima e chance de chuva) e a fonte (Open-Meteo, CC BY 4.0) com o horário da atualização.
- portal.css v=27. Testes: `teste_vitrine_tempo` ganhou a checagem "Comunicados ao lado de Serviços"; `teste_vitrine_tempo`, `teste_escala`, `teste_ajustes8` e `teste_fase8` passaram. Capturas no ambiente de teste (dados fictícios) em 1366, 1000 e 390 px: sem rolagem horizontal; o axe não apontou nada.
- **Implantado na gestão em 15/11/2026, 12h59 (Brasília)**, com aprovação do usuário ("Aprovo, existe snapshot"): mescla `3217a53`; backup ok (plataforma, bd_pm_bora, bd_cm_bora); versão `ajuste-vitrine-tempo (3217a53)`; as 30 suítes passaram contra a imagem nova; `provision atualizar` sem blocos novos. Conferido: as páginas iniciais da Prefeitura e da Câmara e /comunicados respondem 200, com portal.css v=27, Comunicados ao lado de Serviços e a faixa do tempo nova.
- **Falta:** o nó do prefbora recebe esta versão junto com a anterior (pacote novo do console e o instalador; na etapa 8, `s`).

## 15/11/2026 — Comunicados de volta à lista e previsão do tempo sobre a foto principal (código; branch comunicados-lista-tempo)
Pedido do usuário: o bloco Comunicados devia continuar como era (lista), mudando só o alinhamento e o posicionamento; a previsão do tempo numa faixa logo abaixo do cabeçalho, flutuando sobre a foto principal, só com hoje e amanhã; o restante numa página própria.
- **Comunicados na página inicial:** voltou a ser a lista ao lado de "Serviços mais acessados" (sem destaque nem cartões), em duas colunas (pedido seguinte do usuário): à esquerda o tipo (Comunicado, Aviso…) alinhado à direita; à direita o título e, embaixo, a data; linhas finas entre os itens e o botão "Todos os comunicados" no fim. As miniaturas dos PDFs continuam na página /comunicados.
- **Previsão sobre a foto principal:** faixa translúcida no alto da foto, com agora, Hoje e Amanhã (máxima/mínima e chance de chuva) e o botão "Previsão completa". No celular vai para o alto da foto e quebra em linhas. Sem a foto principal (bloco "hero" desligado), a previsão aparece como faixa discreta no lugar do bloco "Previsão do tempo", também só com hoje e amanhã. Desligar o bloco "Previsão do tempo" tira a faixa da foto.
- **Página /tempo (nova):** agora (temperatura, condição, umidade, vento) e os próximos dias (condição, máxima/mínima, chance e milímetros de chuva), com a fonte (Open-Meteo, CC BY 4.0, centro do município pelo IBGE) e o aviso de que é estimativa (alertas oficiais: Defesa Civil). A coleta passa de 4 para 7 dias.
- A coluna à direita das notícias e comunicados mostra também só hoje e amanhã, com o link para /tempo.
- portal.css v=29. Removida `fase8.vitrine_comunicados` (sem uso).
- Testes: `teste_vitrine_tempo` atualizado (lista de comunicados na página inicial, previsão sobre a foto, só 2 dias, página /tempo, faixa quando não há foto, previsão velha some também da página); passaram `teste_vitrine_tempo`, `teste_escala`, `teste_ajustes8`, `teste_ajustes_portal`, `teste_painel_admin` e `teste_fase8`. Capturas no ambiente de teste (dados fictícios), Prefeitura e Câmara, 1366 e 390 px: sem rolagem horizontal; o axe não apontou nada na página inicial nem em /tempo.
- **Implantado na gestão em 15/11/2026, 13h41** (ver a entrada "Linhas finas na seção Notícias").

## 15/11/2026 — Linhas finas na seção Notícias (código; branch noticias-linhas)
Pedido do usuário: Notícias também separada por linhas finas, inclusive o destaque.
- Linha fina abaixo do destaque, linhas verticais entre os 3 cartões (no espaço entre eles, para os cartões ficarem com a mesma largura) e as linhas da lista, que já existiam. No celular, os cartões viram linhas separadas por linha horizontal.
- portal.css v=30. Capturas no ambiente de teste (dados fictícios) em 1366 e 390 px.
- **Implantado na gestão em 15/11/2026, 13h41 (Brasília)**, junto com comunicados-lista-tempo, com aprovação do usuário ("Aprovo, existe snapshot" e "Sim, implantar juntas"):
  - mesclas `523f433` e `054b62f` no main; backups ok (plataforma, bd_pm_bora, bd_cm_bora) às 13h21 e 13h28; versão `noticias-linhas (054b62f)`;
  - as 30 suítes passaram contra a imagem final; `provision atualizar` sem fontes nem blocos novos;
  - conferido: páginas iniciais da Prefeitura e da Câmara com a previsão sobre a foto e portal.css v=30; Comunicados da Prefeitura em duas colunas; /tempo responde 200 nos dois portais. A página mostra 4 dias até a próxima coleta, que passa a trazer 7.
- **Falta:** o nó do prefbora recebe estas versões pelo pacote novo do console e o instalador (etapas 8 e 9: `s`).

## 15/11/2026 — Diário: órgãos cadastrados, texto formatado com pré-formatação e alinhamento dos campos do painel (código; branch alinhamento-diario-orgaos)
Pedido do usuário: no Diário Oficial o órgão já vem escolhido, de uma lista cadastrada (para ninguém digitar de um jeito diferente ou errado); o texto do ato com formatação e uma pré-formatação automática aplicada documento por documento; corrigir os campos desalinhados (caixas de marcar em Notícias e no Período eleitoral, os "Horários (dias úteis)" do Diário) depois de analisar todos os formulários dos portais.
- **Órgãos do Diário (aba nova "Órgãos"):** nome oficial, sigla, caderno (Executivo/Legislativo), "em uso" e órgão padrão; botão para trazer as secretarias já cadastradas na Carta de Serviços. Renomear corrige só os atos ainda fora de edição. Migração `034_orgao_diario_orgaos.sql` (tabela `diario_orgaos`; `diario_atos.orgao_id` e `diario_atos.html`). Nenhum órgão é criado automaticamente: cada órgão cadastra os seus.
- **Envio do ato:** o órgão é escolhido na lista, agrupada por caderno; o caderno vem do órgão. Já vem escolhido o órgão do último ato que a pessoa enviou; para quem nunca enviou, o padrão. Sem órgão cadastrado: aviso com link e envio recusado. Envio de órgão fora da lista ou fora de uso é recusado.
- **Texto do ato:** editor do painel (sem imagem nem vídeo; tabela, listas, alinhamento, negrito etc. continuam), HTML limpo no servidor; o texto simples sai dele (busca, Legislação, verificação de CPF completo). Botão **Pré-formatar** (`app/diario_formato.py`):
  - título centralizado em negrito e ementa recuada (LC 95/1998);
  - "DECRETA:"/"RESOLVE:" em negrito; CAPÍTULO/SEÇÃO centralizados;
  - "Art. 1º" até o 9º e "Art. 10." em diante, "§ 1º", "Parágrafo único.", incisos "I –", alíneas "a)";
  - local e data e assinatura centralizados.

  Nada é inventado; rodar duas vezes dá o mesmo resultado; "Voltar ao texto anterior" desfaz.
- **PDF da edição:** o texto formatado vai para o PDF (alinhamento, negrito/itálico/sublinhado, listas, tabelas, linha divisória); atos sem formatação (e remessas da Câmara) saem como antes.
- **Alinhamento dos campos:** auditoria automática de todas as telas com formulário (Prefeitura, Câmara e console da gestão, 1366 e 390 px; 124 telas). Problemas achados e corrigidos na regra geral do `admin.css` (v=19), sem remendo tela a tela:
  - caixa de marcar/opção abaixo do texto: a altura mínima dos campos valia para ela;
  - campos lado a lado desnivelados quando os rótulos têm tamanhos diferentes (Horários do Diário, Dados do órgão, Transmissões);
  - linha da tabela de menus vazando;
  - campos sem borda na lista de tipos de comunicado;
  - campos das imagens da identidade e cadastro de feriados com rolagem lateral no celular.

  Depois da correção, nenhuma tela com desalinhamento. A presença das sessões tem rótulo por leitor de tela (aria-label).
- admin.js v=7. Testes: `teste_diario_orgaos` (novo) e os testes do Diário ajustados para escolher o órgão na lista. Capturas no ambiente de teste com dados fictícios.
- **Implantado na gestão em 15/11/2026, 18h20 (Brasília)**, fora da janela do Diário, com aprovação do usuário ("Aprovo, existe snapshot"):
  - mescla `bc93691`; backup ok (plataforma, bd_pm_bora, bd_cm_bora) às 17h54; versão `alinhamento-diario-orgaos (bc93691)`;
  - as 31 suítes passaram contra a imagem nova (inclusive o instalador, que tinha falhado uma vez na rodada anterior e passou nas duas seguintes);
  - `provision atualizar` aplicou a `034_orgao_diario_orgaos` na Prefeitura e na Câmara; sem fontes nem blocos novos;
  - conferido: portais e login 200; admin.css v=19 com as regras de alinhamento e admin.js com o Pré-formatar; colunas `html` e `orgao_id` criadas; app e worker de pé, sem erros nos logs.
- **Falta (usuário):** cadastrar os órgãos do Diário da Prefeitura (Diário Oficial → Órgãos, ou "Trazer as secretarias cadastradas") antes do próximo envio de ato; até lá o envio mostra o aviso e é recusado.
- **Falta:** o nó do prefbora recebe esta versão pelo pacote novo do console e o instalador (etapas 8 e 9: `s`).

## 15/11/2026 — Aprovação para publicar: política por módulo (código; branch politica-aprovacao)
Pedido do usuário: parametrizar a aprovação. Conforme a política, o conteúdo vai direto ao ar ou passa por autorização; no painel, escolher se publicar exige autorização e quem autoriza. Vale para tudo no portal, exceto o que tem regras próprias (como o Diário Oficial).
- **Tela nova "Aprovação para publicar"** (Administração; só o administrador do órgão): para cada módulo, "Publica direto" ou "Exige aprovação". Com aprovação, quem aprova pode ser definido por perfil (Administrador, Publicador, Editor, Procuradoria) e/ou por pessoa. Há ainda a opção "quem escreveu não aprova o próprio". Aprovação sem ninguém para aprovar é recusada. Cada mudança vai para a auditoria. A política fica na configuração do órgão (`config.aprovacao`), sem código por órgão (`app/aprovacao.py`).
- **Módulos:** Notícias e páginas; Comunicados; Conheça a cidade e Fotos e álbuns (Prefeitura); atos da Câmara no portal (pauta, presença, votação e ata, pautas e pareceres das comissões, contas; só na Câmara).
- **Padrão = o que já acontecia:** notícias, comunicados e atos da Câmara com aprovação de Administrador/Publicador; Conheça e Fotos publicam direto. Nada muda até o administrador mudar.
- **Com aprovação:**
  - quem não aprova envia para aprovação. Tentar publicar direto vira pedido de aprovação;
  - quem aprova publica direto, aprova ou devolve (devolver exige comentário, que o autor vê);
  - quem não aprova altera algo já no ar: o item sai do ar até a nova aprovação (nada entra no ar sem aprovação);
  - foto ou vídeo incluído ou alterado por quem não aprova fica fora do ar até a aprovação do perfil ou álbum;
  - o menu mostra quantos itens esperam aprovação (Comunicados, Conheça e Fotos, além das Notícias).
- **Publica direto:** quem edita publica (botão "Publicar") e corrige o que já está no ar sem tirar do ar.
- **Ficam com regras próprias (aparecem na tela, sem mudar):** Diário Oficial, Carta de Serviços, exceção do período eleitoral (Procuradoria) e moderação das manifestações do cidadão. As travas do período eleitoral valem nos dois modos.
- Comunicados ganharam as situações "Em aprovação" e "Devolvido". Migração `035_orgao_aprovacao.sql` (só colunas e situações novas; nada é apagado). admin.css v=20. Teste novo `teste_aprovacao` (pessoas e conteúdos fictícios).
- Testes: as 32 suítes passaram contra o código (a `teste_aprovacao` também com data simulada). Captura da tela nova no ambiente de teste em 1366 e 390 px, sem desalinhamento nem rolagem lateral.
- **Implantado na gestão em 15/11/2026, 21h20 (Brasília)**, fora da janela do Diário, com aprovação do usuário ("Aprovo, existe snapshot"):
  - mescla `e29d6f9`; backup ok (plataforma, bd_pm_bora, bd_cm_bora) às 21h18; versão `politica-aprovacao (e29d6f9)`;
  - as 32 suítes passaram contra a imagem nova;
  - `provision atualizar` aplicou a `035_orgao_aprovacao` na Prefeitura e na Câmara; sem fontes nem blocos novos;
  - conferido: portais, login, /comunicados e /fotos 200; /admin/aprovacao pede login (303); admin.css v=20; colunas `aguarda_aprovacao` (5 por banco) e situações novas dos comunicados criadas; app e worker de pé, sem erros nos logs.
- A política começa igual ao comportamento anterior; o administrador muda em Administração → Aprovação para publicar.
- **Falta:** o nó do prefbora recebe esta versão pelo pacote novo do console e o instalador (etapas 8 e 9: `s`).

## 16/11/2026 — Rodapé com imagem de fundo, camada de cor e mascote; "Remover imagem" na Identidade (código; branch rodape-mascote)
Pedido: `Docs/PEDIDO-RODAPE-MASCOTE.md`. Esboço aprovado pelo usuário com as decisões: (1) cores atuais como padrão, editáveis pelo painel, sem código; (2) mascote só no rodapé, com tamanho e posição personalizáveis; (3) aplicar a melhor solução para a captura com camada de 60%; (4) "Suspender o mascote no período eleitoral" ligado por padrão.
- **Cor do rodapé no Tema e cores:** campo novo com seletor, contraste na hora e prévia. O padrão continua o de sempre (Prefeitura `#17212B`, Câmara `#16291A`) e "Voltar à cor padrão" desfaz. As faixas do nome e do © acompanham em tons derivados. Cor que deixa texto, títulos, faixa do nome ou faixa do © abaixo de 4,5:1 é recusada. Com a cor padrão o rodapé é idêntico ao anterior: as capturas antes e depois (sem fundo, sem mascote) batem pixel a pixel nas 3 larguras e nos 2 portais.
- **Faixa das colunas em camadas** (só ela; as faixas do nome, das redes e do © não mudam): 0 imagem de fundo (`<img>` decorativa, `loading="lazy"`, WebP 1920 e 960 px com `srcset`, ponto focal); 1 camada da cor do rodapé com transparência (só a camada, nunca os textos); 2 mascote (`pointer-events:none`, `alt=""`, `aria-hidden`); 3 textos. Sem imagem, a cor é sólida.
- **Contraste da camada:** no envio o servidor mede o trecho mais claro da imagem (percentil 95, Pillow). O painel mostra o contraste do pior caso e o mínimo seguro, com "Usar o mínimo seguro"; o servidor recusa salvar abaixo dele. Trocar por imagem mais clara ou mudar a cor sobe a camada sozinha para o mínimo (registrado na auditoria).
- **Mascote só no rodapé:** saiu da faixa do nome. Lado (esquerda/direita), altura de 120 a 320 px (padrão 220), transparência, mostrar no celular (até 140 px, com espaço reservado), exibir sim/não e suspensão no período eleitoral (padrão ligado). Se não couber na área livre abaixo da coluna, reduz sozinho (portal.js). Conferido no navegador: nenhuma sobreposição com texto e todos os links clicáveis em 1920, 1366 e 390 px.
- **Alto contraste, `prefers-contrast: more` e impressão:** sem imagem de fundo e sem mascote, cor sólida.
- **Seção "Rodapé"** em Identidade → Brasão, mascote e fundos: imagem de fundo (enviar, trocar, remover, restaurar), opacidade da camada, controles do mascote e prévia ao vivo (computador/celular) com o resultado do contraste. Sem mascote, os controles ficam desativados com a nota "Envie um mascote".
- **Remover imagem em toda a Identidade** (brasão, mascote, fundos do destaque, do login e do rodapé, foto da sede, fotos do bloco, favicon): pede confirmação e só desvincula da configuração. O arquivo e a biblioteca de mídia ficam. "Restaurar a anterior" aparece enquanto houver anterior (remover ou trocar guarda as 5 últimas). Tudo na auditoria. Fallbacks: sem brasão, só o nome (selo); sem fundo do destaque, do login ou do rodapé, cor sólida; sem favicon, ícone padrão neutro da plataforma (`/static/favicon-padrao.svg`). Imagem cujo arquivo sumiu não vira `<img>` quebrada.
- Corrigido de passagem: erro de script na tela de Tema (o grupo "Largura máxima" não tem seletor de cor).
- Migração `036_orgao_rodape.sql` (só grava os padrões em `config.rodape`, sem sobrescrever). portal.css v=31, portal.js v=7, admin.css v=21, admin.js v=8. Teste novo `teste_rodape` (camadas, lados, sem fundo = cor sólida, bloqueio de contraste, alto contraste, cliques, defeso, remover/restaurar de cada imagem, favicon, arquivo ausente, Câmara, permissão).
- Capturas em `Docs/avaliacao-rodape/` (antes, esboço e depois), nos dois portais, em 1920, 1366 e 390 px: (a) sem fundo e sem mascote; (b) fundo + camada 85% + mascote à esquerda; (c) fundo + camada 60% + mascote à direita com 50%; (d) alto contraste; celular com o mascote ligado; e as telas do painel. Para (c) a foto é a vista aérea escurecida (exemplo de foto noturna): nenhuma foto real do tema passa com 60% (o mínimo delas fica entre 65% e 80%). O bloqueio com a foto original aparece em `painel-rodape-bloqueio-1366.png`. Mascote fictício marcado EXEMPLO. Ambiente de teste com dados fictícios.
- axe (WCAG 2.1 A/AA) na página inicial com fundo e mascote (Prefeitura 1366 e 390, Câmara 1366) e nas telas Imagens e Tema do painel: sem violações.
- Testes: as 33 suítes passaram contra o código; `teste_rodape` e `teste_painel_admin` repetidas depois dos últimos ajustes visuais do painel, também com data simulada. **Não implantado:** aguarda aprovação do usuário (e snapshot).
- **Implantado na gestão em 16/11/2026, 08h10 (Brasília)**, fora da janela do Diário, com aprovação do usuário ("Aprovo, existe snapshot"):
  - mescla `ee263a4`; backup ok (plataforma, bd_pm_bora, bd_cm_bora) às 08h02; versão `rodape-mascote (ee263a4)`;
  - as 33 suítes passaram contra a imagem nova;
  - `provision atualizar` aplicou a `036_orgao_rodape` na Prefeitura e na Câmara (camada 85%, suspensão no defeso ligada); sem fontes nem blocos novos;
  - conferido: portais, login e favicon padrão 200; portal.css v=31 e portal.js v=7; rodapé com a cor de sempre e camada sólida (sem imagem de fundo); `/admin/identidade/rodape` pede login (303); app e worker de pé, sem erros nos logs;
  - no navegador (só leitura), na Prefeitura: o mascote já enviado passou da faixa do nome para a faixa das colunas (220 px, à esquerda), sem sobrepor texto e com os 23 links clicáveis em 1920 e 1366 px. Captura em `Docs/avaliacao-rodape/depois/producao-pm-1366.png`.
- **Atenção (usuário):** o mascote atual da Prefeitura tem fundo branco opaco e aparece como um quadro branco no rodapé escuro. Opções no painel (Identidade → Brasão, mascote e fundos): enviar o mascote em PNG com fundo transparente, ou desligar "Exibir no rodapé", ou reduzir a altura. Configuração não alterada sem pedido.
- **Falta:** o nó do prefbora recebe esta versão pelo pacote novo do console e o instalador (etapas 8 e 9: `s`).

## 16/11/2026 — Diário: edições de teste no portal, com legenda (código; branch diario-teste-publico)
Pedido do usuário: "publique mesmo o teste, mas com legenda de edição teste - não homologada - sem validade". Antes, a edição de teste nunca aparecia no portal.
- **Diagnóstico (só leitura, produção):** a Prefeitura não tinha nenhuma edição, nem de teste. Há 1 ato aprovado (enviado em 15/11, 17h09, depois do corte) à espera da edição de 16/11. O Diário está em modo teste, e nesse modo a rotina automática não abre edições: a edição precisa ser aberta, fechada, assinada (teste) e publicada pelo painel.
- **Mudança:** a edição de teste publicada aparece na lista do Diário, nos cartões da página inicial, no PDF e na verificação. Sempre traz a legenda **"Edição teste — não homologada — sem validade"** (selo em cada edição e aviso no topo da lista). O PDF traz a mesma legenda na capa e na marca d'água (antes: "SEM VALOR OFICIAL — TESTE").
- **Opção do órgão:** Diário Oficial → Signatários, calendário e lei → "Edições de teste no portal" (padrão: mostrar; registrada na auditoria). Desligada, a edição de teste some da lista, da página inicial, do PDF público e da verificação.
- Nada muda para as edições oficiais. Ao passar para o modo oficial, as edições de teste continuam sendo apagadas (numeração oficial começa do nº 1). portal.css v=32.
- Testes: `teste_fluxos` e `teste_diario_seguranca` atualizados para a regra nova (legenda na lista, na página inicial e na verificação; PDF lido de verdade, com a legenda na capa e na marca d'água; opção desligada esconde tudo, inclusive o PDF; auditoria). As 33 suítes passaram contra o código. Capturas em `Docs/avaliacao-diario-teste/` (ambiente de teste, ato fictício).
- **Implantado na gestão em 16/11/2026, 09h05 (Brasília)**, fora da janela do Diário, com aprovação do usuário ("Aprovo, existe snapshot"):
  - mescla `e2d4e41`; backup ok (plataforma, bd_pm_bora, bd_cm_bora) às 08h54; versão `diario-teste-publico (e2d4e41)`;
  - as 33 suítes passaram contra a imagem nova; sem migração nova (o `provision atualizar` não aplicou nada);
  - conferido: portais, /diario, /diario/verificar e login 200; portal.css v=32 com o estilo da legenda; opção "mostrar edições de teste" ligada (padrão) na Prefeitura; /admin/diario/config pede login (303); app e worker de pé, sem erros nos logs.
  - /diario ainda mostra "Nenhuma edição": a Prefeitura não tem edição publicada.
- **Falta (usuário):** fazer a edição pelo painel (Diário Oficial: Abrir edição → Fechar → Assinar cada etapa → Publicar). Em modo teste a rotina automática não abre edições. Depois disso, a edição aparece no portal com a legenda.
- **Falta:** o nó do prefbora recebe esta versão pelo pacote novo do console e o instalador (etapas 8 e 9: `s`).

## 16/11/2026 — Caixas de marcar e botões de opção: componente padrão do painel e do console (código; branch caixas-selecao)
Bug relatado pelo usuário em Identidade → Fundo do rodapé: a caixa "Imagem decorativa" herdava `width:100%` dos campos de texto, ficava centralizada e empurrava o rótulo para fora do cartão, uma palavra por linha.
- **Causa:** a regra de largura total dos campos (`.campos-m :is(input,select,textarea)`, e também a borda, a altura mínima e o tamanho de fonte de `.campos-m input`, `form.campos input` e `.inline input`) valia também para checkbox e radio.
- **Correção no componente padrão (admin.css, vale para o painel e o console):**
  - largura, borda, altura e fonte dos campos só valem para texto, select e textarea (`:not([type=checkbox],[type=radio])`);
  - caixa de marcar e botão de opção ficam na mesma linha do texto, alinhados à esquerda, com 18 px e alinhados à primeira linha;
  - o rótulo inteiro é clicável e o texto quebra abaixo de si mesmo, sem sair do cartão;
  - as duas regras antigas de alinhamento foram unificadas.
  - Campo desativado agora parece desativado (fundo cinza).
- **Fundo do rodapé:**
  - "Imagem decorativa" vem antes do texto alternativo, com `<label for>`;
  - marcada, desativa o texto alternativo e mostra a nota "o texto alternativo não é necessário".
- **Todas as imagens da Identidade:** ao escolher o arquivo, a prévia local aparece no quadro (antes "sem imagem"), com o selo "Prévia (não salva)", antes de salvar.
- **Varredura de 132 telas** (Prefeitura, Câmara e console; 1366 e 390 px), com a auditoria de formulários ampliada (rótulo fora do cartão, rótulo espremido). Telas afetadas e corrigidas:
  - Identidade → Fundo do rodapé (Prefeitura e Câmara): caixa esticada e rótulo fora do cartão;
  - Sessão da Câmara → Presença: botões de opção sem `<label>` (só `aria-label`). Ganharam `<label for>` com o texto para leitor de tela e área de toque de 44 px;
  - Sessão da Câmara, em 390 px: o campo "Vídeo" vazava e causava rolagem lateral. Os campos de formulários em linha agora cabem na largura.
- **Achados sem relação com caixas/opções (não alterados):** console → Cadastrar órgão (lista "Tipo" 7 px desnivelada em 1366); Comunicados → configuração em 390 px (linha 8 px desalinhada); Redes sociais em 390 px (campos da tabela passam da largura, dentro da tabela com rolagem).
- admin.css v=22, admin.js v=9. Capturas antes/depois em 1366 e 390 px e relatórios da auditoria em `Docs/avaliacao-caixas-selecao/` (ambiente de teste, dados fictícios).
- **Junto (Diário, pedido do usuário "onde publico a edição do teste"):** o aviso de MODO TESTE da tela Diário Oficial ainda dizia "SEM VALOR OFICIAL — TESTE" e "Nada é publicado no portal", desatualizado desde a versão `diario-teste-publico`. Agora mostra a legenda nova e o passo a passo para o Administrador: Abrir edição de hoje → Fechar e gerar PDF/A → Assinar (cada etapa) → Concluir edição de TESTE. Captura `diario-aviso-modo-teste-1366.png`. Em produção (só leitura), a Prefeitura continua sem nenhuma edição aberta, e `admin@pmbora.conectatech.tech` tem perfil Administrador.
- **Diário: nomes dos botões mais específicos** (pedido do usuário: "Abrir edição de hoje" dava a entender reabrir ou refazer algo). As ações enviadas ao servidor não mudam, só os textos:
  - "Abrir edição de hoje" → **Criar a edição de hoje**; "Abrir edição extra" → **Criar edição extra**;
  - "Fechar e gerar PDF/A" → **Fechar a edição e gerar o PDF (inclui os atos aprovados)**;
  - "Assinar no servidor: …" → **Assinar: …**;
  - "Concluir edição de TESTE" / "Publicar edição" → **Publicar a edição de teste (com a legenda)** / **Publicar a edição**;
  - "Reabrir" → **Desfazer o fechamento (voltar a incluir atos)**.
  - O quadro "Edição em andamento" mostra os **4 passos** (Criar a edição · Fechar e gerar o PDF · Assinar · Publicar) com o passo atual destacado (`aria-current="step"`). As mensagens dizem o passo e o próximo, e a de publicação em teste diz se a edição aparece no portal com a legenda. Capturas dos 4 passos em `Docs/avaliacao-caixas-selecao/diario-passos/`.
- Testes: as 33 suítes passaram contra o código (o `teste_diario_orgaos` confere a regra nova do componente). **Não implantado:** aguarda aprovação do usuário (e snapshot).
- **Implantado na gestão em 16/11/2026, 10h45 (Brasília)**, fora da janela do Diário, com aprovação do usuário ("Aprovo, existe snapshot"):
  - mescla `3ef50c0`; backup ok (plataforma, bd_pm_bora, bd_cm_bora) às 10h33; versão `caixas-selecao (3ef50c0)`; nenhuma edição do Diário estava em andamento;
  - as 33 suítes passaram contra a imagem nova; sem migração nova;
  - conferido: portais, /diario e login 200; admin.css v=22 com o componente de caixas, os passos do Diário e a presença; admin.js com a prévia local; app e worker de pé, sem erros nos logs.

## 16/11/2026 — Diário: capa nova, miolo em 2 colunas e carimbos laterais das assinaturas (código; branch diario-capa)
Pedido: `Docs/PEDIDO-DIARIO-CAPA.md`. O protótipo citado estava em `Docs/diario-prototipo-2colunas.html`, não em `Docs/referencia/prototipos/`. Decisões do usuário: baixar a Public Sans (OFL, repositório uswds/public-sans) e o pyphen 0.17.0 (PyPI); os Poderes seguem na mesma página.
- **Capa** (`diario_layout.desenhar_capa`, separada do miolo):
  - faixa de identidade na cor do órgão (a escurecida, se o branco não der 4,5:1) com brasão no círculo, órgão · UF, "DIÁRIO OFICIAL", "Eletrônico do Município de …" e a lei de instituição;
  - cartão da edição: nº, "Ano I" em romanos a partir da 1ª edição, data por extenso, dia da semana, páginas e atos com contagens reais, Ordinária/Extra e responsável;
  - "Nesta edição": por Poder, com ementa em até 2 linhas e "pág. N". Continua em "Sumário (continuação)" se não couber;
  - tarja de TESTE; bloco de autenticidade com QR Code (`/diario/verificar?c=CÓDIGO`, que já mostra o resultado); linha institucional com o CNPJ inteiro.
- **Miolo** (2 colunas, 7 mm entre elas, fio fino):
  - **preenchimento sequencial**: a coluna da esquerda enche até o fim e só então a direita; depois, a página seguinte;
  - cabeçalho com fio na cor principal; caixa do Poder (largura total, cor principal); caixas por tipo (Leis, Leis Complementares, Decretos, Portarias, Resoluções, Editais, Licitações e Contratos etc.); atos agrupados por tipo dentro de cada Poder;
  - ato com ementa em itálico recuada 6 mm, corpo em Helvetica 9,5 pt justificado com hifenização em português, assinatura centralizada e registro em 8,5 pt depois de fio pontilhado;
  - título e caixa do tipo nunca ficam sozinhos no pé da coluna;
  - Poderes na mesma página (decisão do usuário): só a última página de um Poder seguido de outro tem as colunas equilibradas, para a caixa do Poder seguinte entrar logo abaixo, na largura total.
- **Quebras de linha do texto de origem** (`diario_texto.py`): as linhas são juntadas em parágrafos, com quebra mantida depois de ponto e dois-pontos e antes de Art., §, Parágrafo, incisos, alíneas e chamadas (RESOLVE:). "Publique-se / e / Cumpra-se." fica numa linha. Assinatura e registro são separados. O texto não muda: comparado na Edição nº 1 (anterior = nova = cadastro). Regra com antes/depois em `Docs/avaliacao-diario/regra-quebras-de-linha.md`. Só há 1 ato real; os outros 2 exemplos são fictícios.
- **Rodapé em todas as páginas:** a linha de sempre e, abaixo, a linha da MP nº 2.200-2/2001 com o endereço de verificação. A marca d'água de teste continua em todas as páginas.
- **Carimbos laterais** (`carimbo_assinatura.py`):
  - **Formato:** são a aparência do próprio campo de assinatura, com um widget por página, criado na mesma atualização em que a assinatura é aplicada. Os cadernos ficam na esquerda, empilhados, de baixo para cima; a assinatura final fica na direita, de cima para baixo.
  - **Dados:** vêm do certificado (titular e AC). A data e a hora são as gravadas na assinatura, porque a sessão do pyHanko usa a hora mostrada.
  - **Fonte:** Public Sans embutida inteira, para manter o PDF/A.
  - **Validação (pyHanko):** todas as assinaturas ficam íntegras, válidas e confiáveis. Para as anteriores, o acréscimo é "preenchimento de formulário" (FORM_FILLING), permitido.
  - **Testado e descartado:** anotações comuns invalidavam a análise das assinaturas anteriores (modificação "não reconhecida").
  - **Ajustes no pyHanko:** dois, aplicados só nessas assinaturas, para aceitar o campo com vários widgets.
  - **Token A3:** a assinatura feita pelo próprio programa do signatário não recebe o carimbo do sistema.
- Testes: `teste_diario_capa` (novo: quebras, preenchimento sequencial, caixas, sumário com continuação, numeração, linha da MP, contagens, ?c= do QR) e `teste_diario_seguranca` (legenda e capa lidas do PDF pelo Ghostscript, carimbos em todas as páginas, assinaturas sem alteração, ?c=).
- **Entrega em `Docs/avaliacao-diario/`:**
  - PDF anterior da Edição nº 1 (cópia de produção, só leitura) e imagens dele;
  - Edição nº 1 TESTE gerada de novo (com o ato real) e assinada, com imagens das 2 páginas;
  - edição de teste com 12 atos fictícios dos dois Poderes (9 páginas: capa, sumário (continuação) e 7 de miolo), assinada pelos dois cadernos e pela final, com imagens de todas as páginas;
  - `validacao-e-texto.json`: comparação do texto e validação pyHanko das 5 assinaturas.
  - Tudo gerado no ambiente de teste, com a cadeia de certificados de TESTE.
- **Não implantado:** aguarda aprovação. A imagem precisa ser reconstruída (pyphen) antes de subir.
- Testes: as 34 suítes passaram contra o código (inclui a nova `teste_diario_capa`). **Não implantado:** aguarda aprovação do usuário (e snapshot).
- **Implantado na gestão em 16/11/2026, 12h01 (Brasília)**, fora da janela do Diário, com aprovação do usuário ("Aprovo, existe snapshot"):
  - mescla `1784f83f`; backup ok (plataforma, bd_pm_bora, bd_cm_bora) às 11h49; versão `diario-capa (1784f83f)`; imagem reconstruída com o pyphen; nenhuma edição do Diário em andamento;
  - as 34 suítes passaram contra a imagem nova; sem migração nova;
  - conferido: portais, /diario e login 200; `/diario/verificar?c=` mostra o resultado da Edição nº 1; pyphen 0.17.0 e Public Sans carregados no app; app e worker de pé, sem erros nos logs.
  - As edições já publicadas ficam como estão. O novo layout vale para as próximas edições que forem fechadas.
- **Falta (usuário):** validar a regra das quebras (`Docs/avaliacao-diario/regra-quebras-de-linha.md`) e conferir o tipo do ato "Lei 419/2026" (o texto é de Portaria).
- **Falta:** o nó do prefbora recebe esta versão pelo pacote novo do console e o instalador (etapas 8 e 9: `s`).
- **Edição nº 1 de TESTE refeita em produção (16/11/2026, 12h30)**, a pedido do usuário ("altere inclusive na já publicada, é versão teste, não tem validade"; comando aprovado):
  - script `deploy/refazer_edicao_teste.py` (só modo teste; recusa edição oficial). Simulado antes em produção sem gravar e testado de ponta a ponta no ambiente de teste;
  - mantidos número, data, código `9FD6-BC8A-AEDC`, ato e situação; PDF anterior guardado como `diario-2026-11-16-1-TESTE.anterior.pdf`; registrado na auditoria;
  - PDF novo (capa, 2 colunas, linha da MP, carimbos) assinado de novo com os certificados de teste. As 2 assinaturas estão íntegras, válidas e confiáveis, com carimbo do tempo;
  - conferido: /diario/1.pdf entrega o PDF novo (sha256 79c0212b…, igual ao gravado); /diario/verificar?c=9FD6-BC8A-AEDC mostra as assinaturas válidas (cadeia de TESTE) e a legenda. Imagens em `Docs/avaliacao-diario/producao-edicao-1-pagina-*.png`.

## 16/11/2026 — Diário: PDF sempre na versão atual (código; branch diario-pdf-cache)
O usuário não via a Edição nº 1 refeita, embora o servidor já entregasse o PDF novo. O link era sempre o mesmo (`/diario/1.pdf`), o PDF era baixado como anexo com o mesmo nome e não tinha cabeçalho de cache, então o navegador reaproveitava a cópia antiga.
- Links do PDF no portal (lista do Diário, página inicial e verificação) levam a versão: `?v=` com o início do sha256 da edição. Edição refeita ou retificada gera endereço novo.
- O PDF abre no navegador (inline) com `Cache-Control: no-cache` e ETag: sempre confere com o servidor. O PDF baixado no painel para assinar com token também leva a versão e não fica em cache (`no-store`).
- Teste `teste_diario_seguranca` confere o `?v=` e os cabeçalhos.
- Testes: as 34 suítes passaram contra o código. **Não implantado:** aguarda aprovação do usuário (e snapshot).
- **Implantado na gestão em 16/11/2026, 13h15 (Brasília)**, fora da janela do Diário, com aprovação do usuário ("Aprovo, existe snapshot"):
  - mescla `6bd3ec0`; backup ok (plataforma, bd_pm_bora, bd_cm_bora) às 13h03; versão `diario-pdf-cache (6bd3ec0)`;
  - as 34 suítes passaram contra a imagem nova; sem migração nova;
  - conferido: o link do Diário e da página inicial é `/diario/1.pdf?v=79c0212b002a`; o PDF responde inline, com `Cache-Control: no-cache` e ETag, e é o da Edição nº 1 refeita (234.336 bytes); portais 200; app e worker de pé, sem erros nos logs.

## 16/11/2026 — Limpeza de espaço na VPS (pedido do usuário: "faça a limpeza")
- Antes: disco 36 GB de 48 GB (76%), 12 GB livres.
- Removido, só o que era ferramenta de teste deste projeto:
  - ambiente de teste das capturas (`portal-vit-app`, `portal-vit-db`, rede `portal-vit`) e o volume anônimo do banco de teste (dados fictícios; conferido pela data de criação e pelo conteúdo antes de apagar);
  - imagem do Playwright (3,3 GB; volta a ser baixada, com permissão, quando precisar de captura);
  - cache de build do Docker (0,9 GB).
- Depois: disco 32 GB (67%), **16 GB livres**. Memória disponível 1,9 GB. Portais 200; app, worker e banco de pé.
- Não mexi em imagens nem em volumes de outros sistemas da VPS (pmuinix, wg-config etc.), mesmo os que aparecem como "não usados".
- Ainda pendente: backup fora da VPS (os backups do portal ficam só no disco dela).

## 18/11/2026 — Autoavaliação PNTP da matriz inteira, Prefeitura e Câmara (código; branch pntp-matriz)
Pedido do usuário: "implemente a etapa 6 para ambos os portais/painéis". Antes, a autoavaliação só existia na Câmara, cobria só a dimensão 20 e não tinha percentual.
- Matriz oficial do ciclo 2026, baixada da Atricon com permissão do usuário (`criterios_pntp_2026.zip` e Cartilha PNTP 2026): `app/pntp_matriz_2026.json`.
  - 96 critérios da Prefeitura (12 essenciais, 65 obrigatórios, 19 recomendados) e 83 da Câmara (7, 60, 16). Os totais conferem com a Tabela 1 da cartilha.
  - Para cada critério: classificação e itens de verificação que se aplicam.
- Cálculo (`app/pntp.py`), conforme a Cartilha PNTP 2026, seção III:
  - peso da dimensão (Tabela 2) e peso da classificação (2 / 1,5 / 1);
  - itens 30/30/20/10/10, com rateio quando algum não se aplica; sem disponibilidade, o critério vale zero;
  - níveis da Tabela 3: Diamante, Ouro e Prata exigem 100% dos essenciais; sem eles, "Elevado".
- Medições automáticas (`app/pntp_auto.py`): só o que o portal comprova inteiro, a partir dos dados publicados.
  - Exemplos: acessibilidade, e-SIC, Ouvidoria, Radar, contatos e horário; bases da transparência com atualidade de 30 dias, série dos 3 anos anteriores, exportação e filtros.
  - Na Câmara, a dimensão 20 reaproveita a autoavaliação legislativa que já existia.
  - O resto é marcado pelo controle interno (perfil "Procuradoria / Controle" ou administrador), item a item, com o link da evidência (obrigatório quando atende, como no Avalia). Tabela `pntp_marcacoes`, migração 037.
  - Marcação com mais de 30 dias não conta a atualidade. Critério sem marcação conta zero: nada é dado como atendido sem evidência.
- Painel › Transparência › **Autoavaliação PNTP**, agora nos dois órgãos (`/admin/pntp`):
  - índice estimado e nível;
  - lista dos essenciais que impedem o selo;
  - percentual por dimensão;
  - filtros e a tabela de critérios (itens D/A/S/G/F, nota, como foi avaliado, o que o portal já sabe);
  - formulário de marcação e planilha CSV para apoiar o preenchimento no Avalia.
  - A tela avisa que é estimativa interna e que a nota oficial é a do Avalia, validada pelo Tribunal de Contas.
- Permissões: ver = administrador, publicador (DTIC) e Procuradoria/Controle; marcar = administrador e Procuradoria/Controle. As marcações vão para a auditoria.
- A rota antiga da Câmara (só dimensão 20) foi substituída por esta.
- Teste novo `tests/teste_pntp.py`:
  - quantidades e classes da matriz, pesos, rateio e regra da disponibilidade, índice e níveis;
  - telas dos dois órgãos, medições, marcação (link obrigatório, item que não se aplica, critério automático, 30 dias, apagar), CSV, perfis e separação entre os bancos.
- Testes: as 35 suítes passaram contra o código (inclui a nova `teste_pntp`, conferida também com a data real). **Não implantado:** aguarda aprovação do usuário (e snapshot). A implantação tem a migração 037 (tabela nova, sem alterar as existentes) e não precisa reconstruir dependências.
- **Implantado na gestão em 18/11/2026, 13h19 (Brasília)**, fora da janela do Diário, com aprovação do usuário ("Aprovo, há snapshot"):
  - mescla `b1afcf8`; backup ok (plataforma, bd_pm_bora, bd_cm_bora) às 13h03; versão `pntp-matriz (b1afcf8)`;
  - as 35 suítes passaram contra a imagem nova; migração 037 aplicada nos dois bancos (tabela `pntp_marcacoes`, vazia);
  - conferido: portais 200 (~0,05 s; a primeira resposta logo após subir levou 3,9 s); `/admin/pntp` sem login redireciona para o login; app e worker de pé, sem erros nos logs.
- **Situação real logo após a implantação** (sem nenhuma marcação; critério sem marcação conta zero):

  | | Índice estimado | Nível | Essenciais atendidos | Medidos pelo portal | Aguardando marcação |
  |---|---|---|---|---|---|
  | Prefeitura | 24,5% | Inicial | 2 de 12 | 34 | 62 |
  | Câmara | 21,8% | Inicial | 2 de 7 | 44 | 39 |

  - Essenciais pendentes, Prefeitura: 3.1, 3.2, 4.1, 4.2, 4.3, 11.5, 11.6, 11.8, 11.9, 11.10.
  - Essenciais pendentes, Câmara: 3.1, 4.1, 4.2, 4.3, 11.5.
- **Falta (usuário/órgãos):** o controle interno marcar os critérios de marcação (com o link da evidência).
- **Falta (nó do prefbora):** receber esta versão pelo pacote novo do console e o instalador.

## 18/11/2026 — Instalador do nó perdia o token e o nome do nó (correção; branch instalador-dados-no)
Relato do usuário: "o script quando gerado está perdendo as informações do nó, token e o nome do nó". Duas causas, que se somavam:
1. **Instalador** (`deploy/no/instalar.sh`, etapa 5): se a VPS já tinha um `.env.origem` de uma instalação anterior (caso do prefbora), o instalador usava esse arquivo e **não abria o pacote novo**. O token e o nome gerados agora no console eram ignorados. Correção:
   - quando há em /root um pacote **mais novo** que o `.env.origem`, o instalador avisa e pergunta "Usar o pacote novo?" (Enter = sim);
   - o `.env.origem` anterior é guardado com data (`.env.origem.anterior-*`, fora do git).
2. **Pacote de segredos** (`app/instalacao.py`): sem a caixa "token novo" marcada (vem desmarcada para nó que já fez contato), o pacote saía **sem o nome do nó, o endereço da gestão e a chave pública**. Correção: esses três dados, que não são segredo, vão sempre. O token do nó continua indo só quando um token novo é gerado (a gestão guarda só o hash do atual). Sem token novo, o instalador mantém o token já gravado no nó.
- A tela "Instalação do nó" no console explica o que o pacote leva.
- Testes:
  - `teste_instalador_no.sh`: reinstalação com pacote novo com token (usa o token e o nome novos), pacote novo sem token (nome novo, token mantido) e pacote novo recusado (mantém o importado). Rodado também contra o instalador antigo: 5 falhas, exatamente o defeito relatado;
  - `teste_instalacao.py`: pacote sem token novo leva nome, gestão e chave pública, e não leva token.
- Testes: as 35 suítes passaram contra o código. **Não implantado:** aguarda aprovação do usuário (e snapshot). Sem migração; a imagem da gestão precisa ser reconstruída (o pacote de código do nó sai da imagem).
- **Implantado na gestão em 18/11/2026, 15h04 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot" e "suba a atualização"):
  - mescla `24877e8`; backup ok (plataforma, bd_pm_bora, bd_cm_bora) às 14h47; versão `instalador-dados-no (24877e8)`; sem migração;
  - as 34 suítes do app passaram contra a imagem nova. O teste do instalador falhou na primeira rodada; motivo no item abaixo;
  - conferido: a imagem no ar tem o instalador corrigido; gestão 303, portais 200; app e worker de pé, sem erros nos logs.
- **Ocorrência durante a implantação:** os comandos de instalação do nó foram rodados **nesta VPS da gestão**, não na do nó.
  - O que aconteceu:
    - entre 14h20 e 14h51 o pacote de código e o de segredos foram baixados para /root;
    - o código foi extraído por cima de /opt/portal_web e voltou 3 arquivos para a versão anterior à correção. A imagem já tinha sido gerada antes, às 14h47, com a correção;
    - o instalador rodou 4 vezes e parou na etapa 6 (nome do nó inválido, token curto, interrompido).
  - O que não aconteceu: ele **não** gravou o .env (o da gestão continua o de 07/11), pulou atualização, Docker e firewall, e não mexeu no nginx nem nos containers.
  - O que ficou: criou `.env.origem` (cópia das chaves da gestão, permissão 600, fora do git) e copiou a pasta segredos/ do pacote, que tem o mesmo conteúdo da gestão.
  - Os 3 arquivos foram restaurados do commit (iguais aos da imagem) e o teste do instalador passou.
  - Ficaram nesta VPS, para apagar com aprovação: `/root/portal-codigo.tar.gz`, `/root/segredos-no.tar.gz.enc` e `/opt/portal_web/.env.origem`.
- Apagados com aprovação do usuário ("Pode apagar"), às 15h31: `/root/portal-codigo.tar.gz`, `/root/segredos-no.tar.gz.enc` e `/opt/portal_web/.env.origem` (nenhum era usado pela gestão). Gestão e portais seguem no ar.

## 18/11/2026 — Queda da gestão e dos portais (15h38–15h56): instalador do nó rodado na VPS da gestão
- **O que aconteceu:** o pacote do nó (`726025036.conectatech.tech`, gerado às 15h33) foi baixado e o `deploy/no/instalar.sh` rodou **nesta VPS da gestão**, não na do nó. O instalador avisou ".env existe, mas não é de nó" e seguiu:
  - **etapa 7:** gravou um `.env` de nó por cima do da gestão: `PAPEL=no`, senha do banco nova, sem `DOMINIO_PM`/`DOMINIO_CM`, `COMPOSE_FILE` do nó. O original foi guardado como `.env.anterior-20261118183725`;
  - **etapa 8:** recriou db e app com esse `.env`. O banco subiu com a senha nova sobre o volume que usa a antiga, e o provision falhou com `password authentication failed`. O app em modo nó e sem os domínios deixou a gestão em 404 e os portais sem resposta.
- **O que não foi afetado:**
  - volume do banco (`portal_web_pg`, o mesmo) e dados;
  - nginx compartilhado: só o `portal-comum.inc` foi regravado, com conteúdo igual; `nginx -t` ok;
  - ativador, cron, código e os demais sistemas da VPS (casemaster 200, PCA no ar);
  - o pacote não trazia token novo, então o token do nó continua válido.
- **Recuperação (aprovada pelo usuário: "Aprovo, recupere"), 15h56:**
  - `.env` original restaurado (sha256 igual ao backup das 14h47); o gravado por engano foi guardado como `.env.no-gravado-por-engano-20261118`;
  - `.env.origem` apagado; `docker compose up -d db app worker`;
  - pacotes apagados de /root.
- **Conferido:**
  - gestão 303, portais 200, logins da gestão e dos painéis 200, `/transparencia` 200;
  - app em papel "tudo", banco de controle e bancos dos órgãos acessíveis;
  - sem erros nos logs.
- **Falta:**
  - travar o instalador para recusar rodar numa VPS que já é a gestão;
  - apagar `.env.no-gravado-por-engano-20261118` depois de conferido;
  - o nó de teste "asfhaskjhfkas" (criado às 13h18) segue no console.

## 18/11/2026 — Pendências da queda saneadas e trava no instalador do nó (branch instalador-trava-gestao)
Pedido do usuário: "sim, coloque e sane as duas pendências excluindo-os".
- Apagado `.env.no-gravado-por-engano-20261118` (o `.env` de nó gravado por engano na gestão).
- Excluído do console o nó de teste "asfhaskjhfkas" (criado às 13h18, nunca fez contato, sem órgãos), junto com 1 ordem de credencial pendente e 2 links de instalação vencidos. Registrado no log do console.
- **Trava no `deploy/no/instalar.sh`** (etapa 1, antes de qualquer mudança): se a VPS já roda a gestão, o instalador para e avisa "Rode os comandos na VPS do nó, não nesta". Nada é alterado.
  - Considera gestão quando o `.env` existe e não é de nó (PAPEL vazio ou diferente de "no").
  - Ou, sem `.env`, quando o container `portal_web-app-1` roda em outro papel. Sem PAPEL vale "tudo", como na gestão real.
- Tela "Instalação do nó" no console: aviso "Rode estes comandos na VPS do nó (último IP visto), nunca na VPS da gestão".
- Testes:
  - `teste_instalador_no.sh`: gestão com PAPEL=tudo, com PAPEL vazio e só com o container. Nos três casos o instalador para sem alterar o `.env` e sem build, subida, atualização ou firewall;
  - `teste_instalacao.py`: aviso na tela.
- Testes: as 35 suítes passaram contra o código. **Não implantado:** aguarda aprovação do usuário (e snapshot). Sem migração; a imagem da gestão precisa ser reconstruída (o instalador do nó sai da imagem).

## 18/11/2026 — Código no GitHub (pedido do usuário: "suba a versão pro GitHub")
- O projeto ainda não estava no GitHub: não havia remoto, e a conta não tinha repositório dele.
- Antes de enviar, conferi:
  - `.env`, backups, dumps, diagnósticos e pastas de segredos estão fora do git;
  - o `.env.example` só tem valores de exemplo;
  - o `.pem` versionado é o certificado público da AC da RNP;
  - sem tokens, chaves privadas nem CPFs reais (o dos testes é fictício).
- Criado o repositório **privado** https://github.com/anadelson/portal-web.
  - Enviados o `main` (igual ao que está implantado, com os registros) e as 56 tags das implantações.
  - Branch padrão: `main`. O `origin` está configurado neste checkout.
- Ficou só local: o branch `instalador-trava-gestao` (trava do instalador, ainda não implantada), além dos branches antigos de fases já mescladas.

## 18/11/2026 — Autor dos commits trocado em todo o histórico (pedido do usuário)
Pedido: o e-mail institucional e o nome "DTIC Borá" não devem aparecer. Escolha do usuário: histórico todo, com o e-mail `anadelson.bora@gmail.com`; nome `anadelson`, o login do GitHub.
- Backup completo antes: `backups/portal_web-git-antes-autor-20261118.git` (espelho, fora do git).
- Reescritos autor e committer de todos os commits, em todos os branches e nas 56 tags (`git filter-branch`, só os dados de autoria).
  - Conferido: o conteúdo de cada commit, branch e tag é idêntico ao backup, e as relações entre branches e tags não mudaram.
  - O arquivo do usuário `Docs/referencia/prototipos/Main.dc.html` (alteração não versionada) foi guardado e devolvido intacto.
- Enviado ao GitHub com força (`main` e tags). Os 281 commits do `main` no GitHub mostram só `anadelson.bora@gmail.com`.
- Próximos commits neste checkout: `user.name=anadelson`, `user.email=anadelson.bora@gmail.com` (config local do repositório).
- **Os códigos (hashes) dos commits mudaram.** Os citados acima neste arquivo e nas versões em produção são os antigos. Correspondência das implantações:

  | Tag | Antes | Agora |
  |---|---|---|
  | rodape-mascote | ee263a4 | a304ecc |
  | diario-teste-publico | e2d4e41 | 1a9cdb9 |
  | caixas-selecao | 3ef50c0 | c735db2 |
  | diario-capa | 1784f83f | 3b2b467 |
  | diario-pdf-cache | 6bd3ec0 | 7f48860 |
  | pntp-matriz | b1afcf8 | 125f9f2 |
  | instalador-dados-no (em produção) | 24877e8 | 0e8bd9e |
  | main | bb92378 | 84d43f1 |

  As tags mantêm os nomes; para achar uma versão, use a tag.

## 18/11/2026 — Mais de um nó na mesma VPS e mudança de órgão entre nós (branches instancias-no e mover-orgao)
Pedido do usuário: separar Prefeitura e Câmara, que hoje estão no mesmo nó (72.60.250.36), para demonstrar que cada sistema é autônomo. "Faça as 2 etapas."

**Etapa 1 — instâncias** (um segundo nó na mesma VPS, totalmente separado):
- A instância sai do nome da pasta: `/opt/portal_web` é a de sempre (nada muda nela); `/opt/portal_web-<nome>` é uma instância.
- Cada instância tem os seus:
  - containers, banco e volumes (projeto Docker próprio);
  - apelido do app na rede do proxy (`portal-web-app-<nome>`);
  - trecho do nginx (`portal-comum-<nome>.inc`) e arquivo de rotas (`portal-orgaos-<nome>.conf`/`.yml`); no Traefik, nomes com o prefixo `portal-orgaos-<nome>-`;
  - ativador (`portal-ativador-<nome>`, com estado próprio);
  - backup (`/etc/cron.d/portal-backup-<nome>`, 20 minutos depois do outro, com o volume de arquivos da própria instância).
- Instalador:
  - reconhece a instância e usa o nginx da outra instância como nginx existente;
  - busca só o pacote da instância (`segredos-no@<nome>…`);
  - recusa pacote de outra instância.
- Console: o nó ganhou o campo **instância** (migração 038); a tela "Instalação do nó" mostra os comandos com a pasta e os arquivos da instância; o pacote leva a instância.
- Sem instância, tudo fica como antes (a gestão inclusive): conferido pelo `docker compose config`, que continua dando o apelido `portal-web-app`.

**Etapa 2 — mover órgão entre nós** (`deploy/no/mover_orgao.sh` + `app/mover_orgao.py`):
- `exportar SLUG`, no nó de origem:
  - recusa se o domínio ainda estiver publicado;
  - gera `/root/mover-SLUG-….tgz` (permissão 600) com o banco do órgão, a contagem de cada tabela, a pasta de arquivos, as linhas do banco local do órgão e o manifesto com SHA-256.
- `importar ARQ`, no nó de destino:
  - recusa arquivo adulterado e banco ou pasta que já existam;
  - restaura e **confere tabela por tabela**; se não bater, desfaz;
  - copia os arquivos com o dono do app e importa as linhas do banco local.
- `limpar ARQ`, na origem: recusa enquanto o órgão ainda é do nó; pede a confirmação digitada; guarda cópia do banco em `backups/removido-…`; apaga só esse órgão.
- **Inventário assinado:** a gestão entrega ao nó, junto com as licenças, a lista assinada dos órgãos dele, e o nó apaga do cache a licença de quem saiu.
  - Antes, o nó antigo continuaria servindo o órgão até a licença vencer.
  - Inventário de outro nó, antigo (mais de 15 minutos) ou adulterado não apaga nada; nó antigo ignora o campo.
- Console:
  - mudar a hospedagem com o domínio publicado é recusado ("tire do ar antes");
  - a tela do órgão mostra o roteiro de mudança.
- Roteiro passo a passo para a VPS: `Docs/ROTEIRO-SEPARAR-CAMARA.md`.

**Testes:**
- `teste_instalador_no.sh`: segunda instância ao lado da primeira; nada do primeiro nó é alterado; pacote de outra instância é recusado.
- `teste_ativador.sh`: rotas e trecho próprios; recusa de domínio publicado pelo outro nó.
- `teste_ativacao.py`: nomes e apelido por instância.
- `teste_instalacao.py`: campo instância, comandos e pacote.
- `teste_licenca.py`: inventário (esquece / não esquece) e recusa da hospedagem com domínio no ar.
- Novo `teste_mover_orgao.sh`: ensaio real com **dois PostgreSQL** (um por nó). Cobre exportar, recusas, importar com contagens iguais, arquivos e banco local só da Câmara, esquecer pelo inventário, limpar com cópia e Prefeitura intacta.
- Testes: as 36 suítes passaram contra o código (inclui o ensaio novo `teste_mover_orgao`). **Não implantado:** aguarda aprovação do usuário (e snapshot). Implantação na gestão: migração 038 (coluna nova), imagem reconstruída; o branch `mover-orgao` já contém `instancias-no` e a trava do instalador.
- **Implantado na gestão em 18/11/2026, 18h56 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"):
  - mescla `dbc1b78` (instâncias de nó, mover órgão entre nós e a trava do instalador); backup ok às 18h43; versão `instancias-mover-orgao (dbc1b78)`;
  - as 36 suítes passaram contra a imagem nova; migração 038 aplicada (coluna `instancia` nos nós; o nó atual ficou na instância padrão);
  - conferido:
    - gestão 303, portais 200, logins da gestão e dos dois painéis 200;
    - a imagem leva o `mover_orgao.sh`, o instalador com a correção do pacote novo e a trava da gestão;
    - o inventário é assinado e conferido com a chave da gestão;
    - o nó `726025036` buscou as licenças às 18h57, depois da implantação, sem problema (a versão atual dele ignora o inventário);
    - casemaster 200; sem erros nos logs.
- **Próximo (usuário, na VPS do nó):** seguir `Docs/ROTEIRO-SEPARAR-CAMARA.md`, a partir do passo 0 (memória) e do passo 1 (atualizar o nó atual).

## 19/11/2026 — Nó da Câmara instalado por cima do nó da Prefeitura; recuperação
- **O que aconteceu (07h27–07h47):**
  - o nó `726025036.camara.conectatech.tech` foi cadastrado **sem instância**;
  - a hospedagem da Câmara foi trocada para ele antes de mover os dados;
  - o pacote dele foi instalado em `/opt/portal_web` na VPS 72.60.250.36, a pasta do nó da Prefeitura. O instalador gravou o token e o nome do nó novo no `.env` dessa pasta;
  - resultado: a instalação passou a ser o nó 3, que só tinha a licença da Câmara, e **a Prefeitura do nó ficou fora do ar das 07h40 às 08h20**. Os dados não foram afetados: os dois bancos ficaram no mesmo PostgreSQL.
- **Recuperação** (aprovada pelo usuário: "aprovo a recuperação"):
  - gestão: nó 3 marcado com a instância `camara`;
  - VPS do nó (usuário): `.env` do nó 1 restaurado (`.env.anterior-20261119074021`; o do nó 3 foi guardado em `.env.no3-por-engano`) e `docker compose up -d app worker`; o nó 1 voltou às 08h20;
  - gestão: hospedagem da Câmara de volta ao nó 1 às 08h21; Câmara de novo no ar às 08h26.
  - Conferido: pmbora.prefbora.cloud/admin e cmbora.prefbora.cloud (início e /admin) respondem 200; a página inicial da Prefeitura responde 503 como antes (portal em preparação).
- O nó 3 continua cadastrado (instância `camara`), sem instalação. Na VPS ficou `/opt/portal_web/.env.no3-por-engano`, com o token do nó 3: apagar depois.

## 19/11/2026 — A gestão comanda o nó: mudança de órgão e nova instância sem terminal (branch gestao-comanda-no)
Pedido do usuário: "melhore essa parte de exportação/instalação, preferencialmente que tudo seja possibilitado ser realizado pela gestão, e que na gestão ao final fique registrado o repositório do nó; melhore os questionamentos do script para que uma pessoa leiga entenda".

**Instalador mais claro e com trava:**
- **Resumo no começo:** o que o programa faz, a pasta do nó, se é instalação nova ou atualização e como responder ([colchetes], s/N, S/n).
- **Explicações em linguagem simples** em cada etapa (o que é, o que fazer).
- **Trava:** se a pasta já é de **outro nó** (nome do pacote diferente do `.env`), para antes de gravar qualquer coisa e explica as duas saídas: dar uma instância ao nó novo, ou apagar o `.env` para trocar de propósito.
- O `.env` passa a registrar a pasta (`NO_PASTA`). O relatório leva a pasta e a instância, e a gestão as mostra em Nós e licenças, com alerta se a pasta relatada diferir do cadastro.

**Console:**
- Pasta de cada nó e opção "Mudar a pasta (instância)".
- Na tela de instalação: "Onde este nó fica" e aviso quando outro nó já usa a mesma pasta.
- O campo instância ficou explícito no cadastro: "preencha se esta VPS já tem outro nó".

**Tudo pela gestão** (sem terminal, entre nós da mesma VPS):
- Tarefas da gestão: ordem assinada "tarefa" → fila do nó (`tarefas_no`) → **ativador do nó (root)** executa → passos e resultado voltam pelo relatório. Lista fechada de tipos: `exportar`, `importar`, `limpar`, `instalar_instancia`. Parâmetros conferidos na gestão, no nó e no ativador; o arquivo de transferência fica em `/var/lib/portal-transferencias` (só root).
- **Mudar de nó pela gestão** (página do órgão): tirar do ar → exportar → importar e conferir → trocar a hospedagem → esperar a licença no destino → publicar → concluída.
  - Depois: "Apagar da origem" (exige digitar o identificador; guarda cópia do banco) ou "Desfazer" (volta tudo).
  - Erro numa etapa: para, explica e não apaga nada.
  - Avança sozinha (worker da gestão a cada minuto e a cada relatório).
- **Instalar sem terminal** (tela de instalação do nó com instância): o gestor escolhe um nó que já roda na mesma VPS e confirma com senha e 2FA. Esse nó cria a pasta `/opt/portal_web-<instância>`, copia o código, prepara a configuração (mesmas chaves, identidade nova, mesmo proxy) e roda o instalador em **modo automático**.
  - O token novo do nó vai cifrado (CHAVE_CREDENCIAIS) e não aparece em tarefa, tela nem log.

**Testes:**
- Novo `teste_mudancas.py`:
  - mudança completa (retirar, exportar, importar, hospedagem, licença, publicar, limpar);
  - erro e encerrar; desfazer;
  - recusas (outra VPS, sem confirmação, segunda mudança, identificador errado);
  - relatório de outro nó ignorado;
  - fila do nó (recusa de parâmetro malicioso, sem token nos pendentes);
  - instalação sem terminal (senha, 2FA, token novo cifrado).
- `teste_ativador.sh`: tarefas executadas, erro com a explicação do script e parâmetro inválido recusado sem executar.
- `teste_instalador_no.sh`: trava de pasta de outro nó, resumo inicial, `NO_PASTA`, instância criada sem terminal (`.env`, ativador e backup próprios, primeiro nó intacto, sem segredos na saída).
- `teste_instalacao.py`: aviso de pasta em uso, mudar instância, pasta do relatório.
- As 37 suítes passaram contra o código. **Não implantado:** aguarda aprovação do usuário (e snapshot). Implantação na gestão: migração 039 (tabelas novas); os nós recebem a versão nova pelo pacote.
- **Implantado na gestão em 19/11/2026, 08h42 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"):
  - mescla `7df35ee`; backup ok às 08h27; versão `gestao-comanda-no (7df35ee)`;
  - as 37 suítes passaram contra a imagem nova; migração 039 aplicada (tabelas `tarefas` e `mudancas`, vazias);
  - conferido:
    - gestão 303, portais 200, logins da gestão e dos painéis 200;
    - portais do nó (pmbora/cmbora.prefbora.cloud) no ar;
    - a imagem leva `criar_instancia.sh`, o instalador com o modo automático e o ativador com as tarefas;
    - o nó 1 buscou as licenças às 08h41;
    - casemaster 200; sem erros nos logs.
- **Próximos passos (usuário):**
  1. atualizar o nó 1 pelo pacote (Preparar instalação, sem token novo; na VPS, na pasta `/opt/portal_web`). Só então ele executa tarefas da gestão;
  2. no console, instalar o nó da Câmara sem terminal (Nós e licenças → nó `…camara` → Preparar instalação → "Instalar sem terminal", escolhendo o nó 1);
  3. página da Câmara → "Mudar de nó pela gestão".

## 19/11/2026 — Nó 72.60.250.36 apagado para refazer do zero (pedido do usuário)
Pedido: "como não tem nada publicado em nenhum dos dois, como apago tudo e refaço do zero da forma correta para testar"; confirmação: "pode apagar os dois nós, sem mexer nas outras aplicações".
- **Gestão (08h55):** backup antes (`backups/plataforma-antes-apagar-nos-20261119-1155.dump`). Removidos, numa transação:
  - os órgãos `prefbora` (pmbora.prefbora.cloud) e `cmb-bora` (cmbora.prefbora.cloud), com contratos, módulos, licenças, convites, ordens e coletas;
  - os nós `726025036.conectatech.tech` e `726025036.camara.conectatech.tech`.
  - Ficaram o piloto (`pm-bora`, `cm-bora`) e o console, conferidos 200 depois.
- **VPS do nó (usuário, 08h56):**
  - backup final em `/root/portal-removido-20261119` (bancos `bd_prefbora`, `bd_cmb_bora`, `no_local`, arquivos e `.env`);
  - ativador e backup automático desligados e removidos; `portal-orgaos.yml` tirado da pasta do Traefik (Dokploy);
  - `docker compose down -v` do projeto `portal_web` (containers, volumes e rede dele), imagens do portal removidas, `/opt/portal_web` apagada.
  - Conferido: nada do portal sobrou; os outros 53 containers da VPS seguem de pé.
- **Próximo:** cadastrar os nós `prefeitura` e `camara` com instância; instalar o primeiro pelo terminal e o segundo sem terminal; cadastrar cada órgão já no seu nó.
- **19/11/2026, 09h35 — segunda limpeza para refazer com instância:** o usuário instalou um nó na pasta padrão (`726025036.pmbora…`, Prefeitura `pm-prefbora`, publicada às 09h27) e decidiu refazer com instância. Ele limpou a VPS com os mesmos comandos; eu removi da gestão o órgão `pm-prefbora` e o nó, com backup antes (`backups/plataforma-antes-apagar-no4-…dump`). Piloto e console conferidos 200.
  - Atenção: o backup final foi copiado para a mesma pasta da primeira limpeza (`/root/portal-removido-20261119`), e o `.env` do nó anterior foi sobrescrito por este. Os dumps dos bancos dos dois têm nomes diferentes e ficaram.

## 19/11/2026 — Exclusão de órgão e de nó pela gestão (branch excluir-pela-gestao)
Pedido do usuário: "conseguimos replicar essa limpeza via gestão, se um dia precisarmos excluir algum, e ter o registro somente do backup" → "Sim, implemente".
- **Excluir órgão** (página do órgão, só para órgão hospedado em nó; o piloto desta VPS fica de fora):
  - confirmação: identificador digitado, senha e 2FA;
  - a gestão tira o domínio do ar e manda a tarefa `excluir_orgao`;
  - o nó faz o **backup final** (banco, contagens, arquivos e banco local) em `/var/backups/portal-removidos/AAAAMMDD-HHMM-orgao-SLUG/` (só root) e **confere o SHA-256**; só então apaga banco, arquivos, linhas do banco local e licença;
  - a gestão apaga o cadastro (licença, contratos, módulos, ordens, convites, coletas, mudanças);
  - se o backup falhar, nada é apagado e a exclusão para com a explicação ("Encerrar" em Remoções).
- **Excluir nó** (Nós e licenças → Excluir nó; só nó sem órgãos):
  - confirmação: nome digitado, senha e 2FA;
  - nó que nunca foi instalado sai só do cadastro;
  - nó instalado (tarefa `desinstalar_no`, `deploy/no/desinstalar.sh`): backup final conferido de todos os bancos, dos arquivos e do `.env` em `/var/backups/portal-removidos/…-no-…/`. Depois, ele agenda (`systemd-run`, 90 s, para avisar a gestão antes) a remoção **só do que é dele**: ativador e backup automático da instância, a rota dele no nginx/Traefik, `docker compose down -v`, imagens do projeto e a pasta. O proxy e os outros sistemas e nós da VPS não são tocados;
  - a gestão apaga o cadastro do nó.
- **Remoções** (console, menu novo): registro permanente de cada exclusão.
  - O que era, nó e VPS, quando e por quem.
  - Pasta do backup com arquivos, tamanhos e SHA-256.
  - Histórico e passos do nó.
  - "Apagar este backup": mostra o `rm -rf` para a VPS e registra quando foi apagado.
- Migração 040 (`remocoes`; novos tipos de tarefa). O ativador repassa o resultado (onde ficou o backup) à gestão.
- A tela Nós e licenças ficou tolerante a relatório sem o campo de falhas de coleta.
- Testes:
  - novo `teste_remocoes.py` (recusas, domínio retirado antes, erro no nó sem apagar nada, encerrar, cadastro apagado com registro, backup marcado como apagado, nó com órgão recusado, nó nunca instalado, nó desinstalado);
  - `teste_mover_orgao.sh` com PostgreSQL real: excluir com domínio no ar recusa; excluir faz backup 600/700 e apaga só o órgão; **o backup final restaura com as mesmas contagens**; desinstalar recusa com órgão; backup final conferido; remoção agendada só com os nomes da instância.
- Suítes: as 38 rodaram. O teste simulado do instalador falhou uma vez na bateria, sem mostrar a verificação, e passou em 10 rodadas seguidas depois. As baterias agora mostram as linhas de falha dele para identificar se repetir. **Não implantado:** aguarda aprovação do usuário (e snapshot). Migração 040; os nós recebem a versão nova pelo pacote.
- **Implantado na gestão em 19/11/2026, 10h35 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"):
  - mescla `40abab2`; backup ok às 10h17; versão `excluir-pela-gestao (40abab2)`;
  - **as 38 suítes passaram contra a imagem nova**, incluindo o instalador, desta vez sem falha intermitente;
  - migração 040 aplicada (tabela `remocoes`, vazia);
  - conferido: gestão 303, portais 200, logins 200, `/remocoes` sem login redireciona para o login; a imagem leva `desinstalar.sh`; casemaster 200; sem erros nos logs.
  - Nenhum nó cadastrado no momento: o usuário vai recriar os nós com instância.

## 23/11/2026 — Instalações independentes, paridade e e-SIC/Ouvidoria completos (branch integracao-esic-ouvidoria)
Pedido do usuário: relatório colado "Prefeitura e Câmara em instalações independentes, paridade de serviços, e-SIC e Ouvidoria (23/11/2026)", usado como especificação.
- **Integração entre instalações** (commit `cf4e2c8`):
  - a gestão emite um diretório assinado com as licenças: parceiros do município e os tokens dos pares;
  - o nó só aceita o diretório se for dele, recente e mais novo que o guardado;
  - chamadas entre órgãos: endereço interno na mesma instalação, HTTPS com certificado conferido em outra;
  - `GET /api/integracao/ping`;
  - remessa ao Diário, Prefeitura da Câmara e legislação funcionam entre nós;
  - console: renovar chaves e desligar a integração; painel "Órgãos parceiros" com teste de conversa.
- **Paridade** (commit `3bea815`): Diário Oficial e painel de indicadores opcionais também para a Câmara; finanças (Fiorilli) só no Executivo.
- **e-SIC e Ouvidoria**:
  - migração `041_orgao_atendimento.sql`, idempotente; registros antigos ganham prazo calculado;
  - a 019 passou a ter a lista completa de perfis, porque ela roda de novo a cada atualização;
  - perfis novos: "Ouvidoria / SIC" (vê a identidade, junto com o administrador) e "Autoridade de recurso".
- **Portal:**
  - protocolo + código de acesso (só o hash fica no banco); sem o código, a consulta mostra só a situação;
  - complemento, recurso em 1ª/2ª instância e avaliação;
  - denúncia anônima só na Ouvidoria;
  - páginas novas com "Base legal:": `/e-sic/estatisticas` (CSV/JSON), `/e-sic/informacoes-classificadas` (CSV) e `/ouvidoria/relatorio` (CSV/JSON);
  - a página do e-SIC mostra unidade, autoridades, prazos (inclusive recursal), procedimento e norma local.
- **Painel** (`app/admin_atendimento.py`):
  - filtros, histórico com notas internas, setor;
  - prorrogação única (LAI 20+10; Ouvidoria 30+30); complemento único (20 dias, prazo suspenso);
  - resposta com resultado, fundamento obrigatório para negativa ou acesso parcial, CPF completo recusado;
  - decisão de recurso: quem respondeu não decide; quem decidiu a 1ª não decide a 2ª; autoridade configurável;
  - encaminhamento ao parceiro sem a identidade, com protocolo novo no destino e consulta da situação;
  - registro presencial; configuração com SMTP próprio (senha cifrada) e teste; relatório; informações classificadas.
- **E-mails:**
  - ao cidadão em cada passo; à equipe sem dado pessoal, mais um resumo diário dos prazos;
  - envio pelo SMTP do órgão, senão pelo e-mail da plataforma (só na instalação principal), senão esperam na fila;
  - o texto é apagado da fila depois do envio.
- **Worker:** fila a cada minuto; rotina diária a partir das 7h (encerra complementos vencidos e envia o resumo).
- **PNTP automático:** 12.1, 12.3 e 12.5 a 12.9 medidos pela configuração.
- **Testes:** novo `tests/teste_atendimento.py`, só com dados fictícios, em duas partes:
  - fluxos do e-SIC e da Ouvidoria;
  - dois nós simulados com bancos locais separados: diretório, ping, legislação, remessa, encaminhamento, renovação de chaves, integração desligada, diretório adulterado, de outro nó ou antigo.
- **Finanças da Prefeitura no painel da Câmara** (pedido do usuário: publicar os dados da Prefeitura mesmo com contrato só da Câmara, pelo Siconfi ou pelo portal de dados abertos dela):
  - fonte nova `financas_prefeitura`, só da Câmara, cadastrada em modo automático (`app/coletores/financas_prefeitura.py`), de madrugada, uma vez por dia;
  - modo automático: Prefeitura cliente → API pública nova `/painel/api/financas.json` do painel dela (mesma instalação ou outra); senão o portal de dados abertos (se informado); senão o Siconfi;
  - Siconfi: RREO Anexo 1 (receita, previsão, dotação, empenhado, pago) e Anexo 2 (empenhado por função), série por bimestre; portal (Fiorilli VersaoJson): mês a mês e por unidade orçamentária;
  - nunca lê o banco da Prefeitura e nada vai para as tabelas da transparência da Câmara; o resumo fica na configuração da Câmara (`financas_prefeitura`);
  - o bloco aparece como "Dinheiro público da Prefeitura", com o nome da Prefeitura, "não da Câmara", a fonte, o link, o período e a data da consulta;
  - se a fonte falha, o painel mantém o último dado válido e mostra o aviso da falha;
  - configuração em `/admin/integracoes?fonte=financas_prefeitura` (modo, IBGE, API e entidade do portal, link, nome), com teste sem gravar; endereço só https e domínio público; quadro com a situação em `/admin/indicadores` (aba Coleta);
  - a restrição da tabela `fontes` ganhou `financas_prefeitura` em todas as migrações que a refazem (009, 011, 014, 016, 024, 033 e a local 004);
  - conferido sem gravar contra as fontes públicas reais de Borá: Siconfi (5º bimestre de 2026, 12 funções) e portal Fiorilli (totais iguais aos do banco da Prefeitura);
  - teste novo `tests/teste_financas_prefeitura.py` (dados fictícios, sem internet).
- **Implantado em 23/11/2026, às 20h (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"):
  - mescla `e0951e7` na main; backup dos três bancos ok; imagem nova; bateria completa sobre o código e sobre a imagem: 40 suítes sem falha;
  - `atualizar`: migração 041 nos dois órgãos; a Câmara ganhou as 8 fontes do painel (com `financas_prefeitura` em modo automático) e o catálogo de indicadores; pares de integração criados;
  - conferido: gestão 303; portais 200; `/e-sic`, `/ouvidoria`, `/e-sic/estatisticas`, `/e-sic/informacoes-classificadas`, `/ouvidoria/relatorio` e `/acesso?protocolo=` 200; `/painel/api/financas.json` da Prefeitura 200 (origem cliente, 11 meses); casemaster 200; sem erros nos logs;
  - o painel da Câmara (`cmbora…/painel`) segue 404 porque o módulo "Painel de indicadores" não está contratado para a Câmara: o bloco das finanças da Prefeitura aparece quando o módulo for ligado.
- **23/11/2026, 20h20 — módulo "Painel de indicadores" ligado para a Câmara** (pedido do usuário: "Sim, ligar"):
  - `orgao_modulos` (cm-bora, bi) contratado, com registro em `log_console`; coleta imediata só da fonte `financas_prefeitura` (`worker uma-vez financas_prefeitura`);
  - resultado: o painel da Câmara mostra "Dinheiro público da Prefeitura" com os dados do **Siconfi** (5º bimestre de 2026, 12 funções), e não da API da Prefeitura cliente;
  - **falha encontrada (não corrigida, aguardando o usuário):** no worker, a chamada interna à Prefeitura usa `INTERNO_BASE` = `http://127.0.0.1:8000`, que só existe dentro do contêiner do app → conexão recusada; o modo automático caiu para o Siconfi, como previsto. De dentro do worker, `http://app:8000` responde 200. Afeta toda chamada entre órgãos feita pelo worker na mesma instalação.

## 23/11/2026, 21h — Integração entre órgãos independente de onde estão (branch endereco-interno, implantada)
Pedido do usuário: corrigir o endereço interno de forma que os serviços se acertem sozinhos, porque Câmara e Prefeitura podem não ficar na mesma VPS.
- **Endereço interno:** `docker-compose.yml` põe `INTERNO_BASE=http://app:8000` no app e no worker (o serviço "app", alcançável pelos dois em qualquer instalação ou instância); pode ser trocado por variável; o `.env` não foi tocado.
- **Reserva automática:** na mesma instalação, se o endereço interno não responder, a chamada repete pelo domínio público em HTTPS, com certificado conferido (`integracao._pedir`); em outra instalação, direto por HTTPS, como antes.
- **Gestão enxerga órgãos dos nós:** `orgaos.executivo_do`, `integracao.orgao()` e `integracao.parceiros()` passam a reconhecer, na gestão, os órgãos hospedados em nós como parceiros de outra instalação; a Prefeitura da mesma instalação tem prioridade.
- **Testes:** `tests/teste_financas_prefeitura.py` ganhou a reserva pelo domínio público, a chamada direta por HTTPS e a Prefeitura num nó vista pela gestão; bateria completa sobre o código e sobre a imagem: 40 suítes sem falha.
- **Implantado** com aprovação do usuário ("Aprovo, há snapshot"): mescla `858aa63`; backup dos três bancos ok; app e worker recriados (`INTERNO_BASE` = `http://app:8000` nos dois); `atualizar` ok.
- **Conferido:** nova coleta de `financas_prefeitura` → "Prefeitura cliente: até 23/11/2026, 11 meses, 9 áreas"; o painel da Câmara mostra "Dinheiro público da Prefeitura" mês a mês, vindo da API do painel da Prefeitura; gestão 303, portais, `/painel` da Câmara, `/e-sic` e casemaster 200; sem erros nos logs.

## 24/11/2026 — Sessão da Câmara em linha do tempo (branch sessao-linha-do-tempo, não implantada)
Pedido do usuário: controlar a sessão no admin da Câmara de forma fácil, do agendamento (ordinária ou extraordinária) ao encerramento, como uma linha do tempo: presença, ata, moções, requerimentos e demais atos com o vereador autor (aparecendo no perfil dele) e link do vídeo (YouTube/Facebook). Os registros costumam ser feitos **depois** da sessão e muitos passos podem ficar em branco: **nada é obrigatório** e nada pode atrapalhar o registro e a publicação do que existe.
- **Migração `042_orgao_sessao_linha.sql`** (idempotente): número, situação (agendada, realizada, cancelada, com motivo), horários de abertura e encerramento (opcionais), `linha_publicada`; votação simbólica em `pauta_itens` (modo e observação); tabelas `sessao_eventos` (acontecimentos: hora, vereador e matéria opcionais) e `sessao_videos` (vários vídeos por sessão; o `video_url` antigo vira o primeiro e continua sincronizado).
- **Admin** (`/admin/sessoes`): "Agendar sessão" com tipo (Ordinária, Extraordinária, Solene, Especial), número e nome automáticos ("1ª Sessão Extraordinária de 2029"); a página da sessão é uma linha do tempo com 9 etapas e um mapa do que já foi registrado:
  - agendamento e situação (vira "Realizada" sozinha com o primeiro registro do que aconteceu);
  - pauta, com **matéria nova criada dentro da sessão** (moção, requerimento, indicação, projeto…) com os vereadores autores, lida no expediente e/ou incluída na pauta; entra em Proposições e no perfil do autor;
  - abertura e presença (com "marcar todos como presentes"; pode ficar parcial);
  - acontecimentos (expediente, leitura, uso da palavra, tribuna livre, suspensão…), reordenáveis, sem dado pessoal;
  - votações: nominal (a presença deixou de ser exigida antes) ou resultado simples (votação simbólica, retirada, adiamento);
  - encerramento, vídeos (YouTube, Facebook, Instagram ou outro, só https), ata e publicação.
- **Publicação**: cada parte separada ou "Publicar tudo o que já foi registrado"; o que não tem registro fica para depois e não trava as outras.
- **Portal**: a sessão mostra tipo, situação (e motivo do cancelamento), "Como foi a sessão" (linha do tempo publicada), votação simbólica e os vídeos; o perfil do vereador ganhou "Participação nas sessões"; a proposição mostra a votação simbólica.
- Horários e registros de presença/votação só no dia da sessão ou depois; nada é preenchido sozinho.
- **Testes**: `tests/teste_legislativo.py` ganhou a parte 10 (agendamento, numeração por tipo, matéria nova com autores, votação simbólica sem presença, acontecimentos, LGPD, vídeos, publicação parcial, presença publicada depois, sessão futura e cancelada); o caso "votar sem presença" foi ajustado à regra nova.
- **Implantado em 23/11/2026, 22h40 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `70d6d76`; backup dos três bancos ok; bateria sobre o código e sobre a imagem: 40 suítes sem falha (o `teste_diario_orgaos` foi atualizado para a versão nova do CSS do painel, `v=23`); migração 042 aplicada nos dois órgãos.
- **Conferido**: gestão 303; portais, `/sessoes`, página da sessão, login do admin da Câmara, painel e casemaster 200; sem erros nos logs. As 9 sessões existentes (todas passadas, sem presença, votação ou ata registradas) ficaram "agendada": nenhuma foi marcada como realizada sem registro.
- **Selo corrigido e atalhos (implantado em 23/11/2026, 23h25)**, a pedido do usuário ("Sim, corrigir"; "Sim, incluir"; "aprovo e há snapshot"):
  - portal: sessão passada sem nenhum registro não mostra o selo de situação (nem "Agendada" nem "Realizada"); a futura mostra "Agendada";
  - admin da Câmara: o menu passou a "Sessões (agendar e registrar)" (o usuário não tinha achado o gerenciamento) e a Visão geral ganhou o quadro "Sessões da Câmara" (agendar, próximas, já aconteceram sem registro com botão "Registrar", partes a publicar);
  - incidente sem efeito no ar: um teste rodado à mão usou o mesmo banco de teste temporário da bateria em andamento; a bateria foi parada, só os contêineres e a rede de teste foram removidos e tudo rodou de novo, em sequência;
  - mescla `5a1493e`; backup ok; bateria sobre o código e sobre a imagem: 40 suítes sem falha; app e worker recriados; conferido: portais, sessão antiga sem selo, login do admin e casemaster 200; sem erros nos logs.

## 24/11/2026 — Visão geral redesenhada, pauta simplificada e PDFs nos itens da pauta (tag `painel-pauta-pdf`)
- Pedido do usuário: "melhore a apresentação do painel visão geral de ambos os portais…, simplifique o registro de Pauta (ordem do dia), inclusive retire a opção fase da votação, e inclua a opção de inserir pdf e vinculá-los à pauta cadastrada".
- **Visão geral (mesmo modelo para Prefeitura e Câmara)**: faixa de boas-vindas (saudação, data por extenso, pendências, "Ver o portal"); números em cartões com ícone e cor por situação; atalhos conforme perfil e módulos; Câmara: "Proposições em tramitação", "Sessões realizadas no ano" e quadro de sessões com a data em destaque; Prefeitura: cartão do Diário Oficial (atos em revisão, aprovados, devolvidos, última edição publicada); "Últimas ações" em linha do tempo.
- **Pauta**: sem o campo "fase da votação" (itens novos com fase vazia; os antigos ficam como estão, e o portal não repete a fase padrão); formulário único "Incluir na pauta" (proposição ou item avulso, quórum, PDF opcional); itens numerados com ↑ ↓ e "Retirar".
- **PDFs**: "+ Anexar PDF" em cada item (texto da matéria, parecer ou outro); se o item é uma proposição, o PDF também vai para a proposição; PDF só do item aparece no portal depois de publicada a pauta; ao retirar o item, os PDFs só dele saem junto; matéria nova aceita o PDF do texto. Migração `043_orgao_pauta_pdf.sql` (idempotente: `documentos.pauta_item_id`, padrão vazio para `pauta_itens.fase`).
- Testes: `teste_legislativo` parte 11 (pauta e PDFs, visibilidade no portal, ordem, remoção, matéria com PDF) e `teste_painel_admin` (Visão geral dos dois órgãos); `teste_diario_orgaos` com `admin.css?v=24`. Na bateria sobre o código, o `teste_escala` apontou tamanhos de fonte fixos no CSS novo; corrigidos para a escala.
- **Implantado em 24/11/2026, ~07h50 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `fd3eeae`; backup dos três bancos ok; bateria sobre o código e sobre a imagem: 40 suítes sem falha; app e worker recriados; `atualizar` aplicou a 043 nos bancos ("pronto.").
- **Conferido**: gestão 303; portais, `/sessoes`, sessão 9, logins dos admins e casemaster 200; coluna nova nos dois bancos; CSS novo servido; sem erros nos logs.

## 24/11/2026 — Dados antigos: busca no portal antigo (tag `portal-antigo`)
- Pedido do usuário: ferramenta em "Dados antigos" que varra o portal antigo da instituição pelo domínio informado, pesquise o assunto escolhido e traga textos, fotos e arquivos para migrar e vincular na seção certa. O usuário pediu que o endereço seja cadastrado **só pelo painel do admin** (não foi informado no chat; nenhuma leitura de reconhecimento do site foi feita).
- **Decisão mudada com o pedido do usuário**: o importador dizia "nunca raspagem do portal antigo"; a tela agora aponta para a aba nova. A planilha (CSV) continua para votos, presenças e tramitação.
- **Admin** (`/admin/importar/portal`, menu "Dados antigos (importar)" nos dois órgãos): nova busca (só administrador; endereço, assunto, máximo de páginas, palavras-chave, período e declaração de que o site é do órgão), acompanhamento (barra de progresso, motivos do que ficou de fora, pausar/retomar/apagar) e revisão (prévia, sugestão de destino, migrar um a um ou em lote, descartar/restaurar).
- **Varredura** (`app/portal_antigo.py`, chamada pelo worker por até 45 s a cada minuto): só o domínio informado e subdomínios, só endereços públicos (conferidos em cada redirecionamento; IP, localhost, portas e o próprio portal recusados), robots.txt e Crawl-delay respeitados, ≥ 1 s entre pedidos, sem login/formulário/captcha (401/403 e anti-robô ficam de fora), limites de páginas, de tamanho por arquivo e cota de 2 GB por órgão (config `portal_antigo`), pausa com menos de 3 GB livres no disco; .doc/.xls recusados (macro); logos e fotos repetidas fora.
- **LGPD**: CPF mascarado no texto guardado; e-mail e telefone sinalizados para quem revisa; prévia dos arquivos só para quem está no painel (CSP sandbox, nosniff).
- **Migração** (sempre rascunho ou fora do ar): notícia/página (capa em WEBP, nota "Publicado originalmente em …", classificação eleitoral a conferir), álbum (fotos sem autorização de imagem), comunicado com anexo, PDF da sessão (ata só com a ata publicada) ou da proposição. Migração `044_orgao_portal_antigo.sql` (tabelas novas, idempotente).
- Testes: `tests/teste_portal_antigo.py` (site FICTÍCIO em `httpx.MockTransport`, sem internet), incluído nas baterias.
- **Implantado em 24/11/2026, ~08h40 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `69b4509`; backup dos três bancos ok; bateria sobre o código e sobre a imagem: 41 suítes sem falha; app e worker recriados; `atualizar` aplicou a 044 nos dois bancos ("pronto.").
- **Conferido**: gestão 303; portais, `/sessoes`, logins dos admins e casemaster 200; `/admin/importar/portal` sem login redireciona; nenhuma busca cadastrada; worker iniciado; sem erros nos logs.

## 24/11/2026 — Portal antigo: criar sessões e proposições (tag `portal-antigo-legislativo`)
- Pedido do usuário, depois de perguntar se o sistema serve para começar de uma base nova: "Sim, planejar isso" e "Sim, implementar". Antes disso, a busca só ligava PDFs a sessões e proposições que já existiam; numa base vazia, esses PDFs não tinham onde entrar.
- **Leitura** (só na Câmara; o mesmo código serve todos os órgãos): o sistema só aproveita o que está **escrito** no título, no endereço e no texto. Também usa a página onde o PDF estava, se ela for da mesma proposição. O que não aparece fica em branco.
  - Proposição: tipo, número, ano, ementa, autor e apresentação.
  - Sessão: tipo, número, data e hora.
- **Destinos novos** "Criar a proposição" e "Criar a sessão":
  - Formulário de conferência, com o original ao lado e cada campo marcado como lido ou não encontrado. A situação da proposição é sempre escolhida por quem confere, e a sessão só fica "realizada" se a pessoa marcar.
  - "Migrar marcados" mostra antes uma tabela de conferência; os itens incompletos não são criados e continuam esperando revisão.
  - Duplicatas são recusadas, e o PDF do item é anexado. As sugestões são recalculadas na revisão, então os PDFs passam a apontar para a proposição ou sessão criada.
  - Os registros ficam com `origem='portal_antigo'`. Não são criados votos, presenças, pauta nem tramitação deduzidos; a única exceção é a "Apresentação", quando a data foi informada. A sessão nasce sem nada publicado.
  - A proposição aparece no portal assim que é criada, porque o sistema não tem rascunho para proposições.
- Sem migração de banco. `admin.css?v=26`. Testes: `teste_portal_antigo` parte 4b, com proposições e sessões FICTÍCIAS no site de teste.
- **Implantado em 24/11/2026, ~14h05 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"):
  - mescla `b1aa55a`; backup dos três bancos ok;
  - bateria sobre o código e sobre a imagem: 41 suítes sem falha;
  - app e worker recriados; `atualizar` concluiu com "pronto.".
- **Conferido**: gestão 303; portais, `/sessoes`, logins dos admins e casemaster 200; a rota nova sem login redireciona; CSS novo servido; sem erros nos logs.

## 24/11/2026 — Base zerada: página de vereadores vazia e textos do piloto na configuração (tag `vereadores-vazio`)
- **Pergunta do usuário:** se Prefeitura e Câmara estão prontas para uma implantação nova, com base zerada e cadastro manual.
- **Verificação no banco de TESTE descartável** (script só no rascunho da sessão, fora do repositório):
  - criados dois órgãos fictícios, sem dados do piloto e com todos os módulos;
  - login com 2º fator e troca de senha funcionaram; sessão e proposição foram cadastradas à mão;
  - todas as telas alcançáveis foram abertas: 182 (PM) e 196 (CM) no painel, 53 e 48 no portal;
  - único erro: `/vereadores` dava 404 antes da primeira legislatura, e o link está no menu.
- **Achado na correção:** 5 textos do piloto de Borá estavam fixos nos templates, nas páginas de vereadores, do perfil do vereador e de proposições. Exemplos: "consulta de 06/11/2026", "desde 1965", "importados do portal da Câmara".
- **Correções:**
  - `/vereadores` sem legislatura mostra "Composição ainda não cadastrada"; a Prefeitura continua com 404.
  - Os textos foram para a config `notas_fonte` do órgão. O seed `piloto_bora.json` a grava só quando ela ainda não existe (`provision.completar_notas`, chamada no `preparar_orgao` e no `atualizar`).
  - Borá mantém os mesmos dizeres; órgão novo mostra texto neutro ou nenhum.
- **Testes:** `teste_fluxos` cria uma Câmara fictícia sem seed e confere a página vazia e a ausência de textos do piloto; confere também que Borá mantém as notas.
- **Implantado em 24/11/2026, ~14h55 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"):
  - mescla `71b344a`; backup ok;
  - bateria sobre o código e sobre a imagem: 41 suítes sem falha;
  - app e worker recriados; `atualizar` concluiu com "pronto.".
- **Conferido:**
  - gestão 303; portais, `/vereadores` e `/proposicoes` da Câmara, logins e casemaster 200; `/vereadores` da Prefeitura 404, como antes;
  - as três notas de Borá aparecem como antes;
  - sem erros nos logs.
- **Para uma implantação nova, continua fora do código:** domínio e `.env`; identidade; legislatura e vereadores antes das sessões; Diário em modo teste até A1, ICP e ACT; e-mail de saída; código IBGE das fontes; cron do backup; gov.br opcional.

## 25/11/2026 — Sistemas de terceiros e "Transparência em detalhes" (tag `sistemas-terceiros`)
- **Pedido do usuário:**
  - botão "Transparência em detalhes" no bloco "Acompanhe a gestão" da página inicial;
  - faixa no painel de indicadores, logo abaixo das áreas (Tudo, Dinheiro público, Contratações…);
  - ambos levando ao portal da transparência da empresa contratada (na Prefeitura, o da Fiorilli), também na Câmara;
  - local no admin para os endereços de Diário Oficial, e-SIC e Ouvidoria de terceiros;
  - painel de indicadores também na Câmara.
- **Feito:**
  - tela nova `/admin/sistemas-terceiros` (perfil de configuração), com endereço e empresa de 4 sistemas (transparência, Diário, e-SIC, Ouvidoria); config `sistemas_terceiros` no banco de cada órgão; endereço só http(s); alteração na auditoria (`app/sistemas.py`);
  - transparência: botão na home (blocos "Acompanhe a gestão", "números" e "Quanto custa a Câmara") e faixa no `/painel` e no `/transparencia`;
  - Diário, e-SIC e Ouvidoria com endereço: menus e atalhos levam direto ao externo (marcado "site externo" para leitor de tela); `/diario`, `/e-sic` e `/ouvidoria` explicam onde o serviço funciona, com o botão e a base legal; o formulário próprio deixa de ser oferecido; sem endereço, nada muda;
  - menu padrão da Câmara ganhou "Diário Oficial", visível só com o módulo ou com o Diário externo (ex.: o da Prefeitura);
  - painel da Câmara: os indicadores de finanças deixam de aparecer em "Ainda não disponíveis" (o bloco "Dinheiro público da Prefeitura" já os mostra, de fonte pública);
  - CSS `portal.css?v=34`.
- **Testes:** `teste_fase8` cobre recusa de endereço inválido, gravação, auditoria, menus, páginas externas, faixa por órgão e volta ao formulário próprio.
- **Implantado em 25/11/2026, ~8h (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"):
  - mescla `59e5704`; backup ok;
  - bateria sobre o código e sobre a imagem: 41 suítes sem falha;
  - app e worker recriados; `atualizar` concluiu com "pronto.".
- **Conferido:** gestão 303; portais, painéis, transparência, e-SIC, ouvidoria, diário, logins e casemaster 200; tela nova sem login redireciona; CSS v=34 servido; e-SIC próprio da Câmara continua (nenhum endereço cadastrado ainda); sem erros nos logs.
- **Falta (usuário):** cadastrar os endereços em cada admin.
- **Próximo (pedido do usuário):** painel da Câmara com contratações só da Câmara (PNCP pelo CNPJ dela) e gastos de saúde, educação e assistência social da Prefeitura por área.

## 25/11/2026 — Painel da Câmara: gasto por área da Prefeitura e contratações só da Câmara (tag `painel-camara-areas`)
- **Pedido do usuário:** no painel da Câmara, contratações só da Câmara (desconsiderar as da Prefeitura); aplicações de saúde e educação também na Câmara.
- **Feito:**
  - saúde, educação e assistência social na Câmara ganharam "… empenhada em 2026" e "… por habitante", com o empenhado por área da Prefeitura vindo do resumo de fonte pública (`financas_prefeitura`), sempre identificado como dado da Prefeitura, com fonte e base legal no ⓘ; os mínimos legais (Siconfi, RREO Anexo 14) já apareciam;
  - o detalhe por unidade orçamentária continua só na Prefeitura (não vem pela API pública);
  - contratações: frase e fonte dizem "publicadas pela Câmara" e "as da Prefeitura não entram".
- **Testes:** `teste_financas_prefeitura` confere os cartões de saúde e educação da Câmara com o texto "pela Prefeitura".
- **Implantado em 25/11/2026, ~8h40 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `0cba289`; backup ok; 41 suítes sem falha sobre o código e sobre a imagem; app e worker recriados; `atualizar` "pronto.".
- **Conferido:** portais, painéis (temas saúde, educação e social da Câmara), logins e casemaster 200; gestão 303; os 6 cartões novos aparecem na Câmara; sem erros nos logs.
- **Falta (configuração, com aprovação):** ligar a fonte PNCP da Câmara com o CNPJ dela, para o bloco de contratações ter dado. O PNCP recusava conexões na hora da verificação.

## 25/11/2026 — Sistemas de terceiros: mesma aba ou nova aba; faixa sem sumir no hover (tag `aba-e-banner`)
- **Pedido do usuário:** escolher, ao cadastrar o link, se abre na mesma aba ou em nova aba; rever a faixa do painel, que apagava textos e ícones com o mouse em cima.
- **Feito:**
  - `/admin/sistemas-terceiros`: opção "Ao clicar no link" por sistema (mesma aba = padrão; nova aba = `target="_blank"` com `rel="noopener noreferrer"` e aviso "abre em nova aba" para leitor de tela); vale para faixa, botão, menus, atalhos e páginas `/diario`, `/e-sic`, `/ouvidoria`;
  - causa do hover: a regra geral `a:hover` (cor escura) vencia o branco da faixa; cor fixa em todos os estados, leve elevação no hover (sem animação com "reduzir movimento"); `portal.css?v=35`.
- **Testes:** `teste_fase8` confere a opção gravada, o `target` no e-SIC em nova aba, a ouvidoria na mesma aba e o rádio marcado no admin; prévia com o hover forçado sem textos apagados.
- **Implantado em 25/11/2026, ~9h50 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `3247ad1`; backup ok; 41 suítes sem falha sobre o código e sobre a imagem; app e worker recriados; `atualizar` "pronto.".
- **Conferido:** portais, painéis, transparência, e-SIC, logins e casemaster 200; gestão 303; CSS v=35 com a correção; o endereço de transparência já cadastrado na Prefeitura continua (abre na mesma aba até escolherem outra opção); sem erros nos logs.

## 25/11/2026 — Busca única no banner principal e busca geral `/busca` (tag `busca-unica`)
- **Pedido do usuário:** tirar a barra de pesquisa do cabeçalho (altura do brasão, junto aos menus) na Prefeitura e na Câmara, e deixar só a do banner principal ("O que você precisa hoje?"), consultando qualquer coisa no portal.
- **Feito:**
  - saíram a busca do cabeçalho e a do menu do celular; a do banner e os "Mais buscados" vão para `/busca` (antes: `/servicos` na Prefeitura, `/proposicoes` na Câmara);
  - `/busca` nova (`app/busca.py`): sem acentos e sem diferença de maiúsculas, vários termos; procura em páginas do portal (menus e atalhos, inclusive sistemas de terceiros), Carta de Serviços, notícias e páginas, comunicados, legislação, atos publicados do Diário (só tipo, número e ementa), Conheça, proposições, sessões e vereadores (Câmara), indicadores do painel e bases da transparência (contagem com link para a consulta filtrada; ali a comparação ainda distingue acentos); só o que já é público, com as regras do período eleitoral; itens de exemplo marcados;
  - atalho de teclado [3]: na página inicial vai à busca do banner; nas demais, a `/busca`;
  - "Acompanhe seu pedido" (consulta de protocolo) continua;
  - `portal.css?v=36`; "Base legal:" na página (LAI, art. 8º, § 3º, I).
- **Testes:** `teste_fase8` (cabeçalho sem busca, formulários para `/busca`, atalho [3], acentos, vários termos, termo curto, sem resultado, termo escapado); no banco de TESTE, a busca levanta o erro de qualquer seção, e todas foram exercitadas com dados fictícios (inclusive Carta, indicadores e transparência).
- **Implantado em 25/11/2026, ~10h45 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `0953a57`; backup ok; 41 suítes sem falha sobre o código e sobre a imagem; app e worker recriados; `atualizar` "pronto.".
- **Conferido:** portais, páginas internas, logins e casemaster 200; gestão 303; sem busca no topo nos dois portais; banner aponta para `/busca`; buscas reais respondem em 0,03 a 0,12 s; sem erros nos logs.

## 25/11/2026 — Mesa Diretora em 3 colunas de mesmo tamanho (tag `mesa-3-colunas`)
- **Pedido do usuário:** cartões da Mesa Diretora com a mesma altura e largura, em 3 colunas, um abaixo do outro quando houver mais de 3.
- **Feito:** membros de cada biênio em grade de 3 colunas iguais com linhas de mesma altura; o 4º membro em diante desce para a linha de baixo; em caixa estreita (celular), 1 por linha; nomes longos quebram dentro do cartão; `portal.css?v=37`.
- **Testes:** prévia no portal da Câmara (4 cartões de 173×98 px, 3 + 1); `teste_escala` e `teste_legislativo` ok.
- **Implantado em 25/11/2026, ~14h50 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `5ba03ae`; backup ok; 41 suítes sem falha sobre a imagem; app e worker recriados; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200; gestão 303; CSS v=37 no ar com a grade de 3 colunas; sem erros nos logs.
- **Substituído** pela Mesa em 2 colunas (tag `vereadores-mesa`, abaixo).

## 25/11/2026 — Vereadores em 2 colunas, e-mail do perfil e Mesa por biênio em vigor (tag `vereadores-mesa`)
- **Pedido do usuário:** (1) na seção de vereadores, manter o Presidente como está e os demais em cartões menores em 2 colunas; (2) no perfil do vereador (Igor), o e-mail estourava o alinhamento; (3) Mesa Diretora em 2 colunas, Presidente em destaque, só o 1º biênio (100% da largura) enquanto o 2º não estiver em vigor; com os dois, lado a lado ou um abaixo do outro, escolhido no admin; tirar o aviso "Sem foto oficial cadastrada, o cartão mostra as iniciais…".
- **Feito:**
  - página inicial: Presidente no cartão escuro de destaque à esquerda; os demais em cartões compactos (foto pequena, nome, cargo, apelido e partido) em 2 colunas; em caixa estreita, Presidente em cima; no celular, 1 coluna; os vereadores saíram da fileira (exceção registrada em `teste_fileira`);
  - perfil: campos do perfil quebram texto longo (e-mail) dentro da coluna;
  - Mesa: membros em 2 colunas de mesmo tamanho; Presidente em destaque (fundo escuro, faixa amarela); só biênios já iniciados (ano inicial ≤ ano corrente; antes da legislatura, o 1º); biênio único em 100%; com dois, `mesa_layout` (`lado` padrão ou `abaixo`), gravado em config pelo admin em Vereadores e Mesas → Legislaturas e Mesas ("Mesa Diretora na página inicial"), com auditoria;
  - saiu o aviso das iniciais; `portal.css?v=39`.
- **Testes:** `teste_legislativo` (2029: só o 1º biênio, classe `um`, Presidente em destaque, sem o aviso; layout inválido recusado; "abaixo" gravado e marcado no admin; 2031: os dois biênios); `teste_fileira`, `teste_escala`; prévias no portal da Câmara.
- **Implantado em 25/11/2026, ~15h50 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"; o usuário liberou o horário: sem Diário hoje): mescla `16b8f85`; backup ok; 41 suítes sem falha sobre o código e sobre a imagem; app e worker recriados; `atualizar` "pronto.".
- **Conferido:** pmbora, cmbora e perfil 200; gestão e admin 303; CSS v=39; na Câmara, 8 cartões compactos, só o biênio 2025–2026 em 100%, Presidente da Mesa em destaque, sem o aviso; sem erros nos logs.
- **Observação (dado, não código):** a biografia do vereador Igor começa com asteriscos de formatação digitados no cadastro; correção pelo admin.

## 25/11/2026 — Credenciais do YouTube e da Meta por órgão (tag `credenciais-por-orgao`)
- **Pedido do usuário:** as credenciais de fontes do console da gestão pediam as APIs do YouTube e da Meta; isso deve ser particular de cada órgão, cada um com a sua, gerenciada pelo admin de cada portal.
- **Situação antes:** no console só a credencial do IEG-M estava cadastrada; YouTube e Meta nunca tinham sido cadastradas (nada a migrar nem apagar).
- **Feito:**
  - migração `045_orgao_credenciais.sql`: tabela `credenciais_orgao` no banco de cada órgão (cifrada com a mesma CHAVE_CREDENCIAIS dos nós; vai junto ao mover o órgão);
  - admin de cada portal: Administração → Credenciais de API (permissão de configuração): cadastrar, trocar, testar e apagar a chave da YouTube Data API e o token da Meta Graph API; só gravação, valor nunca volta à tela nem à auditoria;
  - coletores (transmissões e "Nas redes") usam só a credencial do próprio órgão, sem reserva da plataforma; avisos das Transmissões e a tela de consultas apontam para o admin do órgão;
  - console: "Credenciais de fontes" fica só com o IEG-M, com aviso de que YouTube e Meta são cadastrados em cada portal.
- **Testes:** `teste_fase9` (valor não volta à tela, cifrado no banco, auditoria sem o valor, isolamento entre Prefeitura e Câmara e em relação à plataforma, coleta com a chave do órgão, chave com espaço recusada, IEG-M recusado no portal, teste de conexão, apagar só a escolhida); `teste_fase8`, `teste_painel_fontes`, `teste_ordens`.
- **Implantado em 25/11/2026, ~16h25 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `dbe56d5`; backup ok; 41 suítes sem falha sobre o código e sobre a imagem; app e worker recriados; `atualizar` "pronto." (tabela criada nos dois bancos, vazia).
- **Conferido:** pmbora e cmbora 200; gestão 303; `/admin/credenciais-api` pede login nos dois portais; console com só o IEG-M; sem erros nos logs.
- **Falta (pelos órgãos):** cada portal cadastrar a sua chave do YouTube e o token da Meta, criados nas contas oficiais dele.

## 25/11/2026 — Selos, galeria de vídeos, câmeras ao vivo, vereadores em 3 linhas e aviso de cookies (tag `vitrine-selos-videos-cameras`)
- **Pedido do usuário:** (1) seção de selos nos dois portais, com cadastro no admin (selo, como foi conseguido, instituição, nota, upload do certificado/documento); na Prefeitura dividindo espaço com "Atos oficiais e oportunidades"; na Câmara num local que apresente melhor; exemplos para ver a exibição; (2) cartões dos vereadores da Câmara em 3 linhas (nome – apelido; Mesa ou comissão; partido e votos); (3) na Prefeitura, galeria de vídeos do YouTube e câmeras ao vivo RTSP no fim do portal, câmeras configuradas no admin; (4) aviso de cookies (LGPD) nos dois portais; (5) exemplos nas galerias de vídeos da Prefeitura e da Câmara.
- **Decisões do usuário (26/11):** câmeras por **conversor na VPS** (MediaMTX); exemplos **no portal, marcados** como "exemplo".
- **Feito:**
  - migração `046_orgao_vitrine.sql`: tabelas `selos`, `videos` e `cameras` no banco de cada órgão;
  - selos: admin Publicar → Selos e reconhecimentos (nome, instituição, como, nota, concessão, validade, link https, imagem convertida para WEBP, documento PDF/imagem até 20 MB conferido pelo conteúdo, ordem, visível); bloco `selos` na home — Prefeitura logo após "Atos oficiais" na proporção 65/35 (lista compacta); Câmara em faixa de largura total após as emendas (medalhas lado a lado); página `/selos`; sai no período eleitoral;
  - vídeos: admin Publicar → Galeria de vídeos (link do YouTube; o portal guarda só o ID); gravações de Transmissões com vídeo do YouTube entram sozinhas; bloco `videos` (destaque + lista) e página `/videos`; player youtube-nocookie só no clique; sai no período eleitoral;
  - câmeras: admin Publicar → Câmeras ao vivo (permissão de configuração); endereço RTSP **cifrado** (CHAVE_CREDENCIAIS), só gravação, nunca na tela nem na auditoria; caminho público aleatório; botão Testar; bloco `cameras` no fim da home da Prefeitura e página `/cameras`; vídeo só no clique, repassado pelo portal em `/cameras/<id>/…` (só GET, só câmera ativa do órgão); worker sincroniza o conversor a cada minuto;
  - novo container `cameras` (bluenviron/mediamtx:1.21.3, `deploy/mediamtx.yml`): só rede interna, nenhuma porta publicada; RTSP/RTMP/WebRTC/SRT/MoQ desligados; só HLS e API, liberados só para redes privadas; câmera lida só enquanto alguém assiste (sob demanda); nada gravado; `mem_limit` 96m (projeto ≈ 1,1 GiB de limite somado, dentro de 1,3 GiB);
  - vereadores: cartões da home e de `/vereadores` (legislatura atual) em 3 linhas: "Nome – Apelido"; cargo na Mesa em exercício ou na comissão ativa (+N quando há mais); "Partido · N votos";
  - aviso de privacidade/cookies (LGPD) nos dois portais, com "Entendi" guardado só no navegador (localStorage) e link para a política; política de privacidade passa a citar vídeos e câmeras; `portal.css?v=40`, `portal.js?v=8`;
  - exemplos só nos órgãos do piloto (`vitrine_exemplo` no arquivo do piloto; não em nó de portais), uma única vez: 3 selos e 5 vídeos em cada portal, 2 câmeras na Prefeitura; imagens genéricas com "EXEMPLO" escrito; editar um selo com dados reais tira a marca; apagados, não voltam.
- **Testes:** nova suíte `teste_vitrine` (exemplos e posição dos blocos, 65/35, faixa da Câmara, cadastro de selo com imagem e PDF, arquivo inválido recusado, arquivos apagados com o selo, links do YouTube, vídeo repetido, RTSP cifrado e fora da tela/auditoria, sincronização do conversor, 503 sem conversor, 404 para exemplo, caminho estranho e outro órgão, defeso, 3 linhas dos vereadores, aviso de cookies); suítes passam a ser 42.
- **Implantado em 25/11/2026, ~22h25 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `600b095`; backup ok; 42 suítes sem falha sobre o código e sobre a imagem; imagem do MediaMTX baixada (~29 MB) e configuração validada num container temporário; app, worker e cameras recriados/criados; `atualizar` "pronto." (Prefeitura: 3 blocos novos e 10 exemplos; Câmara: 2 blocos novos e 8 exemplos).
- **Conferido:** pmbora e cmbora 200 em `/`, `/selos`, `/videos`, `/cameras`; gestão e `/admin/selos` 303; Prefeitura com Atos oficiais 65% + selos 35%, vídeos, câmeras e aviso; Câmara com faixa de selos, vídeos e 9 cartões em 3 linhas; worker alcança o conversor ("0 câmera(s) no conversor"); memória: app 53 MiB, worker 49 MiB, cameras 11 MiB; sem erros nos logs.
- **Falta:** cadastrar os selos, vídeos e câmeras reais e apagar os exemplos; para cada câmera, deixá-la alcançável pela VPS (IP público com porta liberada só para o servidor, ou VPN) e usar usuário só de visualização. O vídeo ao vivo de câmera real ainda não foi testado (não há câmera no ambiente de teste).

## 26/11/2026 — Vídeos e câmeras ao vivo numa só seção, em 2 colunas (tag `videos-cameras-2-colunas`)
- **Pedido do usuário:** primeiro, uma galeria única com os vídeos do YouTube e as câmeras ao vivo, sem seções separadas; depois, ajustado: dentro dessa galeria, vídeos e câmeras separados em 2 colunas, com mais peso para os vídeos do YouTube.
- **Feito:**
  - home: o bloco `videos` passa a ser "Vídeos e câmeras ao vivo"; coluna esquerda (2/3) "Vídeos do YouTube" com destaque + lista; coluna direita (1/3) "Câmeras ao vivo", um cartão por câmera, vídeo só no clique; em tela estreita as câmeras ficam abaixo dos vídeos; com só um dos dois, ele ocupa a largura toda (Câmara: só vídeos);
  - período eleitoral: os vídeos saem e as câmeras continuam (título "Câmeras ao vivo");
  - bloco `cameras` removido do catálogo; migração `047_orgao_galeria_unica.sql` apaga esse bloco da home de cada órgão;
  - página `/videos` mostra a mesma seção em 2 colunas; `/cameras` redireciona (301) para `/videos`; templates `portal/cameras.html` e `portal/_camera.html` removidos;
  - textos do admin de vídeos e câmeras atualizados; `portal.css?v=42`, `portal.js?v=10`.
- **Testes:** `teste_vitrine` atualizado (bloco único no fim, 2 colunas com vídeos antes das câmeras, Câmara sem coluna de câmeras, redirecionamento de `/cameras`, defeso); numa rodada sobre o código o `teste_instalacao` falhou uma vez em "senha do pacote errada: não abre" (acaso do openssl com senha errada, sem relação com a mudança); repetido, passou.
- **Implantado em 26/11/2026, ~07h20 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `5e35666`; backup ok; 42 suítes sem falha sobre a imagem; app e worker recriados; `atualizar` "pronto." (047 aplicada nos dois bancos).
- **Conferido:** pmbora e cmbora 200 em `/`, `/videos`, `/selos`; `/cameras` 301 → `/videos`; gestão 303; Prefeitura com `vc dois` (vídeos + câmeras), Câmara com `vc` (só vídeos); worker alcança o conversor; memória: app 64 MiB, worker 49 MiB, cameras 12 MiB; sem erros nos logs.
- **Falta:** o mesmo da entrada anterior (selos, vídeos e câmeras reais; câmeras alcançáveis pela VPS).

## 26/11/2026 — Câmeras: Testar e vídeo seguem o redirecionamento do conversor (tag `cameras-redirecionamento`)
- **Problema relatado pelo usuário:** ao cadastrar uma câmera real (porta 5545, que abre no VLC) e clicar em Testar, o admin mostrou "a câmera não entregou vídeo (código 302)".
- **Causa:** o MediaMTX 1.21 responde ao primeiro pedido da playlist (`index.m3u8`) com 302 para `?cookieCheck=1` (checagem de cookie), antes mesmo de abrir a câmera; o Testar e o repasse do vídeo do portal não seguiam esse redirecionamento (o repasse devolveria 302 sem destino ao navegador). A porta 5545 e o endereço não tinham relação com o erro; o teste não chegou a tentar a câmera. Não aparecia antes porque as câmeras de exemplo não têm vídeo e o teste não tinha conversor real.
- **Feito:** Testar e repasse `/cameras/<id>/…` seguem o redirecionamento dentro do servidor (no máximo 3, só no conversor); qualquer 3xx que sobrar vira 404, sem expor o caminho interno.
- **Testes:** `teste_vitrine` ganhou um conversor falso que responde 302 como o MediaMTX (Testar "ok, vídeo recebido"; playlist 200 sem `Location` nem caminho interno; arquivo inexistente 404); 42 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 26/11/2026, ~08h25 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `f085db5`; backup ok; app e worker recriados; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200 em `/` e `/videos`; `/cameras` 301; gestão e `/admin/cameras` 303; o app passa pelo 302 do conversor real; memória: app 63 MiB, worker 49 MiB, cameras 14 MiB; sem erros nos logs.
- **Falta (usuário):** cadastrar a câmera de novo e clicar em Testar; se vier "sem resposta em 25 s", liberar a porta 5545 no roteador para o IP da VPS.

## 26/11/2026 — Câmeras: 2 sorteadas na galeria, "Mais câmeras" e mapa da cidade (tag `cameras-mapa`)
- **Pedido do usuário:** na galeria, só 2 câmeras; com mais de 2 cadastradas, sorteio a cada carregamento da página; as demais todas numa página própria aberta pelo botão "Mais câmeras"; no cadastro, a posição geográfica; nessa página, as câmeras sobre o mapa da cidade na posição cadastrada.
- **Decisão do usuário:** mapa do **OpenStreetMap** (Leaflet dentro do portal; imagens do mapa de tile.openstreetmap.org no navegador do visitante, avisado na página e na política de privacidade).
- **Download aprovado:** Leaflet 1.9.4 do registro do npm (`leaflet-1.9.4.tgz`, ~850 KB), integridade sha512 conferida com a publicada; no portal ficaram só `leaflet.js`, `leaflet.css`, 3 imagens do marcador e a licença (BSD-2) em `app/static/vendor/leaflet-1.9.4/` (ORIGEM.txt registra a fonte).
- **Feito:**
  - migração `048_orgao_cameras_posicao.sql`: `lat`/`lon` opcionais em `cameras` (as duas ou nenhuma, faixa válida);
  - galeria (início e `/videos`): no máximo 2 câmeras, sorteadas a cada carregamento (reais antes dos exemplos); botão "Mais câmeras (N)" (ou "Câmeras no mapa" com até 2) para `/cameras-ao-vivo`;
  - página `/cameras-ao-vivo`: mapa (centro do município pelo IBGE, o mesmo da previsão do tempo; enquadra as câmeras), marcador com nome, local e "Assistir ao vivo" que leva ao cartão na lista; lista com todas as câmeras (a sem posição avisada); câmeras de exemplo em posição ilustrativa marcada; dados do mapa sem endereço nem caminho interno; `/cameras` passa a levar (302) para ela (endereço novo porque o 301 anterior para `/videos` fica guardado nos navegadores);
  - admin Câmeras ao vivo: campo "Posição no mapa" (aceita o formato copiado do Google Maps/OpenStreetMap, com ponto ou vírgula decimal) e mapa para marcar com clique, no cadastro e em "Posição no mapa" de cada câmera (em branco apaga); posição fora da faixa recusada; auditoria sem coordenadas;
  - CSP libera só `https://tile.openstreetmap.org` em img-src; o Leaflet só carrega na página das câmeras e na tela de cadastro; `portal.css?v=43`, `admin.css?v=27`.
- **Testes:** `teste_vitrine` (leitura de posição, recusas, exatamente 2 câmeras em 25 carregamentos com combinações variadas e sem exemplo quando há reais, botão com o total, página do mapa, pontos e exemplos ilustrativos, nada de endereço no mapa, 302 de `/cameras`, CSP, apagar posição); `teste_diario_orgaos` atualizada para `admin.css?v=27`; 42 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 26/11/2026, ~09h30 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `dd32b3f`; backup ok; app e worker recriados; `atualizar` "pronto." (048 aplicada nos dois bancos).
- **Conferido:** pmbora e cmbora 200 em `/`, `/videos`, `/cameras-ao-vivo`, `mapa.js` e Leaflet; `/cameras` 302 → `/cameras-ao-vivo`; gestão e `/admin/cameras` 303; CSP com o OpenStreetMap; mapa da Prefeitura centrado no município com os 2 exemplos ilustrativos; início com "Mais câmeras (3)"; memória: app 67 MiB, worker 50 MiB, cameras 28 MiB; sem erros nos logs.
- **Falta (usuário):** cadastrar a posição de cada câmera real; trocar a câmera de teste para H.264 (está em H.265, que o conversor não entrega ao navegador); apagar os exemplos quando houver câmeras reais.

## 26/11/2026 — Mapa das câmeras: visão fixa e zoom travado (tag `cameras-mapa-visao`)
- **Pedido do usuário:** configurar o zoom do mapa e deixá-lo travado, para a página já abrir no zoom configurado.
- **Feito:**
  - admin Câmeras ao vivo → seção "Visão do mapa": o admin arrasta e aproxima o mapa e clica em "Usar esta visão" (grava centro e zoom na configuração do órgão, chave `cameras_mapa`); opção "Travar o zoom" (visitante não aproxima nem afasta; ainda arrasta e clica nas câmeras); "Voltar ao automático" apaga a visão;
  - `/cameras-ao-vivo`: com visão gravada, abre sempre nela, sem enquadrar sozinho; travado, sem botões de zoom, rodinha, duplo clique, pinça ou teclado;
  - zoom aceito de 3 a 19; sem o centro do município, o mapa do painel usa a posição de uma câmera; `mapa.js?v=2`, `admin.css?v=28`. Sem migração.
- **Testes:** `teste_vitrine` (automático no início, gravar visão travada, página com a visão, zoom fora da faixa recusado mantendo a anterior, sem travar, visão separada por órgão, voltar ao automático); `teste_diario_orgaos` atualizada para `admin.css?v=28`; 42 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 26/11/2026, ~10h25 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `7c93933`; backup ok; app e worker recriados; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200 em `/`, `/videos`, `/cameras-ao-vivo` e `mapa.js?v=2`; gestão e `/admin/cameras` 303; mapa da Prefeitura no automático (nenhuma visão gravada ainda); memória: app 63 MiB, worker 50 MiB, cameras 18 MiB; sem erros nos logs.
- **Falta (usuário):** escolher a visão no painel. O mapa ainda não foi visto num navegador real nesta sessão.

## 26/11/2026 — Conheça com "Borá ao vivo", fotos na galeria e miniatura das câmeras (tag `conheca-cameras-miniatura`)
- **Pedido do usuário:** incluir as câmeras ao vivo na seção Conheça (menores), com uma chamada "Borá ao vivo" à esquerda e só 3 câmeras; na galeria de vídeos da home, mostrar a galeria de fotos quando houver; no lugar do fundo cinza, uma miniatura tirada do RTSP só no cadastro do link (ou enviada por upload).
- **Feito:**
  - Conheça: faixa no rodapé da seção, com a chamada à esquerda (selo "Ao vivo agora", título "<cidade> ao vivo", texto e botão "Todas as câmeras (N)" ou "Câmeras no mapa") e até 3 câmeras sorteadas à direita, com as reais primeiro; só aparece se a seção Conheça aparece;
  - galeria de vídeos da home: com câmeras no Conheça e álbum publicado, a 2ª coluna vira "Galeria de fotos" (até 4 álbuns) e o título vira "Vídeos e fotos"; sem álbum, continua com as câmeras; sem a seção Conheça, as câmeras ficam na galeria; `/videos` não muda;
  - miniatura (migração 049, `cameras.miniatura`): tirada do RTSP com PyAV (`av==13.1.0`, PyPI, download aprovado pelo usuário; lê H.264 e H.265) só ao cadastrar ou trocar o endereço; nada atualiza sozinho. No admin, item "Miniatura" com Enviar imagem (PNG/JPG/WEBP até 3 MB → WEBP 800 px), "Tirar da câmera agora" e "Remover miniatura"; a anterior é apagada; o erro do leitor nunca é repassado (pode conter o endereço);
  - cartão da câmera: miniatura como fundo, com o botão por cima; o vídeo continua só no clique;
  - textos de privacidade (cartões, `/cameras-ao-vivo`, política): o portal não grava o vídeo; o cartão mostra uma foto fixa tirada uma vez no cadastro;
  - `portal.css?v=45`, `admin.css?v=29`.
- **Testes:** `teste_vitrine` (faixa no Conheça, 3 reais diferentes, coluna de fotos com álbum, câmeras de volta sem o Conheça, miniatura no cadastro e na troca, falha mantendo a anterior, upload inválido recusado, troca apagando a antiga, remoção, PyAV de verdade lendo um vídeo fictício, erro sem senha, auditoria sem endereço); `teste_diario_orgaos` atualizada para `admin.css?v=29`; 42 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 26/11/2026, ~13h45 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `d31056f`; backup ok; imagem 727 MB (com PyAV); app e worker recriados; `atualizar` "pronto.", com a 049 aplicada nos 2 órgãos.
- **Conferido:** pmbora e cmbora 200 em `/`; `/videos` e `/cameras-ao-vivo` 200; `portal.css?v=45` 200; gestão e `/admin/cameras` 303; faixa "Borá ao vivo" na home da Prefeitura; memória: app 67 MiB, worker 51 MiB, cameras 17 MiB; sem erros nos logs.
- **Falta (usuário):** as 4 câmeras já cadastradas estão sem miniatura; usar "Tirar da câmera agora" ou "Enviar imagem" em cada uma. Ainda não foi visto num navegador real.

## 26/11/2026 — Faixa "Borá ao vivo" sem o aviso do sorteio (tag `conheca-sem-sorteio`)
- **Pedido do usuário:** retirar a frase "A cada visita aparecem 3, sorteadas" da faixa. O sorteio continua; só o aviso saiu. A frase da galeria ("aparecem 2") ficou como estava.
- **Testes:** `teste_vitrine` atualizada; 42 suítes sem falha sobre a imagem.
- **Implantado em 26/11/2026, ~14h25 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `e938f90`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora, cmbora e `/cameras-ao-vivo` 200; gestão 303; faixa sem a frase; sem erros nos logs.

## 26/11/2026 — Home: 6 álbuns mais recentes e 2 selos com "Veja mais" (tag `fotos6-selos2`)
- **Pedido do usuário:** a galeria de fotos com 6 cards, sempre os mais recentes; nos selos, só 2, com "Veja mais" quando houver mais de 2. Também perguntou onde cadastrar a categoria do álbum: Cidade → Fotos e álbuns → aba "Categorias" (a categoria é opcional).
- **Feito:**
  - home: os 6 álbuns publicados mais recentes (por data de criação, sem olhar a ordem manual), no bloco "Galeria de fotos" (3 por linha no computador) e na coluna de fotos de "Vídeos e fotos"; `/fotos` não muda;
  - selos na home: 2; com mais de 2, botão "Veja mais (N selos)" para `/selos`;
  - `portal.css?v=46`.
- **Testes:** `teste_vitrine` (2 selos e "Veja mais (3 selos)"; 7 álbuns fictícios → os 6 mais recentes em ordem); 42 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 26/11/2026, ~15h10 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `b560813`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200 em `/`; `/selos`, `/fotos` e `portal.css?v=46` 200; gestão 303; as duas homes com 2 selos e "Veja mais (3 selos)"; sem erros nos logs. Ainda sem álbum publicado em produção.

## 26/11/2026 — Portal sem avisos nos cartões e sem link para a área restrita (tag `limpar-avisos`)
- **Pedido do usuário:** retirar a mensagem "Canal oficial no YouTube, no modo de privacidade…", as mensagens "o vídeo só carrega quando você clica…" e o link da página inicial para a área restrita.
- **Feito:**
  - home e `/videos`: sem a nota da coluna de vídeos, sem a nota da coluna de câmeras da galeria e sem a nota da faixa "Borá ao vivo";
  - todas as páginas dos dois portais: sem "Área restrita" na barra do topo e sem "Área restrita · painel administrativo" no rodapé. O painel continua em `/admin`;
  - mantidos: as notas de `/cameras-ao-vivo` (atribuição do OpenStreetMap, exigida pela licença, e privacidade), a política de privacidade e o item "Área restrita" do mapa do site.
- **Testes:** `teste_fase8` agora confere que o portal não tem link para `/admin`; `teste_vitrine` confere que as notas saíram; 42 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 26/11/2026, ~16h15 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `ecff36e`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200 em `/`; `/videos` 200; `/admin` e gestão 303; nenhuma das homes tem link para `/admin` nem as notas; sem erros nos logs.

## 27/11/2026 — Mapa do site sem o item "Área restrita" (tag `mapa-sem-admin`)
- **Pedido do usuário:** "tire tambem" — retirar do mapa do site o item "Área restrita", que tinha ficado na entrega `limpar-avisos`.
- **Feito:** `/mapa-do-site` dos dois portais sem o link para `/admin`. Com isso o portal não tem mais nenhum link para o painel; ele continua em `/admin`, digitando o endereço.
- **Testes:** `teste_fase8` confere que o mapa do site não tem `href="/admin"`; 42 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 27/11/2026, ~07h30 (Brasília)**, com o usuário confirmando o snapshot ("sim"): mescla `92e106b`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200 em `/` e em `/mapa-do-site`; nenhum link para `/admin` no mapa do site; memória app 69 MiB e worker 50 MiB.

## 27/11/2026 — Diário Oficial em plataforma de terceiros (DOSP) e Diário do painel em abas (tag `diario-fontes`)
- **Pedido do usuário:** módulo de Diário Oficial multifonte, começando pela DOSP (`imprensaoficialmunicipal.com.br/bora`). Escopo revisto pelo usuário: "quando for de plataforma terceira somente mostre a edição nas sessões diário oficial e atos oficiais, onde ao clicar na edição a mesma deve ser encaminhada à plataforma que hospeda o diário abrindo a edição clicada". Depois: "tudo referente ao diário oficial no admin fique em um único menu … separadas/organizadas por aba".
- **Consulta à DOSP (só leitura, autorizada pelo usuário; sem baixar PDFs):** página de Borá 200 e código do município 4730. A API `dioe.js/4730` trouxe 122 edições (25/03 a 26/11/2026), nenhuma extra; 24 vêm com `link` direto do PDF. HEAD nos dois formatos de link (`exibe_do.php?i=base64(iddo)` e `/diario/sp/bora/…pdf`) deu 200 `application/pdf`. A página normal da DOSP traz o script passivo do Cloudflare (`/cdn-cgi/challenge-platform/scripts/jsd/…`); isso não é tratado como bloqueio.
- **Feito:**
  - migração `050_orgao_diario_fontes.sql` (banco de cada órgão): `diario_fontes`, `diario_externo_edicoes` (UNIQUE fonte + id_externo) e `diario_sincronizacoes`;
  - `app/diario_fontes/`: contrato `FonteDiario`, registro por tipo e HTTP respeitoso (User-Agent, 30 s, 1 req/s, novas tentativas; verificação do Cloudflare para na hora, sem contornar); adaptador `dosp.py` (código do município guardado e redescoberto só se falhar; JSONP puro ou dentro de `<p>`; link da DOSP só se for https em dosp.com.br, senão `exibe_do.php`);
  - `app/diario_externo.py`: sincronização idempotente, log, alerta no painel depois de 3 falhas seguidas, linha de comando `python -m app.diario_externo sincronizar [--orgao=] [--fonte=] [--desde=] [--completo]`; o worker sincroniza as fontes vencidas (padrão a cada 60 min);
  - portal: `/diario` e "Atos oficiais e oportunidades" da home listam as edições externas junto com as nativas; o link abre a edição na plataforma (mesma aba, ou nova aba se marcado), com "Fonte oficial:" e "Base legal:". Desativar a fonte mantém o histórico;
  - painel: o Diário fica num só item do menu, com as abas Visão geral, Atos, Edições, Plataformas externas, Órgãos, Signatários, Calendário e "Lei, horários e teste"; cada ação volta para a aba de onde veio.
- **Fora do escopo (combinado):** arquivar PDFs, extrair texto e OCR, busca no texto, API pública, regra de vigência e adaptador nativo.
- **Testes:** nova suíte `teste_diario_fontes` (fixtures em `tests/fixtures/dosp`, sem rede: adaptador, Cloudflare, idempotência, falhas e alerta, portal, painel e abas); `teste_diario_regras`, `teste_fluxos` e `teste_fase8` ajustados às abas; 43 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 27/11/2026, ~12h16 (Brasília)**, com o usuário confirmando o snapshot ("há snapshot"): mescla `4644f23`; backup ok; `atualizar` "pronto." com a `050` nos dois órgãos.
- **Conferido:** pmbora 200 em `/` e `/diario`; cmbora 200 em `/` e 404 em `/diario` (sem o módulo, como antes); `/admin/diario/fontes` 303 para o login; app 73 MiB e worker 49 MiB. Na partida, o worker registrou uma vez "diario_fontes não existe" (às 15:16:25 UTC, antes do `atualizar`); o erro não voltou.
- **Pendente (usuário):** cadastrar a fonte DOSP no painel da Prefeitura (Diário Oficial → Plataformas externas, endereço `bora`).

## 27/11/2026 — Diário: campos alinhados no painel e edições em linhas na página inicial (tag `diario-exibicao`)
- **Pedido do usuário:** "reveja o alinhamento dos campos do formulário da seção nova plataforma … verifique todos os alinhamentos do menu diário oficial, e no portal, a apresentação das publicações do diário ficaram em card lado a lado, ele deve ter a opção de colocar em linhas uma abaixo da outra, sempre obedecendo o tamanho da seção, onde os demais links ficam no portal acessado pela opção todas as edições do diário".
- **Como foi conferido:** prévias das telas geradas no banco de TESTE e abertas no Chrome do usuário (sem login no painel de produção). Na página inicial, só o bloco do Diário foi trocado, no próprio navegador, sem alterar nada no servidor.
- **Feito:**
  - Plataformas externas: cada fonte num cartão próprio (`.lista-fontes`; antes herdava a grade de 5 colunas da lista de órgãos); a ajuda do "Endereço" saiu de dentro do rótulo (linha abaixo, ligada por `aria-describedby`), então os campos ficam alinhados; "Nova plataforma" com 2 campos por linha;
  - Visão geral: botão "Resolvido" dentro da faixa do alerta (antes ficava fora); aba Edições com aviso quando não há edição própria;
  - Signatários e Calendário na largura toda, como as demais abas; botão "Designar" sem esticar; as 9 abas quebram em duas linhas em vez de rolar; o aviso de modo teste das designações só aparece em Signatários;
  - nova aba **Exibição no portal**: página inicial em cartões lado a lado (padrão) ou em linhas, uma abaixo da outra, na largura da seção, de 1 a 10 edições (padrão 4), com as demais em "Todas as edições do Diário". "Edições de teste no portal" mudou para essa aba, e "Lei, horários e teste" agora se chama "Lei e horários";
  - `portal.css?v=47` e `admin.css?v=30`.
- **Testes:** `teste_diario_fontes` (abas, ajuda fora do rótulo, cartões por padrão, linhas com 2 edições, valores inválidos recusados, volta para a aba); 43 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 27/11/2026, ~13h20 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `6fb6ded`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200 em `/`, com `portal.css?v=47` servido; `admin.css?v=30` com as regras novas; Prefeitura com 122 edições da DOSP, ainda em cartões (padrão: 4); sem erros nos logs; app 71 MiB e worker 49 MiB.

## 02/12/2026 — Piloto publicado pelo ativador na VPS nova da gestão (`PILOTO_PELO_ATIVADOR`)
- **Pedido do usuário:** publicar pmalfa.fggtech.cloud (pm-bora) na mesma VPS da gestão ("suba a alteracao e implemente a liberacao da publicacao do piloto"; autorização: "autorizo gravar na VPS 189.24.42.140, commit/push no GitHub e recriar app e worker").
- **Causa:** o console escondia "Publicar domínio" e recusava o pedido para o piloto sem nó, porque na VPS antiga os domínios dele ficavam no `portal-bora.conf` feito à mão. Na VPS nova esse arquivo não existe, então o domínio nunca era publicado. O ativador e `app/ativacao.py` não tinham regra de piloto.
- **Feito:** opção `PILOTO_PELO_ATIVADOR` em `app/config.py` (desligada por padrão); `app/console.py` só trata o piloto como manual com a opção desligada; cabeçalho do vhost gerado ajustado; `tests/teste_ativacao.py` mantém o teste do bloqueio e testa a opção ligada (botão e pedido na fila). O ativador continua recusando domínio já presente em outro arquivo do nginx.
- **Testes:** `teste_ativacao` sem falha num PostgreSQL descartável.
- **Implantado em 02/12/2026, ~18h20 (Brasília):** backup `backups/diario-20261202-181351` antes (snapshot da Hostinger não confirmado); `.env` com `PILOTO_PELO_ATIVADOR=1` (cópia anterior guardada); `docker compose build app worker` e `up -d app worker`; app healthy, console 200 em `/login`.
- **Pendente (usuário):** no console, órgão pm-bora → Publicação → "Publicar domínio".

## 02/12/2026 — Usuários do painel: pílula do 2º fator, dados básicos, "Meus dados" e telefone
- **Pedido do usuário:** "eu deveria ter a opcao de pelo menos corrigir o nome, dados de contato, (dados basicos) e salvar, bem como conseguir cadastrar nova senha, e pilula de cadastro em 2fa nao atualiza"; aprovação: "pode implementar e acrescente telefone tambem".
- **Causa da pílula:** a lista de `/admin/usuarios` não buscava `totp_ativo`, `cpf_hash` e `bloqueado_ate`; a pílula ficava sempre em "2º fator a cadastrar" e "Refazer 2º fator"/"Desbloquear"/"gov.br vinculado" nunca apareciam.
- **Feito:** consulta da lista com essas colunas (do `cpf_hash` só se existe); migração `051_orgao_usuarios_telefone.sql` (`usuarios.telefone`); telefone no cadastro, na lista e no Gerenciar; seção "Dados básicos" em Gerenciar (nome, e-mail, telefone, setor, escopo, validade; e-mail repetido recusado; só para outro usuário); tela "Meus dados" (`/admin/meus-dados`: nome, telefone e setor do próprio usuário; e-mail só por outro administrador) com link no rodapé do menu. Nova senha continua em "Trocar senha". Tudo auditado.
- **Testes:** nova suíte `teste_usuarios_dados`; `teste_painel_admin` e `teste_aprovacao` sem falha, cada um num PostgreSQL descartável. `teste_fluxos` falha no Diário (linha 60) igual no código anterior (sem relação com esta mudança).
- **Implantado em 02/12/2026, ~19h00 (Brasília):** backup `backups/diario-20261202-185336`; build; `provision atualizar` aplicou a `051` (e semeou os exemplos da vitrine do piloto, marcados como exemplo, como faz em todo `atualizar`); app e worker recriados; pmalfa e gestão 200.

## 02/12/2026 — Menu "Conheça {cidade}" acompanha a Identidade
- **Pedido do usuário:** "no menu que fica a frente do brasao ... esta fixo como conheca borá, e na verdade deve ser conheca + o nome da cidade/municipio cadastrado"; aprovação do deploy: "suba, tem autorizacao".
- **Causa:** `menus.semear` gravava "Conheça " + o nome curto da época; o item não acompanhava mais a Identidade (no pmalfa: nome curto "Alfa", menu "Conheça Borá").
- **Feito:** o rótulo guarda `{cidade}` e `menus.barras` troca pelo nome curto da Identidade ao mostrar ("a cidade" sem nome); conversão única por órgão do "Conheça <nome>" antigo (marca `menu_conheca_cidade` em config; rótulo editado depois é respeitado); dica do `{cidade}` em Menus e atalhos.
- **Testes:** nova suíte `teste_menu_cidade`; `teste_painel_admin`, `teste_cadastro_orgao`, `teste_ajustes8`, `teste_ajustes_portal` sem falha. `teste_fase8` falha em "Câmara: filtro por situação" igual no código anterior.
- **Implantado em 02/12/2026, ~19h50 (Brasília):** backup do projeto antes; build; `provision atualizar`; app e worker recriados. Conferido: pmalfa mostra "Conheça Alfa"; gestão 200.

## 02/12/2026 — Conheça: perfis redesenhados, fotos em lote e mosaico de 5 na página inicial
- **Pedido do usuário:** "melhore a apresentacao dos perfis de conheça ... enviar em lote de pelo menos 10 fotos, atraves de arrastar"; depois "suba o numero do mosaico para ate 5 perfis ... perfis ilimitados ... mais de 5 perfis a exibicao ser ramdomica"; aprovação do deploy: "implemente".
- **Perfil (portal/perfil.html + portal.css v48):** capa grande com categoria, título e nº de fotos sobrepostos; texto em cartão de leitura (abertura em destaque, títulos com barra na cor, listas e citações estilizadas); ficha "Sobre este perfil" (categoria, fotos, vídeos, atalhos, WhatsApp e copiar link); galeria em mosaico sem buracos; ampliação em fundo escuro com legenda e crédito; "Conheça também" sorteia 3.
- **Painel (admin/conheca.html, admin.js v10, admin.css v31, admin_fase8.py):** área de arrastar e soltar + seleção múltipla (até 30 por envio); prévia com miniaturas, validação de formato/3 MB, envio uma a uma (JSON, `js=1`) por causa do limite de 25 MB do nginx; sem JS, todas no mesmo envio. Legenda/crédito/marcações valem para o lote; texto alternativo só em envio de uma foto. Fotos já enviadas em grade. Aprovação e regra de pessoas identificáveis mantidas.
- **Página inicial (portal.py):** sem o limite de 3 destaques; mosaico mostra até 5 (`MOSAICO_CONHECA`), sorteados a cada visita quando há mais de 5; CSS do mosaico para 4 e 5.
- **Testes:** nova suíte `teste_conheca_lote`; `teste_fase8` ajustado (limite de 3 removido). `teste_fase8` segue com as falhas antigas de Legislação/Diário (iguais no código anterior); `teste_fluxos` linha 60 idem.
- **Implantado em 02/12/2026, ~20h25 (Brasília):** backup `diario-20261202-202154`; build; `provision atualizar`; app e worker recriados. Conferido: pmalfa 200 em /, /conheca e perfil; capa e ficha novas no ar.
## 27/11/2026 — Diário próprio separado da plataforma externa no painel; Comunicados em Publicações oficiais (tag `diario-separado`)
- **Pedido do usuário:** "organizar/separar o que é referente ao diário nativo do portal ao diário de plataforma externa, ficou confuso, e no portal principal onde está o card diário oficial, pode remover … ficou meio que duplicado, no lugar do diário se quiser colocar uma para levar aos concursos pode trocar". Depois: "pode ser comunicados e o drop lista as categorias do comunicado levando a um portal já com os filtros selecionados".
- **Feito:**
  - painel → Diário Oficial com as abas em três grupos, uma linha cada: **Diário próprio do portal** (Visão geral, Atos, Edições, Órgãos, Signatários, Calendário, Lei e horários), **Diário em plataforma externa** (Plataformas e sincronização; nova aba **Edições importadas**, com filtro por plataforma e link para a edição) e **No portal** (Exibição no portal). Cada grupo é um `<nav>` com o nome do grupo;
  - as abas do Diário próprio não mostram mais nada da plataforma externa. Os alertas de falha da sincronização (`fonte_externa`) aparecem na aba da plataforma, e o "Resolvido" volta para ela;
  - página inicial → Publicações oficiais: saiu o cartão "Diário Oficial", que repetia "Atos oficiais e oportunidades". No lugar entrou **Comunicados**, com o total publicado no ano e a lista dos tipos de comunicado do órgão; a página `/comunicados` abre já filtrada pelo tipo escolhido;
  - `admin.css?v=31`.
- **Conferência visual:** prévia no Chrome do usuário (sem login no painel). Ela mostrou que o CSS só desenha abas dentro de `nav.abas`; os grupos foram ajustados antes dos testes.
- **Testes:** `teste_diario_fontes` (grupos e aba atual em todas as telas; Diário próprio sem itens da DOSP; Edições importadas; alerta só na aba da plataforma; cartão Comunicados com os tipos; filtro aplicado); 43 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 27/11/2026, ~14h50 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `fea9d8f`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200 em `/`; a home da Prefeitura tem o cartão Comunicados e não tem mais o do Diário; "Atos oficiais e oportunidades" continua; `/comunicados?tipo=Aviso` abre com Aviso selecionado; `admin.css?v=31` com as abas em grupos; sem erros nos logs; app 72 MiB e worker 49 MiB.

## 28/11/2026 — Página inicial: botões sempre lado a lado (tag `botoes-lado`); análise do histórico dos mínimos de saúde e educação
- **Pedido do usuário:** "analise porque alguns índices histórico do painel de indicadores pula exercício passando de 2021 para 2024, isso acontece na saúde, educação, fundeb, alguns botões como os da sessão paço municipal, dependendo da resolução da tela fica um abaixo do outro, eu preciso que esses botões se ajustem a resolução e sempre fiquem um ao lado do outro, isso vale para todas as sessões do portal principal".
- **Análise (só leitura, nada alterado):** `saude_minimo`, `edu_mde_minimo` e `edu_fundeb_minimo` vêm do RREO Anexo 14 no Siconfi. Na API pública, Borá (IBGE 3507209) enviou o Anexo 14 de 2022 (43 linhas) e de 2023 (37 linhas) **sem** as linhas de saúde, de MDE e do FUNDEB; elas aparecem em 2021 e de 2024 em diante. Os Anexos 8 e 12 não estão no Siconfi em nenhum ano. O coletor tenta esses anos de novo uma vez por dia. O gráfico desenha só os anos que têm valor, e por isso 2021 aparece ao lado de 2024 sem nenhuma marca da lacuna. Nada foi corrigido aqui; os caminhos possíveis foram apresentados ao usuário: marcar 2022 e 2023 como "não declarado ao Siconfi" ou criar um coletor do SIOPS/SIOPE.
- **Feito:** em `main.home`, `.acoes` e `.botoes` não quebram mais a linha. Cada botão encolhe e o texto quebra dentro dele; abaixo de 420 px de largura do grupo (container query), o espaço interno e a letra diminuem um pouco. As outras páginas não mudaram. `portal.css?v=48`.
- **Conferência visual:** não feita; o Chrome do usuário estava desconectado.
- **Testes:** 43 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 28/11/2026, ~21h40 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `81bad0d`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200 em `/`, com `portal.css?v=48` servido e contendo a regra nova; sem erros nos logs.

## 28/11/2026 — Painel: anos sem os mínimos no Siconfi marcados como "não declarado" (tag `minimos-lacuna`)
- **Pedido do usuário:** escolheu "Marcar como não declarado" para a lacuna de 2022 e 2023 (ver a entrada `botoes-lado`).
- **Feito:** `painel.LACUNA_ANUAL` (saude_minimo, edu_mde_minimo, edu_fundeb_minimo) e `com_lacunas(ind, serie)`, usada só na página do indicador. Os anos que faltam entre o primeiro e o último aparecem no gráfico sem barra, com "não declarado", e na tabela com "não declarado ao Siconfi" e a nota "O RREO (Anexo 14) deste ano no Siconfi não traz este percentual.". Nada é gravado: o banco, a API, os downloads, o último valor e a variação continuam só com dados reais. O IDEB, que é bienal, não é afetado. Se a declaração for corrigida no Siconfi, o coletor (que tenta uma vez por dia) grava o valor real e a marca some.
- **Testes:** `teste_painel` (série com lacunas, gráfico, página, API sem o ano, IDEB sem lacuna); 43 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 28/11/2026, ~22h20 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `e4dde3b`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora, nos três indicadores: 2022 e 2023 marcados na tabela e no gráfico; a API de `saude_minimo` não tem 2022; sem erros nos logs.

## 30/11/2026 — PNTP: checklist de evidências por critério; botões da home em 320 px (tag `pntp-evidencias`)
- **Pedido do usuário:** "dentro do portal auto avaliação PNTP gostaria que para cada questionamento tenha a opção de registrarmos a evidência atendida dentro do portal como se fosse um checklist e qual lugar/sessão/página do portal atendemos o requisitado".
- **Feito:**
  - migração `051_orgao_pntp_evidencias.sql`: coluna `evidencias` (JSONB) em `pntp_marcacoes`, com `{item: {pagina, secao}}`;
  - painel → Autoavaliação PNTP: em todo critério, um checklist com uma linha por item de verificação aplicável (D, A, S, G, F), mostrando ✓ ou ✗, a página do portal (com link) e a seção. O formulário fica numa linha própria da tabela, com "atende", "Página do portal" (sugestões: menus, seções da Transparência do órgão e páginas públicas, sem as que só existem na Câmara e sem `/api`) e "Seção ou local na página";
  - critérios medidos pelo portal: só os locais são registrados ("Salvar locais"); a nota continua a da medição;
  - a página da Disponibilidade é obrigatória quando o item atende e vira o "link da evidência"; endereço inválido é recusado; marcações antigas mostram o link como local da Disponibilidade;
  - a planilha CSV ganhou a coluna "Onde no portal (checklist)"; tudo vai para a auditoria;
  - `admin.css?v=32`.
- **Junto:** página inicial com botões em grupos de até 280 px (telas de 320 px): letra menor, sem a seta, sem transbordar (`portal.css?v=49`). Conferido no Chrome em 300, 320, 360, 375, 768 e 1024 px, com a home de produção num iframe `srcdoc`.
- **Conferência visual:** prévia da tela do PNTP (banco de teste, valores marcados EXEMPLO) injetada no Chrome com o CSS de produção. A primeira versão espremia o formulário na última coluna; ele foi para uma linha própria antes dos testes finais.
- **Testes:** `teste_pntp` (checklist gravado, página da disponibilidade como link, sugestões, página inválida recusada, locais em critério automático sem mudar a nota, auditoria, CSV); 43 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 30/11/2026, ~14h20 (Brasília)**, com aprovação do usuário ("implemente há snapshot"): mescla `69702d4`; backup ok; `atualizar` "pronto." (coluna criada nos dois órgãos).
- **Conferido:** pmbora e cmbora 200 em `/`; `/admin/pntp` pede login; `admin.css?v=32` com as regras novas; `portal.css?v=49`; avaliação da Prefeitura (96 critérios, 40 automáticos, 25,1%) e da Câmara (83, 50, 22,5%) iguais às de antes; sem erros nos logs.

## 02/12/2026 — Sessão da Câmara: etapas em abas (tag `sessao-abas`)
- **Pedido:** "a parte de agendamento/gerenciamento de sessoes, ao inves ser por ancora ficando cada etapa uma abaixo da outra seja configurado para abas".
- **Feito:**
  - painel da Câmara → Sessões → uma sessão: a barra de etapas virou barra de abas (Agendamento, Pauta, Abertura e presença, Acontecimentos, Votações, Encerramento, Vídeos, Ata, Publicação), e só a etapa escolhida aparece. "Publicação" entrou na barra;
  - os formulários já enviavam para `#etapa`, e o navegador mantém o `#` depois do redirecionamento: ao salvar, a tela volta à mesma aba (`#materia` abre a aba Pauta com o quadro aberto);
  - abas acessíveis (`role=tab/tabpanel`, setas, Home, End) e links "anterior / próxima" no pé de cada etapa;
  - sem JavaScript, continua a linha do tempo com âncoras;
  - código único: a tela só existe no módulo legislativo; `admin.js?v=10`, `admin.css?v=33`.
- **Testes:** `teste_legislativo` confere as 9 abas, um painel para cada uma e que todo formulário volta para uma aba existente; 43 suítes sem falha sobre o código e sobre a imagem.
- **Não conferido visualmente:** o Chrome estava desconectado e não há navegador na VPS; a troca de abas no navegador foi revisada só no código. Conferir abrindo uma sessão no painel da Câmara.
- **Implantado em 02/12/2026, ~21h10 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `c9fcea3`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200 em `/`; `/admin/sessoes/1` pede login (303); `admin.js?v=10` e `admin.css?v=33` com as regras novas; sem erros nos logs.

## 02/12/2026 — Sessão da Câmara: abas clássicas e botões de salvar em destaque (tag `sessao-abas2`)
- **Pedido:** "nao vejo botao de salvar e a selecao da aba quando a mesma selecionada fica muito estranha".
- **Causa:** a aba ativa virava uma "pílula" cheia no meio de pílulas vazadas, e a barra quebrava em duas linhas; os botões de salvar eram secundários (brancos) e se perdiam nos formulários.
- **Feito:**
  - abas clássicas: a ativa é branca, unida ao quadro da etapa, com faixa na cor do órgão; as outras são discretas; barra numa linha só (rola para o lado em telas estreitas, sem rolagem vertical);
  - botões principais de cada etapa em destaque e com o que salvam: "Salvar agendamento", "Salvar horário de abertura", "Salvar presença", "Registrar acontecimento", "Registrar resultado", "Salvar horário de encerramento", "Vincular vídeo", "Salvar ata";
  - `admin.css?v=34`.
- **Conferência visual:** prévia do banco de teste (sessão fictícia, item marcado EXEMPLO) renderizada com o `wkhtmltoimage` da VPS em 1100 e 1366 px, inclusive a troca de aba por clique. O Chrome estava desconectado; o layout de celular não foi visto.
- **Testes:** 43 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 02/12/2026, ~22h (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `4dba65a`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200; `/admin/sessoes/1` pede login (303); `admin.css?v=34` com as regras novas; sem erros nos logs.

## 03/12/2026 — Legislaturas: editar e excluir; excluir vereador (tag `legislaturas-editar`)
- **Pedido:** "eu preciso ter opcao de excluir/editar legislaturas, para excluir legislatura a mesma nao pode ter vereador inserido para isso primeiramente deve-se excluir o vereador para depois excluir a legislatura".
- **Feito (painel da Câmara → Vereadores e Mesas → Legislaturas e Mesas):**
  - "Editar legislatura": anos, prefeito e vice (o número não muda); anos com quatro anos; se os anos mudam, os biênios das Mesas e das datas de eleição/posse acompanham;
  - "Excluir legislatura": só sem vereadores (a tela mostra "exclua antes os N vereador(es)" e o servidor recusa); exige "Confirmo a exclusão"; as Mesas da legislatura saem junto;
  - "Excluir" em cada vereador (não existia), com confirmação. Recusado, com o motivo, quando há presença, voto, autoria, comissão, registro na linha do tempo de sessão ou cargo na Mesa: o histórico da Câmara não é apagado;
  - tudo vai para a auditoria; sem migração.
- **Conferência visual:** prévia do banco de teste (legislaturas e vereadores fictícios) renderizada com o `wkhtmltoimage` da VPS em 1366 px.
- **Testes:** `teste_legislativo` (recusa com vereador, recusa sem confirmação, anos inválidos, biênios renomeados, vereador com autoria recusado, exclusão, auditoria, 16ª intacta); 43 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 03/12/2026, ~7h35 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `621ad2b`; backup ok; `atualizar` "pronto.".
- **Conferido:** pmbora e cmbora 200; `/admin/legislaturas` pede login (303); `/vereadores` 200; sem erros nos logs.

## 03/12/2026 — Cartões com link, avaliação 0–5 moderada, e-SIC/Ouvidoria com sigilo, barra LGPD e design system (tag `pedido-0312`)
- **Pedidos:** cartão "Últimas sessões" (e comunicados, proposições, serviços) abrindo cada item; Sim/Não do "Avalie esta página" fora de formatação; nota de 0 a 5 e comentário com publicação controlada pelo painel; e-SIC com a estrutura da Ouvidoria (protocolo; identificado, sigiloso e anônimo); Ouvidoria com sigilo; CPF e telefone opcionais; barra de cookies/LGPD com mais destaque; verificar o design system, principalmente nos painéis.
- **Decisões do usuário (03/12/2026):** anônimo no e-SIC permitido com aviso (não é pedido formal da LAI, art. 10; sem recurso); identidade do sigiloso não aparece no painel para ninguém; avaliações aprovadas aparecem na própria página.
- **Feito:**
  - home: cada sessão e proposição dos cartões abre a página dela; "Ver a pauta" abre a próxima sessão; sessão cancelada com chip "Cancelada". Comunicados e serviços já tinham link (a Carta de Serviços está vazia);
  - avaliação: o Sim/Não perdia a largura pela regra `container` dos botões da home (introduzida em `botoes-lado`) — agora usa `.aval-sn`; nota 0–5 e comentário opcionais (migração `052_orgao_avaliacao_nota.sql`: `util` aceita nulo, `nota`, `publicado`, `publicado_em`); painel "Notas e comentários" com Publicar / Não publicar / Tirar do portal (comentário com dado pessoal ou ofensa não publica); a página mostra a média e os comentários publicados;
  - atendimento: três modos (migração `053_orgao_atendimento_sigilo.sql`: `modo`, `cpf`, `telefone`); com sigilo, a ficha mostra só "com sigilo" e o e-mail serve só aos avisos; CPF validado e mascarado (`***.456.789-**`) para o perfil Ouvidoria/SIC; Ouvidoria anônima continua só para denúncia; registro presencial com os três modos;
  - barra de privacidade: fundo na cor escura do órgão, faixa de destaque, ícone, título, botão grande;
  - design system: `estatico()` dá a versão dos CSS/JS pelo conteúdo (console e login pediam `admin.css?v=22`); console com o esqueleto do painel (pular para o conteúdo, menu no celular, usuário, `admin.js`); abas da sessão no padrão `nav.abas`.
- **Fica para depois (design system):** 35 de 62 telas do painel sem o cabeçalho padrão (`cab`) e 123 estilos inline nos templates.
- **Conferência visual:** prévias do banco de teste (avaliações marcadas EXEMPLO) renderizadas com o `wkhtmltoimage`: e-SIC (formulário, avaliação, barra) e abas da sessão. Celular e Chrome não vistos.
- **Testes:** `teste_legislativo` (links dos cartões), `teste_fase9` (nota, publicação, retirada, dado pessoal, auditoria), `teste_atendimento` (três modos, sigilo escondido para Ouvidoria/SIC e administrador, CPF mascarado, avisos), `teste_diario_orgaos` (mesma versão do CSS no painel e no console); 43 suítes sem falha sobre o código e sobre a imagem.
- **Implantado em 03/12/2026, ~9h05 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `fbcd22a`; backup ok; `atualizar` "pronto." (colunas novas nos dois órgãos; nenhum pedido existente).
- **Conferido:** pmbora, cmbora e gestao 200; `/e-sic` com os três modos, a nota e a barra nova; home da Câmara com link para as sessões; console e login da Câmara com o mesmo `admin.css?v=7ae1cd172c`; sem erros nos logs.

## 03/12/2026 — Painel: cabeçalho padrão nas telas e classes no lugar de estilos inline (tag `design-painel`)
- **Pedido do usuário:** "Sim, padronize" (o que tinha ficado para depois na entrada `pedido-0312`).
- **Feito:**
  - cabeçalho padrão `cab()` (descrição + ações à direita) em Registro de ações, Comissões, Conteúdos, Emendas, Período eleitoral, Funcionalidades, Proposições, Importar Carta de Serviços, Indicadores, Integrações, Página inicial e Participação;
  - `voltar()` nas telas de detalhe Proposição, Sessão, Comissão, Vereador e Indicador, com "Ver no portal ↗" ao lado (classe `.tela-volta`);
  - Conteúdos: filtros por situação viram abas `nav.abas`;
  - 129 estilos inline estáticos trocados por classes utilitárias do `admin.css` (`.msg.alerta/erro/info/aviso`, `label.opc`, margens, larguras etc.); ficaram 15 estilos estáticos únicos e os que dependem de dados.
- **Sem padrão de propósito ou por serem telas especiais:** `painel` (visão geral), `login`, `senha`, `versao`, `carta_ficha` e `conteudo` (formulários de edição) — 6 de 61 telas.
- **Testes:** `teste_vitrine` esperava o texto antigo da barra LGPD ("Privacidade (LGPD)"), trocado em `pedido-0312`; atualizado para "Privacidade e cookies (LGPD)" com aprovação do usuário. 43 suítes sem falha sobre o código e sobre a imagem.
- **Conferência visual:** prévias do banco de teste com o `wkhtmltoimage` (Proposições, Nova proposição, Conteúdos). No motor antigo, os botões do cabeçalho de Proposições caem abaixo da descrição; não foi visto em navegador atual nem no celular.
- **Implantado em 03/12/2026, ~12h50 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `11a6cd2`; backup ok; `atualizar` "pronto." (sem migração nova).
- **Conferido:** pmbora, cmbora e gestao 200; `/admin/proposicoes` redireciona para o login (303); `admin.css` novo (`v=a2f70acfae`) com `.tela-volta`; app saudável; sem erros nos logs.

## 03/12/2026 — E-mail do portal (um SMTP para todos os serviços) e e-SIC/Ouvidoria identificados por cor (tag `email-portal`)
- **Pedido do usuário:** o SMTP das configurações do e-SIC e da Ouvidoria deve ser o mesmo para todo o portal (criar um se o órgão não tiver), não exclusivo de um serviço; pedidos e manifestações bem identificados, talvez por cores, quando a mensagem parte da Ouvidoria ou do e-SIC.
- **Feito:**
  - `app/email_orgao.py`: um SMTP por órgão para todos os serviços; sem SMTP próprio, a instalação principal usa o e-mail da plataforma (com o nome do órgão e do serviço como remetente); num nó, a fila espera;
  - Administração → **E-mail do portal** (`/admin/email-portal`, só administrador): situação, configurar, testar, remover; a configuração do atendimento só mostra o estado e o link (antes o perfil Ouvidoria/SIC também configurava o SMTP);
  - migração `054_orgao_smtp_portal.sql`: `atendimento_smtp` → `smtp_portal` (em produção nenhum órgão tinha SMTP gravado; conferido só com contagem); a 041 deixa de criar a tabela antiga (as migrações rodam a cada `atualizar`);
  - remetente "Órgão — e-SIC" / "Órgão — Ouvidoria" (mesmo endereço) e assunto começando por "e-SIC · " ou "Ouvidoria · ";
  - cores: azul = e-SIC, roxo = Ouvidoria — faixa na linha e chip na lista (com legenda), borda na ficha, quadro colorido em "Resposta do e-SIC/da Ouvidoria" e no complemento pedido, no painel e no acompanhamento do cidadão.
- **Testes:** `teste_atendimento` (só administrador configura, senha cifrada, tabela renomeada, mesmo endereço para os dois serviços, remetente e assunto com o serviço, linhas e ficha com a cor); 43 suítes sem falha sobre o código e sobre a imagem.
- **Conferência visual:** prévias do banco de teste (registros EXEMPLO) com o `wkhtmltoimage`: lista, ficha da Ouvidoria e E-mail do portal. Celular e Chrome não vistos.
- **Implantado em 03/12/2026, ~13h50 (Brasília)**, com aprovação do usuário ("Aprovo, há snapshot"): mescla `976a19c`; backup ok; `atualizar` "pronto." (054 aplicada nos dois órgãos).
- **Conferido:** pmbora, cmbora e gestao 200; `/e-sic` 200; `/admin/email-portal` pede login (303); `smtp_portal` existe e `atendimento_smtp` não, nos dois órgãos; `portal.css` com as cores; sem erros nos logs.
- **Para o usuário:** configurar o SMTP em Administração → E-mail do portal em cada órgão (Prefeitura e Câmara) e usar "Testar"; até lá os e-mails do atendimento saem pelo e-mail da plataforma, se ele estiver configurado no console.

## 03/12/2026 — Mescla dos 32 commits do anadelson/portal-web no servidor da gestão
- **Pedido do usuário:** "vc consegue replicar alteracoes realizadas atraves dos 16 commits nesse projeto"; aprovação: "suba e coloque em producao".
- **Situação antes:** servidor (origin flavioruiz19/portal-gestao) e anadelson/portal-web partiam de 73cec5c (Gabriel); servidor com 7 commits próprios (infra + 28fa505, 5f82aca, feeb56a, 3521074), anadelson com 32 (até 627450d). O Gabriel-Hasegawa/portal.gestao parou em 73cec5c (27/11).
- **Feito:** merge 26f2860. Conflitos em admin.css/admin.js/portal.css (mantidos os dois lados), admin/base.html e portal/base.html (links via `estatico()`, mantido "Meus dados"), admin/conheca.html (envio em lote com as classes novas `opc`/`linha-opcoes`), PROGRESSO.md (os dois). `teste_fase9` passa a procurar "senha provisória" em minúsculas. Migrações novas 051_pntp_evidencias, 052_avaliacao_nota, 053_atendimento_sigilo, 054_smtp_portal (convive com 051_orgao_usuarios_telefone).
- **Testes (cópia temporária, árvore idêntica à implantada):** conheca_lote, usuarios_dados, menu_cidade, ativacao, atendimento, diario_fontes, diario_orgaos, pntp, fase9 sem falha. Falhas que existem igualmente no anadelson sem a mescla: painel (INEP/CNES externos), vitrine (h-videos), legislativo (autoria antiga), fase8 (Legislação: filtro por situação).
- **Implantado em 03/12/2026, ~14h30 (Brasília):** backup `diario-20261203-142640`; build; `provision atualizar`; app e worker recriados. Conferido: pmalfa 200 em /, /conheca, perfil, /fale-conosco, /ouvidoria, /e-sic, /admin/login; gestão 200.

## 03/12/2026 — Download do pacote de instalação do nó dava erro 500
- **Pedido do usuário:** "ao baixar o pacote gerado para instalar na vps deu erro 500"; aprovação: "pode corrigir".
- **Causa:** `instalacao.pacote_codigo` empacota `deploy/`; `backup.sh`, `backup-completo.sh` e `backup-semanal.sh` (criados no servidor em 02/12, commit 44f2ab1) estavam com modo 700 (só root) e o app roda como `portal` → PermissionError. O link é marcado como usado antes de montar o pacote, então o link que falhou não serve mais.
- **Feito:** chmod 755 nos 3 scripts (sem senhas/chaves); `pacote_codigo` pula arquivo ilegível em vez de derrubar o download; imagem refeita, app e worker recriados. Conferido: pacote gerado (~2,9 MB, 396 arquivos, com os scripts de backup).

## 03/12/2026 — www na publicação de domínio
- Publicação passa a cobrir www.DOMINIO: se o DNS do www aponta para a VPS (e nenhum outro site o usa), o certificado sai com os dois nomes; senão, ou se o Let's Encrypt recusar o www, publica só o domínio.
- nginx: www.DOMINIO → 301 para https://DOMINIO (só para domínios cujo certificado cobre o www, lido pelo ativador em CERTS_DIR). Traefik: rotas do www com redirectRegex quando o DNS do www aponta para a VPS.
- Conclusão no console informa se o www entrou. Testes: teste_ativacao.py (novos casos) e tests/teste_ativador_www.sh (ativador com docker/certbot simulados).
- Nós precisam do pacote novo (instalar.sh em modo atualização) e de nova publicação do domínio para ganhar o www.
- Console: botão "Publicar de novo" para domínio já publicado (refaz certificado/configuração sem tirar do ar, ex.: incluir o www); comandos longos da página de instalação do nó quebram dentro do quadro.
- 04/12/2026: VPS da gestão passa a consultar primeiro DNS públicos (1.1.1.1, 8.8.4.4; Hostinger 153.92.2.6 por último) em /etc/netplan/50-cloud-init.yaml (cópia em /root/50-cloud-init.yaml.antes-dns-20261204), aplicado com resolvectl + restart do systemd-resolved. Motivo: o DNS da Hostinger mantinha a zona antiga do pmbora.sp.gov.br.

## 04/12/2026 — Estrutura organizacional (anadelson 3c6cdb1) + miniatura
- Mesclado 3c6cdb1 (portal das secretarias/departamentos, /estrutura, /admin/estrutura, migração 055) e acrescentada a miniatura (thumbnail) do cartão de cada unidade: campo na aba Dados, migração 056; sem miniatura usa a foto da unidade, sem as duas mostra a sigla.
- Testes em banco descartável: estrutura, ajustes8, fase10, pntp, painel_admin, fase9, conheca_lote, menu_cidade, ativacao, usuarios_dados — ok. Implantado na gestão; nós (ex.: pmbora) recebem com o pacote novo + instalar.sh.
- 04/12/2026: atualização de nó já instalado em uma linha — deploy/no/atualizar.sh (sem perguntas: backup, imagem, banco/app/migrações, worker, ativador, aviso à gestão) e quadro "Atualizar este nó" no console (link de uso único só do código, sem segredos). Testes: teste_instalacao, teste_atualizar_no.sh.

## 04/12/2026 — Integrações de redes mais simples (commit f488075)
- YouTube: últimos vídeos do bloco "Nas redes" pelo feed público do canal (youtube.com/feeds/videos.xml), sem chave e sem cota. A chave da YouTube Data API fica só para o "ao vivo" das transmissões.
- ID do canal (UC…) descoberto sozinho pelo endereço (@nome, /c/, /user/, /channel/) ao salvar a aba Redes sociais e em Transmissões → Canal (cookie SOCS=CAI: o servidor na Europa recebia a página de consentimento do Google).
- Meta: ao cadastrar o token em Credenciais de API, o portal consulta /me e debug_token, recusa token de usuário com explicação, guarda (cfg meta_conta) página, Instagram vinculado e validade, e mostra tudo na tela (alerta quando o acesso aos dados vence em menos de 15 dias). Linhas Facebook/Instagram com a coluna Conta vazia usam esses IDs.
- Integrações: botão "Coletar agora" para YouTube e Redes sociais; lista "Para esta integração funcionar, falta…" (consultas.pendencias + pendencias() dos coletores youtube e redes); o teste sem requisição diz o motivo.
- Testes: novo tests/teste_integracoes_simples.py (rede simulada) + teste_fase9 ajustado; teste_fase9, teste_painel_admin e teste_legislativo ok; teste_fase8 com as mesmas 8 falhas de legislação já existentes no main.
- Implantação: backup.sh, build app/worker, provision atualizar, up -d app worker. Nós recebem com "Atualizar este nó" no console.
- 04/12/2026 (commit facebook-facil): Credenciais de API → Meta aceita o token do Explorador direto; com ID + chave secreta do app (não gravada) vira longa duração e o portal lista as páginas para escolher (cfg meta_escolha cifrada, 15 min). Testes: teste_integracoes_simples (seção 2b) e teste_fase9 ok.

## 04/12/2026 — Telas únicas por rede (YouTube; Facebook e Instagram)
- Nova Administração → YouTube: canal oficial (URL → ID), chave da API, exibir no rodapé/"Nas redes", situação e botões de coleta.
- Nova Administração → Facebook e Instagram: token da Meta (com escolha de página), endereços do rodapé preenchidos pelo token, situação.
- Identidade (redes) e Transmissões (canal) mostram os dados dessas telas em modo leitura; /admin/credenciais-api redireciona.
- app/canais.py centraliza leitura/gravação; testes: teste_integracoes_simples, teste_fase9 e demais suítes ok.

## 04/12/2026 — IBGE, CNPJ e Fiorilli informados num lugar só
- consultas.herdados/efetivos: código IBGE de todas as fontes vem do cadastro do órgão; CNPJ do PNCP vem de Dados do órgão; base/empresa da série mensal (financas) vêm da fonte Fiorilli.
- Integrações mostra esses campos só para leitura com a origem; teste (ensaiar) e coleta (worker.rodar) usam sempre o valor da origem. Origem vazia: o campo volta a ser editável.
- Testes: teste_fase9 ampliado; fase10, painel_admin, legislativo, cadastro_orgao ok; painel/transparência/fase8 com as mesmas falhas de antes (iguais no main).

## 04/12/2026 — Redes sociais numa tela só (abas)
- Administração → Redes sociais: abas Facebook e Instagram, YouTube e Outras redes (estas saíram de Dados do órgão). Menu com um item só; endereços antigos redirecionam.
- Testes: integracoes_simples, fase9, pntp, painel_admin, legislativo, rodape, estrutura ok.

## 04/12/2026 — Fotos e vídeos com abas; e-SIC e Ouvidoria separados
- Menu "Fotos e vídeos" (abas fotos/vídeos/câmeras). e-SIC e Ouvidoria com menus, filas, relatório e configuração próprios e link para o serviço no portal; atalho do portal separado (cfg atalho_esic_separado).
- Testes: atendimento, painel_admin, vitrine, vitrine_tempo, pntp, fase10, menu_cidade, ajustes8, fase9 ok; teste_fluxos falha igual no main.

## 04/12/2026 — Card único "Ouvidoria e e-SIC" no portal
- Atalho da home: um card só, levando a /fale-conosco (botões distintos para Ouvidoria e e-SIC); migração em menus.semear (cfg atalho_atendimento).
- Testes: atendimento, painel_admin, menu_cidade, cadastro_orgao ok.

## 04/12/2026 — Vídeos da página inicial: galeria com envio ao portal, Transmissões só ao vivo
- Pedido: três seções mostravam vídeo do YouTube (Nas redes, Transmissões, Galeria). Agora: Nas redes = feed do YouTube; Transmissões = só enquanto ao vivo; Galeria = vídeos enviados pelo painel (MP4/WEBM ≤300 MB, pedaços de 8 MB, capa de um quadro, /midia com Range). Migração 057. Links antigos do YouTube listados à parte no painel para apagar.
- Testes: vitrine (seção de vídeos reescrita), legislativo (bloco ao vivo), vitrine_tempo, fase9, painel_admin ok; demais suítes iguais ao main.

## 04/12/2026 — Facebook: HTTP 400 no pmbora corrigido
- Causa: linha facebook com conta 4762673447301131 (ID antigo, não é página); coleta preferia esse ID ao pagina_id do token (104322921618544, que responde 200 — conferido no nó só com leitura). redes.contas passa a usar o ID do token; sync_meta limpa o antigo; erro da Graph mostra o motivo.
- Testes: integracoes_simples (novo caso), fase9, rodape ok.

## 04/12/2026 — Painel: admin.js quebrado desde a mescla de 03/12 (editor sem formatação)
- Causa: a mescla 26f2860 perdeu o fechamento do bloco de fotos em lote do Conheça; o admin.js parava com erro de sintaxe e nenhum script do painel rodava (editor de texto em todas as telas, envio em lote, abas da sessão, envio de vídeos). Corrigido e conferido no navegador numa instância de teste (justificar, centralizar e à direita gravam al-just/al-centro/al-dir). Editor também guarda o cursor no input/selectionchange.
- Lição: depois de mesclar, rodar node --check nos .js de app/static.

## 04/12/2026 — Selos: imagem maior
- Pedido do usuário: home 56→72 px (celular) e 96→128 px (tela larga, cartão mínimo 190 px); página /selos 140→180 px.

## 04/12/2026 — Serviços em destaque (quadro "Serviços mais acessados")
- Menus e atalhos → aba "Serviços em destaque": links fixos (até 12) que aparecem primeiro no quadro, com ou sem Carta de Serviços (a Carta completa até 6). Migração 058; teste novo tests/teste_servicos_destaque.py; fase8/fileira iguais ao main.

## 04/12/2026 — Menu "Serviços" (Em destaque + Carta de Serviços em abas)
- Pedido do usuário: juntar os serviços em destaque e a Carta num menu só, em abas. Atendimento → Serviços (/admin/servicos-destaque, perm. editar); abas da Carta só com o módulo e carta_ver; /admin/menus?aba=servicos redireciona. Testes: servicos_destaque, fase10, painel_admin, aprovacao, ajustes8 ok; fase8 igual ao main.

## 04/12/2026 — Legislação: cadastro no painel, repositório dos documentos e nova página do ato
- Pedido do usuário: com Diário Oficial de terceiros os atos não chegam à Legislação; cadastrar no admin, baixar os documentos (também na importação) para a VPS e usar o link do portal; melhorar a leitura do ato.
- Publicar → Legislação (/admin/legislacao, Prefeitura, perm. editar): lista com filtros, cadastrar/editar/apagar (atos do Diário só leitura), envio de arquivo (PDF até 40 MB, DOCX/ODT/imagem) ou link https com "baixar e guardar no portal", texto integral no editor, relações (altera/revoga/regulamenta).
- Repositório: DADOS_DIR/<órgão>/legislacao, servido em /legislacao/arquivo/<hex>.<ext> (só arquivo ligado a ato). pdf_url = link do portal; link_origem = de onde veio. Download só https, host público conferido a cada redirecionamento, limite de tamanho, tipo pelo conteúdo; fila no worker (a cada minuto, 30 s, até 3 tentativas) e botão "Baixar agora".
- Importação (modelo legislacao): opção "baixar os documentos dos links para o portal" (marcada).
- Página do ato redesenhada (cabeçalho, situação, ementa, caixa do documento, relações, texto). Migração 059. Testes: legislacao_cadastro, painel_admin, estrutura, ajustes8, servicos_destaque ok; fase8 igual ao main.

## 04/12/2026 — Dados do órgão: aba Sede
- Pedido do usuário: em Dados do órgão, uma aba para mais informações da sede (nome do prédio, inauguração, descrição etc.) que completam o cartão da sede. Campos em identidade.sede (titulo, predio, inaugurada, endereco, descricao, acessibilidade, mapa, foto); título saiu de Dados e textos. Cartão da home e Fale conosco usam os dados. Testes: sede_dados, cadastro_orgao, ajustes8, rodape, estrutura, painel_admin ok.

## 04/12/2026 — Mapa: localização da sede e Como chegar nas unidades
- Pedido do usuário: estender o mapa às unidades/secretarias, identificando por latitude e longitude. Unidades já tinham lat/lon (aba Contatos e horários); ganharam Como chegar (rota OSM) na página e ver no mapa na lista. Sede ganhou latitude/longitude (identidade.sede.lat/lon). Testes: sede_dados, estrutura, cadastro_orgao, ajustes8 ok.

## 04/12/2026 — Legislação: download pelo redirecionamento do site antigo
- Pedido do usuário: Leis Complementares importadas (53, links www.bora.sp.gov.br/portal/download/legislacao/<código>/) não baixavam. Causa: o link devolve página HTML com meta refresh para /publicos/....pdf. legis_arquivos.baixar segue meta refresh/location (mesmas checagens). Testado com 2 links reais (PDF ok). Teste legislacao_cadastro ok.

## 04/12/2026 — Legislação: página do ato em duas colunas
- Pedido do usuário: muito espaço vazio à direita na página do ato. Agora em tela larga (>=1000px): ementa e texto à esquerda, documento/relações à direita; celular: ementa, documento, relações, texto. Ato sem texto mostra aviso. Teste legislacao_cadastro ok; conferido no navegador.

## 04/12/2026 — Página inicial: simetria dos blocos lado a lado
- Pedido do usuário: Atos oficiais/Selos e Notícias/Paço com larguras diferentes. CSS no fim de portal.css: >=1000px pares com largura fixa (65/35 e 55/45, descontado o gap); <1000px um por linha. Conferido no navegador (1440 e 1100 px: 845/455 e 639/344 nas duas linhas).

## 04/12/2026 — Serviços em destaque, menus e atalhos aceitam http://
- Pedido do usuário: não cadastrava Holerite Online (http://borasp.dcfiorilli.com.br:8081/sipweb/) porque só aceitava https://. menus.destino_valido aceita http(s)://; serviço http abre em nova aba. Testes servicos_destaque, ajustes8 ok.

## 04/12/2026 — Serviços em destaque: ícones e largura total
- Pedido do usuário: escolher ícone de uma biblioteca no cadastro; fundo do item na largura do quadro; serviços da Carta com ícone do assunto. menus.ICONES_SERVICO + icone_palpite; migração 060. Testes servicos_destaque, ajustes8, painel_admin, fase10 ok. Não conferido no navegador (limite de uso).

## 04/12/2026 — Cartão da sede redesenhado
- Pedido do usuário (print do card): informações em lista com ícones (atendimento, endereço, telefone, inauguração, acessibilidade), botões sem quebra, sem espaço vazio; inauguração valida o ano (o nó tinha 01/01/0101). Testes sede_dados, cadastro_orgao, ajustes8, estrutura ok; conferido no navegador.

## 04/12/2026 — Cartão da sede: título e botão da Estrutura
- Pedido do usuário: tirar o rótulo Sede da Prefeitura; botão segue o tipo das unidades da Estrutura (secretaria/departamento/diretoria, só ativas e publicadas). Sem unidades: Secretarias e departamentos. Testes sede_dados, estrutura ok.

## 04/12/2026 — Licitações: cadastro manual, fontes publicadas e em aberto
- Pedido do usuário: valor de R$ 140 mi fora da realidade (sistema de compras com registro de preços de R$ 100 mi + PNCP repetindo os mesmos processos). Painel Licitações com cadastro manual e escolha das fontes; página abre nas em aberto; PNCP grava prazo de propostas; ano real do sistema de compras. Migração 061. Testes licitacoes_manual, legislacao_cadastro, fase9 ok; painel igual ao main.

## 04/12/2026 — Licitações: documentos por fase e fonte por modalidade
- Pedido do usuário: anexos de todas as fases no cadastro (edital até extrato do contrato) e escolher, por modalidade, se busca do cadastro, do PNCP ou do sistema terceiro. Fiorilli: documentos não saem pela API (tela interna DevExpress); cada processo leva link para a consulta do sistema, com prazo de propostas. Migração 062. Testes licitacoes_manual, legislacao_cadastro, fase9 ok.

## 04/12/2026 — Página inicial: legenda das redes e setas dos carrosséis
- Pedido do usuário: tirar a legenda das redes sociais; setas dos carrosséis ficavam sobre a barra de rolagem (todas as fileiras). Barra oculta quando as setas aparecem.

## 04/12/2026 — Fontes do cartão da sede e do Conheça
- Pedido do usuário: conferir com a escala do projeto (TABELA-FONTES, 10/11). Fora da escala: prédio, descrição e informações da sede e texto do Conheça em 17 px; chamada das câmeras em 14 px. Passam a 15 px (--fs-desc). teste_escala ok.

## 04/12/2026 — Serviços mais acessados: perfis com cor e filtro
- Pedido do usuário: escolher se o serviço é para cidadão, servidor ou empresa; quadro com todos na ordem e botões de filtro por perfil; cor do perfil nos botões, ícones e barra. Migração 063. Testes servicos_perfis, servicos_destaque ok; conferido no navegador.

## 04/12/2026 — Mapa do site completo e automático
- Pedido do usuário: o mapa do site deve refletir o projeto. Antes listava 13 páginas; agora é montado (app/mapa_site.py) pelo tipo do órgão, módulos ligados, bases da transparência, câmeras e selos cadastrados, menu do painel e portais vizinhos. Teste mapa_site (todo link abre), fase8 e ajustes8 ok; conferido no navegador.

## 04/12/2026 — Contratos: fonte escolhida por modalidade
- Pedido do usuário: contratos na mesma política das licitações. Aba Contratos na tela Licitações e contratos (painel): escolha por modalidade entre cadastro, PNCP e sistema terceiro; cadastro manual com documentos (contrato, extrato, aditivos, apostilamentos, rescisão). Página pública abre nos vigentes; /contrato/{id}. Coletor do PNCP passa a trazer os contratos. Migração 064. Testes contratos_manual, licitacoes_manual e mapa_site ok; conferido no navegador.

## 05/12/2026 — Serviços em destaque: cadastro e perfis refeitos
- Pedido do usuário: melhorar o cadastro dos serviços em destaque e a formatação da criação dos perfis. Lista compacta com setas de ordem e edição recolhida; perfil escolhido por botões coloridos; atalho da Carta; perfis em cartões com prévia ao vivo e cores sugeridas. Testes servicos_cadastro, servicos_perfis e servicos_destaque ok; conferido no navegador.

## 05/12/2026 — Página da secretaria: biografia e "Fale com o órgão"
- Pedido do usuário: a biografia aparecia só como a palavra "Biografia", sem dizer se tinha texto; o "Fale com o órgão" juntava os links. Agora a biografia mostra um trecho e o botão "Ler a biografia completa" (ou "Biografia ainda não publicada"); o "Fale com o órgão" virou opções separadas com ícone e descrição. Teste estrutura ok; conferido no navegador.

## 05/12/2026 — Usuários do painel: convite por e-mail; console explica "Publicar de novo"; repositório
- Pedido do usuário: cadastrar usuário no painel do órgão como no console da gestão. Agora "Novo usuário" não pede senha: o painel manda ao e-mail cadastrado um link de uso único (7 dias, só o hash no banco) para a pessoa criar a senha e o segundo fator (/admin/primeiro-acesso). "Gerenciar" tem "Enviar/Reenviar convite" (o link anterior deixa de valer). Envio pelo SMTP do portal (app/email_orgao.py); sem SMTP, cadastra e avisa. Senha provisória continua opcional. Novo app/convite_usuario.py e tests/teste_convite_usuario.py.
- Console (Domínio e publicação): aviso de por que "Publicar de novo" fica desabilitado quando o DNS do domínio não aponta só para a VPS (ex.: proxy da Cloudflare).
- pmbora: SMTP do portal (Microsoft 365, conector por IP) aceitou destinatário externo (gmail) no RCPT, sem envio de mensagem.
- Repositório: desde 05/12 o origin é Gabriel-Hasegawa/portal.gestao (deploy key /root/.ssh/github_portal_upstream, alias github-upstream); o antigo flavioruiz19/portal-gestao virou o remoto "flavio", sem envio.

## 05/12/2026 — Console: "Publicar de novo" com o domínio atrás da Cloudflare
- Pedido do usuário: corrigir o www do pmbora sem tirar o domínio principal do proxy da Cloudflare. Agora "Publicar de novo" vale também quando o domínio já está publicado e só o www aponta para a VPS ou o nó (ativacao.republicar_ok, no console e no validar do ativador). O certificado do domínio é renovado pelo desafio HTTP, que passa pelo proxy: o bloco 443 do nginx também responde ao desafio. Teste ativação ok. Para valer no pmbora, o nó precisa ser atualizado.

## 05/12/2026 — Login gov.br do painel: opção por órgão, desligada por padrão
- Pedido do usuário: deixar o vínculo com o gov.br desativado, com uma opção no cadastro do órgão; ao marcar “sim”, mostrar as instruções. Nova aba Dados do órgão → Login gov.br (/admin/acesso-govbr, app/admin_govbr.py, config govbr_login). Desligada: sem botão “Entrar com gov.br”, rotas /admin/govbr* dão 404, sem campo de CPF nem “Vincular gov.br” em Usuários. Ligada: situação (chave do CPF, credenciais, usuários vinculados, botão) e os passos da adesão ao Login Único com o endereço de retorno. Credenciais continuam só no .env. Testes govbr_opcao, convite_usuario, usuarios_dados e diario_seguranca ok; conferido no navegador.

## 05/12/2026 — Norma da estrutura (PNTP 2.1): busca do ato em vez de lista
- Pedido do usuário: o campo “Ato da Legislação do portal” abria uma lista com todos os atos, ruim de achar. Agora é uma busca (filtro por tipo + texto por número, ano ou palavra da ementa, sem acento, 30 resultados com o total) no servidor (/admin/legislacao-busca, app/admin_estrutura.py) e o macro admin/_ato.html, usado na Norma e organograma e nas competências da unidade. Também corrige o limite antigo de 400 atos (normas mais antigas ficavam de fora). Testes ato_busca e estrutura ok; JS com node --check; conferido no navegador.

## 05/12/2026 — Métricas de acesso do portal
- Pedido do usuário: métricas de acesso ao portal, das seções mais acessadas e dos serviços (notícias, comunicados, editais, leis etc.). Novo middleware Metricas (o mais interno; app/metricas.py) conta GET 200 do portal por dia, seção e caminho (sem query string), fora robôs, estáticos e APIs; visitantes únicos por dia com hash de IP + navegador + dia + SECRET_KEY (sem guardar IP; usa CF-Connecting-IP atrás da Cloudflare). Buffer em memória gravado a cada 30 s; guarda 400 dias. Migração 065 (portal_acessos, portal_visitantes). Tela Métricas de acesso (/admin/metricas, perfil de configuração): 7/30/90 dias e 12 meses, cartões, gráfico por dia/mês, seções com %, 25 páginas mais vistas com título, filtro por seção e planilha CSV. Testes metricas, fase9, estrutura, contratos, mapa do site ok (fase8 com as 8 falhas de sempre); conferido no navegador.

## 07/12/2026 — Transparência: métricas e série histórica
- Pedido do usuário: aplicar o patch "Transparência: métricas e série histórica" sobre o código em produção, mantendo o que já roda. Aplicado com merge de 3 vias; conflitos resolvidos à mão: README, main.py, admin/base.html e portal.css (mantidos estrutura, contratos, mapa do site, métricas de acesso, gov.br etc.). O admin do patch (app/admin_metricas.py) virou app/admin_serie_historica.py, porque o nome já era das métricas de acesso (/admin/metricas); a migração 056 virou 066_orgao_serie_historica.sql. Entra: tabela serie_historica com fechamento (mês 60 dias, ano 30/04), revisões e cargas de anos anteriores; portal /transparencia/metricas e /transparencia/metricas/<métrica> com CSV/JSON e /dados/serie-historica.json; funil exercício/mês em /transparencia; cartões em grade de 4 colunas com fundo do tema (app/static/img/transp); painel Métricas e série histórica (pntp_ver/pntp_marcar) e Cartões da Transparência (config); faixa própria do sistema terceiro dentro da Transparência; painel de indicadores e "Acompanhe a gestão" levam a /transparencia; worker apura diariamente a partir das 5h. Testes serie_historica, fase9, fase10, metricas, vitrine, pntp, contratos_manual, mapa_site, estrutura ok (fase8, painel e transparencia com as falhas de sempre).

## 07/12/2026 — Edital na página da licitação
- Pedido do usuário: a página da licitação (aberta pelo cartão Licitações) não dava caminho para baixar o edital. Causa: a base da Fiorilli vem como /versaoJson (minúsculo) e o link da consulta de licitações (InformacoesLicitacoes.aspx) saía vazio. Corrigido sem diferenciar maiúsculas; a coleta passa a completar o link dos registros antigos. Na página: botão "Baixar edital no PNCP" (PNCP) ou "Edital e documentos" (sistema), dizendo o processo a procurar; sem link gravado, leva ao portal de transparência da contratada cadastrado em Sistemas externos. Teste novo teste_edital_licitacao; licitacoes_manual e contratos_manual ok.

## 07/12/2026 — Origem da informação nas licitações e contratos
- Pedido do usuário: saber de onde vem cada registro (PNCP, portal próprio ou empresa terceirizada). A coluna Fonte das bases da Transparência passa a mostrar etiqueta colorida: "Portal próprio" (cadastro no painel), "PNCP", "Empresa terceirizada" (Fiorilli/GOVBR, nome completo ao passar o mouse) ou "TCESP"; antes cadastro e sistema apareciam os dois como "Prefeitura". As páginas da licitação e do contrato mostram "Origem da informação" no cabeçalho. O contrato ganhou o mesmo caminho para os documentos da licitação (link da fonte ou portal da contratada). Testes edital_licitacao, licitacoes_manual, contratos_manual e legislacao_cadastro ok.

## 07/12/2026 — Nome da fonte nas etiquetas
- Pedido do usuário: em vez de "Empresa terceirizada", mostrar o nome da empresa (Fiorilli); cadastro no portal = "Prefeitura" (na Câmara, "Câmara"); PNCP = "PNCP"; cada origem com uma cor (Prefeitura verde, PNCP azul, Fiorilli laranja, GOVBR roxo, TCESP vermelho). Páginas da licitação e do contrato: "Prefeitura (cadastro no portal)", "Fiorilli (empresa terceirizada)", "PNCP (...)". Testes edital_licitacao, licitacoes_manual, contratos_manual ok; fase8 com as 8 falhas de sempre.

## 07/12/2026 — Topo do organograma no cadastro de unidades
- Pedido do usuário (pmbora): o topo criado ao informar a norma (item 2.1) não aparecia para vincular unidades. O topo é o próprio órgão; unidades sem unidade superior já ficam ligadas a ele. O campo "Vinculada a" passa a mostrar "<nome do órgão> (topo do organograma)" em vez de "nenhuma (primeiro nível)", e a lista de unidades ganhou a primeira linha com o topo (Editar leva a Norma e organograma; "+ Vinculada" cria unidade ligada ao topo), com as unidades de 1º nível recuadas abaixo dele. Testes estrutura e ato_busca ok.

## 07/12/2026 — Foto da unidade em círculo nos cartões de /estrutura
- Pedido do usuário: thumbnail com a foto cadastrada da unidade num círculo à esquerda dentro do cartão. O cartão virou grade: círculo de 76 px (60 px em telas muito estreitas) à esquerda do tipo e do nome; sem foto, as iniciais ou a sigla no círculo. Usa a miniatura (ou a foto) já cadastrada. Teste estrutura ok; conferido no navegador.

## 07/12/2026 — Linhas do organograma
- Pedido do usuário (pmbora): no organograma as unidades não se ligavam à linha do topo. Agora, em tela larga, sai um traço do topo até uma barra horizontal e um traço desce até cada unidade de 1º nível, numa fileira (rola de lado se não couber); em tela estreita, árvore com linha vertical à esquerda e um traço para cada unidade, terminando na última. Só CSS (portal.css). As fotos em círculo dos cartões já apareciam no pmbora (conferido no site); era cache do navegador. Teste estrutura ok; conferido no navegador em 1280 px e no celular.

## 07/12/2026 — Foto em círculo nos quadros do organograma
- Correção do pedido anterior: a foto em círculo era para o quadro do organograma, não para o cartão da lista. Revertido o commit 253dcbc (cartão de /estrutura volta à imagem no topo) e cada quadro do organograma ganhou a foto da unidade num círculo à esquerda (48 px; 36 px nas vinculadas; sem foto, sigla ou iniciais). Teste estrutura ok; conferido no navegador.

## 07/12/2026 — Organograma em tronco
- Pedido do usuário (pmbora, 5 unidades): o organograma não podia quebrar a hierarquia nem espremer os quadros (com a fileira horizontal, cada quadro ficava com ~150 px). Novo desenho: topo no alto e um tronco descendo pelo centro; unidades de 1º nível em duas colunas (até 440 px cada), uma de cada lado, cada uma ligada ao tronco por um traço; as vinculadas logo abaixo da unidade a que pertencem; o tronco termina no último traço. Abaixo de 900 px, uma coluna com o tronco à esquerda. Quadros com texto maior e foto de 56 px. Só CSS. Teste estrutura ok; conferido com 6 unidades e uma vinculada, em 1280 px e no celular.

## 07/12/2026 — Cadastro simplificado de unidades
- Pedido do usuário: ao cadastrar unidades, poder manter o cadastro completo ou fazer um simplificado (muitas unidades não têm todas as informações, nem responsável designado por ato). Migração 067 (secretarias.cadastro: completo/simples). Na nova unidade, escolha "Completo" (abas, como era) ou "Simplificado" (tudo numa tela: nome, tipo, vínculo, telefone, e-mail, endereço, horário em texto, responsável só com nome e cargo, competências em texto; só o nome é obrigatório). Na unidade, botão para trocar de modo sem apagar nada; a lista marca "simplificado". PNTP continua contando o que falta. Teste novo estrutura_simples; estrutura, ato_busca e pntp ok; conferido no navegador.

## 07/12/2026 — Ícone do tema da unidade
- Pedido do usuário: sem foto, poder escolher um ícone relacionado ao tema da unidade. O campo de ícone que já existia (imagem neutra das notícias) ganhou 17 temas novos (gabinete, administração, finanças, obras, tecnologia, agricultura, meio ambiente, cultura, esporte, segurança, jurídico, comunicação, transporte, habitação, RH, limpeza urbana, eventos e turismo), com nomes em português e prévia ao lado da lista. Sem foto, o círculo do organograma e o cartão da lista mostram o ícone em vez das iniciais. Sem migração. Testes estrutura e estrutura_simples ok (fase8 com as 8 falhas de sempre); JS conferido com node --check; conferido no navegador.

## 07/12/2026 — Correção: erro ao salvar unidade no modo simplificado
- Erro 500 no pmbora ao salvar o Fundo Social no simplificado: responsável com nome e cargo em branco violava a regra do banco (cargo com 2 a 120 letras). Agora, cargo em branco vira "Responsável". Teste estrutura_simples com o caso novo; ok.

## 07/12/2026 — Mensagens de erro claras
- Pedido do usuário: trocar o "Internal Server Error" por aviso que identifique o problema. Novo app/erros.py: erro do banco ao salvar (campo obrigatório, fora do tamanho/formato, repetido, ligado a outro registro, texto longo, data ou número inválido) volta para a tela de origem com "Não salvo: <tela>: o campo “<campo>” ... (código XXXXXX)"; sem tela de origem, página com a mensagem. Qualquer outro erro: página "Não foi possível concluir" com o código, sem detalhe técnico. O código fica no log como ERRO-XXXXXX com o traceback (docker compose logs app | grep ERRO-XXXXXX). Teste novo erros_claros; fase10, contratos, licitações, convite, govbr, métricas, série histórica, estrutura e legislação ok (fase8 com as 8 de sempre).

## 07/12/2026 — Página da unidade em cadastro simplificado
- Pedido do usuário: no cadastro simplificado o portal não mostra mais o card do responsável (com espaço de biografia nem responsáveis anteriores); nome e cargo do responsável aparecem no card de atendimento, junto com os dados da unidade. Unidades em cadastro completo seguem como antes. Teste novo portal_simples; estrutura e estrutura_simples ok, fase8 com as 8 de sempre.
- Manutenção: disco da VPS chegou a 100% (449 volumes anônimos de bancos de teste, ~45 GB; o banco de produção teve PANIC e falhas de gravação entre 16h04 e 16h09). Com autorização do usuário os volumes foram apagados (disco em 25%) e /root/rodar1.sh passou a usar docker rm -fv.

## 08/12/2026 — Reanálise da autoavaliação PNTP (pmbora)
- Pedido do usuário: reanalisar os parâmetros com o que já foi preenchido no pmbora. Autoavaliação rodada só para leitura no nó: índice estimado 27,65% (Inicial), 43 critérios automáticos, 0 marcados, 53 sem marcação; essenciais 2 de 12.
- Correção: o critério 1.4 (ferramenta de pesquisa) não reconhecia a busca geral, porque as rotas do portal ficam sob /_p (/_p/busca); agora atende (índice estimado do pmbora sobe para cerca de 28,8%).
- Empenhos: a busca da base passa a achar pelo CNPJ do credor (item filtro do 4.3). O 4.3 continua sem disponibilidade: a fonte não traz o objeto do empenho.
- Teste pntp atualizado; pntp, atendimento, estrutura e série histórica ok (transparencia com a falta de amostras de sempre).

## 08/12/2026 — Autoavaliação PNTP: mapa de preenchimento
- Pedido do usuário: na Autoavaliação PNTP, clicar no critério e ir direto ao lugar do painel onde se preenche (como o quadro 2.1 a 2.8 da Estrutura), sem mexer em menus nem telas; o que o portal ainda não tem deve aparecer para ir sendo implementado.
- Novo app/pntp_onde.py: para cada critério, os links do painel onde se preenche, ou "vem pronto", ou "ainda não existe no portal". Na tela: seção "Mapa de preenchimento" por dimensão (chip verde quando atende, botão Preencher), "Onde preencher" em cada critério, KPI e lista "Ainda não existe no portal: a implementar"; CSV com a coluna "Onde preencher no painel".
- Teste novo pntp_onde (todo critério da Prefeitura tem destino e todo link existe); pntp (índice da coluna do CSV ajustado), legislativo e estrutura ok.

## 08/12/2026 — Despesa (PNTP 4.1 a 4.3): empenhos com classificação completa e objeto
- Pedido do usuário: o portal já não atende 4.1 a 4.3? Análise: a API do Fiorilli (DespesasGerais) já devolvia SUBFUNCAO/SUBFUNCAONOME, CATEC (natureza completa), CFPRO (funcional programática) e PRODU (objeto); o coletor descartava.
- Migração 068_orgao_empenhos_classificacao (empenhos.subfuncao, natureza_codigo, funcional, objeto); coletor do Fiorilli grava os campos; Transparência → Empenhos mostra Objeto, Subfunção e Cód. natureza e busca por eles e pela funcional.
- Autoavaliação: 4.1 medido pelos empenhos (totais com filtro por mês); 4.2 e 4.3 valem quando os empenhos do ano trazem os campos. Série histórica (2023–2025) depende da carga histórica no painel.
- Teste novo empenhos_classificacao; pntp, pntp_onde, govbr (com DATA_SIMULADA=2026-11-10, agora no rodar1.sh), série histórica ok; fase8 com as 8 de sempre.

## 08/12/2026 — Receitas mês a mês, pessoal completo e número de ato com letras
- Pedido do usuário (autorizou implementar e publicar): receitas, pessoal e diárias no contexto do PNTP; legislação e importação aceitando números e letras.
- Receitas: o coletor do Fiorilli grava também o arrecadado de cada mês (ARRECADADO_PERIODO); sem mês escolhido, a tela mostra o acumulado; com mês, as linhas do mês (PNTP 3.1/3.2 filtro).
- Pessoal: migração 069 (servidores.carga_horaria, desligamento, termino, provimento, local_trabalho); colunas novas na Transparência; 6.1 passa a valer com carga horária.
- Legislação: número do ato com algarismos e letras (ex.: 12-A), no cadastro, na importação CSV, nas relações (altera:Decreto 16A/2026), no Diário e na busca (fase8.num_ato/num_ato_ok).
- Diárias: período e destino seguem no texto da descrição do sistema contábil (QUANT vem vazio na API).
- Teste novo pntp_fontes; legislacao_cadastro, pntp, pntp_onde, empenhos_classificacao, série histórica, govbr ok; fase8 com as 8 de sempre.

## 08/12/2026 — Emendas parlamentares da Prefeitura (PNTP 17)
- Pedido do usuário: emendas federais, estaduais e municipais recebidas pela Prefeitura.
- Migração 070 (emendas.esfera, tipo_emenda, transferencia, beneficiario). Coletor do Fiorilli: na Prefeitura lê as três esferas do CadEmendasImpositivas (numeração F12/2026 federal, E12/2026 estadual, 12/2026 municipal; federal e estadual com a execução do cadastro); na Câmara segue só a municipal. Prefeitura que já lê empenhos passa a ler emendas automaticamente.
- Portal: /emendas da Prefeitura ("Emendas parlamentares", com esfera e autor) sem depender do módulo nem de menu; cartão na central da Transparência quando houver emendas. Autoavaliação: dica com a contagem por esfera em 17.1 a 17.3.
- Teste novo emendas_prefeitura; pntp, pntp_onde, pntp_fontes, vitrine, cadastro_orgao, legislativo ok (transparencia e fluxos com as faltas de amostras de sempre).

## 08/12/2026 — Autoavaliação: 17.1 a 17.3 automáticos
- Pedido do usuário: os critérios 17.1 a 17.3 continuavam "para preencher". Agora são medidos pelo portal quando há emendas do ano em /emendas (17.1 federais; 17.2 estaduais ou municipais; 17.3 qualquer, com execução); atualidade pela data da coleta, série pelos anos anteriores. Sem emendas do ano, segue como marcação (com dica).
- No pmbora o nó já estava atualizado (migrações 068–070), mas a última coleta do Fiorilli (13h03) foi antes; os campos novos e as emendas entram na próxima coleta (de hora em hora, 7h–19h).
- Testes emendas_prefeitura, pntp e pntp_onde ok.

## 08/12/2026 — Horário estruturado no cadastro simplificado
- Pedido do usuário: no simplificado o horário (texto livre) aparecia como faltando e não saía no Fale conosco. Agora o simplificado tem as mesmas linhas de horário do completo (dias, início e fim) mais a observação. Unidades que já tinham só o texto: ele vale como horário da unidade (conta no 2.5 e aparece no Fale conosco, estrutura, CSV e página).
- Testes horario_simples, portal_simples, estrutura_simples e estrutura ok.

## 08/12/2026 — Autoavaliação PNTP: descritivo de cada critério
- Pedido do usuário: no mapa de preenchimento, ao clicar num critério (ex.: 3.1 a 3.3 da Receita) aparece o que já está preenchido e o que falta, item a item (disponibilidade, atualidade, série, gravação, filtro), com o motivo medido pelo portal (registros do ano, data mais recente, anos que faltam, filtro). Vale para todos os critérios; nos de marcação diz o que falta marcar. O quadro de cada critério também mostra o motivo de cada item.
- Testes pntp_explica, pntp_onde, pntp, pntp_fontes e emendas_prefeitura ok.

## 08/12/2026 — Disco do pmbora e nova política de backup
- Com autorização do usuário, no nó pmbora: apagados 29 backups antigos (mantidos os 3 mais recentes), cache de montagem do Docker e pacotes (disco de 13 GB para 11 GB usados). PDFs repetidos da legislação e a pasta do Cursor ficaram como estavam, a pedido.
- Causa: desde a importação dos PDFs da legislação (2,2 GB), cada backup diário ocupava 1,9 GB e guardava 14 dias.
- Nova política (pedido do usuário): completo a cada 30 dias, incremental diário (e a cada atualização), guarda 3 completos; configurável no console → Backup e entregue aos nós com as licenças. Vale a partir do próximo backup (o primeiro de cada servidor é completo). Desinstalar volta a ter backup final (estava com o caminho antigo).
- Testes backup_politica, backup_sh, fase9 e ativacao ok.

## 08/12/2026 — Planejamento e LRF (PNTP 11.5, 11.6, 11.8 a 11.10)
- Pedido do usuário: 11.5 (RGF) e 11.6 (RREO) via Siconfi; PPA, LDO e LOA com lugar próprio no painel, num menu único com abas, informando períodos e atos legais.
- Siconfi: o coletor diário passa a ler todos os anexos do RREO e do RGF dos períodos encerrados (relê os dois últimos e os incompletos); a carga de anos anteriores (Série histórica) lê o ano inteiro.
- Painel: Transparência → Planejamento e LRF (abas PPA, LDO, LOA, RREO, RGF; Câmara só RGF). Sugestões de PPA/LDO/LOA tiradas da Legislação, cadastráveis de uma vez. Relatório completo (PDF) opcional por período do RREO/RGF.
- Portal: /transparencia/planejamento (novo cartão na Transparência) e /transparencia/relatorios-fiscais com escolha de relatório, ano, período e anexo.
- Autoavaliação mede 11.5, 11.6 e 11.8 a 11.10. Migração 072. Testes planejamento, pntp, pntp_onde, pntp_explica, serie_historica e fase9 ok (teste_transparencia não roda no ambiente de teste por falta das amostras, como antes).

## 08/12/2026 — Convênios e parcerias (PNTP 5.1 a 5.3)
- Pesquisa a pedido do usuário: a API de dados abertos da Fiorilli não tem convênios; o catálogo dela tem só Receitas, Despesas, Transferências (duodécimo e emendas), Licitações/Contratos e Pessoal. Fontes externas existem só para os recebidos: Transferegov (aberta), CGU (com chave) e Governo de SP (dados abertos). TCE-SP só traz valores.
- Painel: Transparência → Convênios e parcerias, com abas Recebidos, Concedidos e Sem repasse. Inclui inteiro teor, aditivos, ato da Legislação, a lista do que falta e a declaração de inexistência por ano. A chave da CGU é cadastrada na aba Recebidos e fica cifrada.
- Coleta diária (fonte "convenios", criada para cada Prefeitura com IBGE): na leitura real de Borá vieram 3 repasses fundo a fundo e 3 transferências especiais do Transferegov, e 6 convênios do Governo de SP. Correções feitas no painel não são desfeitas pela coleta.
- Portal: base Convênios e parcerias na Transparência, com página de cada convênio. A autoavaliação mede 5.1 a 5.3. Migração 073; a lista de fontes permitidas foi atualizada nas migrações.
- Testes ok: convênios, pntp, pntp_onde, pntp_explica, fase9, planejamento, integrações simplificadas.

## 09/12/2026 — Pessoal e diárias (PNTP 6.1 a 6.5, 7.1 e 7.2)
- Análise a pedido do usuário: a API da Fiorilli tem a folha de todos os meses (testado de 2022 a 2026), mas o coletor só guardava o mês corrente. Por isso o portal mostrava só a folha de 11/2026. O coletor agora busca sozinho os meses do ano que faltam. A atualidade do 6.1 passou a usar o fim do mês da folha, e não mais o dia 1º.
- 6.3: padrão remuneratório montado da folha, com referência salarial, valor inicial do cargo, carga horária, ato de criação e ocupantes (/transparencia/padrao-remuneratorio, com CSV).
- 6.4 e 6.5: Painel → Pessoal, com as abas Estagiários, Terceirizados e Folha de pagamento. Tem cadastro com os campos do PNTP, o botão "A lista está em dia" e a declaração de inexistência por ano, que o portal mostra no lugar da lista. São novas bases da Transparência, filtradas pelo ano do período do contrato.
- 7.1: o histórico das diárias passa a ser lido para tirar a quantidade, o período, o destino e o motivo. Nas 749 diárias de Borá de 2026, a quantidade e o período foram lidos em todas, mas o destino e o motivo não constam no histórico. O cargo vem da folha quando o nome coincide. Painel → Diárias → Pagamentos mostra o modelo de histórico e permite completar à mão; a coleta não sobrescreve o que foi completado. A disponibilidade passou a ser medida: 90% dos pagamentos dos últimos 60 dias completos. Antes era sempre "falta", e isso zerava o critério.
- 7.2: Painel → Diárias → Tabela de valores, para Prefeitura e Câmara. Tem vigência, norma escolhida na Legislação do portal ou escrita/anexada e valores dentro do Estado, fora do Estado e fora do país. Página em /transparencia/diarias-valores.
- Migração 074. Testes ok: teste_pessoal_diarias (novo) e mais 18 suítes.

## 09/12/2026 — e-SIC: página do SIC e informações classificadas por ano (PNTP 12.1, 12.5, 12.6, 12.8, 12.9)
- Análise a pedido do usuário: no portal de Borá (nó pmbora), a configuração do e-SIC está vazia (unidade do SIC, autoridades de recurso, norma local e declaração das classificadas). Por isso o 12.1, o 12.5, o 12.6, o 12.8 e o 12.9 aparecem sem atendimento, embora a página do e-SIC funcione. A Legislação de Borá tem o Decreto 1.419/2013, sobre acesso à informação.
- Nova aba Painel → e-SIC → Página do e-SIC (/admin/esic/pagina, app/admin_sic.py e app/sic.py). Mostra a situação de 12.1, 12.2, 12.5 e 12.6. Tem a unidade, a norma local da LAI (ato da Legislação pela busca, com sugestão dos atos sobre acesso à informação e o botão "Usar este", ou nome e endereço escritos) e as autoridades de recurso. A Configuração do e-SIC ficou só com os avisos e o e-mail.
- Informações classificadas por ano: a declaração de inexistência agora é por ano (cfg atendimento.classificadas_decl), com o botão "O rol está em dia". No portal, /e-sic/informacoes-classificadas ganhou um filtro de ano e mostra a declaração do órgão e o aviso de que não houve desclassificação no período. O CSV é por ano. Cadastrar uma classificada retira a declaração dos anos em que ela vale. A declaração antiga ("desde") continua valendo até a primeira declaração por ano.
- PNTP 12.8/12.9: disponibilidade = rol ou declaração do ano; atualidade = conferido ou alterado em até 30 dias; série = três anos anteriores com rol ou declaração.
- Testes ok: teste_sic (novo), teste_atendimento (ajustado), teste_pntp, teste_pntp_onde, teste_pntp_explica, teste_ato_busca, teste_painel_admin, teste_mapa_site e teste_pessoal_diarias.

## 09/12/2026 — Emendas parlamentares: exercícios anteriores e filtros (PNTP 17)
- Análise a pedido do usuário: o portal de Borá tinha só as emendas de 2026, porque a coleta lia apenas o exercício corrente e só as emendas com ANO igual ao exercício. A API da Fiorilli tem emendas de 2023, 2024 e 2025 (federais e estaduais). Emendas antigas ainda em execução reaparecem nos exercícios seguintes.
- Coleta (fiorilli.emendas): na Prefeitura, lê o exercício corrente e os três anteriores. Cada emenda leva o próprio ano (F5/2024) e fica com os dados do exercício mais recente em que aparece. Os empenhos só são lidos quando há emenda de vereador do exercício. Na Câmara, nada mudou.
- /emendas: filtros de ano e esfera, totais do filtro e aviso quando o filtro não tem resultado.
- Testes ok: teste_emendas_prefeitura (ampliado), teste_pntp, teste_legislativo, teste_mapa_site e teste_painel_admin.

## 09/12/2026 — Renúncia de receitas (PNTP 16.1 a 16.4)
- Análise a pedido do usuário: a API de dados abertos da Fiorilli não tem listagem de renúncia. O portal da Fiorilli (Receitas → Renúncia Fiscal, HomeRenunciaFiscalRelatorio.aspx) monta um relatório das deduções da receita, que em 2026 diz que não há renúncia prevista nem realizada.
- Migração 075: tabelas renuncias, renuncia_beneficiarios e incentivos_cultura. As declarações de inexistência por ano e a conferência ficam em cfg 'renuncias'.
- Painel → Renúncia de receitas (só na Prefeitura; app/admin_renuncias.py e app/renuncias.py), com duas abas:
  - Desonerações: tributo, espécie, benefício, fundamentação legal (ato da Legislação ou texto), previsto, realizado e beneficiários; o CPF é mascarado no portal.
  - Incentivo à cultura e ao esporte: projeto, beneficiário e valor aprovado.
  - Nas duas abas: "A lista está em dia" e a declaração de inexistência por ano. Um cadastro retira a declaração do ano.
- Portal: /transparencia/renuncia-de-receitas?ano=, com as desonerações, os totais por tributo e espécie, os beneficiários e os projetos; ano sem cadastro mostra a declaração. Há CSV por parte e um cartão na Transparência.
- PNTP 16.1 a 16.4 automáticos: disponibilidade pelo cadastro completo ou pela declaração; atualidade pela conferência em até 30 dias; série pelos três anos anteriores.
- Testes ok: teste_renuncias (novo), teste_pntp, teste_pntp_onde, teste_pntp_explica, teste_painel_admin, teste_mapa_site, teste_estrutura, teste_pessoal_diarias, teste_sic, teste_emendas_prefeitura e teste_ato_busca.

## 09/12/2026 — Concursos e seleções (PNTP 6.6 e 6.7)
- Análise a pedido do usuário: o site antigo da Prefeitura (bora.sp.gov.br, Editais → Concursos, /portal/editais/3) tem 39 publicações. Cada uma traz situação, modalidade, nº do processo, datas e arquivos por tipo. O JSON de dados abertos do site traz só os dados gerais, sem os arquivos.
- Migração 076: tabelas concursos e concurso_atos. A conferência fica em cfg 'concursos' e a importação em cfg 'concursos_importacao'.
- Painel → Concursos e seleções (Prefeitura e Câmara; app/admin_concursos.py e app/concursos.py):
  - concurso com tipo, número/ano, situação, datas, cargos e banca;
  - atos (edital de abertura, retificação, inscrições, convocação para provas, gabarito, resultado e classificação, homologação, convocação e nomeação, atribuição de aulas, anexo), cada um com documento enviado, link (copiado pelo worker) ou texto;
  - "A lista está em dia".
- Importação do site antigo, rodando no worker (concursos_tick, 1 pedido por segundo):
  - junta as publicações pelo tipo e pelo número/ano do concurso e classifica os atos pelo tipo e pelo nome do arquivo;
  - copia os documentos para o repositório do portal, refazendo o endereço do arquivo quando o nome tem espaço ou acento;
  - a chave de cada arquivo é a publicação mais o arquivo, porque o código do link muda a cada carga da página;
  - reimportar só relê o que mudou.
  - Teste real no banco de teste: 39 publicações viraram 24 concursos com 181 atos e 181 PDFs (107 MB), com 6.6 e 6.7 completos.
- Portal: /transparencia/concursos (filtros de ano, tipo, situação e busca, e CSV) e /transparencia/concursos/<id> (dados, atos com documento ou texto, filtro por tipo de ato e CSV). Há cartão na Transparência, e o documento é servido em /legislacao/arquivo/.
- PNTP 6.6 e 6.7 automáticos.
- teste_pntp: o exemplo de marcação manual passou do 6.6 (agora automático) para o 9.3.
- Testes ok: teste_concursos (novo), teste_pntp, teste_pntp_onde, teste_pntp_explica, teste_painel_admin, teste_mapa_site, teste_estrutura, teste_renuncias, teste_pessoal_diarias, teste_legislacao_cadastro, teste_legislativo e teste_ato_busca.

## 09/12/2026 — Cartões de "Publicações oficiais" na página inicial
- Pedido do usuário: o cartão de Concursos entra no lugar de Comunicados na Prefeitura, e o órgão escolhe no painel quais cartões aparecem, até 4.
- app/pub_cartoes.py: cartões possíveis (Comunicados, Concursos e seleções, Contas públicas, Licitações, Legislação), guardados em cfg 'home_publicacoes'.
  - Padrão da Prefeitura: Concursos, Contas, Licitações e Legislação.
  - Padrão da Câmara: Comunicados, Contas, Licitações e Legislação.
- Painel → Página inicial: seção "Cartões de Publicações oficiais" com 4 posições, mais o botão "Voltar ao padrão" (POST /admin/pagina-inicial/publicacoes, perfil config).
- O cartão de Concursos traz quantos estão em andamento e o filtro de tipo.
- teste_diario_fontes passou a fixar o cartão de Comunicados antes de conferi-lo.
- Testes ok: teste_pub_cartoes (novo), teste_diario_fontes, teste_ajustes_portal, teste_portal_simples, teste_painel_admin, teste_mapa_site, teste_estrutura e teste_concursos.

## 09/12/2026 — Concursos por planilha (mesmo princípio da legislação)
- Pedido do usuário: ao atualizar o nó pmbora, os concursos não vieram, porque a importação é um passo do painel. A importação de concursos passa a seguir o mesmo princípio da legislação: planilha em Dados antigos → Planilha (CSV), com simulação, gravação tudo ou nada e documentos dos links copiados para o portal.
- importar.py: modelo `concursos` (Prefeitura e Câmara), uma linha por ato: tipo;numero;ano;titulo;situacao;ato_tipo;ato_titulo;ato_data;link;texto.
  - A chave tipo:numero/ano é a mesma da importação direta do site antigo; reimportar não duplica.
  - O tipo do ato é deduzido do título quando vem vazio.
  - Linhas com CPF são recusadas.
- admin_leg (importar): depois de gravar concursos, baixa os documentos por 40 s; o resto fica com o worker.
- Docs/modelos/concursos.csv e seção no README.
- Planilha de Borá gerada a partir do bora.sp.gov.br (181 atos, com os links diretos dos PDFs): a simulação deu 181 linhas válidas.
- Testes ok: teste_importar_concursos (novo), teste_concursos, teste_legislacao_cadastro e teste_legislativo.

## 09/12/2026 — e-SIC e Ouvidoria em sistema externo com as informações do PNTP
- Pedido do usuário: em pmbora.sp.gov.br faltavam informações do SIC (12.1 a 12.9). O e-SIC e a Ouvidoria de Borá funcionam no 1Doc, e nesse modo a página do portal só mostrava o link.
- Agora /e-sic e /ouvidoria continuam com a página completa, e só o formulário vira o botão para o sistema externo:
  - e-SIC: unidade, contatos, norma local, prazos, procedimento, autoridades de recurso, autoridade de monitoramento (art. 40) e links do relatório e das classificadas;
  - Ouvidoria: unidade, responsável, normas locais, prazos, relatório e Carta de Serviços.
- Painel → e-SIC → Página do e-SIC:
  - prazos da norma local (resposta, prorrogação, recurso e decisão), que só aparecem com sistema externo;
  - autoridade de monitoramento.
- Painel → Ouvidoria → Página da Ouvidoria (nova):
  - unidade e responsável;
  - normas escolhidas da Legislação, com sugestão automática (Ouvidoria, Lei 13.460, Carta de Serviços).
- Aba "Números do sistema externo" (e-SIC e Ouvidoria): números anuais tirados do relatório do sistema externo, que aparecem nas estatísticas e no relatório do portal (CSV e JSON). Ficam na configuração 'atendimento_numeros'.
- PNTP com sistema externo:
  - 12.3 e 14.2 apontam para o sistema externo;
  - 12.4 vai para conferência manual;
  - 12.6 usa os prazos da norma local;
  - 12.7 exige os números do ano anterior.
- Testes ok: teste_sic_externo (novo), teste_sic, teste_atendimento, teste_pntp, teste_painel_admin, teste_mapa_site, teste_ajustes_portal e teste_portal_simples.
- teste_fase8 tem 8 falhas de legislação que já existiam no main, com o mesmo número.

## 09/12/2026 — Licitações antigas por planilha, substituindo os anos dela
- Pedido do usuário: a série histórica de licitações de Borá não tinha 2023. A API da Fiorilli só tem os exercícios 2025 e 2026 (com 2019 a 2024 ela responde vazio) e o PNCP só tem 1 registro de 2024. O site antigo (bora.sp.gov.br) tem 2018 a 2024.
- Novo modelo licitacoes.csv em Dados antigos → Planilha: uma linha por documento; ano, número e modalidade formam a licitação.
- Pedido explícito: ao gravar, as licitações já armazenadas dos anos da planilha (todas as fontes) são descartadas na mesma transação, e esses anos ficam na configuração 'licitacoes_anos_planilha'. Os coletores Fiorilli e PNCP deixam de gravar neles. A simulação mostra quantas seriam descartadas.
- Documentos: copiados para o repositório do portal (migração 077, fila em licitacao_anexos e tick no worker). A série histórica passa a usar a fonte 'manual' quando é a única do ano.
- Planilha de Borá gerada a partir do site antigo (2018 a 2024), entregue ao usuário para importar no nó.
- Testes ok: teste_importar_licitacoes (novo), teste_importar_concursos, teste_licitacoes_manual, teste_concursos, teste_serie_historica, teste_painel_admin e teste_portal_simples. teste_fase8 mantém as 8 falhas de legislação que já existiam.

## 09/12/2026 — PNTP 8.2 a 8.5 pelos documentos das licitações
- Pedido do usuário: o 8.2 (íntegra do edital) não subiu depois de importar a planilha de licitações no pmbora.
- Causas: (1) 8.2 a 8.5 eram só dica pelos links do PNCP; (2) no pmbora as fontes por modalidade publicam só o PNCP, então as licitações importadas (fonte manual) não aparecem no portal.
- Agora licitacoes.pntp() mede 8.2 (edital ou link do PNCP), 8.3 (documentos das fases), 8.4 (dispensa/inexigibilidade) e 8.5 (ata de registro de preços) nas licitações publicadas, com série histórica e atualidade, e avisa quantas com documentos estão fora das fontes publicadas.
- A gravação da planilha passa a marcar "Cadastro no painel" em todas as modalidades quando o órgão já tinha escolhido as fontes.
- Testes ok: teste_importar_licitacoes, teste_pntp, teste_licitacoes_manual, teste_painel_admin e teste_portal_simples.

## 09/12/2026 — Plano de contratações anual e sancionados (PNTP 8.6 e 8.7)
- Pedido do usuário: analisar o 8.6 no PNCP e permitir cadastrar o 8.7, com a declaração de que não houve no período; tudo publicado no portal, não só no painel.
- PNCP: Borá (CNPJ 44.544.906/0001-42) tem o PCA de 2025 (2.486 itens, R$ 12.455.011,19, publicado em 13/12/2024). Não há PCA de 2024, 2026 nem 2027.
- Novo Painel → Transparência → Plano de contratações e sanções (Prefeitura e Câmara), com migração 078 (tabelas pca e sancoes) e declarações em config 'contratacoes':
  - PCA: consulta diária ao PNCP pelo CNPJ de Dados do órgão, botão para consultar na hora, documento (arquivo ou link), norma de aprovação e declaração de não elaboração com justificativa;
  - Sancionados: nome, CNPJ/CPF (CPF mascarado), condição, sanção (art. 156 da Lei 14.133), fundamento, processo, multa, vigência e decisão; declaração de inexistência por ano e "A lista está em dia".
- Portal: /transparencia/plano-de-contratacoes e /transparencia/sancoes, com CSV, cartões na Transparência e "Veja também" nas páginas de licitações e contratos.
- PNTP: 8.6 mede o PCA do ano corrente; 8.7 mede o cadastro ou a declaração do ano, a conferência mensal e a série dos 3 anos anteriores.
- Testes ok: teste_contratacoes (novo), teste_pntp, teste_mapa_site, teste_painel_admin, teste_portal_simples, teste_licitacoes_manual, teste_importar_licitacoes, teste_ajustes_portal, teste_renuncias e teste_legislativo. teste_fase8 mantém as 8 falhas antigas.

## 09/12/2026 — uni73: Câmara com os próprios dados; legislação com bases da Prefeitura configuráveis
- Bases da transparência da Câmara (empenhos, despesas por unidade, pessoal, licitações, contratos) com dados da própria Câmara; GOVBR padrão da Câmara ampliado; PNCP pelo CNPJ da Câmara. Receitas e itens fiscais seguem só na Prefeitura.
- Painel da Câmara ganha Legislação e Licitações e contratos. Em Legislação, "Bases da Prefeitura": tipos (padrão Lei e Lei Complementar) lidos da API pública da Prefeitura; demais atos cadastrados na Câmara.
- Migrações 079_plataforma_camara_bases e local 008: Câmaras com lista antiga (só repasses) ampliadas.
- Testes: teste_camara_bases e suítes de legislação, licitações, PNTP, mapa do site, GOVBR, cadastro ok (teste_fase8 com as 8 falhas antigas).

## 09/12/2026 — uni74: PNTP 12.4 com e-SIC externo
- Sistemas de terceiros → e-SIC: marcação "conferi: o pedido não exige documentos, assinatura, declaração nem maioridade", com data. Marcado, 12.4 atendido; trocar o endereço pede nova conferência.
- Testes: teste_esic_externo_pntp, teste_sic_externo, teste_pntp, teste_pntp_onde, teste_pntp_explica, teste_painel_admin ok.

## 09/12/2026 — uni75: diárias com a tabela como está na norma
- Painel → Diárias → Tabela de valores: bloco "Tabela como está na norma" (código, local/distância, duas colunas de valor nomeáveis, título). Portal /transparencia/diarias-valores mostra a da norma e a completa. Migração 080_orgao_diarias_simples.
- Testes: teste_diarias_simples, teste_pessoal_diarias, teste_pntp, teste_painel_admin, teste_mapa_site ok.

## 09/12/2026 — uni76: página de diárias sem rolagem e com os valores antes
- Base com opção `compacta` (colunas agrupadas na tela) e `valores_diarias` (tabela 7.2 no topo). Aplicado em diarias e diarias-camara.
- Testes: teste_diarias_tela, teste_diarias_simples, teste_pessoal_diarias, teste_portal_simples, teste_legislativo, teste_mapa_site ok (teste_transparencia depende de /srv/amostras, ausente no ambiente de teste).

## 09/12/2026 — uni77: Governo digital (PNTP 15.5)
- /admin/governo-digital vincula o ato da Legislação que regulamenta a Lei 14.129/2021 (cfg governo_digital); aparece em /servicos#governo-digital; PNTP 15.5 automático.
- Testes: teste_governo_digital, teste_pntp, teste_pntp_onde, teste_pntp_explica, teste_painel_admin, teste_servicos_cadastro, teste_legislacao_cadastro, teste_mapa_site ok.

## 09/12/2026 — uni78: área "LGPD e governo digital" no painel
- /admin/lgpd (menu Administração): encarregado + normas LGPD, Governo Digital (15.5) e assinatura eletrônica, por lista de atos que citam a lei ou pelo número; cfg lgpd.normas. /privacidade#normas lista as normas.
- Testes: teste_governo_digital, teste_pntp, teste_pntp_onde, teste_pntp_explica, teste_painel_admin, teste_portal_simples, teste_rodape, teste_legislacao_cadastro, teste_mapa_site ok (teste_painel_layout: 2 falhas de data já existentes).

## 10/12/2026 — uni79: Transparência por assunto
- TEMAS em transparencia.py; central agrupa (agrupar/todos_cartoes); rota /transparencia/tema/{slug} com template transparencia_tema.html.
- Testes: teste_transp_temas e suítes com cartões (concursos, contratações, convênios, emendas, pessoal/diárias, planejamento, renúncias) ok; teste_painel com 2 falhas já existentes no main; teste_fase8 com as 8 antigas.

## 10/12/2026 — uni80: série histórica nos assuntos e padrão de formulários
- transparencia.tema: ano padrão = corrente; serie (consulta por ano, até 8). Template transparencia_tema.html seção tema-serie.
- admin.css: main form.campos:not(.estreito) largura total com grade de 300px (mesma regra de .largo).
- Testes: teste_transp_temas, contratações, pessoal/diárias, ajustes do portal, portal simples, cadastro de órgão ok.

## 10/12/2026 — uni81: painel do assunto em cards
- Série com 5 anos; .tema-card (grid-auto-rows:1fr, botões no rodapé); .tema-dest (números na cor do órgão); .tema-terceiro.
- teste_transp_temas ok.

## 10/12/2026 — uni82: painel do assunto com fundos
- Sem kpis; .tema-terceiro abaixo da série na cor do órgão; .tema-card com --fundo do tema e botões nowrap.
- teste_transp_temas ok; teste_fase8 com as 8 antigas.

## 10/12/2026 — uni83: licitações por modalidade e forma
- licitacoes.GRUPOS com forma (eletrônico/presencial), PADRAO (dispensas PNCP, demais manual), conversão de _ANTIGOS, escolhida(); ABERTA_SQL manual por regex com prazo para planilha.
- Planilha 2025–2026 do site antigo gerada (/root/up74/licitacoes_bora_2025_2026.csv: 30 processos, 272 linhas). Não importada no pmbora.
- Testes: licitações/contratos manuais, importar licitações, Câmara, temas, contratações, PNTP ok.

## 10/12/2026 — uni84: página de avaliação do portal
- avaliacao.areas/area_de/resultados; GET /avaliacao (portal_leg); /avaliar aceita voltar=/avaliacao e pagina '/*' (portal todo).
- base.html: bloco do fim vira GET para /avaliacao (pagina, util); sistemas: campo aval para esic/ouvidoria; pntp 15.6 sim.
- Testes ok: avaliacao_portal, fase9, legislativo, pntp, ajustes8, fase10, mapa_site, esic_externo, atendimento, ajustes_portal, portal_simples.

## 10/12/2026 — uni85: legislação da Prefeitura no portal da Câmara
- executivo_do prefere Prefeitura em nó e domínio próprio (cmbora lia pm-bora de demonstração, pmalfa.fggtech.cloud, com o mesmo IBGE).
- /legislacao: busca multi-palavra sem acento (fase8.termos_busca/casa_busca), origem, ordem, paginação de 50, cache 120 s da base da Prefeitura.
- Testes ok: legislacao_busca, camara_bases, atendimento, legislacao_cadastro, ato_busca, no_local (fase8 8 e financas_prefeitura 2 já falhavam no main).

## 10/12/2026 — uni86: domínio da Prefeitura no painel da Câmara
- cfg prefeitura_dominio (Câmara) decide de onde vêm legislação e finanças da Prefeitura; usado em portal_fase8, admin_legislacao e coletor financas_prefeitura.
- Contexto: principais após homologação bora.sp.gov.br e camarabora.sp.gov.br (hoje no portal antigo); pmbora/cmbora viram secundários com redirecionamento.
- Testes ok: dominio_prefeitura, legislacao_busca, camara_bases, atendimento, legislacao_cadastro, no_local (financas_prefeitura 2 já falhavam).

## 10/12/2026 — uni87: Prefeitura só pelo domínio informado na Câmara
- Pedido do usuário: sem busca automática por IBGE (risco de dados de outra Prefeitura). Sem prefeitura_dominio, a Câmara não lê legislação nem finanças-cliente; Siconfi por IBGE continua no modo automático/siconfi.

## 10/12/2026 — uni88: texto do quadro de finanças da Prefeitura (Câmara)
- admin/indicadores.html: modo automático explica que depende do domínio informado em Legislação → Bases da Prefeitura.

## 10/12/2026 — uni89: página inicial da Câmara com Publicações oficiais e Diário Oficial do Município
- catalogo: publicacoes 'ambos'; legislativo ganha publicacoes + diario depois de emendas (DEPOIS_DE).
- portal.home: Câmara sem módulo diario lê /diario/ultimas.json da Prefeitura (prefeitura_dominio); título "Diário Oficial do Município".
- Testes ok: camara_home_diario, pub_cartoes, diario_fontes, camara_bases, legislativo, fase9, dominio_prefeitura, ajustes8.

## 10/12/2026 — uni90: "Acompanhe a gestão" na Câmara
- catalogo: numeros 'ambos'; legislativo: emendas → numeros → publicacoes → diario. Diário da Câmara sem edição própria usa o da Prefeitura (cmbora tem módulo diario ligado sem edições).
- Testes ok: camara_home_diario, pub_cartoes, fase9, legislativo (painel 2 já falhavam).

## 10/12/2026 — uni91: duodécimo e diárias na transparência da Câmara
- Causa: o portal da Câmara (cidade360, pronimtb_cm) não gera o XML quando há dados ("acesso negado" em C:\inetpub\wwwroot\pronimtb_cm\dll\DotNetZip-*.tmp); por isso a Câmara não tem empenhos, repasses nem diárias coletados. Precisa ser corrigido pela Cidade360.
- Repasses: lidos da transparência da Prefeitura (domínio informado), fonte 'prefeitura'. Diárias: derivadas dos empenhos da GOVBR quando a exportação voltar.
- Testes ok: camara_repasses, dominio_prefeitura, camara_home_diario (financas_prefeitura 2 já falhavam).

## 10/12/2026 — uni92: Câmara sem leitura de repasses pela Prefeitura
- Pedido do usuário: os dados da Câmara vêm só do portal dela. Removido repasses_da_prefeitura; fica a coleta GOVBR da Câmara (aguarda a Cidade360 corrigir a exportação do pronimtb_cm).

## 10/12/2026 — uni93: topo e rodapé só com o órgão oficial
- pmbora e cmbora mostravam "Prefeitura Municipal de Alfa" (demo pmalfa.fggtech.cloud, mesmo IBGE) no topo e no rodapé. vizinhos() agora filtra um por poder, o oficial.

## 10/12/2026 — uni94: tabela da legislação da Câmara
- Ato só com o número, em uma linha; Publicação "Portal Prefeitura" para os atos lidos da Prefeitura.

## 11/12/2026 — uni95: cartão Proposições nas Publicações oficiais da Câmara
- Escolha em Painel → Página inicial → Cartões de "Publicações oficiais"; Proposições só aparece para a Câmara.

## 11/12/2026 — uni96: finanças da própria Câmara no painel
- Fonte financas_camara, origem manual (Prefeitura: Fiorilli consolidado, unidade CAMARA; ou Câmara: dados GOVBR coletados). cmbora: preencher base https://borasp.dcfiorilli.com.br:879/transparencia/versaoJson/ e empresa 2 depois da atualização do nó.
- Home da Câmara: títulos "Acompanhe a gestão do município" / "Números oficiais do Município de Borá".

## 11/12/2026 — uni97: correção da atualização do nó
- cmbora: atualizar-no.log parou em "provision falhou" (CheckViolation fontes_fonte_check, financas_camara). Causa: migrations_local/004_local_fontes_tempo.sql com a lista antiga. Corrigido; rodar a atualização do nó de novo.

## 11/12/2026 — uni98: banner da Câmara 580px e cartões de proposições
- .hero.leg min-height 580px; lista-prop com ícones, zebra e "Continue lendo" (140 caracteres).

## 11/12/2026 — uni99: cartão de proposição em todas as páginas
- cartao_prop na home, /proposicoes e /vereador/{id}.

## 11/12/2026 — uni100: atalhos da Câmara sobre a foto
- .atalhos.leg margin-top -94px; atalho renomeado para "Transparência da Câmara" (cfg atalho_transp_camara).

## 11/12/2026 — uni101: banner do sistema terceiro igual ao do painel
- banner_terceiro passa a renderizar banner_transp.

## 11/12/2026 — uni102: Fiorilli lê todos os contratos
- ContratosApenasPublicados=False; situação de anulados/encerrados. Anos anteriores: rodar a carga histórica no painel.

## 11/12/2026 — uni103: licitação com agendamento, linha do tempo e PNCP
- Migração 082 (publicar_em, modalidade/processo separados, pncp_*, licitacao_eventos); pncp_sincronizar no worker (6 h).

## 11/12/2026 — uni104: aba "De onde vêm os dados" em Licitações e contratos

## 11/12/2026 — uni105: documentos um a um (um só bloco + tabela) em licitação e contrato

## 11/12/2026 — uni106: painel da execução no PNCP na página da licitação (migração 083)

## 11/12/2026 — uni107: perfil do vereador com proposições por ano

## 11/12/2026 — uni108: PNTP com serviços externos por critério (migração 084)

## 11/12/2026 — uni109: PNTP — serviço externo também no mapa de preenchimento

## 11/12/2026 — uni110: botões de ano do perfil do vereador numa linha, sem contagem

## 11/12/2026 — uni111: página da licitação reorganizada, com os contratos do processo

## 11/12/2026 — uni112: lista de licitações abre em todas, com a linha inteira clicável

## 11/12/2026 — uni113: PNTP, aba "Onde atende cada item" (endereço e seção por item, para o questionário)

## 11/12/2026 — uni114: saúde pelo DigiSUS Gestor, CNES e BNAFAR (PNTP 18.1, 18.2 e 18.5)

## 11/12/2026 — uni115: dados das consultas de saúde no perfil da Secretaria (Estrutura → unidade → Dados das consultas)

## 14/12/2026 — uni116: na legislação da Câmara, as normas vindas da Prefeitura abrem em outra página

## 14/12/2026 — uni117: opção "usar só o portal externo" da transparência (pedido para o cmbora: só o botão para a GOVBR da Câmara)

## 14/12/2026 — uni118: "Quanto custa a Câmara" mantém os números com a transparência só externa (um único botão para a GOVBR)

## 14/12/2026 — uni119: Finanças da Câmara com origem automática (Câmara primeiro, Prefeitura no que faltar), emendas impositivas da Prefeitura e duodécimo dos repasses na home

## 14/12/2026 — uni120: Câmara — opção de prestação de contas numa seção só na página inicial (contas + emendas + Acompanhe a gestão + barra da transparência)

## 14/12/2026 — uni121: emendas da home só do exercício (oculta sem emendas) e virada do ano do duodécimo

## 14/12/2026 — uni122: Câmara — card principal de prestação de contas (3/2 cartões + barra da transparência); Dados abertos no rodapé em Privacidade e acessibilidade

## 14/12/2026 — uni123: transparência só externa — painel simplificado, coletas pausadas e todas as páginas da transparência própria levando ao portal externo

## 14/12/2026 — uni124: concursos como exceção da transparência só externa (cadastro e página continuam no portal)

## 14/12/2026 — uni125: painel reorganizado (período eleitoral sob Estrutura, redes sociais em Dados do órgão, excluir vínculo com parceiro, integrações sem as fontes pausadas)

## 14/12/2026 — uni126: integrações sem o aviso das fontes pausadas (ficam só ocultas)

## 14/12/2026 — uni127: card Contas públicas/Licitações com transparência só externa (abria nada por CSP form-action) e relatórios fiscais do Siconfi como exceção

## 14/12/2026 — uni128: banner do Portal da Transparência sem menção à empresa contratada

## 14/12/2026 — uni129: card Contas públicas com "Despesas"/"Receitas" sem o complemento

## 14/12/2026 — uni130: previsão do tempo na região Destaque no painel (migração 087), igual à tela

## 14/12/2026 — autoavaliação PNTP do cmbora com o portal da GOVBR (só dados, sem código)
- Conferido no portal da transparência da Câmara na GOVBR/Cidade360 (webapp1-bora.cidade360.cloud/pronimtb_cm): despesas por natureza/função/subfunção de 2015 a 2026 (atualizado em 23/11/2026, exporta PDF/Excel/CSV/ODS), credores/empenhos, salários por colaborador mensais de 2021 a 11/2026, tabela de remuneração dos cargos, perguntas frequentes.
- Gravados 6 registros em pntp_externos do bd_cmb_bora (ciclo 2026): 4.1, 4.2, 4.3, 6.2 (todos os itens), 6.3 (disponibilidade e atualidade), 2.7 (disponibilidade). Cópia antes: /root/pntp_externos_backup_20261214.json no nó (tabela estava vazia).
- Índice: 22,43% (Inicial, 3/7 essenciais) → 33,62% (Básico, 6/7). Falta o essencial 3.1 (receitas/duodécimos).
- Não registrado por falta de comprovação: 6.1 (GOVBR não mostra carga horária nem admissão), 11.1 (prestação de contas na GOVBR só até 2023), 8.x/9.x (GOVBR da Câmara não tem página de licitações/contratos).

## 14/12/2026 — uni131: licitações, contratos e repasses como exceção à transparência só externa; repasses da Prefeitura na Câmara
- Exceções em sistemas.TRANSP_EXCECOES (middleware, rotas e menus): concursos, relatórios fiscais, licitações, contratos, transferências.
- O portal externo da Câmara (GOVBR/Cidade360) não tem licitações/contratos e a consulta de transferências não devolve dados; licitações e contratos são cadastrados pelo painel.
- financas_camara grava os duodécimos da API da Prefeitura (2023 a 2026) em transferencias da Câmara (fonte financas_camara) para a página Repasses e o PNTP 3.1.

## 14/12/2026 — uni132: repasses deixam de ser exceção à transparência só externa
- Exceções: concursos, relatórios fiscais, licitações e contratos. Repasses ficam no portal externo (decisão do usuário).
- Retirada a cópia dos duodécimos da Prefeitura para a tabela transferencias da Câmara (feita no uni131, nunca rodou no nó).

## 15/12/2026 — uni133: pautas das sessões com os documentos do site antigo
- Pedido do usuário: na sessão (ex.: 16/2026), além da quantidade, listar requerimentos, indicações e proposituras com o teor.
- No cmbora as 124 sessões importadas só tinham o texto da pauta com as quantidades ("2 requerimentos encontrado(s)…") e nenhum item.
- Novo: app/pautas_antigas.py + caixa em Painel → Sessões ("Trazer as pautas do site antigo") + worker; página da sessão agrupa os itens.
- Endereço da página Pautas do site antigo da Câmara: https://www.camarabora.sp.gov.br/?pag=T1RFPU9EUT1PVGc9T1RrPU9EWT1PV0U9TnpVPU9HVT1ZVEE9&pg=1

## 15/12/2026 — uni134: autoria nos itens da pauta
- Pedido do usuário: mostrar título e autor de cada documento da pauta e ligar ao perfil do vereador.
- Página da sessão mostra título, ementa e "Autoria" com link para o perfil; a importação liga o autor ao vereador cadastrado (Prefeito → Poder Executivo).

## 15/12/2026 — uni135: pauta sem anexos na lista
- Pedido do usuário: na página da sessão a pauta lista só os registros; o anexo aparece ao abrir o registro.

## 15/12/2026 — uni136: página do item da pauta
- Pedido do usuário: ofícios e documentos diversos com o mesmo tratamento dos requerimentos (página própria com o anexo).

## 15/12/2026 — uni137: pauta em cartões
- Pedido do usuário: separar os itens da pauta no mesmo padrão do portal (antes um texto abaixo do outro).

## 15/12/2026 — uni138: quantidade de últimas sessões
- Pedido do usuário: escolher quantas sessões aparecem na página inicial. Painel → Sessões → Exibição no portal (1 a 20; padrão 4).

## 15/12/2026 — uni139: anexos das proposições do site antigo
- Pedido do usuário: projetos e proposições só tinham o registro; trazer os anexos como nas pautas.
- cmbora tem 374 proposições sem PDF (281 indicações, 70 projetos de lei/complementares, 13 requerimentos, 4 moções…).
- Painel → Proposições → "Trazer os anexos do site antigo", com o endereço https://www.camarabora.sp.gov.br/ (59 listas por ano conferidas, sem gravar).

## 15/12/2026 — uni140: PDFs do site antigo não vinham
- No cmbora (nó atualizado) as pautas foram importadas (360 documentos em 96 sessões) mas 0 PDF; os anexos idem.
- Causa: o site antigo só entrega o PDF a User-Agent "Mozilla/5.0…". Corrigido; depois de atualizar o nó, rodar de novo "Trazer os anexos do site antigo" (Painel → Proposições).

## 15/12/2026 — uni141: anexos dos projetos (página de detalhes)
- Nó cmbora atualizado por mim (link de uso único gerado na Gestão; atualização em 30 s). A pasta /srv/dados/cmb-bora/docs estava com dono root (455 arquivos): chown para portal (era a causa de PermissionError).
- 1ª importação dos anexos: 340 PDFs anexados; restaram 85 projetos sem PDF, porque no site antigo o arquivo dos projetos fica na página de detalhes (autógrafo, lei). Corrigido aqui.

## 15/12/2026 — uni142: ícone do tipo de arquivo nos anexos
- Pedido do usuário: nos documentos (requerimentos, indicações…), ícone de PDF ou do tipo do anexo.

## 15/12/2026 — uni143: sem menção ao portal anterior
- Pedido do usuário: o portal não deve dizer de onde o registro/documento foi tirado (exceto cargas por API, que podem citar a fonte).
- Código das importações não grava mais essas menções; migração 088 limpa as já gravadas (documentos, tramitação, conteúdos, álbuns, mídias) e cria documentos.origem_ref.

## 15/12/2026 — uni144: Carta com fichas incompletas (opção do órgão)
- Pedido do usuário após importar 35 cartas no pmbora (planilha da Prefeitura convertida; Departamento de Educação e Cultura criado, sigla DE): poder publicar sem os complementos.
- Opção em Carta → Monitoramento → Configuração; só o básico continua obrigatório.

## 16/12/2026 — uni145: transparência do pmbora só pela Fiorilli, com exceções
- Pedido do usuário: simplificar a transparência do pmbora como no cmbora, usando só o portal da Fiorilli, salvo as exceções da Câmara e estagiários/terceirizados; tabela de valores das diárias com link da legislação; painel de indicadores continua.
- Exceções opcionais por órgão (Sistemas de terceiros); migração 089 (diarias_tabelas.legislacao_link).

## 16/12/2026 — uni146: Informações complementares da transparência
- Pedido do usuário: no card de prestação de contas, botão "Informações complementares" com o que o portal da Fiorilli não publica (estagiários, terceirizados etc.).

## 16/12/2026 — uni147: menu do painel com as exceções da transparência só externa
- Pedido do usuário: não achava Diárias no painel do pmbora (o menu escondia tudo da transparência própria). Pessoal e Valores das diárias aparecem quando marcados como exceção.

## 16/12/2026 — uni148: diárias nas informações complementares
- Pedido do usuário: com algo além do link da legislação, as diárias aparecem em Informações complementares (página do portal); só com o link, vão direto para o link.

## 16/12/2026 — uni149: ícone do tipo de arquivo nos links de legislação
- Pedido do usuário: onde houver link para legislação, mostrar o ícone da extensão do arquivo. Também sai "acervo importado" da lista da Legislação (regra de não citar a origem).

## 16/12/2026 — uni150: página inicial no celular
- Barra de acessibilidade em uma linha (sem link da Câmara), tempo compacto à direita e clicável, busca em linha única, 3 mais buscados, filtro de serviços com ícones, botões da prestação de contas sem estouro.

## 16/12/2026 — uni151: cabeçalho e menu do celular
- Nome do órgão em uma linha; barra do menu entre o cabeçalho e a foto, menu abre para baixo em tom mais claro (vale para pmbora e cmbora).

## 16/12/2026 — uni152: mini álbum da notícia
- Até 10 fotos por notícia, que formam um álbum automático em Fotos e vídeos (título e capa da notícia; publica e sai do ar com ela). Migração 090.

## 16/12/2026 — uni153: destaque numerado com prazo
- Notícias, comunicados e álbuns: ordem do destaque (maior primeiro) válida até a data informada ou por 7 dias; depois, ordem da data de publicação. Migração 091.

### 16/12/2026 — Estrutura: prefeito(a), vice e galeria dos prefeitos (uni154)
- Migração 092 `governantes`; painel /admin/estrutura/governo (cadastro e importação da galeria do portal antigo);
  portal: bloco em /estrutura e página /galeria-de-prefeitos. Testes: teste_governo, teste_estrutura, teste_estrutura_simples ok.
- Nós (pmbora) precisam ser atualizados para ter a aba; depois, importar a galeria pelo painel e cadastrar o mandato 2025–2028.

### 16/12/2026 — Estrutura: chefe de gabinete (uni155)
- Migração 093 (cargo chefe_gabinete); bloco do prefeito, vice e chefe também na página das unidades tipo gabinete. teste_governo ok.

### 16/12/2026 — Padrão remuneratório pela lei (uni156)
- Migração 094; Pessoal › Cargos e referências; marcação "alteração salarial" na Legislação; portal e PNTP 6.3 pela lei.
  Testes: teste_padrao_leis, teste_legislacao_cadastro, teste_pessoal_diarias, teste_pntp_fontes, teste_ato_busca ok.

### 16/12/2026 — Ouvidoria, e-SIC e Protocolo (uni157)
- Link do protocolo digital em Dados do órgão; botão no Fale conosco; card renomeado; PNTP 15.3 automático.
  Testes: teste_protocolo, teste_atalhos_camara, teste_atendimento, teste_esic_externo_pntp, teste_menu_cidade, teste_pntp ok;
  teste_pntp_onde só com a falha antiga do 15.6 (/avaliacao), que já existia antes.

### 16/12/2026 — Padrão remuneratório como exceção da transparência externa (uni158)
- Exceção opcional 'padrao'; marcada ao salvar os cargos. pmbora: exceção gravada. Testes: teste_padrao_leis, teste_transp_so_externo ok;
  teste_transp_so_externo_admin com a falha antiga "IBGE sem destaque" (já existia).

### 16/12/2026 — Legislação no perfil dos departamentos (uni159)
- Migração 095; marcação no cadastro do ato (inclusive do Diário); seção "Legislação da unidade" no portal.
  Testes: teste_leg_unidades, teste_legislacao_cadastro, teste_estrutura, teste_padrao_leis ok.

### 16/12/2026 — Protocolo digital com página própria (uni160)
- Sistema de terceiros "protocolo"; /protocolo; menu Protocolo e "Acesso à Informação (e-SIC)"; outros canais nas páginas externas.
  Testes: teste_protocolo, teste_atalhos_camara, teste_atendimento, teste_esic_externo_pntp, teste_sic_externo, teste_pntp_externos, teste_menu_cidade, teste_transp_so_externo ok.

### 16/12/2026 — Atendimento externo: só relatórios no painel (uni161)
- Migração 096; controle interno oculto com serviço externo; relatórios avulsos no perfil de cada serviço; Protocolo no menu do painel.
  Testes: teste_relatorios_atend, teste_atendimento, teste_sic_externo, teste_esic_externo_pntp, teste_protocolo, teste_pntp ok; teste_pntp_onde só com a falha antiga do 15.6.

### 16/12/2026 — Link dos números do sistema externo (uni162)
- Campo de link na aba Números; aviso nos relatórios do portal; 12.7 pelo link. Testes: teste_numeros_link, teste_esic_externo_pntp, teste_sic_externo, teste_relatorios_atend, teste_atendimento ok.

### 16/12/2026 — Botão da Estrutura no Fale conosco (uni163)
- Rótulo conforme as unidades. pmbora (aprovado): menu sem Painel, Legislação e Serviços; "Secretarias" → "Departamentos"; Educação e Cultura com tipo departamento (antes: /tmp/menu_antes_20261216.json no contêiner).

### 16/12/2026 — teste_estrutura acompanha o rótulo do botão (uni164)

### 16/12/2026 — Dispensas do PNCP nos anos da planilha (uni165)
- fora_da_planilha no coletor; pncp_tick inclui fonte pncp (documentos). Testes ok.

### 16/12/2026 — Link do PNCP corrigido (uni166)
- Coletor monta /app/editais/{cnpj}/{ano}/{seq}. pmbora (aprovado): links existentes corrigidos e dispensa 534/2026 sincronizada.

### 16/12/2026 — Dados do PNCP no quadro do processo (uni167)
- licitacao.html: painel do PNCP integrado ao cabeçalho. Testes ok.

### 16/12/2026 — Ícone por extensão nos documentos (uni168)
- Licitação e contrato. Testes ok.

### 16/12/2026 — Emenda à Lei Orgânica (uni169) e importação da Câmara
- TIPOS_LEGISLACAO com 'Emenda à Lei Orgânica'. cmbora (pedido do usuário): Resoluções, Decretos Legislativos e Emendas à LOM importados do site antigo da Câmara, com os PDFs (baixa lenta por reCAPTCHA; /root/k434.log no nó). teste_fase8: 9 erros já existentes, iguais antes e depois.

### 16/12/2026 — Retenção dos incrementais e limpeza do nó (uni170)
- backup.sh guarda os 3 incrementais mais novos de cada ciclo. Nó 189.24.17.59 (aprovado): apagados incrementais antigos, ciclos e diario-* (pmbora e cmbora); disco de 95% para 35%.

### 16/12/2026 — Julgamento das contas do Prefeito (uni171)
- Tabela contas_prefeito (097), painel, página do portal, galeria e PNTP 11.3/11.4. Importação dos 9 decretos legislativos do cmbora depois da atualização do nó.

### 16/12/2026 — Contas no perfil do prefeito (uni172)
- cartao_gov com os exercícios julgados (CJ.do_prefeito). pmbora: 9 exercícios importados dos decretos do cmbora (contas_prefeito).

### 16/12/2026 — PDFs do julgamento das contas no portal (uni173)
- Rota /legislacao/arquivo serve os documentos de contas_prefeito. pmbora: PDFs dos decretos 41 a 44 copiados do cmbora.

### 16/12/2026 — Educação (uni174)
- Cadastro e página de Educação (PNTP 19.1 a 19.3) com importação do FNDE e do Fundeb (Tesouro).

### 16/12/2026 — Educação: leitura do FNDE (uni175)
- Colunas pelo cabeçalho de cada programa; agrupamento por sigla.

### 16/12/2026 — Educação: Fundeb leve (uni176)
- Tesouro: ano atual e anterior; depois só os 3 arquivos mais novos.

### 16/12/2026 — Educação: município sem a UF no Fundeb (uni177)

### 16/12/2026 — teste_educacao ajustado (uni178)

### 16/12/2026 — PNCP: dispensas e inexigibilidades pela API de consulta (uni179)
- pmbora: fontes de Dispensa, Dispensa eletrônica e Inexigibilidade = PNCP + cadastro (aprovado; cópia em /tmp/licitacoes_publicar_antes_20261216.json no app).

### 16/12/2026 — PNCP: busca fora do ar não derruba a coleta (uni180)
- pmbora: dispensas/inexigibilidades só do PNCP (pedido do usuário).
- 16/12/2026 — Obras (uni182, migração 099): cadastro com mapa, planilha contratada, medições, paralisadas e declaração de inexistência; portal /transparencia/obras; PNTP 10.1 a 10.4.
- 17/12/2026 — Obras (uni183): declaração de inexistência de obras paralisadas sem assinatura; quem incluiu só no registro de ações.
- 17/12/2026 — uni184: Obras sempre nas informações complementares da Prefeitura; texto de abertura na largura toda.
- 17/12/2026 — uni185 (migração 100): obras paralisadas por exercício em tabela, sem PDF.
- 17/12/2026 — uni186: Educação no perfil da unidade (Dados das consultas); textos de abertura na largura toda.
- 17/12/2026 — uni187: endereço de entrada do painel (/admin/<token>, padrão fggfgg), recuperação pelo console.
- 17/12/2026 — uni188: endereço de entrada como aba de Dados do órgão.
- 17/12/2026 — uni189 (migração 101): propostas comerciais no console, link único no portal de demonstração e acompanhamento.
- 17/12/2026 — uni190: propostas só com portal de demonstração da VPS da gestão.
- 17/12/2026 — uni191: e-mail da proposta em HTML no padrão do portal de demonstração.
- 18/12/2026 — uni192 (migração 102): domínios secundários do órgão. Console → Domínio e publicação: principal + secundários (o antigo vira secundário na troca; publicação pedida na hora). Ativador: certificado com www e secundários com DNS na VPS (sem quebrar a publicação quando um fica de fora), 301 para o principal no nginx/Traefik e no app. Testes: teste_dominios_secundarios, teste_ativacao, teste_no_local, teste_ativador.sh e teste_ativador_www.sh ok (mocks dos ativadores atualizados); teste_ordens/teste_licenca/teste_relatorio/teste_fluxos com as falhas antigas, iguais à main.
- 18/12/2026 — uni193: rodapé dos portais sem o aviso de piloto em homologação; "Desenvolvido por FGGTech" com link para https://fggtech.cloud. Testes: teste_menu_cidade, teste_estrutura, teste_dominios_secundarios ok.
- 19/12/2026 — uni194 (migração 103): acesso da Gestão ao painel dos órgãos. Console → "Entrar no painel" (lista e página do órgão): passe assinado com a chave das licenças, uso único, 90 s, só para o órgão; entra como o usuário técnico "Gestão FGG" (sem senha, criado na implantação e na atualização), sem o endereço de entrada, sessão de até 4 h; Registro de ações com o nome do gestor. Nó precisa estar atualizado (informa 'recursos' no relatório). Testes: teste_acesso_gestao (69) ok.
- 19/12/2026 — uni195 (migração 104): monitoramento dos portais e das VPS. Serviço `monitor` (perfil "gestao" do compose; no deploy da gestão: `docker compose --profile gestao build app worker monitor` e `up -d monitor`), medidor por VPS em deploy/medidor.sh (timer portal-medidor; no nó entra pelo atualizar.sh/instalar.sh e manda para /api/no/metricas; na gestão grava medidas/host.json), avisos por e-mail a todos os gestores ativos, página Monitoramento no console e sinal opcional ao Healthchecks.io. Testes: teste_monitor (80), teste_instalador_no.sh e teste_atualizar_no.sh ok.
- 21/12/2026 — uni196 (migração 105): PNTP da Câmara. Dimensão 20 medida quesito a quesito em app/pntp_leg.py (legislativo.pntp virou resumo dela); verba de gabinete (20.10) em Painel → Diárias, mostrada em /vereadores#verba; /sessoes com filtros por ano e tipo e /sessoes.csv e /sessoes.json; /proposicoes paginada (50 por página); busca geral com as seções da transparência; migração 105 conserta acentuação corrompida dos perfis dos vereadores e unifica situações que só diferem em maiúsculas. Testes: teste_pntp_legislativo (54) e as suítes do Legislativo/PNTP ok.
- 30/12/2026 — uni197: documentos de licitação aceitam XLSX, ODS, DOC, XLS e ZIP (pedido do DTIC, para os anexos vindos do www.bora). `LA.detectar/guardar(..., extras=LA.EXTRAS_LICITACAO)` só no painel de licitações e na cópia dos documentos importados (licitacoes.processar); tipo pelo conteúdo, diretório OLE lido para DOC/XLS, recusa macro (vbaProject, _VBA_PROJECT, Macros) e ZIP com executável; /legislacao/arquivo entrega esses formatos sempre como attachment. Demais cadastros sem mudança. Testes: teste_licitacao_formatos (novo), teste_licitacoes_manual, teste_edital_licitacao, teste_importar_licitacoes, teste_legislacao_cadastro, teste_contratos_manual, teste_concursos, teste_planejamento, teste_convenios e teste_anexos ok.
- 31/12/2026 — uni198: Visibilidade do portal ganha "em manutenção" (cfg portal_oculto = 'manutencao', além de true/false): mesmo filtro web.PortalOculto, página /_em_preparacao com texto de manutenção e Retry-After 3600, faixa "Portal em manutenção" para a equipe logada, botão em Painel → Funcionalidades. O monitor já trata 503 + noindex como no ar. Testes: teste_ajustes_portal (com manutenção), teste_porta_admin, teste_acesso_gestao ok; teste_monitor tem 1 falha que já existia no main ("página 200").
