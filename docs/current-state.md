# Estado atual do checkout

Data: 26/12/2026

## Inventário técnico

- Aplicação única Python 3.12: FastAPI local em `apps/api/main.py`, módulo estático em `apps/dashboard/`, motor determinístico em `packages/engine.py` e persistência SQLite em `packages/store.py`.
- Banco local `data/kise.db`, migração versionada em `migrations/001.sql`, configuração de ensaio em `configs/default.json` e scripts Windows em `scripts/`.
- Interface: FastAPI serve o painel em `127.0.0.1:8765`; comandos são `start`, `pause`, `resume` e `stop`.
- API local: `/api/health`, `/api/state`, `/api/export/{id}` e ações `/api/{start|pause|resume|stop}/{id}` protegidas por loopback, origem e cabeçalho `X-Kise`.
- Persistência: SQLite com eventos por passo, recuperação pausada, backup e parada independente.
- Testes: Pytest unitário, integração/API, recuperação e Playwright Chromium em `tests/`; Ruff e `ruff format --check` configurados no CI Windows/Linux.
- Dados atuais: séries artificiais geradas por hash determinístico. Não existe importador, histórico autorizado, dataset versionado, relatório estatístico avançado ou serviço externo implementado.

## Estado após o PR 02

- Importação local de CSV UTF-8 disponível pela API e pelo painel.
- Manifesto SQLite com SHA-256, procedência, período, contagem e status.
- Arquivo bruto persistido separadamente em `data/datasets/{sha256}.csv`.
- Validação de colunas, timestamps, duplicatas, OHLC, preços finitos e intervalos.
- Reimportação idempotente pelo mesmo hash.
- Dados inválidos ficam em quarentena sem observações disponíveis ao laboratório.

## Estado após os PR 03 e 04

- Catálogo inicial de hipótese, especificação congelada e replay descritivo determinístico.
- Relatórios persistidos com proveniência, cobertura, amostra, métricas, limitações e auditoria.
- Dados sintéticos produzem resultado `inconclusive`; não há afirmação de mercado ou recomendação operacional.
- Jobs persistidos em SQLite com estados, progresso, cancelamento e recuperação após reinício.
- Painel local lista datasets, inicia jobs offline e acompanha resultados sem prints.
- Migrações disponíveis até a versão 5; as versões antigas do catálogo são preservadas como superseded.

## Estado após o PR 05

- Auxiliar opcional habilitado somente para endpoint HTTP de loopback compatível com `/api/chat`.
- Sem configuração local, o auxiliar fica desligado e o MVP segue funcional.
- Prompts tratam contexto como dado não confiável; respostas são comentários e não alteram cálculos ou relatórios.
- Não há chamada para provedor remoto, chave de API, instalação de modelo ou fallback silencioso.
- Prontidão de implantação documentada, mas cloud, custos e deploy permanecem bloqueados até autorização.

## Estado após os PRs 06 e 07

- Interface permite escolher dataset, hipótese e períodos cronológicos derivados das observações; o relatório integral expõe cobertura e proveniência declarada.
- Importação põe arquivos vazios ou inválidos em quarentena, verifica duplicatas, OHLC, cadência e consistência entre tipo/origem; dados sintéticos não podem ser declarados históricos.
- Jobs têm cancelamento, recuperação após interrupção, persistência e repetição idempotente.
- Catálogo SQLite aceita versões imutáveis por hipótese; cinco regras retrospectivas inspiradas no estudo original permanecem não validadas.
- Relatórios congelam configuração, método, hipótese, SHA-256 e períodos; comparam erro de previsão a referências de retorno zero e média de treino, e informam amostras, incerteza aproximada e resultados negativos.
- Toda análise permanece retrospectiva, local e sem recomendação; o simulador de saldo fictício é separado. Procedência e direitos declarados pelo usuário não são verificados independentemente.

## Procedência e limites

- O dataset fornecido neste checkout é sintético. O ativo exibido não representa OTC, spot ou dados de corretora.
- Não há credenciais, corretora conectada, carteira real, endpoint de ordens, depósitos, saques, martingale ou automação.
- O ensaio preservado em `docs/ensaio.md` é uma evidência de funcionamento do software e não valida vantagem de mercado.
- Arquivos externos devem ser tratados como dados não confiáveis; referência e direitos declarados não validam independentemente sua procedência.

## Limitações conhecidas

- A importação é limitada a CSV; Parquet permanece fora do escopo desta fase.
- Métricas e intervalos são descritivos/aproximados; não há inferência que valide hipótese, causalidade ou desempenho de mercado.
- A CI declara matriz Windows/Ubuntu, mas os jobs remotos desta branch não foram executados porque ela não foi publicada.

## Diff mínimo do PR 01

1. Confirmar labels de ativos como sintéticos e advertir no painel que não há dados externos.
2. Expor no health check `source_kind=synthetic` e ausência de histórico autorizado.
3. Fixar leitura UTF-8 da migração e incluir configuração de exemplo offline.
4. Registrar a arquitetura offline aprovada em uma nova ADR e inventariar o estado neste documento.

## Validação executada

Com o ambiente local `.venv`:

- Ruff lint: aprovado.
- Ruff format check: aprovado.
- Pytest: 23 testes aprovados; permanece 1 aviso de depreciação do Starlette/TestClient.
- Playwright Chromium: fluxo completo local passou no Windows.
- CI remota Ubuntu/Windows: não executada para esta branch, que não foi publicada.
