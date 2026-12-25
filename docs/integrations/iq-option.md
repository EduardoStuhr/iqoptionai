# Fase 0 · Acesso à IQ Option

Decisão de liberação — bloqueado. Pesquisa documental pública, sem login, instalação da biblioteca, teste com credenciais ou inspeção de tráfego privado. A região e a entidade contratante do titular não foram confirmadas.

## Evidências e limites

- A [página oficial](https://iqoption.com/en) aponta para [Historical Quotes](https://iqoption.com/en/quotes) e [Demo trading](https://iqoption.com/en/demo-trading). A oferta para usuários não comprova licença de captura, granularidade de ticks, histórico OTC, feed em tempo real ou permissão de execução por software.
- [Termos](https://iqoption.com/en/terms-and-conditions) e [FAQ](https://iqoption.com/en/faq) devolveram apenas a estrutura da aplicação na leitura HTTP. A referência alternativa [terms-reg](https://iqoption.com/lp/regulation/terms-reg/) retornou Not Found. Não foi possível verificar cláusulas de automação aplicáveis. Nas fontes examinadas não se confirmou API pública documentada, WebSocket autorizado, escopos exclusivos de treino, SLA ou cotas. Isso deixa a autorização indeterminada.
- [iqoptionapi](https://github.com/iqoptionapi/iqoptionapi) declara manutenção comunitária. O README menciona Python 3.7 e websocket-client 0.56. [Metadados GitHub](https://api.github.com/repos/iqoptionapi/iqoptionapi) indicaram push em 12/08/2024. O [homônimo no PyPI](https://pypi.org/pypi/iqoptionapi/json) indicou 0.5 de 2016. Não presumir equivalência. A [documentação](https://iqoptionapi.github.io/iqoptionapi/en/) descreve login e [candles históricos e contínuos](https://iqoptionapi.github.io/iqoptionapi/en/candle/candle/). Compatibilidade com Python 3.12, autenticação vigente, USD/BRL OTC, EUR/USD OTC, Blitz 30 s e demo não validada. Risco de expor senha, cookie e segundo fator. Não instalar.
- [Registro MCP](https://registry.modelcontextprotocol.io/v0/servers?search=iqoption) retornou zero itens nessa busca. Busca limitada ao termo e registro. Um servidor MCP não concede permissões sobre a corretora.

## Alternativas

Estimativas qualitativas, sem benchmark. Custo inclui operação e manutenção.

|Opção|Latência / confiança|Manutenção / custo|Segurança e permissão|
|---|---|---|---|
|API oficial se disponível|a medir / depende do SLA|média / tarifa desconhecida|exigir token restrito e contrato|
|Biblioteca comunitária|variável / baixa|alta / suporte próprio|sessão sensível, autorização incerta|
|Visão no desktop|alta / OCR falível|alta / máquina dedicada|pode confundir conta, exigir anuência|
|Navegador automatizado|variável / DOM instável|alta / testes frequentes|sessão autenticada, exigir autorização|
|Importação de arquivo licenciado|em lote / depende da procedência|média / licença variável|verificar direitos, timestamps e lacunas|
|MCP próprio local|baixa esperada / depende da API local|média / sem provedor obrigatório|futuro, começar por leitura com escopos|
|Simulação independente|local / reproduzível|baixa / CPU local|sem credenciais, liberada para testes|

Antes de liberar qualquer conector, solicitar ao suporte documentação e autorização por escrito para região, automação, captura, retenção e limites. Exigir isolamento técnico de conta demo, validar por sessão identidade do ambiente, ativos, relógio, payout, vencimentos, reconexão e limites em sandbox. Se faltar confirmação, manter bloqueio. Nunca contornar MFA ou CAPTCHA. Não inferir preços OTC de forex público. US$ 11.542,32 é referência relatada, sem sincronização.
