# Resultados da validação com telemetria

> Gerado por `python -m validation.report`. Não edite à mão: as conclusões estão no [README](README.md).

Volta da pole de 2025 contra dois veículos do projeto, cada um no traçado otimizado para ele, em 11 pistas:
"Fórmula (alto grip)" e "Fórmula 1 2025", esta calibrada com estas mesmas voltas. O erro em pistas fora do ajuste está em
[calibracao.md](calibracao.md). Diferença positiva: o modelo é mais lento. Acelerações em m/s².

## Tempo de volta

| Pista | Pole (s) | Alto grip (s) | Diferença | F1 2025 (s) | Diferença |
| --- | ---: | ---: | ---: | ---: | ---: |
| Austin | 92,51 | 95,25 | +3,0% | 91,43 | −1,2% |
| Budapest | 75,37 | 80,39 | +6,7% | 76,35 | +1,3% |
| Mexico City | 75,59 | 77,46 | +2,5% | 74,19 | −1,9% |
| Montreal | 70,90 | 75,31 | +6,2% | 73,74 | +4,0% |
| Monza | 78,79 | 84,38 | +7,1% | 79,85 | +1,3% |
| Sakhir | 89,84 | 90,26 | +0,5% | 87,39 | −2,7% |
| Sao Paulo | 69,51 | 71,23 | +2,5% | 67,91 | −2,3% |
| Silverstone | 84,89 | 88,57 | +4,3% | 83,13 | −2,1% |
| Spa | 100,56 | 106,92 | +6,3% | 101,61 | +1,0% |
| Spielberg | 63,97 | 68,99 | +7,8% | 65,90 | +3,0% |
| Suzuka | 86,98 | 90,72 | +4,3% | 85,62 | −1,6% |
| **Média** |  |  | +4,7% |  | −0,1% |
| **Erro médio, sem sinal** |  |  | 4,7% |  | 2,0% |

## Velocidade nas curvas

| Curvas | Quantidade | Alto grip | F1 2025 | Grip real estimado | Grip da F1 2025 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lentas (até 100 km/h) | 22 | −10,2% | +0,4% | 21,1 | 20,9 |
| Médias (100–150 km/h) | 27 | −14,0% | −2,8% | 25,8 | 25,1 |
| Rápidas (150–200 km/h) | 15 | −17,5% | −2,8% | 35,3 | 33,8 |
| Muito rápidas (acima de 200 km/h) | 9 | −14,9% | +7,6% | 39,4 | 41,5 |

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
