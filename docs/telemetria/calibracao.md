# Calibração da "Fórmula 1 2025"

> Gerado por `python -m validation.calibrate`. Não edite à mão.

Ajuste às voltas da pole de 2025 em 11 pistas. São valores efetivos, que fazem o modelo andar como o carro, e não
a ficha técnica dele: potência e arrasto, por exemplo, saem do mesmo ajuste e compensam um ao outro. Arrasto e downforce
são calculados com a densidade do ar na altitude de cada pista.

| Parâmetro | Valor | De onde vem |
| --- | ---: | --- |
| Massa | 808 kg | fixada: 800 kg do regulamento mais o combustível de uma volta |
| Potência | 483 kW | aceleração cravada acima de 180 km/h |
| Cd·A | 0,93 m² | junto com a potência; média da volta, com e sem DRS |
| Aceleração máxima | 11,5 m/s² | saída de curva entre 80 e 140 km/h |
| Frenagem máxima | 18,9 m/s² | freadas entre 140 e 220 km/h |
| Teto de freada | 41,0 m/s² | freadas acima de 220 km/h |
| Grip lateral | 18,7 m/s² | velocidade mínima nas curvas |
| Cl·A | 4,10 m² | junto com o grip lateral |
| Largura | 2,0 m | fixada: máximo do regulamento |
| Uso da zebra | 1,0 m | fixado: meio carro, só onde há zebra |
| Rolamento | 0,012 | o mesmo dos outros veículos |
| Velocidade máxima | 360 km/h | acima da medida: quem limita é o arrasto |

## Erro no tempo de volta

| Pista | Dentro do ajuste | Fora do ajuste |
| --- | ---: | ---: |
| Austin | −1,2% | −1,5% |
| Budapest | +1,4% | +1,6% |
| Mexico City | −0,3% | −0,8% |
| Montreal | +2,6% | +3,2% |
| Monza | +1,7% | +0,2% |
| Sakhir | −2,7% | −2,9% |
| Sao Paulo | −1,5% | −2,0% |
| Silverstone | −1,1% | −1,8% |
| Spa | +1,4% | +1,6% |
| Spielberg | +4,3% | +4,5% |
| Suzuka | −1,1% | −1,3% |
| **Média** | +0,3% | +0,1% |
| **Erro médio, sem sinal** | 1,7% | 1,9% |

Fora do ajuste: o carro é calibrado de novo sem aquela pista e só então testado nela. É o erro a esperar numa pista
nova. Positivo: o modelo é mais lento que a pole.
