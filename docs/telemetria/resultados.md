# Resultados da validação com telemetria

> Gerado por `python -m validation.report`. Não edite à mão: as conclusões estão no [README](README.md).

Volta da pole de 2025 contra o veículo "Fórmula (alto grip)" no traçado otimizado, em 11 pistas.
Diferença positiva: o modelo é mais lento. Acelerações em m/s².

## Tempo de volta

| Pista | Pole (s) | Modelo (s) | Diferença | Só com o grip corrigido |
| --- | ---: | ---: | ---: | ---: |
| Austin | 92,51 | 96,34 | +4,1% | −2,6% |
| Budapest | 75,37 | 80,67 | +7,0% | −0,9% |
| Mexico City | 75,59 | 77,99 | +3,2% | −3,3% |
| Montreal | 70,90 | 75,63 | +6,7% | +1,8% |
| Monza | 78,79 | 84,64 | +7,4% | +0,8% |
| Sakhir | 89,84 | 91,12 | +1,4% | −4,7% |
| Sao Paulo | 69,51 | 71,43 | +2,8% | −4,2% |
| Silverstone | 84,89 | 89,27 | +5,2% | −2,0% |
| Spa | 100,56 | 107,50 | +6,9% | +1,2% |
| Spielberg | 63,97 | 69,15 | +8,1% | +1,8% |
| Suzuka | 86,98 | 91,26 | +4,9% | −1,9% |
| **Erro médio, sem sinal** |  |  | 5,2% | 2,3% |

Na última coluna, só o grip em curva muda. Para cada pista ele é ajustado com as curvas das outras, nunca com as dela.
Com todas juntas, o ajuste dá a_lat = 19,1 + 6,70·v²/1000; o modelo usa
17,0 + 4,95·v²/1000.

## Curvas

| Curvas | Quantidade | Velocidade do modelo | Grip real estimado | Grip do modelo |
| --- | ---: | ---: | ---: | ---: |
| Lentas (até 100 km/h) | 22 | −3,1% | 21,3 | 19,5 |
| Médias (100–150 km/h) | 27 | −12,7% | 27,0 | 22,6 |
| Rápidas (150–200 km/h) | 15 | −15,3% | 37,2 | 29,1 |
| Muito rápidas (acima de 200 km/h) | 9 | −18,9% | 43,5 | 35,0 |

Mediana de cada grupo. O grip real é estimado pela velocidade mínima, supondo o mesmo raio de curva do modelo.

![Velocidade mínima em cada curva, real e modelo](curvas.svg)

![Velocidade ao longo da volta em Suzuka, real e modelo](velocidade.svg)

## Freada e aceleração

| Velocidade (km/h) | Freada real | Freada modelo | Aceleração real | Aceleração real com DRS | Aceleração modelo |
| --- | ---: | ---: | ---: | ---: | ---: |
| 100–140 | 19,2 | 27,7 | – | – | 16,0 |
| 140–180 | 32,6 | 33,6 | – | – | 13,5 |
| 180–220 | 39,7 | 41,2 | 8,6 | 10,5 | 9,2 |
| 220–260 | 44,7 | 50,5 | 5,2 | 6,7 | 5,8 |
| 260–300 | 45,0 | 61,5 | 2,6 | 3,8 | 2,7 |
| 300–340 | 46,3 | 74,2 | 0,8 | 1,5 | 0,0 |

Freada: percentil 95. Aceleração: mediana com o acelerador cravado. As duas já descontam subidas e descidas.

## Pistas fora da comparação

- Catalunya: a volta real passa 37 m da borda do mapa
- Melbourne: a volta real passa 24 m da borda do mapa
- Shanghai: a volta real passa 9 m da borda do mapa
- Yas Marina: a volta real passa 48 m da borda do mapa
- Zandvoort: a volta real passa 13 m da borda do mapa
