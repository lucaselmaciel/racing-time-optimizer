# Resultados da validação com telemetria

> Gerado por `python -m validation.report`. Não edite à mão: as conclusões estão no [README](README.md).

Volta da pole de 2025 contra dois veículos do projeto, cada um no traçado otimizado para ele, em 11 pistas:
"Fórmula (alto grip)" e "Fórmula 1 2025", esta calibrada com estas mesmas voltas. O erro em pistas fora do ajuste está em
[calibracao.md](calibracao.md). Diferença positiva: o modelo é mais lento. Acelerações em m/s².

## Tempo de volta

| Pista | Pole (s) | Alto grip (s) | Diferença | F1 2025 (s) | Diferença |
| --- | ---: | ---: | ---: | ---: | ---: |
| Austin | 92,51 | 96,08 | +3,9% | 91,31 | −1,3% |
| Budapest | 75,37 | 81,40 | +8,0% | 76,38 | +1,3% |
| Mexico City | 75,59 | 78,45 | +3,8% | 74,46 | −1,5% |
| Montreal | 70,90 | 76,30 | +7,6% | 74,09 | +4,5% |
| Monza | 78,79 | 85,35 | +8,3% | 80,66 | +2,4% |
| Sakhir | 89,84 | 90,80 | +1,1% | 87,21 | −2,9% |
| Sao Paulo | 69,51 | 71,74 | +3,2% | 67,76 | −2,5% |
| Silverstone | 84,89 | 89,08 | +4,9% | 83,10 | −2,1% |
| Spa | 100,56 | 108,05 | +7,4% | 101,83 | +1,3% |
| Spielberg | 63,97 | 69,58 | +8,8% | 66,11 | +3,3% |
| Suzuka | 86,98 | 91,65 | +5,4% | 85,60 | −1,6% |
| **Média** |  |  | +5,7% |  | +0,1% |
| **Erro médio, sem sinal** |  |  | 5,7% |  | 2,2% |

## Velocidade nas curvas

| Curvas | Quantidade | Alto grip | F1 2025 | Grip real estimado | Grip da F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lentas (até 100 km/h) | 22 | −11,5% | +2,2% | 21,0 | 22,0 |
| Médias (100–150 km/h) | 27 | −15,0% | −1,7% | 26,7 | 26,1 |
| Rápidas (150–200 km/h) | 15 | −19,9% | −3,8% | 37,4 | 34,6 |
| Muito rápidas (acima de 200 km/h) | 9 | −18,2% | +5,0% | 40,4 | 42,1 |

Mediana de cada grupo. O grip real é estimado pela velocidade mínima, supondo o mesmo raio de curva do modelo.

![Velocidade mínima em cada curva, real e modelo](curvas.svg)

![Velocidade ao longo da volta em Suzuka, real e modelo](velocidade.svg)

## Freada e aceleração

| Velocidade (km/h) | Freada real | Alto grip | F1 2025 | Aceleração real | Alto grip | F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100–140 | 19,2 | 27,7 | 25,5 | – | 16,0 | 14,7 |
| 140–180 | 32,6 | 33,6 | 31,4 | – | 13,5 | 11,8 |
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
