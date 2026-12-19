"""Baixa os textos em português dos mods de item, das gemas e das bases e grava dados/traducao_pt.json.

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
from urllib.parse import quote, unquote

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

# --- bases e únicos: português -> inglês, para ler o item copiado do jogo ---
# As duas listas vêm na mesma ordem, mas a em português junta bases que têm o mesmo nome. Os únicos, em número igual
# nas duas, dizem qual base é qual; o que fica entre dois deles é casado quando há a mesma quantidade dos dois lados.
bases: dict[str, str] = {}
unicos: dict[str, str] = {}
duvidas: list[str] = []
listas = [{c["id"]: c["entries"] for c in json.loads(baixar(f"https://{s}.pathofexile.com/api/trade2/data/items"))["result"]} for s in ("www", "br")]
for categoria in ("accessory", "armour", "weapon", "flask", "jewel"):
    (un_en, ba_en), (un_pt, ba_pt) = [
        ([e for e in lista[categoria] if e.get("flags", {}).get("unique")],
         [e["type"] for e in lista[categoria] if not e.get("flags", {}).get("unique")]) for lista in listas]
    if len(un_en) != len(un_pt):
        raise SystemExit(f"As listas de únicos de {categoria} não batem")
    pares: dict[str, set[str]] = {}
    for a, b in zip(un_en, un_pt, strict=True):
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
        titulo = re.search(r"<title>(.*?) - PoE2DB", baixar("https://poe2db.tw/pt/" + quote(ingles.replace("'", "").replace(" ", "_"))))
    except OSError:
        titulo = None
    if titulo:
        bases.setdefault(html.unescape(titulo.group(1)).strip(), ingles)

destino = Path(__file__).resolve().parent.parent / "dados" / "traducao_pt.json"
destino.write_text(json.dumps({"mods": mods, "gemas": gemas, "bases": bases, "unicos": unicos}, ensure_ascii=False), encoding="utf-8")
print(f"{len(mods)} mods, {len(gemas)} gemas, {len(bases)} bases ({len(duvidas)} conferidas uma a uma) e {len(unicos)} únicos gravados em {destino}")
