# ADR 001 · Fundação local aprovada para simulação

Windows com Python 3.12, processo único FastAPI e interface estática de mesma origem. Evita serviço de banco separado e build Node. Troca escalabilidade horizontal por instalação simples. Migrar a PostgreSQL e fila apenas se houver múltiplos escritores. SQLite com migração versionada, uma transação por passo e recuperação pausada. Valores monetários em centavos. Polling para a cadência inicial de 1 s.

Interface → API validada → orquestrador → série sintética determinística → decisões → risco → liquidação → eventos e estado SQLite. Sem saída para corretora ou LLM. Estratégias recebem somente prefixos. Relógio de simulação congela em pausa. Parada terminal cancela exposição simulada sem débito. Um experimento ativo por vez.

Aceite da fundação — instalar dependências fixadas, abrir painel, iniciar e pausar, recuperar estado após reinício, parar, recusar modo externo, comprovar persistência e executar testes locais. CI Windows e Linux deve repetir o fluxo. Escopo científico, MCP e certificação da integração terão validações separadas.
