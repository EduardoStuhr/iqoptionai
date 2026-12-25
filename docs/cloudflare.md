# Publicação no Cloudflare

Endereço https://kise-trader-ai.transjap-controle.workers.dev

Worker Python com Durable Objects SQLite e alarmes. O motor é gerado diretamente de packages/engine.py, substituindo apenas Settings por uma validação sem dependências externas. O painel é o mesmo da versão local. O adaptador web não executa o servidor FastAPI nem copia data/kise.db. Mantém os resultados científicos históricos negativos em docs/ensaio.md.

Cada navegador recebe cookie aleatório HttpOnly, Secure e SameSite Strict que identifica seu laboratório. Não existe conta, senha, recuperação ou sincronização entre dispositivos. Limpar cookies perde o acesso ao laboratório anterior. Qualquer visitante pode criar simulações independentes. Não inserir informações pessoais. Os dados ficam na conta Cloudflare do proprietário. Não há acesso a corretoras.

Limites da versão web escolhidos para conter armazenamento por laboratório — 20 experimentos e pausa em 100.000 segundos virtuais por experimento. Uma chamada de alarme avança um segundo virtual, com possível atraso de agendamento. A pausa e a parada congelam ou cancelam a simulação. Cada gravação de estado e eventos usa transação síncrona. O relógio persistido evita repetir passos em alarmes reexecutados antes do vencimento seguinte. Quotas Cloudflare podem interromper execução. Não foi contratado plano adicional. Não há proteção contra criação massiva de laboratórios nem garantia de operação contínua sob esgotamento de quota.

Publicação feita pela API autenticada do plugin Cloudflare. Gere módulos com python -m scripts.build_cloudflare. Envie multipart PUT /accounts/{account_id}/workers/scripts/kise-trader-ai com main_module main.py, compatibility_date 2026-01-01, flag python_workers e binding LABS de tipo durable_object_namespace, class_name Lab. Cada arquivo gerado usa text/x-python. Na primeira publicação somente, use migrations com new_tag v1 e new_sqlite_classes contendo Lab. Nas seguintes omita migrations para preservar o estado. Habilite workers.dev via POST no subrecurso subdomain com enabled true e previews_enabled false. Não envie credenciais no repositório.

A primeira tentativa de empacotamento de pydantic diretamente foi recusada pela plataforma. A solução usa Settings sem dependências, com testes de equivalência de validação e de 1.000 passos do motor em dois cenários. A gravação de cookie precisou construir nova resposta para o runtime Python. A versão corrigida foi retestada.

Validação — 17 testes locais aprovados, Ruff aprovado e navegador Chromium no endereço público validou configuração, resultado, pausa, recarga, retomada, avanço com página fechada, parada, exportação, isolamento de sessões, recusa de comando sem cabeçalho próprio e layout móvel. scripts/verify_cloudflare.py repete o teste remoto e cria um laboratório de teste, encerrando seu ensaio ao final. A verificação remota usa uma sessão nova e não modifica laboratórios de usuários.

MCP, IQ Option, agentes especializados completos e validação estatística avançada continuam pendentes. Não há evidência de rentabilidade.
