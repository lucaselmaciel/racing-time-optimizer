# Guia de uso

Tudo o que a página faz, por assunto. Para instalar e dar os primeiros passos, veja o [README](../README.md). As pistas das
imagens usam dados de [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL), pela TUM.

- [Traçado](#traçado): pontos, otimizar, desfazer e salvar
- [Veículo](#veículo): editar e salvar o seu carro
- [Pista molhada](#pista-molhada)
- [Visão do carro](#visão-do-carro)
- [Comparar](#comparar): com outro traçado, outro veículo ou a pole real
- [Gráficos e setores](#gráficos-e-setores)
- [Análises](#análises): o que mais melhora a volta, asa ideal, estratégia de corrida e tempos na pista
- [O que o cálculo leva em conta](#o-que-o-cálculo-leva-em-conta)
- [O que a página lembra](#o-que-a-página-lembra)

## Traçado

**Pontos de controle.** Clique na pista para criar um ponto, arraste para ajustar e dê um duplo clique para remover. O tempo
de volta é recalculado enquanto você arrasta. São precisos ao menos 3 pontos. Entre eles, a linha é a de **menor curvatura
que cabe na pista**: poucos pontos já dão um traçado bom, e cada ponto extra serve para desviar dele.

**Mapa.** A roda do mouse aproxima, o botão direito arrasta a visão, e o botão ⌂ volta a mostrar a pista inteira. A cor da
linha é a velocidade: escura onde o carro é lento, clara onde é rápido.

**No tablet e no celular.** Toque na pista para criar um ponto. Toque num ponto para escolhê-lo: ele fica azul, sai junto com o
dedo, e o botão **Remover ponto** aparece embaixo do mapa. Segurar um ponto por um instante e arrastar também funciona. A pinça
aproxima, e dois dedos movem a visão. Um dedo que só desliza rola a página, mesmo por cima dos pontos. Com muitos pontos na tela,
aproxime o mapa antes.

**Otimizar traçado** busca o menor tempo de volta **para o veículo selecionado**, com os parâmetros que estiverem no painel,
e troca os pontos pelos do traçado encontrado. São até 96, editáveis, concentrados onde a linha mais precisa deles. Leva cerca
de meio segundo, e a linha anterior vira a referência da comparação. Ao trocar de veículo, otimize de novo: a melhor linha de
um carro pode ser segundos pior para outro.

**Desfazer e refazer.** Ctrl+Z e Ctrl+Y, ou os botões ao lado do mapa. Valem para criar, arrastar e remover ponto, otimizar o
traçado e usar a asa ideal, que volta junto com a linha se o carro ainda for o mesmo. Um arraste inteiro é um passo só. Trocar
de pista ou de traçado começa um histórico novo; salvar, renomear e excluir não entram nele.

**Salvar.** O botão segue o nome digitado: nome novo cria outro traçado, e nome já usado na pista pede confirmação antes de
substituir. Depois de otimizar, o nome sugerido é "pista — veículo", para cada carro ter o seu. **Renomear** troca o nome do
traçado selecionado, sem salvar os pontos em edição. **Excluir** apaga o traçado selecionado, com confirmação.

## Veículo

**Editar.** Mude qualquer parâmetro do painel, e o tempo é recalculado na hora. Alguns pedem explicação:

- **Cl·A** é o downforce: com ele, o grip cresce com a velocidade.
- **Teto de freada** é opcional e limita a freada em alta velocidade.
- **Largura** define a que distância da borda o carro pode passar: ele fica inteiro na pista. Ao trocar para um carro mais
  largo, os pontos perto da borda são puxados para dentro; os originais ficam guardados.
- **Uso da zebra** deixa o carro passar da borda, até 1,5 m, só onde há zebra: por dentro das curvas e na saída delas.

**Salvar.** Guarda, com o nome digitado, a configuração que está no painel. O carro aparece em "Meus veículos", no alto da
lista, e pode ser alterado, renomeado e excluído. Os 13 originais não mudam: um deles, editado, é salvo com outro nome.

## Pista molhada

**Condição da pista** troca o asfalto seco por um úmido, de pneu intermediário, ou molhado, de pneu de chuva. O carro perde grip em
curva, freada e tração: sobram 74% na pista úmida e 59% na molhada. Tudo passa a valer para ela: a volta, o traçado otimizado, a
tabela de tempos, a asa ideal e o que mais melhora a volta.

<p>
  <img src="imagens/chuva-carro.webp" width="39%" align="top" alt="A Fórmula 1 2025 numa pista molhada, com o céu fechado e o asfalto espelhando">
  <img src="imagens/chuva-graficos.webp" width="59%" align="top" alt="Velocidade e diferença de tempo entre a volta na pista molhada e a na pista seca, em Interlagos">
</p>

- **Otimize de novo ao trocar a condição.** O melhor traçado é outro: na pista molhada, a Fórmula 1 2025 perde cerca de 1,5 s por
  volta se continuar no do seco. O nome sugerido leva "(úmida)" ou "(molhada)", para um não substituir o outro.
- **Quanto a chuva custa:** escolha "este carro na pista seca" em **Comparar com**. O fantasma é o mesmo carro no seco, no melhor
  traçado para ele.
- **A asa ideal cresce**, porque as curvas pesam mais. Em Budapeste, na pista molhada, a maior asa testada é a mais rápida.
- **De onde vêm os números:** de 16 voltas de F1 com pneu de chuva, a mais rápida com cada um em 13 treinos e classificações. Para os outros veículos,
  é uma suposição.
- **O que fica de fora:** poças, o trilho que seca antes e a zebra escorregadia. Por isso, o traçado é só o melhor com menos grip, e
  não a "linha de chuva" que os pilotos procuram fora do trilho emborrachado.

## Visão do carro

Ao lado do mapa, o veículo selecionado percorre o traçado no tempo real da volta. O botão da câmera alterna entre atrás e a
bordo, **Pausar** e **Andar** param e retomam a volta, e **Reiniciar** leva o
carro de volta à largada.

- **Linha no asfalto:** verde onde ele acelera, amarela onde mantém a velocidade e vermelha onde freia.
- **Onde ele está:** a seta amarela no mapa e o traço amarelo no gráfico. Clique num gráfico para levá-lo até
  aquele ponto, ou num setor para levá-lo ao começo dele.
- **Carro fantasma:** com uma referência em **Comparar com**, ela aparece como um segundo carro, translúcido, na linha
  tracejada. Os dois largam juntos a cada volta, e clicar num gráfico põe os dois juntos naquele ponto: o painel mostra quem
  ganhou tempo dali em diante. Quando o seu carro é o mais rápido, o fantasma fica para trás; a câmera "atrás do fantasma"
  mostra os dois.

O formato do carro sai do nome do veículo e, se o nome não disser nada, dos parâmetros.

## Comparar

A referência escolhida em **Comparar com** aparece tracejada na pista e, nos gráficos, em laranja. O gráfico de diferença
mostra onde cada volta ganha tempo: abaixo do zero, a atual está na frente.

<p>
  <img src="imagens/comparar-carros.webp" width="39%" align="top" alt="O Hypercar e o GT translúcido lado a lado na pista, cada um com a sua linha">
  <img src="imagens/comparar-graficos.webp" width="59%" align="top" alt="Gráficos de velocidade e de diferença de tempo entre o Hypercar e o GT, com os três setores">
</p>

**Com outro traçado:** um salvo, ou a linha de antes de otimizar. Os dois usam o veículo selecionado.

**Com outro veículo:** qualquer um, original ou salvo. Cada um anda no melhor traçado para ele: na linha de outro, ele
pareceria pior do que é. Por isso, otimize também o traçado atual. Escolher o próprio veículo compara o que está no painel com
o que está salvo. A escolha continua valendo ao trocar de pista.

**Com a pista seca:** com a pista úmida ou molhada, a lista traz também este mesmo carro no seco.

**Com a pole real:** nas 14 pistas com telemetria, a lista traz também a pole de 2025, e o fantasma vira um Fórmula 1 no ritmo
dela. Tempo e velocidade são os medidos; a linha é aproximada, porque a posição na telemetria erra alguns metros. As voltas não
vêm no repositório: baixe com `make poles` (ou `python -m validation.poles`), que leva uns 3 minutos na primeira vez, e
recarregue a página. A pole foi na pista seca, e continua sendo quando você escolhe chuva.

## Gráficos e setores

O gráfico de velocidade mostra também o limite de grip ou, numa comparação, a velocidade da referência. O eixo horizontal é a
posição na linha central, igual para qualquer traçado. Passe o mouse, ou deslize o dedo de lado, para ver os valores e o ponto correspondente
na pista.

Os **setores**, acima dele, dividem a volta em três partes, e a soma delas é o tempo de volta. Numa comparação, cada um mostra a
diferença: azul onde a volta atual ganha, laranja onde perde. As divisas aparecem também no mapa (S1, S2 e S3).

- Em 14 pistas, são as **divisas oficiais da F1**, com erro de uns 10 m, e a faixa mostra o tempo da pole de 2025 em cada setor.
- Nas outras 13, são estimadas: ficam em retas, para não dividir uma curva entre dois setores.

## Análises

### O que mais melhora a volta

<img src="imagens/ganhos.webp" width="60%" alt="Barras com os segundos ganhos ao melhorar cada parâmetro da Fórmula 1 2025 em Monza">

Quanto tempo vale melhorar cada parâmetro do carro nesta pista: tirar 15 kg, ganhar 10 kW, ter mais grip ou mais downforce.
Todos melhoram cerca de 2%, em números redondos, para poderem ser comparados. A lista acompanha a pista, o veículo e o traçado,
que não muda na conta.

- Cada efeito vale sozinho. Na prática, mais downforce traz mais arrasto, e é isso que o teste das asas conta.
- Num veículo limitado pela tração, como a MotoGP, tirar massa pode aparecer piorando a volta, porque os limites de grip do
  modelo não dependem da massa.

### Asa ideal para esta pista

<img src="imagens/asa.webp" width="60%" alt="Curva do tempo de volta para cada nível de downforce em Monza, com a asa ideal marcada">

**Testar asas** calcula a volta com 88% a 120% do downforce do carro, já com o arrasto que cada asa custa e sempre no melhor
traçado para ela. Leva alguns segundos. **Usar esta asa** põe a ideal no carro e otimiza o traçado.

A diferença costuma ser de décimos: em Monza, a Fórmula 1 2025 pede 6% menos downforce; em Budapeste, 8% mais. A ordem das
pistas foi conferida com as voltas das equipes de F1 em 2025; para os outros veículos, o custo da asa é uma suposição.

Ao salvar o carro com a asa ideal, o nome já vem sugerido, como "Fórmula 1 2025 — Monza", e ele guarda também a asa de que
partiu, para o teste dar a mesma resposta em outra pista.

### Estratégia de corrida

<img src="imagens/estrategia.webp" width="80%" alt="Painel da estratégia em Suzuka: o controle do desgaste, as faixas de uma, duas e três paradas e a tabela com os tempos">

Quantas vezes compensa parar para trocar os pneus? Depende de quanto eles se desgastam, e é isso que você escolhe: a cada volta, o
pneu fica esse tanto mais lento. As faixas embaixo do controle mostram até que desgaste vale cada número de paradas, e a tabela, em que
volta parar, o tempo de corrida e a diferença para a melhor.

- **Desgaste medido:** em 18 pistas, há botões com o valor de cada ano, medido em corridas secas de F1, e os traços amarelos mostram
  onde eles caem. A página começa com a média deles. Nas outras, começa com a média de todas.
- **Não é uma previsão.** Prever o número de paradas com o desgaste de outros anos foi testado: acerta 60% das corridas, quase o mesmo que dizer
  sempre "2". Na mesma pista, o desgaste muda muito de um ano para o outro.
- **Voltas, tempo da parada e paradas obrigatórias** também podem mudar. O padrão é o da corrida de F1 naquela pista, com uma parada
  obrigatória, porque em pista seca o regulamento pede dois tipos de pneu.
- **O que fica de fora:** o combustível, que deixa o carro mais rápido ao longo da corrida, mas igual em qualquer estratégia; o
  trânsito; o safety car; e a diferença entre os tipos de pneu. O desgaste cresce sempre no mesmo ritmo, sem a queda brusca do pneu
  no fim da vida.

### Tempos nesta pista

<img src="imagens/tempos.webp" width="60%" alt="Tabela com o tempo de volta dos 13 veículos em Monza">

**Calcular tempos** põe todos os veículos, originais e salvos, em ordem de volta, cada um no melhor traçado para ele. A tabela
se preenche aos poucos, em 6 a 8 segundos com os 13 originais, e dá para usar a página enquanto isso. Clicar em um veículo o põe
em **Comparar com**. Todos entram como estão salvos: as mudanças do painel não contam.

## O que o cálculo leva em conta

- **O ar da altitude de cada pista.** Na Cidade do México, a 2.234 m, ele é 24% menos denso que no nível do mar: o carro anda
  mais nas retas e tem menos downforce nas curvas. A altitude e a densidade aparecem na lateral.
- **A aderência de cada pista**, em 14 delas, medida com a pole de 2025: em Spielberg o asfalto oferece uns 10% mais grip que a
  média, e em Sakhir uns 6% menos. Ela vale para todos os veículos, em curva, freada e tração, e aparece na lateral; nas outras 13
  pistas, "não medida". Com ela, o tempo da Fórmula 1 2025 bate com a pole de 2025 por construção.
- **A zebra**, para os carros que a usam. Os mapas não trazem as zebras, então a posição é estimada pela curvatura; ao aproximar o
  mapa, elas aparecem em vermelho.

O modelo considera a pista plana, sem subidas, descidas nem inclinação. O quanto ele erra está em
[docs/telemetria](telemetria/README.md).

## O que a página lembra

Ao recarregar, voltam a pista e a condição dela, o veículo com as mudanças do painel, os pontos do traçado, mesmo não salvos, a comparação, a
estratégia de corrida e a câmera. Isso fica guardado só no navegador. O histórico de desfazer recomeça a cada carregamento.

Quando o veículo ou o traçado tem mudanças não salvas, um aviso amarelo diz quais são, com um botão para **Descartar**.
