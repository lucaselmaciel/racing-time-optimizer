# De onde vêm os dados

A [licença MIT](../LICENSE) do projeto vale para o código, e não para os dados desta pasta: eles vêm de terceiros, ou foram
medidos a partir de dados de terceiros, e cada um segue a licença da origem. Quem copiar os arquivos precisa manter estes
avisos.

| Arquivo | Origem | Licença |
|---|---|---|
| `tracks/*.csv`, menos os três abaixo | TUM, a partir do OpenStreetMap | LGPL-3.0 e ODbL 1.0 |
| `tracks/catalunya.csv`, `imola.csv` e `miami.csv` | OpenStreetMap e fotos aéreas abertas | ODbL 1.0, com o crédito das fotos |
| `track_altitudes.json` | Copernicus DEM, pela Open-Meteo | Licença do Copernicus DEM e CC BY 4.0 |
| `official_sectors.json`, `track_grip.json`, `race.json` | Medidas deste projeto, com dados da OpenF1 | CC BY-NC-SA 4.0: **só para uso não comercial** |

## Pistas

Os arquivos, menos os de Barcelona, Ímola e Miami, são cópias, sem mudança no conteúdo, dos de
[TUMFTM/racetrack-database](https://github.com/TUMFTM/racetrack-database) (commit `e59595d`, de 18/09/2021), da Universidade
Técnica de Munique. Só os nomes mudaram: aqui são em minúsculas, e `IMS.csv` virou `indianapolis.csv`.

- **Licença da TUM:** [LGPL-3.0](tracks/LGPL-3.0.txt), que complementa a [GPL-3.0](tracks/GPL-3.0.txt).
- **Linha central:** a TUM a tirou do OpenStreetMap e a suavizou. © OpenStreetMap contributors, disponível sob a
  [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/); veja
  [openstreetmap.org/copyright](https://www.openstreetmap.org/copyright). O crédito também aparece no mapa da
  página. Quem publicar uma versão modificada destas linhas precisa usar a mesma licença.
- **Larguras:** a TUM as mediu em imagens de satélite.

### Pistas medidas em fotos

Os mapas de Barcelona, Ímola e Miami foram feitos por este projeto em 30/12/2026, por `validation/photo_map.py`, e não têm larguras nem linhas da
TUM; o de Barcelona só foi posto nas coordenadas do mapa antigo. O OpenStreetMap diz por onde a pista passa, e os arquivos seguem a ODbL. O
meio e as larguras foram medidos nestas fotos aéreas, que não estão no repositório: o programa as baixa.

| Arquivo | OpenStreetMap | Foto | Licença da foto |
|---|---|---|---|
| `catalunya.csv` | relação 284540 | [Ortofoto de Catalunya de 25 cm, 2025](https://www.icgc.cat/en/Geoinformation-and-Maps/Data-and-products/Image/Territorial-Orthophoto), do Institut Cartogràfic i Geològic de Catalunya (ICGC) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `imola.csv` | relação 9291096 | [Ortofoto RER 2022 RGB](https://geoportale.regione.emilia-romagna.it/catalogo/dati-cartografici/cartografia-di-base/immagini/layer-10), da Regione Emilia-Romagna | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `miami.csv` | sete trechos, listados no programa | NAIP de 17/11/2025, do U.S. Department of Agriculture, Farm Service Agency, pelo [Planetary Computer](https://planetarycomputer.microsoft.com/dataset/naip) | [Domínio público](https://www.fpacbc.usda.gov/geospatial-services/customer-services) |

## Altitudes

Um valor por pista, arredondado para o metro, do Copernicus DEM GLO-90, pela
[API de elevação da Open-Meteo](https://open-meteo.com/en/docs/elevation-api), que oferece os dados sob a
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Avisos exigidos pela
[licença do Copernicus DEM](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM):

> produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under
> COPERNICUS by the European Union and ESA; all rights reserved.
>
> The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the
> Copernicus WorldDEM™-90.

## Medidas da Fórmula 1

O começo de cada setor, o tempo da pole, a aderência, o desgaste dos pneus e o tempo perdido na parada foram medidos por
este projeto com a telemetria da [OpenF1](https://openf1.org) (o método está em [docs/telemetria](../docs/telemetria/README.md)).
A OpenF1 publica sob a [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), para análise não comercial, e
avisa que não é dona dos dados da Fórmula 1. Estas medidas seguem a mesma licença.

O mesmo cuidado vale para os números que saíram da mesma telemetria e estão fora desta pasta: o veículo "Fórmula 1 2025", em
`app/seed.py`; a perda de grip na chuva, em `app/track_data.py`; e as tabelas e o gráfico de `docs/telemetria/`. Para um uso
comercial, troque-os por medidas próprias.

A telemetria em si não está no repositório. Cada pessoa baixa a sua, para `data/telemetry/`, que o Git ignora.

Este projeto não tem ligação com a Fórmula 1, a FIA, a MotoGP, a IndyCar nem com as outras categorias e circuitos citados. Os
nomes são dos respectivos donos.
