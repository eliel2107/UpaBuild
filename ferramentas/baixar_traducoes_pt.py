"""Baixa os textos em português (ou espanhol) dos mods de item, das gemas e das bases e grava dados/traducao_<idioma>.json.

Mods: listas públicas de dados do site oficial de trade, em inglês e em português, casadas pelo id do stat
(é a lista de nomes dos filtros, não uma busca de itens). Gemas: páginas de listagem do poe2db.tw.
Textos de jogo © Grinding Gear Games. Uso pessoal e local. Rode de novo a cada liga nova:
    python ferramentas/baixar_traducoes_pt.py        (português)
    python ferramentas/baixar_traducoes_pt.py es     (espanhol)
"""
import html
import json
import re
import urllib.request
from pathlib import Path
from urllib.parse import quote, unquote
import sys

AGENTE = {"User-Agent": "Mozilla/5.0 (painel local de uso pessoal)"}
IDIOMA = sys.argv[1] if len(sys.argv) > 1 else "pt"
SITE, DB = {"pt": ("br", "pt"), "es": ("es", "sp")}[IDIOMA]  # subdomínio do trade oficial e pasta do poe2db.tw


def baixar(url: str) -> str:
    return urllib.request.urlopen(urllib.request.Request(url, headers=AGENTE), timeout=90).read().decode("utf-8")


def limpar(t: str) -> str:
    return t.replace(" (Local)", "").strip()


def _blocos(lista: list[dict]) -> list[list[dict]]:
    """Únicos seguidos com o mesmo nome (um por base) formam um bloco."""
    blocos: list[list[dict]] = []
    for e in lista:
        if blocos and blocos[-1][0]["name"] == e["name"]:
            blocos[-1].append(e)
        else:
            blocos.append([e])
    return blocos


def alinhar(en: list[dict], outro: list[dict]) -> list[tuple[dict, dict]]:
    """Casa os únicos das duas listas, que vêm na mesma ordem. Quando uma tem um a menos (o site de um idioma às vezes
    não lista um único), casa os blocos de mesmo tamanho e pula o que não tem par."""
    a, b = _blocos(en), _blocos(outro)
    custo = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        for j in range(len(b) + 1):
            if i and j:
                custo[i][j] = min(custo[i - 1][j - 1] + (0 if len(a[i - 1]) == len(b[j - 1]) else 3), custo[i - 1][j] + 2, custo[i][j - 1] + 2)
            elif i or j:
                custo[i][j] = 2 * (i + j)
    pares, i, j = [], len(a), len(b)
    while i and j:
        if custo[i][j] == custo[i - 1][j - 1] + (0 if len(a[i - 1]) == len(b[j - 1]) else 3):
            if len(a[i - 1]) == len(b[j - 1]):
                pares[:0] = list(zip(a[i - 1], b[j - 1], strict=True))
            i, j = i - 1, j - 1
        elif custo[i][j] == custo[i - 1][j] + 2:
            i -= 1
        else:
            j -= 1
    return pares


# --- mods: inglês -> português, pelo id ---
ordem = ["explicit", "implicit", "enchant", "rune", "skill", "desecrated", "fractured", "crafted", "sanctum"]
en = {g["id"]: g["entries"] for g in json.loads(baixar("https://www.pathofexile.com/api/trade2/data/stats"))["result"]}
pt = {e["id"]: e["text"] for g in json.loads(baixar(f"https://{SITE}.pathofexile.com/api/trade2/data/stats"))["result"] for e in g["entries"]}
mods: dict[str, str] = {}
for grupo in ordem:
    for e in en.get(grupo, []):
        chave, valor = limpar(e["text"]), pt.get(e["id"])
        if valor and chave not in mods and limpar(valor) != chave:
            mods[chave] = limpar(valor)

# --- gemas: nome em inglês -> nome em português, endereço da descrição e do ícone ---
gemas: dict[str, dict] = {}
figura = re.compile(r'<img[^>]*src="([^"]+)"[^>]*></a></div><figcaption[^>]*><a[^>]*data-hover="([^"]+)"[^>]*href="/'+DB+'/([^"]+)">([^<]+)</a>')
for pagina in ("Skill_Gems", "Support_Gems", "Spirit_Gems"):
    for icone, dica, slug, nome in figura.findall(baixar(f"https://poe2db.tw/{DB}/{pagina}")):
        ingles = unquote(slug).replace("_", " ")
        gemas.setdefault(ingles, {"n": html.unescape(nome).strip(), "d": dica, "i": icone})

# --- bases e únicos: português -> inglês, para ler o item copiado do jogo ---
# As duas listas vêm na mesma ordem, mas a em português junta bases que têm o mesmo nome. Os únicos, em número igual
# nas duas, dizem qual base é qual; o que fica entre dois deles é casado quando há a mesma quantidade dos dois lados.
bases: dict[str, str] = {}
unicos: dict[str, str] = {}
duvidas: list[str] = []
listas = [{c["id"]: c["entries"] for c in json.loads(baixar(f"https://{s}.pathofexile.com/api/trade2/data/items"))["result"]} for s in ("www", SITE)]
for categoria in ("accessory", "armour", "weapon", "flask", "jewel"):
    (un_en, ba_en), (un_pt, ba_pt) = [
        ([e for e in lista[categoria] if e.get("flags", {}).get("unique")],
         [e["type"] for e in lista[categoria] if not e.get("flags", {}).get("unique")]) for lista in listas]
    pares: dict[str, set[str]] = {}
    for a, b in alinhar(un_en, un_pt):
        unicos.setdefault(b["name"], a["name"])
        pares.setdefault(a["type"], set()).add(b["type"])
    marcos = [(-1, -1)]
    for i, j in sorted((ba_en.index(a), ba_pt.index(next(iter(b)))) for a, b in pares.items()
                       if len(b) == 1 and a in ba_en and next(iter(b)) in ba_pt):
        if i > marcos[-1][0] and j > marcos[-1][1]:
            marcos.append((i, j))
            bases.setdefault(ba_pt[j], ba_en[i])
    marcos.append((len(ba_en), len(ba_pt)))
    for (i, j), (k, m) in zip(marcos, marcos[1:], strict=False):
        if k - i == m - j:
            for a, b in zip(ba_en[i + 1:k], ba_pt[j + 1:m], strict=True):
                bases.setdefault(b, a)
        else:
            duvidas += ba_en[i + 1:k]
for ingles in duvidas:  # trecho em que as listas não batem: a página de cada base diz o nome
    try:
        titulo = re.search(r"<title>(.*?) - PoE2DB", baixar(f"https://poe2db.tw/{DB}/" + quote(ingles.replace("'", "").replace(" ", "_"))))
    except OSError:
        titulo = None
    if titulo:
        bases.setdefault(html.unescape(titulo.group(1)).strip(), ingles)

destino = Path(__file__).resolve().parent.parent / "dados" / f"traducao_{IDIOMA}.json"
destino.write_text(json.dumps({"mods": mods, "gemas": gemas, "bases": bases, "unicos": unicos}, ensure_ascii=False), encoding="utf-8")
print(f"{len(mods)} mods, {len(gemas)} gemas, {len(bases)} bases ({len(duvidas)} conferidas uma a uma) e {len(unicos)} únicos gravados em {destino}")
