# Racing Line Optimizer — Contexto do Projeto

> Documento de contexto. Abrir/colar no início de sessões com assistente de código.

## 1. O que é

Aplicação (desktop ou web) para **cálculo de traçado otimizado (racing line) em circuitos**.

O usuário configura um veículo (potência, capacidade de frenagem, massa, aerodinâmica, tipo de pneu), escolhe uma pista, e a aplicação:

1. Calcula o **traçado ideal** dentro dos limites da pista.
2. Exibe o traçado **dividido em N pontos de controle ajustáveis** pelo usuário.
3. Recalcula o **tempo previsto de volta em tempo real** conforme o usuário arrasta os pontos ou altera a configuração do carro.

O diferencial é o loop interativo: não é só "calcule a linha ótima", é "veja quanto você perde/ganha ao desviar dela".

## 2. Conceitos-chave do domínio

- **Racing line / traçado**: trajetória percorrida pelo carro dentro dos limites da pista.
- **Linha central (center line)**: eixo da pista, com largura à esquerda e à direita em cada ponto.
- **Curvatura (κ)**: inverso do raio da curva. Curvatura alta = curva fechada = velocidade limitada.
- **Diagrama GG / GGV**: envelope de aceleração máxima combinada (longitudinal × lateral), opcionalmente em função da velocidade (V). Traduz "quanto grip o carro tem". Usar grip para frear/acelerar reduz o grip disponível para curvar (elipse de atrito).
- **Apex**: ponto de curvatura máxima do traçado dentro de uma curva.
- **Quasi-steady-state (QSS)**: modelo que assume equilíbrio dinâmico instantâneo em cada ponto. Muito mais barato que modelo transiente e suficientemente preciso para lap time.
- **Minimum Curvature vs Minimum Lap Time (MLTP)**: duas formulações de otimização. Curvatura mínima é QP rápido e boa aproximação; MLTP é controle ótimo, mais preciso (~4% mais rápido) e muito mais caro.

## 3. Pipeline técnico

```
Pista (x, y, w_left, w_right)
        ↓
Parametrização: traçado = center_line + alpha_i * normal_i   (alpha ∈ [-w_left, +w_right])
        ↓
Linha de menor curvatura pelos pontos de controle, dentro dos limites → x(s), y(s)
        ↓
Curvatura κ(s) = (x'y'' - y'x'') / (x'² + y'²)^(3/2)
        ↓
Velocidade limitada por grip: v_max(s) = sqrt(a_y_max(v) / |κ(s)|)
        ↓
Forward pass  (limite de aceleração / potência)
Backward pass (limite de frenagem)
        ↓
Perfil de velocidade v(s) = min(v_grip, v_fwd, v_bwd)
        ↓
Tempo de volta = ∫ ds / v(s)
```

### 3.1 Cálculos por etapa

**Curvatura a partir da spline**
Derivadas primeira e segunda da spline paramétrica em função do comprimento de arco `s`.

**Velocidade limitada por grip**
`v_grip(s) = sqrt(a_y_max / |κ(s)|)`
Onde `a_y_max` vem do diagrama GG. Com downforce, `a_y_max` cresce com a velocidade → resolver iterativamente ou por ponto fixo.

**Forward-backward integration**
- Forward: partindo de cada apex, `v_{i+1}² = v_i² + 2·a_x_accel·Δs`, com `a_x_accel` limitado pelo menor entre (a) tração disponível no envelope GG dado o `a_y` já consumido pela curva, e (b) `F_motor(v)/m - arrasto/m`.
- Backward: mesma lógica no sentido inverso com `a_x_brake`.
- Combinação: elipse de atrito → `(a_x/a_x_max)² + (a_y/a_y_max)² ≤ 1`.

**Forças longitudinais**
- Tração: `F_x = min(torque_roda(v)/r_roda, μ·F_z)`
- Arrasto: `F_drag = 0.5·ρ·Cd·A·v²`
- Downforce: `F_down = 0.5·ρ·Cl·A·v²` → aumenta `F_z` → aumenta grip
- Resistência ao rolamento: `F_rr = Crr·m·g`

**Tempo de volta**
`t = Σ (Δs_i / v_médio_i)` — soma simples sobre os segmentos discretizados.

**Otimização do traçado (curvatura mínima)**
Minimizar `Σ κ(s)²` sujeito a `alpha_i ∈ [-w_left_i, w_right_i]`. Com spline linear nos `alpha`, vira um **problema quadrático (QP)** — resolvível com OSQP / quadprog em milissegundos.

## 4. Fontes de dados

### Pistas
| Fonte | Conteúdo |
|---|---|
| `TUMFTM/racetrack-database` | Center lines (x, y) + larguras esquerda/direita de 20+ circuitos F1/DTM. Formato CSV. Racelines de referência já otimizadas + perfis de curvatura. |
| OpenStreetMap | Traçados brutos de qualquer circuito mapeado (via Overpass API). Requer suavização e estimativa de largura. |

⚠️ A qualidade dos dados do racetrack-database varia por circuito (origem em GPS + imagens de satélite). Validar antes de usar em produção.

### Veículos e pneus
| Fonte | Conteúdo |
|---|---|
| `TUMFTM/laptime-simulation` (pasta inputs) | Parâmetros de veículos de referência + arquivos `ggv` e `ax_max_machines`. |
| Arquivos `.TIR` (Pacejka Magic Formula) | Coeficientes de pneu padrão da indústria. |
| FSAE Tire Test Consortium | Dados reais de teste de pneu (requer cadastro/licença). |
| FastF1 (Python) | Telemetria real de F1: velocidade, GPS, tempos de setor — **para validação**, não para input. |

### Formato de entrada do TUM (referência)
- `tracks/*.csv`: `[x_m, y_m, w_tr_right_m, w_tr_left_m]`
- `veh_dyn_info/ggv.csv`: envelope de aceleração por velocidade
- `veh_dyn_info/ax_max_machines.csv`: aceleração máxima do trem de força **sem arrasto** (`F_x_drivetrain / m_veh`)
- `frictionmaps/`: mapas de atrito espacialmente resolvidos (opcional)

## 5. Repositórios de referência

| Repo | Uso |
|---|---|
| `TUMFTM/racetrack-database` | Dados de pistas |
| `TUMFTM/global_racetrajectory_optimization` | Otimização de traçado (curvatura mínima, shortest path, MLTP) |
| `TUMFTM/laptime-simulation` | Simulação QSS de tempo de volta em Python |
| `TUMFTM/trajectory_planning_helpers` | Funções auxiliares: splines, vetores normais, curvatura |

## 6. Arquitetura proposta

```
racing-line-optimizer/
├── engine/              # núcleo de cálculo (puro, sem UI)
│   ├── track/           # parsing, spline da center line, normais, larguras
│   ├── geometry/        # spline do traçado, curvatura, comprimento de arco
│   ├── vehicle/         # modelo do carro, GG diagram, forças
│   ├── solver/          # forward-backward, lap time
│   └── optimizer/       # QP de curvatura mínima
├── api/                 # camada de serviço (se web)
├── ui/                  # canvas interativo, pontos arrastáveis
└── data/                # pistas e veículos
```

**Decisão de stack pendente.** Opções:
- **Python (protótipo) → Go (produção)**: valida a matemática rápido com numpy/scipy, depois porta o hot path.
- **Go + WASM**: engine compilada para o browser, recálculo local sem round-trip de rede.
- **Python + FastAPI + frontend web**: mais rápido de entregar, mas latência de rede no loop interativo.

**Requisito não-funcional crítico:** o recálculo do tempo de volta ao arrastar um ponto precisa ser < ~16ms para parecer "tempo real". O forward-backward é O(n) sobre os pontos discretizados — viável. A otimização QP completa é mais lenta e deve ficar num botão explícito ("Otimizar"), não no loop de arrasto.

## 7. Roadmap

### Fase 1 — Pesquisa e baseline
- [ ] Clonar e rodar `laptime-simulation` e `global_racetrajectory_optimization`
- [ ] Entender os formatos de entrada (track CSV, ggv, ax_max_machines)
- [ ] Reproduzir um tempo de volta conhecido de um circuito do database
- [ ] Documentar as premissas do modelo QSS deles

### Fase 2 — Motor próprio (MVP)
- [ ] Parser de pista (CSV do TUM) + spline da center line + vetores normais
- [ ] Representação do traçado por deslocamento lateral `alpha` nos pontos de controle
- [ ] Cálculo de curvatura da spline
- [ ] Modelo de veículo simples: massa, potência, `a_x_brake_max`, `a_y_max` constante
- [ ] Forward-backward integration + tempo de volta
- [ ] **Critério de aceite:** dado um traçado fixo, o tempo calculado bate com o do TUM dentro de uma margem aceitável

### Fase 3 — Interatividade
- [ ] Renderização da pista + traçado em canvas
- [ ] Pontos de controle arrastáveis com clamp nos limites da pista
- [ ] Recálculo do lap time no drag (< 16ms)
- [ ] Painel de configuração do veículo com recálculo reativo
- [ ] Visualização do perfil de velocidade e do delta vs. traçado de referência

### Fase 4 — Otimização
- [ ] QP de curvatura mínima → botão "Otimizar traçado"
- [ ] Comparação visual: traçado do usuário vs. traçado ótimo
- [ ] Modelo de veículo refinado: downforce, GGV dependente de velocidade, curva de torque, marchas

### Fase 5 — Dados reais
- [ ] Importação de pistas via OpenStreetMap
- [ ] Suporte a coeficientes Pacejka via `.TIR`
- [ ] Validação contra telemetria FastF1

## 8. Riscos e pontos de atenção

- **Precisão do modelo:** QSS ignora transientes (transferência de carga, resposta do pneu). Aceitável para comparação relativa de traçados; não confiar em valores absolutos de lap time sem validação.
- **Qualidade dos dados de pista:** larguras extraídas de satélite têm erro. Elevação e banking geralmente não estão nos datasets — o modelo assume pista plana por padrão.
- **Performance no loop interativo:** cuidado com recálculo de spline completa a cada frame; considerar recálculo local apenas no segmento afetado.
- **Licenças:** o código dos repos da TUM é LGPL-3.0, e o deste projeto é MIT: não copiar trechos deles. Dado novo entra em `data/README.md` com a origem e a licença.

## 9. Decisões tomadas (2026-08-02)

- **Stack:** Python + FastAPI + frontend web (HTML/JS vanilla, canvas).
- **Plataforma:** aplicação web.
- **Modelo de veículo:** GG constante na Fase 2; dependência de velocidade (downforce/GGV) fica para a Fase 4.
- **Pontos de controle:** o usuário cria os próprios pontos clicando na pista (mínimo 3); arrasta para ajustar, duplo clique remove.
- **Traçado entre os pontos (2026-12-27):** menor curvatura com os limites da pista dentro do cálculo (`engine/geometry.py` + `engine/qp.py`); o otimizador usa a mesma função, sem pontos fixos. Substitui a spline em x/y com corte na borda: o corte criava quinas, e o tempo de volta dependia do número de amostras.
- **Otimização por veículo (2026-12-27):** o botão minimiza o tempo de volta simulado, e não mais a curvatura (`engine/optimizer.py`). É uma busca local no modelo QSS, não um MLTP completo.
- **Otimizador estável (2026-12-27):** cada passo é um QP que decide linha e velocidade juntas, com os limites do carro em todas as amostras (`engine/lap_model.py` + `engine/lap_qp.py`). A versão anterior seguia só o gradiente do tempo e travava em pontos diferentes: mudar o carro em 0,5% mudava a volta em até 1%. Começar de vários lugares foi testado e descartado, porque os outros inícios paravam em linhas 1% a 4% piores. Hoje, partir da linha central ou da borda da pista muda a volta em 0,02% na média e em até 0,12% numa pista isolada. Depois de escolher os pontos de controle, a busca é refeita só com as linhas que eles desenham.
- **Validação com telemetria (2026-12-27):** voltas da pole de 2025 pela OpenF1 (`validation/`, conclusões em `docs/telemetria/`). O FastF1 foi descartado porque o servidor da F1 que ele usa passou a exigir login.
- **Fórmula 1 2025 (2026-12-27):** veículo calibrado com as voltas da pole (`validation/calibrate.py`). O modelo ganhou um teto de freada opcional (`a_brake_cap`); sem ele, a freada cresce sempre com o downforce.
- **Visão do carro (2026-12-27):** WebGL 2 puro em `ui/`, sem biblioteca, para manter a tela sem etapa de build. `lap-motion.js` transforma a volta em movimento, `car-models.js` e `scenery.js` montam as malhas, `gl.js` desenha e `drive-view.js` cuida de câmera e animação. A pista é plana, como no modelo.
- **Margem pela largura do carro (2026-12-27):** cada veículo tem `width`, e o centro dele passa a pelo menos meia largura da borda (`Vehicle.edge_margin`). Antes eram 0,5 m para todos, e um carro de 2 m ficava até 0,5 m para fora. O parâmetro `margin` de `/api/optimize` saiu: ele só valia para o otimizador, e não para a linha desenhada.
- **Carro fantasma (2026-12-27):** a volta de "Comparar com" anda como um segundo carro, no mesmo relógio. `meetAt` acerta o relógio dele para os dois passarem juntos por um ponto; a diferença mostrada é a do gráfico, contada desde esse ponto.
- **Uso da zebra (2026-12-27):** `kerb_use` por veículo, padrão 0; só o Fórmula 1 2025 usa (1 m). As zebras são estimadas pela curvatura em `engine/track.py` (`_kerbs`), por dentro das curvas e na saída, e a tela desenha as mesmas. Liberar a borda inteira dava erro parecido na telemetria, mas o carro andava na grama antes das curvas. Bordas com menos de 3 m de raio não têm zebra: os pontos da linha se amontoariam no centro da curva.
- **Tempos por setor (2026-12-28):** três setores por pista, calculados em `engine/track.py` (`_sector_starts`) e enviados em `sector_starts`; não ficam no banco. Cada divisa é o ponto de reta mais próximo do terço da volta: com terços exatos, 16 das 50 divisas cairiam numa curva, que ficaria dividida entre dois setores. Dependem só da pista, para valerem igual para qualquer traçado e veículo. A tela arredonda o tempo acumulado, e não o de cada setor, para a soma bater com o tempo de volta. Valem nas pistas sem setores oficiais.
- **Setores oficiais (2026-12-28):** em 12 pistas, as divisas vêm da volta da pole (`validation/sectors.py` → `data/official_sectors.json`, lido por `app/sectors.py` pelo nome da pista). O relógio da volta na OpenF1 está 0,56 s atrasado em relação ao da telemetria, medido pelas velocidades oficiais; os mapas da FIA de quatro pistas confirmam as divisas, com 11 m de diferença média. O setor 1 começa na linha de chegada, que fica antes do início do mapa, então ele passa pelo fim da volta. As cinco pistas com mapa diferente do atual ficam com as divisas estimadas.
- **Ar pela altitude (2026-12-28):** `air_density(altitude)` em `engine/vehicle.py` e `Vehicle.air_density`, preenchido pela pista em `services.on_track_air`. A altitude fica em `data/track_altitudes.json`, lida por nome em `app/track_data.py`, fora do banco. Só a pressão cai com a altitude; a atmosfera padrão também esfria o ar, e daria 8% a mais de densidade que a medida na Cidade do México. O clima real de cada sessão foi testado e não melhorou o erro. A potência não muda: vale para motor turbo.
- **Pole real na comparação (2026-12-28):** `validation/poles.py` monta a volta da telemetria em `data/telemetry/poles/` (fora do Git: a OpenF1 não dá permissão explícita para republicar) e `/api/tracks/{id}` a devolve em `pole_lap`, nula se não foi baixada. Tempo e velocidade são os medidos; a linha é aproximada. Na visão 3D cada carro tem o próprio modelo, porque o fantasma da pole é sempre um Fórmula 1.
- **Arquivos da tela sem cache cego (2026-12-28):** o servidor manda `Cache-Control: no-cache`, e o navegador confere a cada carregamento se eles mudaram. Sem isso, ele misturava arquivos novos com cópias antigas depois de uma atualização.
- **Aderência por pista (2026-12-28):** `data/track_grip.json`, gerado por `validation/grip.py`, multiplica os limites do pneu de todos os veículos (`Vehicle.on_track`, chamado em `services.on_track`). É ajustada com a pole de 2025 e conferida com as de 2024 e 2023. A calibração do Fórmula 1 2025 não a usa, para uma não depender da outra: ao recalibrar, refaça a aderência. Testados e descartados: composto do pneu (o efeito teria de ser várias vezes o real), DRS e energia elétrica (não melhoram a volta).
- **O que mais melhora a volta (2026-12-28):** `engine/gains.py` e `/api/gains` recalculam a volta com cada parâmetro cerca de 2% melhor, em passos redondos. O traçado fica o mesmo: em 16 combinações de pista e carro, otimizar de novo mudou o resultado em 0,012 s na média, menos que a variação do otimizador, e custaria segundos em vez de uns 35 ms. A tela pede a análise depois de cada volta, mas não enquanto um ponto é arrastado.
- **Asa ideal (2026-12-28):** `engine/wing.py` e `/api/wing` testam sete asas, cada uma no traçado otimizado para ela, e suavizam a curva para tirar a variação do otimizador (até 0,1 s). O traçado não pode ficar fixo, como em `gains.py`: o do carro tem curvas de pé cravado no limite, e qualquer asa menor pareceria segundos pior. O custo em arrasto tem dois números para todos os carros, ajustados em `validation/wings.py`; a ordem das pistas foi conferida com o arrasto medido das equipes e com a nota da Pirelli. A tela conta as asas a partir da original (`state.wingBase`), para testar de novo não mudar a ideal. Testados e descartados: partir da linha da asa vizinha (só 20% mais rápido) e calcular em threads (mais lento).
- **Veículos salvos (2026-12-28):** os 13 do seed são os originais, reconhecidos pelo nome (`original` em `VehicleOut`), e a API recusa alterá-los ou excluí-los com 403: o seed os regrava, e as comparações com a pole usam um deles. `base_cl_a` e `base_cd_a` guardam a asa que o carro tinha antes de receber a ideal; sem elas, a ideal seria contada a partir da já aplicada e mudaria a cada vez que o carro fosse salvo e testado. Quem calcula ignora as duas: só a tela as usa (`state.wingBase`).
- **Comparação entre carros (2026-12-28):** só na tela, sem rota nova: a referência `car-<id>` pede `/api/optimize` para o veículo salvo e guarda a volta em `state.carLaps`, por pista e parâmetros. Cada carro usa o próprio traçado otimizado; o atual é o da pessoa, e a tela sugere otimizá-lo quando não sabe se já foi. O resumo por curva não vale entre carros: com um kart e um F1, uma "curva" cobria meia pista. No lugar dele, vão as velocidades.
- **Desfazer e refazer (2026-12-28):** só na tela. Cada passo guarda uma foto do que ele muda (`takeSnapshot`): sempre os pontos; em otimizar, também qual traçado eles são e a comparação com a linha anterior; na asa ideal, também a asa do carro. Mudanças nos outros parâmetros do veículo não entram: o campo tem o Ctrl+Z dele.
- **Lembrar a tela (2026-12-28):** `saveScreen` grava em `localStorage`, meio segundo depois de cada mudança e ao sair da página. Pista e veículo vão pelo nome, porque os ids mudam se o banco for refeito; do veículo vão só os parâmetros que diferem do salvo, para uma recalibração não ficar escondida atrás de uma cópia antiga. Ao mudar o formato, aumente `SCREEN_VERSION`. Como recarregar deixou de descartar as mudanças, a tela avisa o que não está salvo e tem um botão para descartar.
- **Tabela de tempos (2026-12-28):** só na tela, sem rota nova. `computeRanking` pede `/api/optimize` para um veículo por vez, para o servidor continuar atendendo o resto da página, e para se a pista mudar. `bestLap` guarda as voltas em `state.carLaps` e é a mesma da comparação entre carros: uma volta pedida pelas duas é calculada uma vez só. A linha de um carro alterado perde o tempo, porque a chave são os parâmetros dele.
- **Pista molhada (2026-12-29):** `surface` ("dry", "damp" ou "wet") em todo pedido com pista e carro; `services.surroundings` multiplica a aderência da pista por `SURFACE_GRIP` (`app/track_data.py`), medido por `validation/rain.py`. É um fator só, para curva, freada e tração: o erro por setor não pediu mais que isso. Na tela, a condição entra em `carKey`, que identifica toda volta guardada; uma chave sem ela misturaria seco e molhado. O brilho do asfalto é o `wetness` dos programas de vídeo em `ui/gl.js`.
- **Estratégia de corrida (2026-12-29):** é um simulador, e não uma previsão, porque a previsão não passou no critério fixado antes (`docs/telemetria/corrida.md`): 57% de acerto no número de paradas, contra 62% de dizer sempre "2". A conta fica toda em `ui/strategy.js`, para responder enquanto o desgaste é arrastado; `validation/race.py` tem a mesma em `race_cost`, para a conferência. `data/race.json` traz voltas, tempo de parada e desgaste de cada ano, e chega à tela em `race`, no detalhe da pista. O combustível fica de fora porque muda o tempo, mas não a escolha.
- **Toque e telas pequenas (2026-12-28):** o mapa usa pointer events. Com o dedo, um ponto só se move se já estiver escolhido (`state.picked`) ou depois de 200 ms parado: num celular, os 96 pontos cobrem boa parte do mapa, e rolar a página mudaria o traçado. O navegador rola (`touch-action: pan-y`), a não ser que o gesto seja do mapa, e aí `touchstart` e `touchmove` são cancelados. Até 900 px, a página tem uma coluna, com a lateral entre a visão do carro e os gráficos. Testado com toques simulados no Chrome e no Edge.
- **Mapa novo de Barcelona (2026-12-30):** `validation/osm_map.py` troca, no CSV da TUM, só os trechos que mudaram, pela linha do OpenStreetMap. A emenda exige as duas linhas próximas e no mesmo sentido: só próximas, viravam uma quina. Melbourne e Yas Marina não passaram nos critérios (`docs/telemetria/README.md`). Barcelona fica fora da calibração do carro (`LEFT_OUT`). Ao trocar um mapa, ponha em `app/map_update.py` a impressão digital do antigo: o seed então atualiza o banco, converte os traçados salvos e grava antes uma cópia em `data/backups/`. Um mapa mudado pela pessoa não é tocado.
- **Mapa de Ímola (2026-12-30):** a primeira pista que a TUM não tem. `validation/photo_map.py` desenrola a volta do OpenStreetMap numa faixa reta de foto aérea e acha as duas linhas brancas; o meio e a largura saem delas. Nada da telemetria entra no mapa: a licença dela não combina com a ODbL. A volta é seguida reta de ponto a ponto, e não por uma curva suave: nas retas, com pontos a centenas de metros, a curva saía até 10 m do lugar. `validation/osm_map.py` ainda usa a curva, com até 4,6 m de desvio em Barcelona e 12,5 m em Yas Marina. Ímola fica fora da calibração (`LEFT_OUT`), porque a foto dá quase 1 m a mais de largura que a TUM. Lusail e Jeddah esperam uma foto com licença aberta. Critérios em `docs/telemetria/README.md`.
- **Teste num tablet de verdade (2026-12-30):** Galaxy Tab S10 FE, Android 17, Chrome 159, deitado e em pé, pelo cabo (`adb reverse`). Os gestos com um dedo são toques do próprio Android; a pinça foi sintética, feita pelo Chrome do aparelho. A visão 3D fica em 60 quadros por segundo, com menos de 2,5 ms de cálculo por quadro. O único defeito: rolar a página a partir do controle de desgaste mudava o valor, porque o navegador o move já no primeiro toque; no `pointercancel` ele volta. Não testado no iPhone.
- **Abrir na rede (2026-12-28):** só o `make lan` (`app/lan.py`) atende outros aparelhos. O app não tem senha, então os outros comandos continuam só neste computador.
- **Porta da página (2026-12-29):** `PORT` no `.env`, 8000 por padrão, lida por `app/config.py`; `make run` usa `app/server.py`. Ele e o `app/lan.py` conferem antes se alguém já atende nela: no Windows, um servidor em 0.0.0.0 e outro em 127.0.0.1 abrem a mesma porta sem erro, e `localhost` cai sempre no segundo.
- **Testes automáticos (2026-12-28):** GitHub Actions a cada PR e na `main` (`.github/workflows/tests.yml`): Python 3.12 e 3.14, com o Postgres do `docker-compose.yml`, e a tela no Node. `tests/test_migration.py` parte das tabelas mais antigas que o `migrate()` atualiza e compara com um banco novo; só roda com `--postgres`.
- **Arquivos da tela (2026-12-29):** o `ui/app.js` tinha 2.165 linhas e virou um arquivo por assunto. Continuam scripts comuns, no mesmo escopo e sem etapa de build, na ordem do `index.html`. As contas ficam em arquivos sem DOM (`compare.js`, `strategy.js`, `lap-motion.js`), testados no Node, e cada painel no seu (`reference.js`, `strategy-panel.js`, `drive-panel.js`), junto com os eventos dele. O `app.js` só junta as partes: `recompute`, `render` e o carregamento. `tests/ui/page-files.test.js` recusa um nome repetido entre dois arquivos e um arquivo fora do `index.html`.
- **Licença (2026-12-29):** MIT para o código e a documentação, em nome de Lucas Maciel; os dados mantêm a licença da origem, em `data/README.md`. As pistas são cópias idênticas das da TUM (LGPL-3.0), menos Barcelona, que tirou a linha central do OpenStreetMap, e Ímola, que não vem da TUM (OpenStreetMap e fotos da Regione Emilia-Romagna, CC BY 4.0): como a ODbL só aceita ela mesma ou uma compatível para dados derivados, os avisos das duas ficam juntos, e o mapa mostra o crédito. As medidas da F1 seguem a CC BY-NC-SA da OpenF1, só para uso não comercial. O gráfico com a velocidade da pole de Suzuka saiu de `docs/telemetria/`, porque mostrava a volta real inteira. É uma leitura dos termos, e não um parecer jurídico.
- **`main` protegida (2026-12-29):** uma regra do GitHub só libera o merge por PR e com as cinco verificações de teste passando, e impede apagar a `main` ou reescrever o histórico dela. Vale também para quem administra, e não exige aprovação de outra pessoa. As verificações são citadas pelo nome: ao renomear uma em `tests.yml`, atualize a regra.
- **Teste da página (2026-12-28):** `tests/test_page.py` usa o app num navegador, com o Playwright e o Chrome ou o Edge instalado; só roda com `--page`. O banco é um SQLite temporário e a pole de Spa é uma volta calculada, porque a real fica fora do Git. No GitHub, roda em duas máquinas ao mesmo tempo ("Tela: página 1 de 2" e "2 de 2"): `--part N/TOTAL`, no `tests/conftest.py`, alterna os testes entre as partes, e um teste novo entra sozinho numa delas.
- **README e guia de uso (2026-12-28):** o README tem só o essencial, e o que cada parte da página faz fica em `docs/uso.md`, por assunto. Uma função nova da tela entra no guia, e no README só se mudar o que o projeto oferece. As imagens de `docs/imagens/` são da página de verdade; refaça as que mostrarem uma parte alterada. Elas não mostram a volta da pole, que não pode ser republicada.
- **Persistência:** PostgreSQL (Docker Compose) via SQLAlchemy; dados iniciais via seed idempotente (`python -m app.seed`) — pista Silverstone (TUM) + 2 veículos de exemplo + traçado padrão na center line.
