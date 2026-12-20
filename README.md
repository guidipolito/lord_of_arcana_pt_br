# Lord of Arcana (PSP) — Tradução PT-BR

Tradução não-oficial para **Português do Brasil (PT-BR)** de *Lord of Arcana* (PSP, versão Europeia `ULES01507`).

> **Créditos:** Projeto mantido por **DIpolito**. Extração, tradução e empacotamento assistidos por IA.

## Aviso Legal
Este repositório **não** contém arquivos originais do jogo, ISOs ou assets protegidos por direitos autorais. Ele contém apenas os scripts em Python, o manifesto de imagens e os arquivos CSV de tradução.

## Screenshots

| Menu Principal | Aviso de Save | Cutscene de Abertura |
| :---: | :---: | :---: |
| ![Menu Principal](screenshots/main_menu.jpg) | ![Aviso de Save](screenshots/save_prompt.jpg) | ![Cutscene de Abertura](screenshots/opening_cutscene.jpg) |

## ISO Base (Original)
- **Título:** `Lord of Arcana` (`Lord of Arcana (Europe) (En,Fr,De,Es).iso`)
- **Disc ID:** `ULES01507`
- **Versão:** `1.00` (PSP System `6.31`)
- **Tamanho:** `812,908,544` bytes (`775.25 MiB`)
- **CRC32:** `63F4FA48`
- **MD5:** `93e64b6b3235afce40ae84e7095603ef`
- **SHA-1:** `c228b2d2d906d98d183fc033d750d7260bb10647`

## O que está traduzido
- `translation_texts.csv` — Menus, itens, missões, monstros, loja, habilidades e invocações (`MES_COMMONEN`, 4.348 linhas)
- `subtitles_translation.csv` — Legendas dos vídeos `MOVIE01–03.PMF` (`MES_M01EN–M03EN`, 81 linhas)
- `chapters_translation.csv` — Diálogos de capítulos e tutoriais in-game (`MES_C01EN–C11EN`, 1.870 linhas)
- `images_manifest.json` — Mapeamento de dimensões, offsets e formatos das texturas `.TEX` convertidas

## Nota importante para jogadores
Desative o **Data Install** nas opções do jogo (ou apague dados instalados antigos na `PSP/SAVEDATA`) para que o jogo leia os textos traduzidos diretamente da ISO em vez do cache original em inglês.

## Como gerar o patch `.xdelta`
```bash
sudo apt install xdelta3
xdelta3 -e -s "Lord of Arcana (Europe) (En,Fr,De,Es).iso" "Lord of Arcana (PT-BR).iso" "Lord_of_Arcana_ULES01507_PTBR.xdelta"
```
