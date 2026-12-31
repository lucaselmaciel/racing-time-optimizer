# Asa ideal de cada pista

> Gerado por `python -m validation.wings`. Não edite à mão: as conclusões estão no [README](README.md).

A aplicação testa asas de 88% a 120% do downforce do carro, cada uma no traçado otimizado para ela, e mostra qual dá a
melhor volta. Aqui, a asa ideal da "Fórmula 1 2025" é comparada com o que as equipes fizeram em 2025.

## A ordem das pistas está certa?

| Comparação | Pistas | Correlação de ordem |
| --- | ---: | ---: |
| Com o arrasto medido das equipes | 14 | 0,72 |
| Com a nota de downforce da Pirelli | 14 | 0,76 |
| Com a nota da Pirelli, em todas as pistas de 2025 do projeto | 18 | 0,77 |

1 é a mesma ordem; 0, nenhuma relação. Uma ordem ao acaso teria 0,4% de chance de ficar tão perto, para mais ou para
menos, do arrasto medido.

## Pista por pista

| Pista | Downforce ideal | Arrasto ideal | Arrasto das equipes | Nota da Pirelli | Ganho na volta |
| --- | ---: | ---: | ---: | ---: | ---: |
| Monza | −6,0% | −10,9% | −20,7% | 1 | 0,20 s |
| Spa | −6,0% | −10,9% | −9,8% | 2 | 0,32 s |
| Montreal | −4,0% | −7,9% | +2,1% | 1 | 0,05 s |
| Miami | −3,0% | −6,1% | −12,9% | 3 | 0,06 s |
| Silverstone | −3,0% | −6,1% | −8,0% | 4 | 0,05 s |
| Yas Marina | −2,0% | −4,3% |  | 3 | 0,02 s |
| Melbourne | −1,0% | −2,3% |  | 3 | 0,01 s |
| Sakhir | −1,0% | −2,3% | +1,2% | 3 | 0,00 s |
| Shanghai | −1,0% | −2,3% |  | 3 | 0,01 s |
| Catalunya | +0,0% | +0,0% | +8,7% | 4 | 0,00 s |
| Imola | +0,0% | +0,0% | −0,3% | 3 | 0,00 s |
| Sao Paulo | +1,0% | +2,4% | +5,4% | 4 | 0,00 s |
| Suzuka | +1,0% | +2,4% | +4,0% | 4 | 0,00 s |
| Mexico City | +2,0% | +5,0% | +12,2% | 5 | 0,02 s |
| Spielberg | +3,0% | +7,7% | −0,6% | 3 | 0,03 s |
| Austin | +4,0% | +10,5% | +3,9% | 4 | 0,06 s |
| Zandvoort | +7,0% | +20,0% |  | 4 | 0,27 s |
| Budapest | +8,0% | +23,5% | +14,7% | 5 | 0,34 s |

Os valores ideais são em relação ao carro calibrado, e o arrasto das equipes, à média das 14 pistas.

- **Arrasto das equipes:** Cd·A com o DRS fechado, pela aceleração em reta na melhor volta de cada equipe na classificação.
  Medido com metade das equipes e com a outra metade, dá quase a mesma ordem (correlação de 0,97).
- **O que foi ajustado:** só dois números para todas as pistas, custo de 0,52 m² de arrasto por m² de downforce e
  saturação de 3,4. O primeiro faz a asa do carro ser a ideal na média das 11 pistas com mapa da TUM; o segundo, o arrasto
  variar entre elas tanto quanto nas equipes. A ordem não entra no ajuste. `engine/wing.py` usa 0,52 e 3,5.
