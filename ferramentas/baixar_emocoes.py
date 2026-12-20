"""Baixa as receitas do amuleto (três emoções líquidas para cada passiva notável) e grava dados/emocoes.json.

A árvore 1.0 do PoB2 veio sem as receitas, e as da 0.5 mudaram. Fonte: poe2db.tw (conteúdo do site sob CC BY-NC-SA 3.0,
dados do jogo © Grinding Gear Games). Uma página só. Rode de novo a cada liga nova:
    python ferramentas/baixar_emocoes.py
"""
import html
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

URL = "https://poe2db.tw/us/Liquid_Emotions"
DADOS = Path(__file__).resolve().parent.parent / "dados"
pedido = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (painel local de uso pessoal)"})
pagina = urllib.request.urlopen(pedido, timeout=90).read().decode("utf-8")
conhecidos = json.loads((DADOS / "itens_avulsos.json").read_text(encoding="utf-8"))

receitas, estranhas = {}, 0
for bloco in re.split(r'<div class="passive-icon-container', pagina)[1:]:
    nome = re.search(r'<a class="PassiveSkills"[^>]*>(.*?)</a>', bloco)
    emocoes = [urllib.parse.unquote(x).replace("_", " ") for x in re.findall(r'<a class="BlightCraftingItems" href="([^"]+)"', bloco)]
    imagem = re.search(r'<img[^>]* src="(https://cdn\.poe2db\.tw/image/[^"]+)"', bloco)
    if nome and len(emocoes) == 3 and all(e in conhecidos for e in emocoes):
        receitas[html.unescape(nome[1])] = {"emocoes": emocoes, "imagem": imagem[1] if imagem else None}
    else:
        estranhas += 1
if len(receitas) < 500:
    raise SystemExit(f"só {len(receitas)} receitas: a página deve ter mudado de formato; nada foi gravado")
(DADOS / "emocoes.json").write_text(json.dumps({"fonte": URL, "passivas": receitas}, ensure_ascii=False), encoding="utf-8")
print(f"{len(receitas)} receitas gravadas, {estranhas} blocos sem receita")
