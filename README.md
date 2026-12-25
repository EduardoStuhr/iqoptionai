# Kise Trader AI

[Abrir versão web no Cloudflare](https://kise-trader-ai.transjap-controle.workers.dev) · [Operação e limites da versão web](docs/cloudflare.md)

Fundação local para pesquisa com preços sintéticos. Requer Python 3.12 de 64 bits e internet apenas para instalar dependências. Não pede conta ou senha.

A integração com IQ Option permanece bloqueada e não foi implementada. MCP, agentes especializados completos e validação científica avançada estão pendentes. O ensaio sintético inicial teve prejuízo nas seis carteiras, conforme o relatório preservado em docs/ensaio.md.

O indicador online identifica o servidor do Kise que respondeu a `/api/state`. O gráfico usa preços sintéticos. Nenhum modo atual lê o aplicativo ou envia operações à conta demo. [Fontes e critérios de conexão](docs/integrations/iq-option.md#revisão-da-conta-demo-e-de-blitz).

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

[Configuração inicial](configs/default.json) para banco vazio. Ao iniciar de novo pelo painel, os últimos parâmetros ficam pré-selecionados. Um ativo por ensaio. EUR/USD OTC e USD/BRL OTC são rótulos de séries geradas localmente. Os primeiros 360 segundos aquecem os indicadores. Alta ou baixa correta rende 85% do valor, erro perde a entrada e empate devolve o valor integral. O saldo é liquidado no vencimento. A exposição é limitada a uma entrada por carteira. Dia virtual de 86.400 passos contado desde o começo. As perdas diária e total usam 2% e 5% da banca inicial como orçamentos, medidos contra saldo de início do dia e saldo inicial, respectivamente. Drawdown mede queda desde o pico e pode ultrapassar a perda diária. Quando todas as carteiras atingem a meta ou ficam bloqueadas o ensaio termina.

Alpha segue média móvel, Beta inverte o sinal, Gamma usa vizinhos históricos com alvo de um segundo, Delta observa rompimentos e Omega combina tendência e impulso. Controle usa sorteio reproduzível em carteira à parte. São regras experimentais sem treinamento validado para Blitz. US$ 60.000 agregam seis carteiras de US$ 10.000. Os totais incluem o controle. A série não replica a distribuição OTC.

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

[Investigação](docs/integrations/iq-option.md) · [ADR](docs/adr/001-local.md) · [Validação e pendências](docs/entrega.md) · [Segurança](SECURITY.md)
