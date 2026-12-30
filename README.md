# Racing Line Optimizer

[![Testes](https://github.com/lucaselmaciel/racing-time-optimizer/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/lucaselmaciel/racing-time-optimizer/actions/workflows/tests.yml)

Escolha uma pista e um carro, desenhe o traçado e veja na hora o tempo de volta. Ou deixe o otimizador achar a melhor
linha para aquele carro, em cerca de meio segundo. São 27 circuitos e 13 veículos, do kart ao Fórmula 1, e tudo roda no
seu computador, numa página do navegador.

![A tela do app: o mapa de Interlagos com o traçado, a visão do carro na pista, o gráfico de velocidade e o painel do veículo](docs/imagens/tela.webp)

*Interlagos com a Fórmula 1 2025. O carro translúcido e a linha tracejada são o traçado de antes de otimizar, 3,16 s mais
lento.*

## O que dá para fazer

- **Desenhar o traçado** com pontos que você arrasta no mapa, ou **otimizá-lo** para o carro escolhido.
- **Andar na pista** em 3D, com a câmera atrás ou a bordo e a linha mostrando onde o carro acelera e onde freia.
- **Comparar** dois traçados, dois carros ou a sua volta com a pole de 2025: um carro fantasma, a velocidade, os setores e
  onde cada um ganha tempo.
- **Pôr a pista na chuva**, úmida ou molhada, com a perda de grip medida em voltas reais de F1.
- **Montar o seu carro**: mudar massa, potência, grip e aerodinâmica, e salvar com o nome que quiser.
- **Descobrir onde está o tempo**: quanto vale melhorar cada parâmetro, qual é a asa ideal para a pista e a tabela de
  tempos de todos os veículos.
- **Simular a estratégia de uma corrida**: escolher quanto o pneu se desgasta e ver quantas paradas compensam, e quando.

<p>
  <img src="docs/imagens/comparar-carros.webp" width="39%" align="top" alt="O Hypercar e o GT translúcido lado a lado na pista, cada um com a sua linha">
  <img src="docs/imagens/comparar-graficos.webp" width="59%" align="top" alt="Gráficos de velocidade e de diferença de tempo entre o Hypercar e o GT, com os três setores">
</p>

*Um Hypercar contra um GT em Interlagos: 12,10 s de diferença, cada um no melhor traçado para ele.*

<p>
  <img src="docs/imagens/tempos.webp" width="49%" align="top" alt="Tabela com o tempo de volta dos 13 veículos em Monza">
  <img src="docs/imagens/asa.webp" width="49%" align="top" alt="Curva do tempo de volta para cada nível de downforce em Monza, com a asa ideal marcada">
</p>

*Em Monza: os tempos dos 13 veículos e a asa ideal da Fórmula 1 2025, com 6% menos downforce que a dela.*

## Como rodar

Você precisa do Python 3.12 ou mais novo, do Docker, para o banco, e de um navegador com WebGL 2, para a visão do carro.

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
.\.venv\Scripts\python -m app.server                   # servidor
```

Abra <http://localhost:8000>. Outros alvos: `make test`, `make seed`, `make db-down`, `make help`.

Depois de atualizar o projeto, rode `make dev` de novo: ele também atualiza o banco, sem mexer no que você salvou.

Configuração via `.env` (copie de `.env.example`):

- `PORT`: porta da página. Padrão: `8000`. Se outro projeto já a usar, escolha outra, como `PORT=8001`, e abra
  <http://localhost:8001>. Os traçados e veículos salvos continuam lá, mas a página não lembra o que estava na tela com a
  porta antiga. Para trocar só uma vez: `make dev PORT=8001`.
- `DB_PORT`: porta do Postgres na sua máquina, usada pelo Docker Compose e pela aplicação. Padrão: `5432`. Se ela já
  estiver em uso por outro projeto, use por exemplo `DB_PORT=5433`.
- `DATABASE_URL`: opcional, para usar um banco fora do Docker Compose. Preenchida, ela ignora a `DB_PORT`.

### No tablet ou no celular

A página também funciona com o toque e em telas pequenas. O `make dev` atende só o seu computador; para abri-la em outro
aparelho da mesma rede, use:

```powershell
make lan       # ou, com o banco já no ar: .\.venv\Scripts\python -m app.lan
```

Ele mostra o endereço para abrir no aparelho. **Use só numa rede de confiança:** o app não tem senha, e quem estiver nela pode
ver, mudar e excluir o que está salvo. Na primeira vez, o Windows pergunta se o Python pode usar a rede: permita nas redes
privadas. Se a página não abrir no aparelho, veja nas configurações do Windows se a sua rede está marcada como privada.

## Primeiros passos

1. Na lateral, escolha a **pista** e o **veículo**.
2. Clique em **Otimizar traçado**. A linha de antes vira a referência da comparação.
3. **Arraste um ponto** no mapa e veja quanto tempo o desvio custa. Clicar na pista cria um ponto, o duplo clique remove, e
   Ctrl+Z desfaz.
4. Veja a volta na **visão do carro**, ao lado do mapa. Um clique no gráfico de velocidade leva o carro até aquele ponto.
5. Em **Comparar com**, escolha outro carro e veja onde cada um ganha tempo.

O resto está no **[guia de uso](docs/uso.md)**: salvar traçados e carros, setores, pole real, chuva, zebra, asa ideal e o
que o cálculo leva em conta.

## Quanto dá para confiar nos tempos

O modelo foi comparado com as voltas da pole de F1 de 2025 em 14 pistas. A "Fórmula 1 2025", calibrada com 11 delas, erra
1,7% no tempo de volta, em média, e 1,9% em pistas fora do ajuste. Com a aderência medida em cada pista, o erro nas
poles de 2024, descontado o nível dos carros daquele ano, cai de 1,5% para 0,6%. Na chuva, a perda de grip
vem de 16 voltas de F1 com pneu de chuva. Os outros veículos têm parâmetros aproximados. Conclusões e método em [docs/telemetria](docs/telemetria/README.md).

## Pistas e veículos

O seed cadastra **27 circuitos**: Barcelona, Ímola e Miami, com mapas feitos por este projeto, e 24 do
[TUMFTM/racetrack-database](https://github.com/TUMFTM/racetrack-database)
(Silverstone, Spa, Monza, Suzuka, Interlagos/Sao Paulo, Austin, etc., com a linha central do OpenStreetMap e as larguras
medidas em imagens de satélite). Cadastra também **13 veículos**: Fórmula 1 2025, Fórmula genérica, IndyCar, LMP/Hypercar, Fórmula E,
Fórmula 4, GT, Stock Car Brasil, TCR, MotoGP, kart e dois carros de rua.

Para adicionar outra pista, coloque um CSV no formato TUM (`x_m, y_m, w_tr_right_m, w_tr_left_m`) em `data/tracks/`, a
altitude dela em `data/track_altitudes.json` (sem isso, vale o nível do mar) e rode `python -m app.seed` de novo: as
pistas já cadastradas e o que você salvou não mudam.

**Barcelona**, **Ímola** e **Miami** têm as bordas medidas em fotos aéreas abertas, com o traçado de hoje. **Melbourne**, **Yas Marina** e
**Zandvoort** ainda são os circuitos de antes das reformas ([por quê](docs/telemetria/README.md#os-mapas-medidos-em-fotos)).

Quem já usava o app recebe as pistas novas e o mapa novo de Barcelona no próximo `make dev`. Os traçados salvos em Barcelona passam
para ele, no mesmo lugar do asfalto, e uma cópia de como tudo estava fica em `data/backups/`. Quem ainda tinha o mapa original, com a
chicane, perde os pontos dos trechos que mudaram. Otimize os traçados de novo: o mapa anterior errava uns 2 m, e até 3 m em alguns
pontos, e um traçado ótimo nele fica alguns segundos mais lento no novo. Se você baixou as voltas da pole, rode também `make poles`.

## Como o projeto é organizado

| Pasta | O que tem |
|---|---|
| `engine/` | O cálculo, em numpy e scipy: geometria do traçado, modelo do veículo, tempo de volta e otimizador |
| `app/` | A API, em FastAPI, com SQLAlchemy e PostgreSQL |
| `ui/` | A tela, em HTML e JavaScript puros, sem etapa de build. Cada arquivo cuida de um assunto, e o fim do `index.html` os lista. A visão do carro usa WebGL 2, sem bibliotecas |
| `validation/` | A comparação com a telemetria real da F1 |
| `data/` | As pistas, com altitude, aderência, setores oficiais e desgaste de pneu |

O tempo de volta vem de um modelo quasi-estático (QSS): em cada ponto, o carro anda no limite do grip, que cresce com o
downforce, da potência ou da freada. O contexto do domínio e as decisões do projeto estão em
[.claude/CONTEXT.md](.claude/CONTEXT.md).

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
momento da falha fica em `test-results/`. No GitHub, ela vem anexada à execução. É o mais demorado: com `--part 1/2` e
`--part 2/2`, dá para rodar as duas metades ao mesmo tempo, em dois terminais.

Os testes de banco criam bancos próprios no servidor e os apagam no fim, sem mexer nos seus dados. Eles atualizam um banco
antigo até a versão atual: ao criar uma coluna em `app/models.py`, acrescente o `ALTER TABLE` em `migrate()`, no
`app/seed.py`, ou eles falham.

O GitHub roda tudo isso a cada PR e a cada merge na `main`, no Python 3.12 e no 3.14
([.github/workflows/tests.yml](.github/workflows/tests.yml)).

## Licença

O código e a documentação têm a [licença MIT](LICENSE): você pode usar, mudar e distribuir, mantendo o aviso de autoria.

Os dados têm as licenças de quem os fez, com os avisos completos em [data/README.md](data/README.md):

- **Pistas:** [TUMFTM/racetrack-database](https://github.com/TUMFTM/racetrack-database) (LGPL-3.0), com a linha central de
  [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL). O crédito vale também para as pistas que
  aparecem nas imagens da documentação. As bordas de três pistas foram medidas em fotos aéreas: Barcelona, do
  [ICGC](https://www.icgc.cat/) (CC BY 4.0); Ímola, da [Regione Emilia-Romagna](https://geoportale.regione.emilia-romagna.it/) (CC BY 4.0); e
  Miami, do Departamento de Agricultura dos Estados Unidos (domínio público).
- **Altitudes:** Copernicus DEM, pela [Open-Meteo](https://open-meteo.com/) (CC BY 4.0).
- **Medidas da Fórmula 1:** feitas com dados da [OpenF1](https://openf1.org) (CC BY-NC-SA 4.0), **só para uso não comercial**.

O projeto não tem ligação com a Fórmula 1, a FIA nem com as outras categorias e circuitos citados.
