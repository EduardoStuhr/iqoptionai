# Registro de revisão

## Fase 0 · docs/discovery

Objetivo de avaliar acesso autorizado. Evidências públicas, alternativas e lacunas estão em integrations/iq-option.md. Decisão em adr/001-local.md. Sem sessão, credenciais ou requisições privadas. Termos e suporte ao produto continuam sem confirmação. Próxima etapa externa depende de documentação contratual da entidade aplicável.

## Fase 1 · feat/project-foundation

Objetivo de provar instalação, controles, auditoria e persistência com simulação independente. apps contém FastAPI e painel. packages contém motor e armazenamento. migrations e configs definem banco e cenário. scripts cobre Windows, backup, parada e ensaio. tests e .github/workflows cobrem validação. [Captura do painel](evidencias/painel.png).

Validação em Linux, CPython 3.12 e Chromium local. Ambiente virtual limpo instalado com uv a partir de requirements-dev.txt. Pytest aprovou 15 casos, incluindo payout, empate, saldo, vencimento, risco, repetição, recuperação, concorrência, rollback, API, navegador, parada independente e backup. Aviso de depreciação de httpx no TestClient do Starlette. Ruff verificou estilo e formatação. Um erro JavaScript detectado no primeiro teste de interface foi corrigido e o fluxo foi repetido. Windows e GitHub Actions ainda precisam de execução. Na entrega inicial não houve PR remoto, merge ou publicação. A publicação posterior foi autorizada pelo proprietário em EduardoStuhr/kise-trader-ai.

A fundação antecipa parte do motor e estratégias. Próxima fase deve endurecer o motor com relógio injetável, testes de virada diária e falhas prolongadas, métricas por estratégia e tratamento de cotações atrasadas antes de qualquer feed. Uma única instância, eventos sem assinatura e histórico sem retenção automática. A interface concentra visão geral, arena e eventos. Ainda faltam os demais módulos e telas, oito agentes especializados completos, memória de pesquisa, backtesting fora da amostra, avaliação de ML, relatórios estatísticos, MCP e provedores de IA. Testes específicos desses módulos ainda pendentes. O ensaio sintético não valida vantagem estatística.
