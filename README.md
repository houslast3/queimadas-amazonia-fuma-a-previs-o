# Vigia

Painel ao vivo da Amazônia: fogo, fumaça, previsão, animais, clima, solo e mar. Python no servidor, mapa escuro no navegador, sem chave de API.

## Rodar

```bash
pip install -r requirements.txt
python run.py            # http://localhost:8000
PORT=9000 python run.py  # outra porta
```

Precisa de Python 3.11 ou mais novo, internet e cerca de 2 GB de RAM. O mapa abre em segundos. A previsão de fogo é treinada a cada início e leva de 2 a 4 minutos.

## As cinco abas

| Aba | O que mostra |
|---|---|
| Fogo | Focos do INPE a cada 10 min. Toque num incêndio: avanço em até 72 h e fuga dos animais |
| Fumaça | Toque num lugar: o vento é refeito para trás por até 48 h e cruzado com os focos |
| Previsão | Chance de fogo por dia, 7 dias, em quadrados de 28 km. Também o Risco de Fogo do INPE |
| Animais | Transmissores, rotas, avistamentos recentes e busca por espécie |
| Clima | Água no solo, chuva, secura, calor, umidade, perigo de fogo, El Niño e mar |

"Camadas" liga imagens de satélite (GOES, VIIRS e outras), estações, sensores, boias e desmatamento.

## De onde vêm os dados

Clique em "x de y fontes", no topo do painel, para ver a situação de cada uma. Se um site cai, o sistema usa a cópia anterior e a marca como tal.

- Fogo: INPE Queimadas, INPE Risco de Fogo, INPE DETER
- Clima e ar: Open-Meteo, Copernicus CAMS, METAR, Sensor.Community, NOAA
- Animais: OCEARCH, Projeto Tamar, Siguiendo Ballenas, Movebank, iNaturalist, GBIF
- Imagens: NASA GIBS. Mapa: OpenFreeMap e OpenStreetMap
- Sedes de municípios: kelvins/municipios-brasileiros

Confira a licença de cada fonte antes de uso comercial. O método do Risco de Fogo do INPE é CC BY-NC.

## Modelos

| Conta | Método | Arquivo |
|---|---|---|
| Origem da fumaça | Partículas lagrangianas para trás no vento, com turbulência | `vigia/models/smoke.py` |
| Avanço do fogo | Rothermel, elipse de Anderson, tempo mínimo | `vigia/models/spread.py` |
| Fogo em 7 dias | Gradient boosting com calibração | `vigia/models/forecast.py` |
| Água no solo, secura, perigo | FAO-56, secura do INPE, FWI | `vigia/models/danger.py` |
| Posição do animal | Passeio correlacionado com filtro de Kalman | `vigia/models/motion.py` |
| Fuga e sobrevivência | Hirt et al. 2017 e Jolly et al. 2022 | `vigia/models/fauna.py` |

## Limites

- Sobrevivência por tipo de animal é estimativa. Não há estudo de campo da América do Sul que dê esses números.
- A distância de fuga parte da velocidade máxima da espécie e de uma hipótese sobre quanto tempo ela a mantém.
- O avanço do fogo ignora aceiros, rios, estradas e bombeiros, então tende a exagerar.
- Na Amazônia o PM2,5 vem de modelo: não achamos sensor aberto em tempo real na região.
- As onças são um arquivo de 2008 a 2016. As aves aparecem por avistamento, não por transmissor.
- Nuvem densa esconde focos. Não use para decidir evacuação. Em emergência, ligue 193.

## Pastas

`vigia/sources` coleta, `vigia/models` calcula, `vigia/server.py` serve, `static` é a tela, `data` é cache e pode ser apagada.
