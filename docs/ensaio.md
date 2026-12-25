# Ensaio funcional com dados sintéticos

Semente 42, 27871 segundos virtuais. Estado FINISHED. Sem conexão externa.

|Carteira|Encerradas|Acerto|Resultado US$|Média US$/op.|Drawdown máximo|Saída|
|---|---:|---:|---:|---:|---:|---|
|Alpha|121|45.45%|-192.50|-1.591|2.50%|Limite de perda|
|Beta|929|52.85%|-196.50|-0.212|3.91%|Limite de perda|
|Gamma|140|46.43%|-197.50|-1.411|1.98%|Limite de perda|
|Delta|135|45.93%|-193.00|-1.430|2.27%|Limite de perda|
|Omega|65|36.92%|-196.00|-3.015|2.70%|Limite de perda|
|Controle|34|23.53%|-192.00|-5.647|1.92%|Limite de perda|

Execução acelerada do motor em memória com configs/default.json. Acerto usa todas as operações encerradas. A regra de risco bloqueia a próxima entrada se a perda integral excederia o limite. O encerramento pode ocorrer antes da meta de coleta. Os preços são artificiais. O ensaio verifica o software e não permite estimar desempenho em mercado real.
