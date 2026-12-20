"""Baixa os nomes e efeitos da árvore de passivas em português e grava dados/arvore_pt.json.

Fonte: poe2db.tw (dados do jogo em pt-BR; conteúdo do site sob CC BY-NC-SA 3.0, textos de jogo
© Grinding Gear Games). Uso pessoal e local. Rode de novo quando a árvore mudar de versão:
    python ferramentas/baixar_arvore_pt.py 1.0        (português)
    python ferramentas/baixar_arvore_pt.py 1.0 es     (espanhol)
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

versao = sys.argv[1] if len(sys.argv) > 1 else "1.0"
idioma = sys.argv[2] if len(sys.argv) > 2 else "pt"
url = f"https://poe2db.tw/data/passive-skill-tree/{versao}/data_{ {'pt': 'pt', 'es': 'sp'}[idioma] }.json"
pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (painel local de uso pessoal)"})
bruto = json.load(urllib.request.urlopen(pedido, timeout=60))

_MARCA = re.compile(r"\[(?:[^\]|]*\|)?([^\]]*)\]")  # "[Spell|mágico]" -> "mágico"; "[Fogo]" -> "Fogo"
limpar = lambda t: _MARCA.sub(r"\1", t).strip()

saida = {}
for no in bruto["nodes"].values():
    if isinstance(no, dict) and no.get("skill") and no.get("name"):
        saida[str(no["skill"])] = {"n": limpar(no["name"]), "s": [limpar(s) for s in no.get("stats", [])]}

destino = Path(__file__).resolve().parent.parent / "dados" / f"arvore_{idioma}.json"
destino.write_text(json.dumps({"versao": versao, "fonte": url, "nos": saida}, ensure_ascii=False), encoding="utf-8")
print(f"{len(saida)} nós gravados em {destino}")
