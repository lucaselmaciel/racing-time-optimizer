# Validação com telemetria real

O modelo foi comparado com as voltas da pole de 2025 em 13 pistas, com dois veículos do projeto, cada um no traçado
otimizado para ele. Conclusões de 30/12/2026; os números completos estão em [resultados.md](resultados.md).

## Conclusões

1. **A "Fórmula (alto grip)" é 6,0% mais lenta que a pole, em média.** Os parâmetros dela são aproximados. O principal
   motivo é o grip em curva: ela perde de 12% a 23% nas curvas, em todas as faixas de velocidade.
2. **A "Fórmula 1 2025", calibrada com 11 dessas voltas, erra 1,6% em média**, para mais ou para menos. Numa pista que ficou
   de fora do ajuste, o erro médio é de 1,9% ([calibracao.md](calibracao.md)). Em Barcelona e em Ímola, que nunca entraram
   nele, é de −0,5% e −1,0%.
3. **O que sobra depende da pista.** O modelo é lento em Spielberg (+4,3%) e Montreal (+2,6%) e rápido em Sakhir
   (−2,7%) e em Interlagos (−1,5%).
4. **A freada real tem um teto.** Acima de uns 220 km/h ela para de crescer, perto de 45 m/s² com o arrasto. Por isso o
   modelo ganhou o parâmetro opcional "teto de freada", que só a "Fórmula 1 2025" usa.
5. **A altitude importa, sobretudo na Cidade do México.** A 2.234 m, o ar é 24% menos denso. Com o ar do nível do mar em
   toda pista, o modelo era 3,0% lento no setor de retas de lá e 6,7% rápido no de curvas, e o tempo de volta (−2,2%)
   escondia parte disso. Com o ar da altitude, os erros caem para +2,1% e −2,5%, e a volta fica a −0,2%. A velocidade
   máxima, que não entra direto no ajuste, passa de 333 para 351 km/h, igual à da pole.
6. **O relevo não parece ser a causa principal do que sobra.** Nos 33 setores, o erro quase não acompanha a subida ou a
   descida (correlação de −0,13, já sem o erro médio de cada pista). A conta usa só o desnível entre o começo e o fim do
   setor.
7. **O que sobra é da pista, e se repete de um ano para o outro.** Por isso cada uma ganhou uma aderência, ajustada só com a
   pole de 2025. Ela derruba o erro na volta de 1,5% para 0,6% nas poles de 2024, e de 2,1% para 1,0% nas de 2023, que não
   entram no ajuste. Os números estão em [aderencia.md](aderencia.md).
8. **O modelo sabe quais pistas pedem mais asa.** A ordem das asas ideais que ele calcula acompanha a do arrasto que as
   equipes usaram em 2025 (correlação de 0,72) e a da nota de downforce da Pirelli (0,76). Os números estão em
   [asa.md](asa.md).
9. **A chuva tira 26% do grip com pneu intermediário e 41% com pneu de chuva.** Um número só, para curva, freada e tração,
   basta: o erro por setor é de 1,8% e 2,5%. Os números estão em [chuva.md](chuva.md).
10. **Não dá para prever o número de paradas de uma corrida com os números de outros anos.** O modelo acerta 57%, e dizer sempre "2"
    acerta 62%. A conta funciona, mas o desgaste do pneu muda demais de um ano para o outro. Os números estão em
    [corrida.md](corrida.md).

![Velocidade mínima em cada curva, real e modelo](curvas.svg)

## Como a comparação é feita

- A telemetria vem da [OpenF1](https://openf1.org), uma API pública, não oficial e sem login, com cerca de 4 amostras
  por segundo. Os dados ficam em `data/telemetry/`, fora do Git.
- A volta real está em outro sistema de coordenadas. Ela é girada e deslocada até cair sobre a pista do projeto, e a
  velocidade é lida na mesma posição da linha central usada pelo modelo.
- Se a volta real passa mais de 6 m da borda do mapa em algum ponto, a pista sai da comparação. Isso separa sozinho
  os circuitos que mudaram de traçado (Melbourne e Yas Marina) e os que diferem do mapa em algum trecho
  (Shanghai e Zandvoort). Nas pistas aceitas, o máximo é de uns 4 m, dentro do erro de posição.

## Como os setores oficiais foram localizados

A OpenF1 dá o tempo de cada setor, mas não onde ele termina. `validation/sectors.py` lê na telemetria a posição do carro
naquele instante e grava o resultado em `data/official_sectors.json`, que a aplicação usa nessas 13 pistas.

- **Os relógios não batem.** O da volta está 0,56 s atrasado em relação ao da telemetria. O valor vem da velocidade oficial
  no fim dos setores 1 e 2: com ele, o erro médio nas 34 medidas cai de 8,6 para 1,4 km/h. Sem a correção, as divisas
  ficariam uns 40 m adiante.
- **Conferência com a FIA.** Os mapas de [Monza](https://www.fia.com/system/files/decision-document/2025_monza_event_-_circuit_map_-_monza_2025.pdf),
  [Budapeste](https://www.fia.com/system/files/decision-document/2025_budapest_event_-_circuit_map_-_budapest_2025.pdf),
  [Silverstone](https://www.fia.com/system/files/decision-document/2025_silverstone_event_-_circuit_map_-_silverstone_2025.pdf),
  [Spielberg](https://www.fia.com/system/files/decision-document/2025_spielberg_event_-_circuit_map_-_spielberg_2025.pdf) e
  [Ímola](https://www.fia.com/system/files/decision-document/2025_imola_event_-_circuit_map_-_imola_2025.pdf)
  dão a distância de cada divisa até uma curva. A diferença média é de uns 10 m: até 14 m em nove das dez, e 33 m no setor 1 de
  Budapeste, onde o começo da curva é difícil de definir.
- **A linha de chegada não é o início do mapa.** Ela fica de 14 a 46 m antes dele, e 246 m antes na Cidade do México, onde o
  mapa começa na linha de largada. Lá, a [distância oficial da corrida](https://www.formula1.com/en/racing/2026/mexico) é
  230 m menor que 71 voltas completas, que é a distância entre as duas linhas.

## A volta da pole na aplicação

`python -m validation.poles` monta a volta real de cada uma das 13 pistas em `data/telemetry/poles/`, e a tela passa a
oferecê-la em "Comparar com".

- **Tempo e velocidade são os medidos.** O tempo em cada setor sai igual ao oficial, com diferença de até 0,014 s.
- **A linha é aproximada.** A posição lateral medida se afasta de 2 a 4 m da linha ideal do modelo, às vezes sempre para o
  mesmo lado, numa pista de uns 12 m de largura. Ela é suavizada em trechos de 90 m e mantida dentro da pista. Não serve
  para estudar por onde o piloto passou.
- **As voltas ficam fora do Git, e também dos gráficos daqui.** A OpenF1 libera os dados para uso não comercial, mas não é
  dona deles e não dá permissão explícita para republicá-los. Só entram no repositório medidas tiradas deles, também para uso
  não comercial ([data/README.md](../../data/README.md)).

## O mapa novo de Barcelona

O mapa da TUM é de antes das reformas: tinha a chicane do fim da volta e a curva 10 antiga, e a pole passava 37 m fora dele.
`validation/osm_map.py` refaz só esses dois trechos, com a linha do OpenStreetMap. Os critérios foram fixados antes de medir, e
Spielberg, que já tem um mapa bom, serviu de controle.

| Critério | Barcelona | Melbourne | Yas Marina |
| --- | ---: | ---: | ---: |
| Comprimento a até 0,5% do oficial | +0,2% | **+0,6%** | +0,2% |
| Distância para o nosso mapa onde nada mudou, em 95% da pista: até 4 m | 2,0 m | 2,9 m | **4,2 m** |
| A pole passa da borda em até 6 m | 1,3 m | 5,0 m | **6,1 m** |
| Erro no tempo da "Fórmula 1 2025": de −2,7% a +4,3% | −0,5% | +2,9% | +3,3% |

- **Só Barcelona passou.** Em Melbourne, a volta usa ruas do parque, e o OpenStreetMap mostra a esquina da rua na curva do km 1,9: o
  modelo faria 125 km/h onde a pole passou a 242. Em Yas Marina faltou muito pouco: perto do km 4,5, a volta real ainda passa de 5 a 6 m da borda.
- **A largura dos trechos novos é estimada**, de 13 a 14 m no primeiro e perto de 11 m no segundo, a mesma das pontas. Por isso Barcelona
  não entra na calibração do carro.
- **A pole de 2024 confirma o mapa.** Ela não entra em ajuste nenhum, e o modelo erra 0,7% nela.
- **O grip na chuva foi medido antes** e não usa voltas em Barcelona nem em Ímola.

## O mapa de Ímola

A TUM não tem Ímola. `validation/photo_map.py` faz o mapa inteiro: o OpenStreetMap diz por onde a pista passa, e as duas linhas
brancas são medidas nas [fotos aéreas de 2022 da Regione Emilia-Romagna](https://geoportale.regione.emilia-romagna.it/catalogo/dati-cartografici/cartografia-di-base/immagini/layer-10),
de 20 cm por pixel e com licença aberta (CC BY 4.0). O meio e a largura da pista saem delas. Lusail e Jeddah foram conferidas junto, e
os critérios foram fixados antes de baixar os dados.

| Critério | Ímola | Lusail | Jeddah |
| --- | ---: | ---: | ---: |
| Comprimento a até 0,5% do oficial | −0,1% | −0,1% | −0,2% |
| A pole passa da borda em até 6 m | não passa | 2,7 m* | 1,6 m* |
| Erro no tempo da "Fórmula 1 2025": de −2,7% a +4,3% | −1,0% | +1,2%* | **−3,4%*** |
| Nenhuma curva mais de 19% lenta demais, a pior das pistas em uso | −4% | −12%* | −11%* |
| Largura medida em fonte aberta, ou por um método que funcione nas pistas conhecidas | sim | **não** | **não** |

\* Com 12 m de largura na volta inteira, que é uma suposição.

- **A largura decide.** Um metro a mais em toda a pista deixa a volta 1,0% mais rápida, em média. Para Lusail e Jeddah não achei foto com
  licença aberta. As posições dos carros não servem: os 20 passam quase pelo mesmo lugar, e a largura estimada pelos extremos da linha deles
  muda a volta em 1,1% na média de 12 pistas e em 3,5% na pior. O limite era de 0,5% e 1,0%.
- **O método das fotos foi conferido em Barcelona e Spielberg**, com fotos abertas de lá. Ele dá cerca de 0,9 m a mais que a TUM, e a volta
  muda −0,9% e −0,1%. Não se sabe qual dos dois está certo. Por isso Ímola não entra na calibração do carro. Com 1 m a menos, o erro lá iria
  de −1,0% para +0,9%.
- **A linha branca aparece em mais de 90% da volta.** O resto são sombras, copas de árvores e uma ponte, e ali o programa liga as pontas visíveis.
- **O mapa começa na linha de cronometragem**, que não é a de largada. A de largada se vê na foto, e em 2025 o primeiro do grid parou 5 m
  atrás dela. A outra fica 218 m antes: é o que falta à [distância oficial da prova](https://www.formula1.com/en/racing/2025/emiliaromagna/circuit)
  para 63 voltas inteiras.
- **As fotos são de 2022 e de janeiro de 2023.** Uma obra depois disso não aparece nelas, mas a pole de 2025 cabe no mapa.

## Aderência de cada pista

É um número por pista, que multiplica o grip em curva, freada e tração. `validation/grip.py` acha o valor com que a
"Fórmula 1 2025" repete a pole de 2025, e a aplicação o usa para todos os veículos.

- **É uma correção medida, não uma causa.** Ela junta o asfalto com tudo o mais que é próprio da pista, como erros do mapa,
  zebras e a asa que as equipes escolhem.
- **O pneu não explica a diferença.** O composto usado em cada pole tem alguma relação com o grip da pista, mas cada degrau
  teria de valer quase 2 s por volta, e a diferença real é de décimos. A temperatura da pista e a época do ano também não
  explicam.
- **Só foi conferida com carros de F1.** Para os outros veículos, é uma suposição.
- **A pole de Spa em 2023 é a que mais destoa** (−3,9%). A classificação começou com chuva e a pista ainda secava; ela ficou
  na conta porque não choveu na meia hora anterior à volta.

## A asa ideal de cada pista

`engine/wing.py` supõe quanto arrasto custa cada asa, e a aplicação procura a que dá a melhor volta. `validation/wings.py`
confere o resultado com o que as equipes fizeram.

- **A medida do arrasto vem de dez voltas por pista**, a melhor de cada equipe na classificação. Com a volta da pole
  sozinha ela erra mais: Montreal, por exemplo, sai com o terceiro maior arrasto, e com as dez equipes fica no meio.
- **O critério foi fixado antes: correlação de pelo menos 0,62.** A primeira tentativa não passou: 0,55, com o arrasto
  medido só na pole. Com as dez equipes, o mesmo cálculo já dá 0,71. A nota da Pirelli, que não entra em ajuste nenhum,
  concorda.
- **Cada asa precisa do próprio traçado.** A primeira tentativa usava o mesmo para todas. Num traçado feito para uma asa,
  qualquer asa menor parece muito pior do que é: em Silverstone, 1,2 s com 10% menos
  downforce e 3,8 s com 30% menos.
- **O tamanho da diferença é ajustado, e não previsto.** Com um custo de arrasto que cresce pouco, o modelo acertava a ordem
  das pistas, mas pedia em Budapeste uma asa com mais de 60% de arrasto a mais, e as equipes usam 14% acima da média. O número
  que freia isso foi escolhido para o arrasto variar tanto quanto nas equipes.
- **Em quatro pistas a diferença ainda passa de 8 pontos.** Em Montreal as equipes usam mais arrasto do que o modelo pede; em
  Spielberg e em Budapeste, menos; e em Monza elas tiram quase o dobro do que ele tira.
- **A aderência já inclui parte da asa.** Ela foi ajustada com a mesma asa em toda pista. Por isso, com a asa ideal, a
  "Fórmula 1 2025" pode ficar uns 0,3 a 0,4 s mais rápida que a pole.

## Quanto grip a chuva tira

`validation/rain.py` pega a volta mais rápida com cada pneu de chuva em cada treino e classificação de 2023 a 2025 e acha o grip
com que a "Fórmula 1 2025" a repete. A aplicação usa a mediana.

- **O critério foi fixado antes: erro médio por setor de até 2,5%.** Com o intermediário passa com folga (1,8%); com o pneu
  de chuva, por pouco (2,48%), e são só três sessões. No seco, em anos fora do ajuste, ele fica entre 1,4% e 1,9%.
- **O tempo de volta bate com o que a Pirelli diz.** Para ela, o intermediário passa a valer a pena com a volta em
  [112% da seca](https://www.motorsport.com/f1/news/what-pirelli-wants-to-change-about-the-f1-tyre-nobody-ever-uses-/10735569/),
  e o pneu de chuva, com uns 118%. Aqui, a volta mais rápida com cada um ficou em 115% e 125%.
- **Chuva não é uma coisa só.** Em metade das sessões de intermediário, o grip ficou entre 0,64 e 0,75. A volta mais rápida
  costuma vir no momento menos molhado da sessão.
- **As corridas ficaram de fora**, porque de tanque cheio o carro é mais lento por outro motivo. As que têm intermediário dão um
  valor parecido (0,735).
- **O modelo não conhece** poças, o trilho que seca antes, a borracha que escorrega na água nem a zebra molhada, que ele continua
  usando.
- **Só foi medida com carros de F1.** Para os outros veículos, é uma suposição.

## Desgaste dos pneus e estratégia

`validation/race.py` mede, nas 42 corridas secas de 2023 a 2025 em 17 pistas do projeto, quanto o pneu piora a cada volta e quanto custa
uma parada. A ideia era prever a estratégia. Os quatro critérios foram fixados antes, e dois falharam.

- **A parada e o desgaste são medidos com firmeza.** O tempo perdido na parada muda 0,64 s de um ano para o outro, e o desgaste de dois
  anos prevê o do terceiro com 0,36 s de erro em 20 voltas.
- **O número de paradas não se prevê, que era o critério decisivo.** Uma diferença pequena de desgaste já troca uma parada por duas, e em
  Suzuka ele caiu de 0,117 para 0,038 s por volta entre 2024 e 2025. Além disso, 9 dos 18 erros foram em corridas com paradas no safety
  car ou com bandeira vermelha.
- **Com o desgaste da própria corrida, a conta acerta 71%.** Por isso, a aplicação deixa a pessoa escolher o desgaste, em vez de dizer
  qual será a estratégia.
- **O combustível também falhou, por pouco.** Os carros melhoram 34% mais por volta do que o modelo prevê só pela massa, e o limite era
  30%. Uma explicação provável é a pista, que ganha borracha ao longo da corrida, mas isso não foi separado. Não afeta a escolha das
  paradas, porque vale igual para qualquer estratégia.
- **O desgaste é uma média dos tipos de pneu** e só vale para a F1. A primeira contagem das paradas estava errada: em algumas corridas, a
  OpenF1 numera os pneus com uma volta a menos, e a passagem pelos boxes atrás do safety car parece uma parada.

## Como a "Fórmula 1 2025" foi calibrada

- **Grip em curva:** pela velocidade mínima em cada uma das 73 curvas.
- **Potência e arrasto:** pela aceleração com o acelerador cravado. O modelo não tem DRS, então o arrasto é a média de
  uma volta de classificação, com os trechos de DRS incluídos. Deixá-los de fora piorava o erro fora do ajuste.
- **Tração e freada:** pelo que o carro entrega no limite em cada faixa de velocidade.
- São valores efetivos, que fazem o modelo andar como o carro, e não a ficha técnica dele.
- **Ar:** arrasto e downforce usam a densidade do ar na altitude de cada pista. Fora do ajuste, o erro no tempo de volta cai
  de 2,2% para 1,9%, e por setor, de 2,6% para 2,3%. O ganho vem quase todo da Cidade do México: nas outras dez pistas, a
  média só vai de 2,13% para 2,05%, e Spielberg piora um pouco. Usar a temperatura e a pressão medidas em cada sessão não
  melhorou mais (2,0%).
- **Largura:** fixada nos 2 m do regulamento.
- **Uso da zebra:** fixado em 1 m, meio carro. O carro só passa da borda onde há zebra.

## Limites

- O uso da zebra foi escolhido, e não medido: a posição do carro na telemetria erra até uns 4 m. Ele baixou o erro fora
  do ajuste de 2,7% para 2,2%. Com mais de 1 m o erro dentro do ajuste caía mais um pouco, mas não foi testado fora dele.
- A posição das zebras é estimada pela curvatura, porque o mapa das pistas não as traz.
- O modelo supõe pista plana. Subidas e inclinação lateral não entram, e Spa, por exemplo, tem cerca de 100 m de
  desnível. O efeito disso no tempo não foi medido diretamente.
- A altitude vem do modelo de relevo [Copernicus](https://doi.org/10.5270/ESA-c5d3d65), pela API da
  [Open-Meteo](https://open-meteo.com/en/docs/elevation-api), com um valor por pista (avisos em
  [data/README.md](../../data/README.md)). Só a pressão muda com ela: a temperatura é a mesma em toda pista.
- A potência não cai com a altitude. Isso vale para motores turbo, como o da F1; um motor aspirado perderia força.
- As divisas dos setores têm erro de uns 10 m, o que desloca cerca de 0,15 s de um setor para o vizinho.
- **O modelo não tem DRS.** Com a asa fechada, a pole para de ganhar velocidade antes dele: em Spa, perto de 315 km/h
  contra 336. Abrir a asa corta uns 20% do arrasto, mas pôr isso no modelo não melhora o tempo de volta em pistas fora do
  ajuste (1,78% para 1,84%). A energia elétrica não explica a diferença: a potência fica praticamente constante nos
  primeiros 12 s de acelerador cravado.
- O grip real varia com o asfalto, a temperatura e o pneu. Nas 13 pistas sem telemetria, a aderência fica na média.
- O grip real é estimado supondo que o piloto usa o mesmo raio de curva do modelo.
- Dois ajustes bem diferentes de grip e downforce dão o mesmo erro no tempo de volta, então as voltas não definem bem
  esses dois valores separados.
- São 13 voltas, uma por pista e de uma só temporada.

## Como refazer

```powershell
.\.venv\Scripts\python -m validation.osm_map     # refaz o mapa de Barcelona
.\.venv\Scripts\python -m validation.photo_map   # refaz o mapa de Ímola
.\.venv\Scripts\python -m validation.calibrate   # ajusta o veículo e gera calibracao.md (cerca de 1 minuto)
.\.venv\Scripts\python -m validation.sectors     # localiza os setores oficiais (cerca de 10 segundos)
.\.venv\Scripts\python -m validation.grip        # mede a aderência das pistas; depende do veículo em app/seed.py
.\.venv\Scripts\python -m validation.wings       # confere a asa ideal; depende do veículo e da aderência
.\.venv\Scripts\python -m validation.rain        # mede o grip na chuva; depende do veículo e da aderência
.\.venv\Scripts\python -m validation.race        # mede o desgaste dos pneus e as paradas
.\.venv\Scripts\python -m validation.report      # compara os veículos e gera resultados.md (cerca de 20 segundos)
```

A calibração não altera o projeto: para valer, copie os parâmetros para `app/seed.py` e rode `python -m app.seed`. Na
primeira vez, o download da telemetria leva cerca de 3 minutos, por causa do limite de 30 pedidos por minuto da OpenF1; o das voltas das equipes, uns 5, o das voltas na chuva, cerca de 1, e o das corridas, uns 5.
