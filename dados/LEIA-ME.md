# dados/

Dados do jogo em JSON, extraídos do Path of Building 2 0.26.0. Refaça a cada versão nova do PoB2:

```powershell
backend\.venv\Scripts\python ferramentas\extrair_dados_pob2.py motor\pob2\src dados
```

- `areas.json`, `bases.json`, `gems.json`, `mods_item.json`, `trade_stats.json`: do PoB2.
- `essencias.json`: o mod que cada essência garante em cada tipo de item, do PoB2.
- `arvore_pt.json`: nomes e textos da árvore em português (`ferramentas/baixar_arvore_pt.py`).
- `traducao_pt.json`: mods e gemas em português (`ferramentas/baixar_traducoes_pt.py`).
- `galeria.json`: onde fica a figura de cada classe e ascendência, para o fundo das telas (`ferramentas/gerar_galeria.py`).
- `emocoes.json`: as três emoções líquidas de cada passiva no amuleto (`ferramentas/baixar_emocoes.py`).
- `itens_avulsos.json`: moedas, runas, gemas e o mais que não se equipa, em inglês e português (`ferramentas/baixar_itens_avulsos.py`).

Dados de jogo © Grinding Gear Games. Path of Building Community, licença MIT.
