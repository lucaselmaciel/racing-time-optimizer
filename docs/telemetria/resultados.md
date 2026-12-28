# Resultados da validação com telemetria

> Gerado por `python -m validation.report`. Não edite à mão: as conclusões estão no [README](README.md).

Volta da pole de 2025 contra dois veículos do projeto, cada um no traçado otimizado para ele, em 11 pistas:
"Fórmula (alto grip)" e "Fórmula 1 2025", esta calibrada com estas mesmas voltas. O erro em pistas fora do ajuste está em
[calibracao.md](calibracao.md). Diferença positiva: o modelo é mais lento. Acelerações em m/s².

## Tempo de volta

| Pista | Pole (s) | Alto grip (s) | Diferença | F1 2025 (s) | Diferença |
| --- | ---: | ---: | ---: | ---: | ---: |
| Austin | 92,51 | 96,08 | +3,9% | 91,45 | −1,1% |
| Budapest | 75,37 | 81,40 | +8,0% | 76,49 | +1,5% |
| Mexico City | 75,59 | 78,45 | +3,8% | 73,91 | −2,2% |
| Montreal | 70,90 | 76,30 | +7,6% | 72,81 | +2,7% |
| Monza | 78,79 | 85,35 | +8,3% | 79,96 | +1,5% |
| Sakhir | 89,84 | 90,80 | +1,1% | 87,52 | −2,6% |
| Sao Paulo | 69,51 | 71,74 | +3,2% | 68,02 | −2,1% |
| Silverstone | 84,89 | 89,08 | +4,9% | 83,84 | −1,2% |
| Spa | 100,56 | 108,05 | +7,4% | 101,64 | +1,1% |
| Spielberg | 63,97 | 69,58 | +8,8% | 66,25 | +3,6% |
| Suzuka | 86,98 | 91,65 | +5,4% | 86,07 | −1,0% |
| **Média** |  |  | +5,7% |  | −0,0% |
| **Erro médio, sem sinal** |  |  | 5,7% |  | 1,9% |

## Tempo por setor

| Pista | Setor 1 da pole (s) | F1 2025 | Setor 2 da pole (s) | F1 2025 | Setor 3 da pole (s) | F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Austin | 24,91 | −1,7% | 37,41 | −1,3% | 30,19 | −0,4% |
| Budapest | 27,54 | +1,8% | 26,45 | +1,9% | 21,38 | +0,6% |
| Mexico City | 26,92 | +3,0% | 29,11 | −6,7% | 19,56 | −2,7% |
| Montreal | 19,78 | +0,4% | 22,28 | +5,3% | 28,84 | +2,3% |
| Monza | 26,26 | +2,3% | 26,48 | +2,7% | 26,05 | −0,5% |
| Sakhir | 28,78 | −1,9% | 38,57 | −3,1% | 22,48 | −2,5% |
| Sao Paulo | 18,04 | −0,7% | 35,53 | −3,4% | 15,94 | −0,9% |
| Silverstone | 27,49 | +0,2% | 33,97 | −0,7% | 23,43 | −3,6% |
| Spa | 30,00 | +1,3% | 42,58 | +2,6% | 27,98 | −1,5% |
| Spielberg | 16,29 | +4,2% | 28,44 | +3,2% | 19,25 | +3,6% |
| Suzuka | 30,39 | +0,3% | 39,35 | −0,6% | 17,24 | −4,4% |
| **Erro médio, sem sinal** |  | 1,6% |  | 2,9% |  | 2,1% |

Setores oficiais da F1. A posição das divisas vem da telemetria (`python -m validation.sectors`) e tem erro de uns 10 m,
o que desloca cerca de 0,15 s de um setor para o vizinho.

## Velocidade nas curvas

| Curvas | Quantidade | Alto grip | F1 2025 | Grip real estimado | Grip da F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lentas (até 100 km/h) | 22 | −11,5% | +3,1% | 20,8 | 21,5 |
| Médias (100–150 km/h) | 27 | −15,0% | −0,5% | 25,2 | 25,2 |
| Rápidas (150–200 km/h) | 15 | −19,9% | −4,4% | 34,5 | 32,9 |
| Muito rápidas (acima de 200 km/h) | 9 | −18,2% | +2,3% | 39,6 | 39,8 |

Mediana de cada grupo. O grip real é estimado pela velocidade mínima, supondo o mesmo raio de curva do modelo.

![Velocidade mínima em cada curva, real e modelo](curvas.svg)

![Velocidade ao longo da volta em Suzuka, real e modelo](velocidade.svg)

## Freada e aceleração

| Velocidade (km/h) | Freada real | Alto grip | F1 2025 | Aceleração real | Alto grip | F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100–140 | 19,2 | 27,7 | 26,0 | – | 16,0 | 14,6 |
| 140–180 | 32,6 | 33,6 | 31,6 | – | 13,5 | 11,8 |
| 180–220 | 39,7 | 41,2 | 38,9 | 8,8 | 9,2 | 8,4 |
| 220–260 | 44,7 | 50,5 | 44,4 | 5,4 | 5,8 | 5,7 |
| 260–300 | 45,0 | 61,5 | 45,5 | 3,1 | 2,7 | 3,3 |
| 300–340 | 46,3 | 74,2 | 46,8 | 1,2 | 0,0 | 1,1 |

Freada: percentil 95. Aceleração: mediana com o acelerador cravado, com e sem DRS. As duas já descontam subidas e
descidas.

## Pistas fora da comparação

- Catalunya: a volta real passa 37 m da borda do mapa
- Melbourne: a volta real passa 24 m da borda do mapa
- Shanghai: a volta real passa 9 m da borda do mapa
- Yas Marina: a volta real passa 48 m da borda do mapa
- Zandvoort: a volta real passa 13 m da borda do mapa
