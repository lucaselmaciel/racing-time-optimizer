# Calibração da "Fórmula 1 2025"

> Gerado por `python -m validation.calibrate`. Não edite à mão.

Ajuste às voltas da pole de 2025 em 11 pistas. São valores efetivos, que fazem o modelo andar como o carro, e não
a ficha técnica dele: potência e arrasto, por exemplo, saem do mesmo ajuste e compensam um ao outro.

| Parâmetro | Valor | De onde vem |
| --- | ---: | --- |
| Massa | 808 kg | fixada: 800 kg do regulamento mais o combustível de uma volta |
| Potência | 478 kW | aceleração cravada acima de 180 km/h |
| Cd·A | 0,86 m² | junto com a potência; média da volta, com e sem DRS |
| Aceleração máxima | 11,0 m/s² | saída de curva entre 80 e 140 km/h |
| Frenagem máxima | 17,1 m/s² | freadas entre 140 e 220 km/h |
| Teto de freada | 41,2 m/s² | freadas acima de 220 km/h |
| Grip lateral | 17,6 m/s² | velocidade mínima nas curvas |
| Cl·A | 4,82 m² | junto com o grip lateral |
| Rolamento | 0,012 | o mesmo dos outros veículos |
| Velocidade máxima | 360 km/h | acima da medida: quem limita é o arrasto |

## Erro no tempo de volta

| Pista | Dentro do ajuste | Fora do ajuste |
| --- | ---: | ---: |
| Austin | +0,5% | −1,0% |
| Budapest | +2,2% | +2,3% |
| Mexico City | +0,0% | −0,5% |
| Montreal | +4,6% | +5,3% |
| Monza | +1,8% | +2,0% |
| Sakhir | −1,9% | −2,4% |
| Sao Paulo | −1,9% | −2,5% |
| Silverstone | −0,8% | −1,9% |
| Spa | +1,8% | +2,0% |
| Spielberg | +3,7% | +3,9% |
| Suzuka | −0,4% | −0,7% |
| **Média** | +0,9% | +0,6% |
| **Erro médio, sem sinal** | 1,8% | 2,2% |

Fora do ajuste: o carro é calibrado de novo sem aquela pista e só então testado nela. É o erro a esperar numa pista
nova. Positivo: o modelo é mais lento que a pole.
