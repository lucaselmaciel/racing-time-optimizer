# Resultados da validação com telemetria

> Gerado por `python -m validation.report`. Não edite à mão: as conclusões estão no [README](README.md).

Volta da pole de 2025 contra dois veículos do projeto, cada um no traçado otimizado para ele, em 11 pistas:
"Fórmula (alto grip)" e "Fórmula 1 2025", esta calibrada com estas mesmas voltas. O erro em pistas fora do ajuste está em
[calibracao.md](calibracao.md). Diferença positiva: o modelo é mais lento. Acelerações em m/s².

## Tempo de volta

| Pista | Pole (s) | Alto grip (s) | Diferença | F1 2025 (s) | Diferença |
| --- | ---: | ---: | ---: | ---: | ---: |
| Austin | 92,51 | 96,34 | +4,1% | 92,95 | +0,5% |
| Budapest | 75,37 | 80,67 | +7,0% | 76,90 | +2,0% |
| Mexico City | 75,59 | 77,99 | +3,2% | 75,84 | +0,3% |
| Montreal | 70,90 | 75,63 | +6,7% | 74,12 | +4,5% |
| Monza | 78,79 | 84,64 | +7,4% | 80,19 | +1,8% |
| Sakhir | 89,84 | 91,12 | +1,4% | 88,04 | −2,0% |
| Sao Paulo | 69,51 | 71,43 | +2,8% | 68,20 | −1,9% |
| Silverstone | 84,89 | 89,27 | +5,2% | 83,72 | −1,4% |
| Spa | 100,56 | 107,50 | +6,9% | 102,13 | +1,6% |
| Spielberg | 63,97 | 69,15 | +8,1% | 66,68 | +4,2% |
| Suzuka | 86,98 | 91,26 | +4,9% | 87,17 | +0,2% |
| **Média** |  |  | +5,2% |  | +0,9% |
| **Erro médio, sem sinal** |  |  | 5,2% |  | 1,9% |

## Velocidade nas curvas

| Curvas | Quantidade | Alto grip | F1 2025 | Grip real estimado | Grip da F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lentas (até 100 km/h) | 22 | −3,1% | +4,0% | 19,9 | 20,9 |
| Médias (100–150 km/h) | 27 | −12,7% | −1,4% | 25,4 | 25,1 |
| Rápidas (150–200 km/h) | 15 | −15,3% | −2,5% | 36,5 | 33,8 |
| Muito rápidas (acima de 200 km/h) | 9 | −18,9% | +6,2% | 40,7 | 41,5 |

Mediana de cada grupo. O grip real é estimado pela velocidade mínima, supondo o mesmo raio de curva do modelo.

![Velocidade mínima em cada curva, real e modelo](curvas.svg)

![Velocidade ao longo da volta em Suzuka, real e modelo](velocidade.svg)

## Freada e aceleração

| Velocidade (km/h) | Freada real | Alto grip | F1 2025 | Aceleração real | Alto grip | F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100–140 | 19,2 | 27,7 | 25,0 | – | 16,0 | 14,7 |
| 140–180 | 32,6 | 33,6 | 31,1 | – | 13,5 | 11,8 |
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
