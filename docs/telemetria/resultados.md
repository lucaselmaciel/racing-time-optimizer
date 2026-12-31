# Resultados da validação com telemetria

> Gerado por `python -m validation.report`. Não edite à mão: as conclusões estão no [README](README.md).

Volta da pole de 2025 contra dois veículos do projeto, cada um no traçado otimizado para ele, em 14 pistas:
"Fórmula (alto grip)" e "Fórmula 1 2025", esta calibrada com estas mesmas voltas, menos as de Catalunya, Imola e Miami, que
têm mapas feitos por este projeto. O erro em pistas fora do ajuste está em [calibracao.md](calibracao.md). Diferença
positiva: o modelo é mais lento. Acelerações em m/s².

## Tempo de volta

| Pista | Pole (s) | Alto grip (s) | Diferença | F1 2025 (s) | Diferença |
| --- | ---: | ---: | ---: | ---: | ---: |
| Austin | 92,51 | 96,17 | +4,0% | 91,47 | −1,1% |
| Budapest | 75,37 | 81,63 | +8,3% | 76,47 | +1,5% |
| Catalunya | 71,55 | 75,66 | +5,8% | 70,57 | −1,4% |
| Imola | 74,67 | 78,87 | +5,6% | 73,91 | −1,0% |
| Mexico City | 75,59 | 79,39 | +5,0% | 75,41 | −0,2% |
| Miami | 86,20 | 89,01 | +3,2% | 84,42 | −2,1% |
| Montreal | 70,90 | 76,30 | +7,6% | 72,77 | +2,6% |
| Monza | 78,79 | 85,33 | +8,3% | 80,20 | +1,8% |
| Sakhir | 89,84 | 90,80 | +1,1% | 87,44 | −2,7% |
| Sao Paulo | 69,51 | 72,13 | +3,8% | 68,49 | −1,5% |
| Silverstone | 84,89 | 89,09 | +4,9% | 84,04 | −1,0% |
| Spa | 100,56 | 108,17 | +7,6% | 101,99 | +1,4% |
| Spielberg | 63,97 | 69,81 | +9,1% | 66,73 | +4,3% |
| Suzuka | 86,98 | 91,68 | +5,4% | 86,06 | −1,1% |
| **Média** |  |  | +5,7% |  | −0,0% |
| **Erro médio, sem sinal** |  |  | 5,7% |  | 1,7% |

## Tempo por setor

| Pista | Setor 1 da pole (s) | F1 2025 | Setor 2 da pole (s) | F1 2025 | Setor 3 da pole (s) | F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Austin | 24,91 | −1,7% | 37,41 | −1,3% | 30,19 | −0,5% |
| Budapest | 27,54 | +1,9% | 26,45 | +1,7% | 21,38 | +0,7% |
| Catalunya | 21,26 | −2,6% | 28,58 | +0,9% | 21,71 | −3,1% |
| Imola | 23,68 | −2,5% | 25,75 | +0,5% | 25,25 | −1,2% |
| Mexico City | 26,92 | +2,1% | 29,11 | −2,5% | 19,56 | −0,1% |
| Miami | 28,25 | −2,7% | 33,08 | −3,0% | 24,88 | −0,2% |
| Montreal | 19,78 | +0,2% | 22,28 | +5,2% | 28,84 | +2,4% |
| Monza | 26,26 | +2,6% | 26,48 | +2,9% | 26,05 | −0,1% |
| Sakhir | 28,78 | −1,8% | 38,57 | −3,4% | 22,48 | −2,6% |
| Sao Paulo | 18,04 | −0,4% | 35,53 | −2,3% | 15,94 | −0,8% |
| Silverstone | 27,49 | +0,3% | 33,97 | −0,4% | 23,43 | −3,4% |
| Spa | 30,00 | +1,4% | 42,58 | +3,3% | 27,98 | −1,4% |
| Spielberg | 16,29 | +4,2% | 28,44 | +3,6% | 19,25 | +5,4% |
| Suzuka | 30,39 | +0,2% | 39,35 | −0,7% | 17,24 | −4,1% |
| **Erro médio, sem sinal** |  | 1,8% |  | 2,3% |  | 1,9% |

Setores oficiais da F1. A posição das divisas vem da telemetria (`python -m validation.sectors`) e tem erro de uns 10 m,
o que desloca cerca de 0,15 s de um setor para o vizinho. Na linha de chegada, o erro é de uns 25 m, ou 0,3 s.

## Velocidade nas curvas

| Curvas | Quantidade | Alto grip | F1 2025 | Grip real estimado | Grip da F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lentas (até 100 km/h) | 26 | −11,4% | +3,2% | 20,4 | 21,6 |
| Médias (100–150 km/h) | 37 | −16,3% | −0,8% | 25,7 | 25,1 |
| Rápidas (150–200 km/h) | 20 | −21,2% | −5,2% | 34,4 | 31,8 |
| Muito rápidas (acima de 200 km/h) | 10 | −19,5% | +2,1% | 39,9 | 39,9 |

Mediana de cada grupo. O grip real é estimado pela velocidade mínima, supondo o mesmo raio de curva do modelo.

![Velocidade mínima em cada curva, real e modelo](curvas.svg)

## Freada e aceleração

| Velocidade (km/h) | Freada real | Alto grip | F1 2025 | Aceleração real | Alto grip | F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100–140 | 18,6 | 27,7 | 26,5 | – | 16,0 | 14,6 |
| 140–180 | 31,9 | 33,6 | 32,3 | – | 13,5 | 11,9 |
| 180–220 | 40,4 | 41,2 | 39,8 | 8,8 | 9,2 | 8,4 |
| 220–260 | 44,9 | 50,5 | 44,4 | 5,4 | 5,8 | 5,6 |
| 260–300 | 45,5 | 61,5 | 45,6 | 2,9 | 2,7 | 3,1 |
| 300–340 | 45,2 | 74,2 | 47,0 | 1,2 | 0,0 | 0,8 |

Freada: percentil 95. Aceleração: mediana com o acelerador cravado, com e sem DRS. As duas já descontam subidas e
descidas. Os valores do modelo são os do nível do mar.

## Pistas fora da comparação

- Melbourne: a volta real passa 24 m da borda do mapa
- Shanghai: a volta real passa 9 m da borda do mapa
- Yas Marina: a volta real passa 48 m da borda do mapa
- Zandvoort: a volta real passa 13 m da borda do mapa
