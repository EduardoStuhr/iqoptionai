# Kise Market Lab

Fundação local para pesquisa com preços sintéticos. Requer Python 3.12 de 64 bits e internet apenas para instalar dependências. Não pede conta ou senha.

A integração com IQ Option permanece bloqueada e não foi implementada. MCP, agentes especializados completos e validação científica avançada estão pendentes. O ensaio sintético inicial teve prejuízo nas seis carteiras, conforme o relatório preservado em docs/ensaio.md.

## Windows

Clone o repositório ou extraia o ZIP, entre na pasta do projeto e abra o PowerShell nessa pasta. Com Python 3.12 instalado, execute os scripts revisados abaixo conforme a política de execução do seu computador.

~~~powershell
.\scripts\install.ps1
.\scripts\start.ps1
~~~

Se a política impedir scripts, use os comandos equivalentes.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8765 --no-access-log
~~~

Abra [o painel local](http://127.0.0.1:8765). Use **Configurar**, salve e clique em **Iniciar experimento**. A configuração salva no formulário vale para o próximo início e fica na aba até iniciar ou recarregar. O painel continua mostrando o estado atual. Consulte as justificativas passando o mouse sobre as posições e eventos ou exportando o JSON. O seletor Atual permite rever ensaios encerrados.

O servidor continua com a aba fechada enquanto o computador estiver acordado e o processo em execução. Cada ciclo concluído avança um segundo virtual. Pausar congela inclusive vencimentos. Parar encerra e cancela posições sem liquidá-las. Em emergência, execute em outro PowerShell na mesma pasta **.\scripts\emergency.ps1**. O comando grava a parada diretamente no banco após qualquer transação em andamento. Se o banco estiver inacessível, encerre o servidor com Ctrl+C. Reinícios pausam ensaios que estavam rodando. Falha do motor exige reinicialização e revisão do histórico.

## Experimento

[Configuração inicial](configs/default.json) para banco vazio. Ao iniciar de novo pelo painel, os últimos parâmetros ficam pré-selecionados. Um ativo por ensaio. EUR/USD Sintético e USD/BRL Sintético são rótulos exclusivos de séries geradas localmente, não cotações OTC, spot ou de corretora. Os primeiros 360 segundos aquecem os indicadores. Alta ou baixa correta rende 85% do valor, erro perde a entrada e empate devolve o valor integral. O saldo é liquidado no vencimento. A exposição é limitada a uma entrada por carteira. Dia virtual de 86.400 passos contado desde o começo. As perdas diária e total usam 2% e 5% da banca inicial como orçamentos, medidos contra saldo de início do dia e saldo inicial, respectivamente. Drawdown mede queda desde o pico e pode ultrapassar a perda diária. Quando todas as carteiras atingem a meta ou ficam bloqueadas o ensaio termina.

Alpha segue média móvel, Beta inverte o sinal, Gamma usa vizinhos históricos com alvo de um segundo, Delta observa rompimentos e Omega combina tendência e impulso. Controle usa sorteio reproduzível em carteira à parte. São regras experimentais sem treinamento validado em mercado. US$ 60.000 agregam seis carteiras de US$ 10.000. Os totais incluem o controle. A série não representa ou replica qualquer distribuição de mercado.

## Operação e desenvolvimento

Linux com Python 3.12, a partir da raiz do projeto

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest -q
python -m ruff check .
python -m scripts.benchmark
python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8765 --no-access-log
~~~

No Windows, substitua python pelo executável da .venv. Para testes com Chromium já instalado, defina KISE_CHROMIUM com o caminho do executável. O benchmark acelerado em memória não altera o banco. [Resultado observado](docs/ensaio.md).

Banco SQLite data/kise.db. KISE_DB pode alterar o caminho no ambiente de todos os processos. Para backup, rode python -m scripts.maintenance backup com a venv ativa. O comando gera uma cópia verificada ao lado do banco. Para restaurar, desligue o servidor, preserve o banco atual e copie o backup para o caminho configurado. Nunca rode duas instâncias no mesmo banco. A migração 001 guarda estado por experimento e eventos por passo, com UTC e tempo virtual. O JSON completo é montado em memória. Monitore espaço e tamanho das exportações.

GET /api/health indica disponibilidade, GET /api/state retorna o estado e GET /api/export/{id} exporta o histórico. A interface envia POST /api/{ação}/{id_atual} com X-Kise local. Iniciar usa start e os parâmetros JSON, com id 0 para banco vazio. pause, resume e stop não recebem corpo. Estado obsoleto ou transição inválida retorna 409. Não há conector ou endpoint de ordens externas.

## Datasets locais

O painel aceita CSV local UTF-8 na seção **Datasets**. O arquivo é identificado por SHA-256, gravado em `data/datasets/` sem substituição e registrado em SQLite. Arquivos em quarentena não recebem observações. Reimportar o mesmo conteúdo retorna o mesmo `dataset_id` sem duplicidade.

GET `/api/datasets` lista os manifestos. GET `/api/datasets/{dataset_id}` fornece o manifesto e uma prévia de observações. POST `/api/datasets/import` recebe JSON local com `filename`, `content_base64` e os metadados de procedência. Dados históricos autorizados exigem referência da fonte e direitos de uso.

O importador valida UTF-8, colunas e linhas, timestamps crescentes e únicos,
cadência constante, preços OHLC positivos e coerentes e correspondência entre
metadados e registros. Arquivos vazios ou inválidos ficam em quarentena e não
geram observações. Os metadados de fonte, referência e direitos são declarações
fornecidas pelo usuário; o laboratório não consegue verificar a origem, a
autorização ou a licença do arquivo. Séries rotuladas como sintéticas não podem
ser importadas como históricas. No painel, escolha um dataset aprovado; os
períodos de treino, validação e holdout são sugeridos a partir do intervalo
disponível e podem ser ajustados. A consulta do experimento mostra proveniência,
contagem, cobertura calculada pela cadência e o relatório JSON integral.

## Jobs offline

POST `/api/jobs` inicia um experimento persistido em segundo plano. GET `/api/jobs` lista estado, progresso e resultado. POST `/api/jobs/{job_id}/cancel` solicita cancelamento sem apagar trabalho já persistido; repetir a mesma configuração retorna o mesmo job. Jobs que estavam em execução ao reiniciar o processo são registrados como falhos por interrupção, sem alegar que a análise foi concluída. A conclusão de um job não comprova uma hipótese.

## Avaliação retrospectiva

O catálogo versionado mantém cinco hipóteses experimentais inspiradas nas regras Alpha, Beta, Gamma, Delta e Omega; todas aparecem como **não validadas**. Para a hipótese escolhida, o relatório compara previsões retrospectivas de retornos close-to-close com referências de retorno zero e média do treino. Inclui contagens, MAE, RMSE, viés, acurácia direcional, intervalos aproximados de 95% para o viés e resultados sem melhoria frente às referências. O intervalo assume erros independentes e pode subestimar incerteza com dependência serial. Mesmo um erro menor não valida uma hipótese nem representa recomendação, entrada ou execução. O saldo fictício do simulador permanece separado desses experimentos. Cada relatório congela hipótese/versão, método, períodos, configuração e hash/procedência declarada do arquivo; a autorização da fonte não é verificada independentemente.

## Auxiliar de pesquisa opcional

O laboratório funciona sem IA. Para habilitar assistência textual, configure `KISE_LOCAL_LLM_URL` e `KISE_LOCAL_LLM_MODEL` no ambiente do processo. O endpoint deve ser HTTP em loopback e usar `/api/chat` compatível com Ollama; exemplo em [.env.example](.env.example). O painel distingue auxiliar desativado, modelo disponível, modelo ausente e serviço indisponível. Nenhuma chave ou autenticação é usada e chamadas para hosts externos são recusadas. O auxiliar pode resumir texto fornecido, estruturar hipóteses e comentar relatórios persistidos; a saída é não autoritativa, não altera os cálculos e não pode ser usada como sinal ou recomendação operacional. Falha do modelo é informada sem fallback silencioso. Os testes cobrem um serviço HTTP local simulado; um modelo real não foi instalado nem testado.

## Implantação

O produto permanece local. Não há configuração de cloud nem automação de deploy nesta fase. Antes de qualquer proposta de hospedagem, revise [a lista de prontidão](docs/deployment-readiness.md), confirme autorização e orçamento e solicite aprovação específica. Nenhum recurso foi provisionado.

[Investigação](docs/integrations/iq-option.md) · [ADR](docs/adr/001-local.md) · [Validação e pendências](docs/entrega.md) · [Segurança](SECURITY.md)
