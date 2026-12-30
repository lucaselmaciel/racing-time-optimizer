# Desgaste dos pneus e paradas

> Gerado por `python -m validation.race`. Não edite à mão: as conclusões estão no [README](README.md).

Medido nas 45 corridas secas de F1 de 2023 a 2025 nas pistas do projeto. O desgaste é quanto a volta fica mais lenta a cada
volta que o pneu dá, em segundos.

## Dá para prever a estratégia?

| Critério, fixado antes de medir | Limite | Resultado | Passou |
| --- | --- | --- | ---: |
| Tempo perdido na parada: diferença entre anos, na mesma pista | até 1,5 s | 0,65 s | sim |
| Desgaste previsto pelos outros dois anos: erro em 20 voltas | até 0,5 s | 0,33 s | sim |
| Ganho por volta com o combustível: diferença para o modelo | até 30% | 34% | **não** |
| Número de paradas, com os números de outros anos | 70% de acerto, e mais que um chute fixo | 60%; dizer sempre 2, 58% | **não** |

Com o desgaste medido na própria corrida, a conta acerta o número de paradas em 73% delas. O que não se sabe antes é o
desgaste. Por isso, a aplicação não prevê a estratégia: a pessoa escolhe o desgaste, e os valores abaixo são só referência.

## Pista por pista

| Pista | Desgaste em 2023 | Desgaste em 2024 | Desgaste em 2025 | Tempo perdido na parada | Paradas mais comuns entre os dez primeiros |
| --- | ---: | ---: | ---: | ---: | ---: |
| Austin | 0,076 | 0,033 | 0,047 | 21,3 s | 2023: 2; 2024: 1; 2025: 1 |
| Budapest | 0,059 | 0,075 | 0,050 | 21,1 s | 2023: 2; 2024: 2; 2025: 1 |
| Catalunya | 0,051 | 0,082 | 0,072 | 22,9 s | 2023: 2; 2024: 2; 2025: 3 |
| Imola |  | 0,050 | 0,055 | 28,1 s | 2024: 1; 2025: 2 |
| Melbourne | 0,045 | 0,046 |  | 20,5 s | 2023: 0; 2024: 2 |
| Mexico City | 0,047 | 0,036 | 0,055 | 22,5 s | 2023: 1; 2024: 1; 2025: 1 ou 2 |
| Miami | 0,022 | 0,024 | 0,026 | 20,5 s | 2023: 1; 2024: 1; 2025: 1 |
| Montreal | 0,024 |  | 0,023 | 19,6 s | 2023: 2; 2025: 2 |
| Monza | 0,059 | 0,051 | 0,019 | 25,4 s | 2023: 1; 2024: 2; 2025: 1 |
| Sakhir | 0,123 | 0,111 | 0,122 | 23,8 s | 2023: 2; 2024: 2; 2025: 2 |
| Sao Paulo | 0,058 |  | 0,056 | 22,2 s | 2023: 2; 2025: 2 |
| Shanghai |  | 0,120 | 0,034 | 23,0 s | 2024: 2; 2025: 1 |
| Silverstone | 0,019 |  |  | 20,2 s | 2023: 1 |
| Spa | 0,160 | 0,064 |  | 18,4 s | 2023: 2; 2024: 2 |
| Spielberg | 0,061 | 0,067 | 0,052 | 21,2 s | 2023: 2; 2024: 2; 2025: 2 |
| Suzuka | 0,113 | 0,117 | 0,038 | 22,8 s | 2023: 2; 2024: 2; 2025: 1 |
| Yas Marina | 0,062 | 0,056 | 0,051 | 22,7 s | 2023: 2; 2024: 1; 2025: 1 |
| Zandvoort |  | 0,041 | 0,041 | 20,7 s | 2024: 1; 2025: 2 |

Faltam as corridas com chuva e as que não aconteceram.

- **Como o desgaste é separado do combustível:** numa mesma volta, uns carros têm pneu novo e outros, velho. Cada carro tem o próprio
  ritmo, e cada tipo de pneu, a própria vantagem. O desgaste é a média dos tipos usados.
- **O que fica de fora:** a largada, o safety car, a bandeira vermelha e as voltas de trânsito ou de erro, 1,2% mais lentas que as vizinhas.
- **As paradas** não contam as trocas feitas com a corrida parada.
