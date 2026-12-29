# Quanto grip a chuva tira

> Gerado por `python -m validation.rain`. Não edite à mão: as conclusões estão no [README](README.md).

O grip na chuva é o que faz a "Fórmula 1 2025" repetir a volta mais rápida com pneu de chuva em cada treino e classificação, já com
a aderência da pista e descontado o ritmo dos carros daquele ano. 1 é o grip da pista seca.

## Resultado

| Pneu | Sessões | Volta, em relação à seca | Grip (mediana) | Metade das sessões | Erro por setor | Na aplicação |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Intermediário | 13 | 115% | 0,74 | 0,64 a 0,75 | 1,8% | 0,74 |
| Chuva | 3 | 125% | 0,59 | 0,59 a 0,62 | 2,5% | 0,59 |

O erro por setor é médio e sem sinal: mostra se um número só, para curva, freada e tração, basta para a volta inteira.

## Sessão por sessão

| Pista | Ano | Sessão | Pneu | Volta, em relação à seca | Grip | Setor 1 | Setor 2 | Setor 3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Montreal | 2023 | Classificação | Intermediário | 110% | 0,77 | −3,0% | +3,0% | −0,2% |
| Spa | 2024 | Classificação | Intermediário | 112% | 0,75 | −0,8% | +1,9% | −2,4% |
| Silverstone | 2024 | Treino 3 | Intermediário | 113% | 0,75 | −3,3% | −0,3% | +4,5% |
| Spa | 2023 | Classificação da sprint | Intermediário | 112% | 0,75 | −0,8% | +2,1% | −2,7% |
| Silverstone | 2023 | Treino 3 | Intermediário | 114% | 0,75 | −0,3% | +0,6% | −0,5% |
| Spa | 2023 | Classificação | Intermediário | 113% | 0,74 | −1,8% | +2,8% | −2,7% |
| Suzuka | 2024 | Treino 2 | Intermediário | 116% | 0,74 | +3,9% | −0,7% | −5,5% |
| Montreal | 2023 | Treino 3 | Intermediário | 115% | 0,70 | −1,9% | +2,3% | −0,6% |
| Sao Paulo | 2024 | Classificação | Intermediário | 119% | 0,70 | −1,5% | +1,2% | −1,1% |
| Spa | 2023 | Treino 1 | Intermediário | 120% | 0,64 | −2,9% | +2,4% | −1,2% |
| Montreal | 2024 | Treino 2 | Intermediário | 119% | 0,64 | −1,6% | +3,4% | −1,5% |
| Budapest | 2023 | Treino 1 | Intermediário | 129% | 0,63 | +1,1% | −1,2% | +0,2% |
| Montreal | 2024 | Treino 1 | Intermediário | 123% | 0,60 | −0,5% | +2,2% | −1,4% |
| Sao Paulo | 2024 | Classificação | Chuva | 126% | 0,64 | −0,8% | +1,7% | −3,2% |
| Montreal | 2023 | Treino 3 | Chuva | 123% | 0,59 | −2,1% | +2,3% | −0,3% |
| Spa | 2023 | Treino 1 | Chuva | 125% | 0,59 | −5,0% | +4,4% | −2,4% |

Setores: erro do modelo. Positivo: ele é mais lento que a volta real.

- **O que entra:** sessões em que alguém completou voltas com o pneu em pelo menos 3 períodos de 5 minutos. As corridas
  ficam de fora, porque o carro anda de tanque cheio.
- **Sem DRS:** ele não é usado na chuva. Com 10,0% de arrasto a mais no carro, o grip muda no máximo 0,01.
