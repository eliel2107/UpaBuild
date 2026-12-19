"""Baixa os textos em português dos mods de item e das gemas e grava dados/traducao_pt.json.

Mods: listas públicas de dados do site oficial de trade, em inglês e em português, casadas pelo id do stat
(é a lista de nomes dos filtros, não uma busca de itens). Gemas: páginas de listagem do poe2db.tw.
Textos de jogo © Grinding Gear Games. Uso pessoal e local. Rode de novo a cada liga nova:
    python ferramentas/baixar_traducoes_pt.py
"""
import html
import json
import re
import urllib.request
from pathlib import Path
from urllib.parse import unquote

AGENTE = {"User-Agent": "Mozilla/5.0 (painel local de uso pessoal)"}


def baixar(url: str) -> str:
    return urllib.request.urlopen(urllib.request.Request(url, headers=AGENTE), timeout=90).read().decode("utf-8")


def limpar(t: str) -> str:
    return t.replace(" (Local)", "").strip()


# --- mods: inglês -> português, pelo id ---
ordem = ["explicit", "implicit", "enchant", "rune", "skill", "desecrated", "fractured", "crafted", "sanctum"]
en = {g["id"]: g["entries"] for g in json.loads(baixar("https://www.pathofexile.com/api/trade2/data/stats"))["result"]}
pt = {e["id"]: e["text"] for g in json.loads(baixar("https://br.pathofexile.com/api/trade2/data/stats"))["result"] for e in g["entries"]}
mods: dict[str, str] = {}
for grupo in ordem:
    for e in en.get(grupo, []):
        chave, valor = limpar(e["text"]), pt.get(e["id"])
        if valor and chave not in mods and limpar(valor) != chave:
            mods[chave] = limpar(valor)

# --- gemas: nome em inglês -> nome em português, endereço da descrição e do ícone ---
gemas: dict[str, dict] = {}
figura = re.compile(r'<img[^>]*src="([^"]+)"[^>]*></a></div><figcaption[^>]*><a[^>]*data-hover="([^"]+)"[^>]*href="/pt/([^"]+)">([^<]+)</a>')
for pagina in ("Skill_Gems", "Support_Gems", "Spirit_Gems"):
    for icone, dica, slug, nome in figura.findall(baixar(f"https://poe2db.tw/pt/{pagina}")):
        ingles = unquote(slug).replace("_", " ")
        gemas.setdefault(ingles, {"n": html.unescape(nome).strip(), "d": dica, "i": icone})

destino = Path(__file__).resolve().parent.parent / "dados" / "traducao_pt.json"
destino.write_text(json.dumps({"mods": mods, "gemas": gemas}, ensure_ascii=False), encoding="utf-8")
print(f"{len(mods)} mods e {len(gemas)} gemas gravados em {destino}")
