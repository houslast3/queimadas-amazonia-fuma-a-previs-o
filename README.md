# Vigia

Painel ao vivo da Amazônia: fogo, fumaça, previsão, animais, clima, solo e mar. Python no servidor, mapa escuro no navegador, sem chave de API.

<img width="1902" height="893" alt="image" src="https://github.com/user-attachments/assets/128e3933-05f9-48a3-bd38-850c296faee1" />

<img width="1907" height="892" alt="image" src="https://github.com/user-attachments/assets/9e9a5453-e59b-408a-ae44-6f1b77fe1459" />

<img width="1901" height="859" alt="image" src="https://github.com/user-attachments/assets/1ac29b76-61c6-4010-9fb0-c0812a5c4470" />
<img width="1905" height="897" alt="image" src="https://github.com/user-attachments/assets/102bcc90-c8c1-41d6-ac6f-2d7c9184cb5e" />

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
<img width="959" height="776" alt="image" src="https://github.com/user-attachments/assets/b28adbf0-1e15-4d23-b39d-8d1feadc9f85" />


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
