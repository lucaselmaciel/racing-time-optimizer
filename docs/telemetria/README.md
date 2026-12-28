# Validação com telemetria real

O modelo foi comparado com as voltas da pole de 2025 em 11 pistas, com dois veículos do projeto, cada um no traçado
otimizado para ele. Conclusões de 28/12/2026; os números completos estão em [resultados.md](resultados.md).

## Conclusões

1. **A "Fórmula (alto grip)" é 5,7% mais lenta que a pole, em média.** Os parâmetros dela são aproximados. O principal
   motivo é o grip em curva: ela perde de 11% a 20% nas curvas, em todas as faixas de velocidade.
2. **A "Fórmula 1 2025", calibrada com essas voltas, erra 1,9% em média**, para mais ou para menos. Numa pista que ficou
   de fora do ajuste, o erro médio é de 2,2% ([calibracao.md](calibracao.md)).
3. **O que sobra depende da pista.** O modelo é lento em Spielberg (+3,6%) e Montreal (+2,7%) e rápido em Sakhir
   (−2,6%) e na Cidade do México (−2,2%).
4. **A freada real tem um teto.** Acima de uns 220 km/h ela para de crescer, perto de 45 m/s² com o arrasto. Por isso o
   modelo ganhou o parâmetro opcional "teto de freada", que só a "Fórmula 1 2025" usa.
5. **O tempo de volta esconde erros que se compensam.** Por setor, o erro médio vai de 1,6% a 2,9%. Na Cidade do México, o
   modelo é 3,0% lento no setor 1, de retas, e 6,7% rápido no setor 2, de curvas. É o que se espera do ar rarefeito, a
   cerca de 2.200 m de altitude: menos arrasto e menos downforce. O modelo usa a densidade do nível do mar em toda pista.
6. **O relevo não parece ser a causa principal.** Nos 33 setores, o erro não acompanha a subida ou a descida (correlação de
   −0,01, já sem o erro médio de cada pista). A conta usa só o desnível entre o começo e o fim do setor.

![Velocidade mínima em cada curva, real e modelo](curvas.svg)

## Como a comparação é feita

- A telemetria vem da [OpenF1](https://openf1.org), uma API pública, não oficial e sem login, com cerca de 4 amostras
  por segundo. Os dados ficam em `data/telemetry/`, fora do Git.
- A volta real está em outro sistema de coordenadas. Ela é girada e deslocada até cair sobre a pista do projeto, e a
  velocidade é lida na mesma posição da linha central usada pelo modelo.
- Se a volta real passa mais de 6 m da borda do mapa em algum ponto, a pista sai da comparação. Isso separa sozinho
  os circuitos que mudaram de traçado (Barcelona, Melbourne e Yas Marina) e os que diferem do mapa em algum trecho
  (Shanghai e Zandvoort). Nas pistas aceitas, o máximo é de uns 4 m, dentro do erro de posição.

## Como os setores oficiais foram localizados

A OpenF1 dá o tempo de cada setor, mas não onde ele termina. `validation/sectors.py` lê na telemetria a posição do carro
naquele instante e grava o resultado em `data/official_sectors.json`, que a aplicação usa nessas 11 pistas.

- **Os relógios não batem.** O da volta está 0,56 s atrasado em relação ao da telemetria. O valor vem da velocidade oficial
  no fim dos setores 1 e 2: com ele, o erro médio nas 32 medidas cai de 8,6 para 1,4 km/h. Sem a correção, as divisas
  ficariam uns 40 m adiante.
- **Conferência com a FIA.** Os mapas de [Monza](https://www.fia.com/system/files/decision-document/2025_monza_event_-_circuit_map_-_monza_2025.pdf),
  [Budapeste](https://www.fia.com/system/files/decision-document/2025_budapest_event_-_circuit_map_-_budapest_2025.pdf),
  [Silverstone](https://www.fia.com/system/files/decision-document/2025_silverstone_event_-_circuit_map_-_silverstone_2025.pdf) e
  [Spielberg](https://www.fia.com/system/files/decision-document/2025_spielberg_event_-_circuit_map_-_spielberg_2025.pdf)
  dão a distância de cada divisa até uma curva. A diferença média é de 11 m: até 14 m em sete das oito, e 33 m no setor 1 de
  Budapeste, onde o começo da curva é difícil de definir.
- **A linha de chegada não é o início do mapa.** Ela fica de 14 a 46 m antes dele, e 246 m antes na Cidade do México, onde o
  mapa começa na linha de largada. Lá, a [distância oficial da corrida](https://www.formula1.com/en/racing/2026/mexico) é
  230 m menor que 71 voltas completas, que é a distância entre as duas linhas.

## Como a "Fórmula 1 2025" foi calibrada

- **Grip em curva:** pela velocidade mínima em cada uma das 73 curvas.
- **Potência e arrasto:** pela aceleração com o acelerador cravado. O modelo não tem DRS, então o arrasto é a média de
  uma volta de classificação, com os trechos de DRS incluídos. Deixá-los de fora piorava o erro fora do ajuste.
- **Tração e freada:** pelo que o carro entrega no limite em cada faixa de velocidade.
- São valores efetivos, que fazem o modelo andar como o carro, e não a ficha técnica dele.
- **Largura:** fixada nos 2 m do regulamento.
- **Uso da zebra:** fixado em 1 m, meio carro. O carro só passa da borda onde há zebra.

## Limites

- O uso da zebra foi escolhido, e não medido: a posição do carro na telemetria erra até uns 4 m. Ele baixou o erro fora
  do ajuste de 2,7% para 2,2%. Com mais de 1 m o erro dentro do ajuste caía mais um pouco, mas não foi testado fora dele.
- A posição das zebras é estimada pela curvatura, porque o mapa das pistas não as traz.
- O modelo supõe pista plana. Subidas e inclinação lateral não entram, e Spa, por exemplo, tem cerca de 100 m de
  desnível. O efeito disso no tempo não foi medido diretamente.
- As divisas dos setores têm erro de uns 10 m, o que desloca cerca de 0,15 s de um setor para o vizinho.
- O grip real varia com o asfalto, a temperatura e o pneu, e um único veículo não acerta todas as pistas.
- O grip real é estimado supondo que o piloto usa o mesmo raio de curva do modelo.
- Dois ajustes bem diferentes de grip e downforce dão o mesmo erro no tempo de volta, então as voltas não definem bem
  esses dois valores separados.
- São 11 voltas, uma por pista e de uma só temporada.

## Como refazer

```powershell
.\.venv\Scripts\python -m validation.calibrate   # ajusta o veículo e gera calibracao.md (cerca de 1 minuto)
.\.venv\Scripts\python -m validation.sectors     # localiza os setores oficiais (cerca de 10 segundos)
.\.venv\Scripts\python -m validation.report      # compara os veículos e gera resultados.md (cerca de 20 segundos)
```

A calibração não altera o projeto: para valer, copie os parâmetros para `app/seed.py` e rode `python -m app.seed`. Na
primeira vez, o download da telemetria leva cerca de 3 minutos, por causa do limite de 30 pedidos por minuto da OpenF1.
