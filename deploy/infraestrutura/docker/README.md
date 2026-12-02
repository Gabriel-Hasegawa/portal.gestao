# Configuracao do Docker

Configuracao homologada em 02/12/2026.

## Ambiente

- Ubuntu 24.04 LTS
- Docker Engine 29.1.3
- Docker Compose 2.40.3

## Rotacao de logs

- Driver: json-file
- Tamanho maximo por arquivo: 10 MB
- Quantidade de arquivos por container: 3
- Limite aproximado por container: 30 MB

## Instalacao

O arquivo daemon.json deve ser instalado em:

/etc/docker/daemon.json

Caso exista uma configuracao anterior, mesclar os parametros
em vez de sobrescrever o arquivo.

Validar antes de aplicar:

dockerd --validate --config-file=/etc/docker/daemon.json

A aplicacao exige uma janela de manutencao.

Reiniciar o Docker e recriar os containers existentes,
preservando os volumes persistentes.

Nunca utilizar docker compose down -v durante esse procedimento.

## Homologacao

- Seis containers com rotacao configurada.
- Volumes persistentes com as mesmas montagens.
- PostgreSQL e aplicacao saudaveis.
- Healthcheck retornando {"ok":true}.
- Portal Ativador executado com sucesso.
