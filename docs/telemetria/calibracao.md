# Calibração da "Fórmula 1 2025"

> Gerado por `python -m validation.calibrate`. Não edite à mão.

Ajuste às voltas da pole de 2025 em 11 pistas. São valores efetivos, que fazem o modelo andar como o carro, e não
a ficha técnica dele: potência e arrasto, por exemplo, saem do mesmo ajuste e compensam um ao outro.

| Parâmetro | Valor | De onde vem |
| --- | ---: | --- |
| Massa | 808 kg | fixada: 800 kg do regulamento mais o combustível de uma volta |
| Potência | 478 kW | aceleração cravada acima de 180 km/h |
| Cd·A | 0,87 m² | junto com a potência; média da volta, com e sem DRS |
| Aceleração máxima | 11,5 m/s² | saída de curva entre 80 e 140 km/h |
| Frenagem máxima | 18,6 m/s² | freadas entre 140 e 220 km/h |
| Teto de freada | 41,2 m/s² | freadas acima de 220 km/h |
| Grip lateral | 18,6 m/s² | velocidade mínima nas curvas |
| Cl·A | 4,06 m² | junto com o grip lateral |
| Largura | 2,0 m | fixada: máximo do regulamento |
| Uso da zebra | 1,0 m | fixado: meio carro, só onde há zebra |
| Rolamento | 0,012 | o mesmo dos outros veículos |
| Velocidade máxima | 360 km/h | acima da medida: quem limita é o arrasto |

## Erro no tempo de volta

| Pista | Dentro do ajuste | Fora do ajuste |
| --- | ---: | ---: |
| Austin | −1,1% | −1,3% |
| Budapest | +1,4% | +1,9% |
| Mexico City | −2,2% | −2,4% |
| Montreal | +2,7% | +3,7% |
| Monza | +1,5% | +1,1% |
| Sakhir | −2,5% | −2,9% |
| Sao Paulo | −2,1% | −2,4% |
| Silverstone | −1,2% | −1,9% |
| Spa | +1,1% | +1,2% |
| Spielberg | +3,6% | +3,9% |
| Suzuka | −1,0% | −1,1% |
| **Média** | +0,0% | −0,0% |
| **Erro médio, sem sinal** | 1,9% | 2,2% |

Fora do ajuste: o carro é calibrado de novo sem aquela pista e só então testado nela. É o erro a esperar numa pista
nova. Positivo: o modelo é mais lento que a pole.
