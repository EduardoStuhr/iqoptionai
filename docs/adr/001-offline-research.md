# ADR 001 · Laboratório de pesquisa exclusivamente offline

Status: aprovado

## Decisão

O laboratório usa FastAPI local, SQLite, interface estática e dados sintéticos determinísticos. O modo permitido é `simulation`; não existe execução em conta real, corretora conectada, ordens, autenticação financeira ou migração automática para dinheiro real.

O sistema permanece local em loopback, com origem e cabeçalho próprios para ações HTTP. Arquivos e banco são dados locais não confiáveis ou locais sensíveis; não devem ser publicados nem usados como evidência de mercado.

## Conformidade

- Rótulos de ativos são explicitamente sintéticos e não representam séries OTC, spot ou de corretora.
- Dados históricos só poderão entrar no laboratório quando houver procedência autorizada e contrato de uso.
- Dados sintéticos não participam de conclusões sobre mercado.
- IA e provedores externos são opcionais e não terão autoridade sobre ordens ou dados determinísticos.
- Persistência usa SQLite versionado, recuperação pausada e uma instância por banco.

## Alternativas rejeitadas

- Conexão direta ou não oficial com a IQ Option.
- Captura contínua de tela, WebSocket não oficial ou automação de cliques.
- Servidor separado, banco externo ou deploy antes da autorização.
