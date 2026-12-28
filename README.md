# Racing Line Optimizer

[![Testes](https://github.com/lucaselmaciel/racing-time-optimizer/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/lucaselmaciel/racing-time-optimizer/actions/workflows/tests.yml)

Aplicação web para cálculo interativo de traçado (racing line) e tempo de volta em circuitos.
Contexto completo do domínio em [.claude/CONTEXT.md](.claude/CONTEXT.md).

## Stack

- **Engine** (`engine/`): núcleo de cálculo puro em numpy/scipy — splines, curvatura, modelo QSS de veículo (GG constante), forward-backward integration.
- **API** (`app/`): FastAPI + SQLAlchemy + PostgreSQL.
- **UI** (`ui/`): HTML/JS vanilla com canvas — pontos de controle criáveis/arrastáveis e recálculo do lap time em tempo real. A visão do carro na pista usa WebGL 2, sem bibliotecas.

## Como rodar

Com `make` (instalável via `winget install ezwinports.make`):

```powershell
make install   # venv + dependências (uma vez)
make dev       # Postgres (Docker) + seed + servidor
```

Ou manualmente:

```powershell
docker compose up -d --wait                            # banco
python -m venv .venv                                   # ambiente
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\python -m app.seed                     # tabelas + migrações + dados
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Abra <http://localhost:8000>. Outros alvos: `make test`, `make seed`, `make db-down`, `make help`.

Configuração via `.env` (copie de `.env.example`):

- `DB_PORT`: porta do Postgres na sua máquina, usada pelo Docker Compose e pela aplicação. Padrão: `5432`. Se ela já estiver em uso por outro projeto, use por exemplo `DB_PORT=5433`.
- `DATABASE_URL`: opcional, para usar um banco fora do Docker Compose. Preenchida, ela ignora a `DB_PORT`.

## Uso da UI

- **Clique** na pista cria um ponto de controle (mínimo 3 para calcular).
- **Arraste** um ponto para ajustar o traçado — o tempo de volta recalcula em tempo real.
- **Duplo clique** remove o ponto.
- **A página lembra o que estava na tela:** ao recarregar, voltam a pista, o veículo com as mudanças do painel, os pontos do traçado (mesmo não salvos), a comparação e a câmera. Isso fica guardado só no navegador. Quando o veículo ou o traçado tem mudanças não salvas, um aviso amarelo diz quais são, com um botão para **Descartar**. O histórico de desfazer recomeça a cada carregamento.
- **Desfazer e refazer:** Ctrl+Z e Ctrl+Y, ou os botões ao lado do mapa. Valem para criar, arrastar e remover ponto, otimizar o traçado e usar a asa ideal, que volta junto com a linha se o carro ainda for o mesmo. Um arraste inteiro é um passo só. Trocar de pista ou de traçado começa um histórico novo; salvar, renomear e excluir não entram nele.
- **Otimizar traçado** busca o menor tempo de volta **para o veículo selecionado**, com os parâmetros que estiverem no painel, e substitui os pontos pelo traçado encontrado (até 96 pontos, editáveis, concentrados onde a linha mais precisa deles). Leva cerca de meio segundo. A linha anterior vira a referência da comparação. Ao trocar de veículo, otimize de novo: a melhor linha de um carro pode ser segundos pior para outro.
- O painel lateral permite trocar pista/veículo, editar os parâmetros do carro, com o tempo recalculado na hora, e salvar traçados e carros no banco. O campo **Cl·A** controla o downforce: o grip cresce com a velocidade (GGV). O **teto de freada** é opcional e limita a freada em alta velocidade.
- **Salvar** segue o nome digitado: nome novo cria outro traçado, e nome já usado na pista pede confirmação antes de substituir. Depois de otimizar, o nome sugerido é "pista — veículo", para cada carro ter o seu.
- **Renomear** troca o nome do traçado selecionado pelo que estiver digitado, sem salvar os pontos em edição. **Excluir** apaga o traçado selecionado, com confirmação.
- **Salvar o veículo** guarda no banco, com o nome digitado, a configuração que está no painel. Ele aparece em "Meus veículos", no alto da lista, e pode ser alterado, renomeado e excluído. Os 13 originais não mudam: um deles, editado, é salvo com outro nome. Depois de **Usar esta asa**, o nome já vem sugerido, como "Fórmula 1 2025 — Monza", e o carro guarda também a asa de que partiu, para o teste das asas dar a mesma resposta em outra pista.
- **Comparar com** mostra o traçado atual contra um salvo, ou contra a linha de antes de otimizar, com o veículo selecionado nos dois. A referência aparece tracejada na pista, a velocidade das duas fica no mesmo gráfico, e o gráfico de diferença mostra onde cada uma ganha tempo: abaixo do zero, a atual está na frente. Passe o mouse nos gráficos para ver o ponto na pista.
- **O que mais melhora a volta**, abaixo dos gráficos, mostra quanto tempo vale melhorar cada parâmetro do carro nesta pista: tirar 15 kg, ganhar 10 kW, ter mais grip ou mais downforce. Todos melhoram cerca de 2%, em números redondos, para poderem ser comparados. A lista acompanha a pista, o veículo e o traçado, que não muda na conta. Cada efeito vale sozinho: na prática, mais downforce traz mais arrasto, e é isso que o teste das asas conta. Num veículo limitado pela tração, como a MotoGP, tirar massa pode aparecer piorando a volta, porque os limites de grip do modelo não dependem da massa.
- **Asa ideal para esta pista**, no fim da página: o botão **Testar asas** calcula a volta com 88% a 120% do downforce do carro, já com o arrasto que cada asa custa e sempre no melhor traçado para ela. Leva alguns segundos. A curva mostra o tempo de cada uma, e **Usar esta asa** põe a ideal no carro e otimiza o traçado. A diferença costuma ser de décimos: em Monza, a Fórmula 1 2025 pede 6% menos downforce; em Budapeste, 8% mais. A ordem das pistas foi conferida com as voltas das equipes de F1 em 2025; para os outros veículos, o custo da asa é uma suposição.
- **Comparar com outro veículo:** "Comparar com" traz também todos os carros, originais e salvos. Cada um anda no melhor traçado para ele: na linha de outro, ele pareceria pior do que é. Por isso, otimize também o traçado atual. O fantasma vira o outro carro, e os gráficos e setores mostram onde cada um ganha tempo. Escolher o próprio veículo compara o que está no painel com o que está salvo. A escolha continua valendo ao trocar de pista.
- **Tempos nesta pista**, no fim da página: o botão **Calcular tempos** põe todos os veículos, originais e salvos, em ordem de volta, cada um no melhor traçado para ele. A tabela se preenche aos poucos, em 6 a 8 segundos com os 13 originais, e dá para usar a página enquanto isso. Clicar em um veículo o põe em "Comparar com". Todos entram como estão salvos: as mudanças do painel não contam.
- **Comparar com a pole real:** nas 11 pistas com telemetria, "Comparar com" traz também a **pole de 2025**. O gráfico mostra a velocidade real, a diferença aparece ao longo da volta e por setor, e o fantasma vira um Fórmula 1 no ritmo da pole. Tempo e velocidade são os medidos; a linha é aproximada, porque a posição na telemetria erra alguns metros. As voltas não vêm no repositório: baixe com `make poles` (ou `python -m validation.poles`), que leva uns 3 minutos na primeira vez, e recarregue a página.
- Os **setores**, acima do gráfico de velocidade, dividem a volta em três partes e mostram o tempo de cada uma e, com uma referência em **Comparar com**, a diferença em cada um: azul onde a volta atual ganha, laranja onde perde. A soma deles é o tempo de volta. Clique num setor para levar o carro até o começo dele; o fantasma vai junto. As divisas aparecem no mapa (S1, S2 e S3) e nos gráficos. Em 11 pistas são as **divisas oficiais da F1**, com erro de uns 10 m, e a faixa mostra também o tempo da pole de 2025 em cada setor. Nas outras 14 elas são estimadas: ficam em retas, para não dividir uma curva entre dois setores.
- A **visão do carro**, ao lado do mapa, mostra o veículo selecionado percorrendo o traçado no tempo real da volta, com câmera atrás ou a bordo. **Reiniciar** leva o carro de volta à largada, com o fantasma junto. No asfalto, a linha é verde onde ele acelera, amarela onde mantém a velocidade e vermelha onde freia. A seta amarela no mapa e o traço amarelo no gráfico mostram onde ele está; clique num gráfico para levá-lo até aquele ponto. Com uma referência em **Comparar com**, aparece um **carro fantasma**, translúcido, na linha tracejada. Os dois largam juntos a cada volta, e clicar num gráfico põe os dois juntos naquele ponto: o painel mostra quem ganhou tempo dali em diante. Quando o seu carro é o mais rápido, o fantasma fica para trás; a câmera "atrás do fantasma" mostra os dois. O formato do carro sai do nome do veículo e, se o nome não disser nada, dos parâmetros.
- O cálculo usa o **ar da altitude de cada pista**. Na Cidade do México, a 2.234 m, ele é 24% menos denso que no nível do mar: o carro anda mais nas retas e tem menos downforce nas curvas. A altitude e a densidade aparecem na lateral.
- Em 11 pistas, o cálculo usa também a **aderência** medida com a pole de 2025: em Spielberg o asfalto oferece uns 10% mais grip que a média, e em Sakhir uns 6% menos. Ela vale para todos os veículos, em curva, freada e tração, e aparece na lateral; nas outras 14 pistas, "não medida". Com ela, o tempo do Fórmula 1 2025 bate com a pole de 2025 por construção.
- O traçado é colorido pela velocidade (escuro = lento, claro = rápido); o gráfico inferior mostra o perfil de velocidade e o limite de grip. O eixo horizontal é a posição na linha central, igual para qualquer traçado.
- Entre os pontos de controle, a linha é a de **menor curvatura que cabe na pista**: ela passa pelos pontos e respeita as bordas. O carro fica inteiro na pista: o centro dele passa a pelo menos meia **largura** da borda. O **uso da zebra** deixa o carro passar da borda, até 1,5 m, só onde há zebra: por dentro das curvas e na saída delas. Os mapas não trazem as zebras, então a posição é estimada pela curvatura; ao aproximar o mapa, elas aparecem em vermelho. Ao trocar para um carro mais largo, os pontos perto da borda são puxados para dentro; os originais ficam guardados. Por isso poucos pontos já dão um traçado bom; cada ponto extra serve para desviar dele.

## Testes

```powershell
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m pytest --postgres   # inclui os de banco; precisa do Postgres no ar
node --test "tests/ui/*.test.js"              # movimento e modelos do carro; precisa do Node 21+, sem instalar pacotes
.\.venv\Scripts\pip install -e ".[dev,page]"  # só na primeira vez, para o comando abaixo
.\.venv\Scripts\python -m pytest --page tests/test_page.py   # a página num navegador; precisa do Chrome ou do Edge
```

Ou `make test`, `make test-db`, `make test-ui` e `make test-page`.

O teste da página sobe o app com um banco temporário e o usa como uma pessoa: otimiza, arrasta pontos, salva, compara
com a pole e clica nos gráficos. Qualquer erro no console ou pedido recusado também o faz falhar, e a imagem da tela no
momento da falha fica em `test-results/`. No GitHub, ela vem anexada à execução.

Os testes de banco criam bancos próprios no servidor e os apagam no fim,
sem mexer nos seus dados. Eles atualizam um banco antigo até a versão atual: ao criar uma coluna em `app/models.py`,
acrescente o `ALTER TABLE` em `migrate()`, no `app/seed.py`, ou eles falham.

O GitHub roda tudo isso a cada PR e a cada merge na `main`, no Python 3.12 e no 3.14
([.github/workflows/tests.yml](.github/workflows/tests.yml)).

## Validação com telemetria

O modelo foi comparado com as voltas da pole de F1 de 2025 em 11 pistas. A "Fórmula 1 2025", calibrada com elas, erra
1,7% no tempo de volta, em média, e 1,9% em pistas fora do ajuste. Com a aderência medida em cada pista, o erro nas
poles de 2024, descontado o nível dos carros daquele ano, cai de 1,9% para 0,6%. Os outros veículos têm parâmetros
aproximados. Conclusões e método em [docs/telemetria](docs/telemetria/README.md).

## Pistas e veículos

O seed cadastra os **25 circuitos** do
[TUMFTM/racetrack-database](https://github.com/TUMFTM/racetrack-database) (Silverstone, Spa,
Monza, Suzuka, Interlagos/Sao Paulo, Austin, etc. — center line medida por GPS + larguras) e
**13 veículos**, do kart ao F1 (Fórmula 1 2025, Fórmula genérica, IndyCar, LMP/Hypercar, Fórmula E,
Fórmula 4, GT, Stock Car Brasil, TCR, MotoGP, kart e dois carros de rua), com parâmetros
aproximados de massa, potência, grip mecânico e downforce por categoria.

Para adicionar outra pista, coloque um CSV no formato TUM
(`x_m, y_m, w_tr_right_m, w_tr_left_m`) em `data/tracks/`, a altitude dela em `data/track_altitudes.json`
(sem isso, vale o nível do mar) e rode `python -m app.seed` de novo — o seed é idempotente.

## Prints

<img width="1115" height="988" alt="image" src="https://github.com/user-attachments/assets/65a6d3bb-2b81-404f-aeaf-657df095007e" />

<img width="1114" height="990" alt="image" src="https://github.com/user-attachments/assets/43023b4f-4bba-4a7b-8b2a-8a90e1e19f5c" />


