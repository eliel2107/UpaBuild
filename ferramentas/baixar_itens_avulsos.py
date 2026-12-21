"""Baixa os itens que não se equipam (moedas, runas, essências, gemas, pedras-guia, tabuletas...) e grava dados/itens_avulsos.json.

Cada item: nome em inglês, em português e em espanhol, categoria e, nos que se trocam em pilha, o id da troca do trade oficial.
São as listas públicas de nomes do site de trade, não uma busca de anúncios. Textos de jogo © Grinding Gear Games.
Rode de novo a cada liga nova:
    python ferramentas/baixar_itens_avulsos.py
"""
import json
import urllib.request
from pathlib import Path

AGENTE = {"User-Agent": "Mozilla/5.0 (painel local de uso pessoal)"}
DADOS = Path(__file__).resolve().parent.parent / "dados"


def baixar(site: str, lista: str) -> dict[str, list[dict]]:
    url = f"https://{site}.pathofexile.com/api/trade2/data/{lista}"
    texto = urllib.request.urlopen(urllib.request.Request(url, headers=AGENTE), timeout=90).read()
    return {g["id"]: g["entries"] for g in json.loads(texto)["result"]}


def casar(en: list[str], pt: list[str], certos: dict[str, str]) -> dict[str, str]:
    """As listas vêm na mesma ordem, mas a em português junta nomes repetidos: os já conhecidos (inglês -> português)
    servem de marco, e o trecho entre dois marcos só é casado quando tem o mesmo tamanho dos dois lados."""
    if len(en) == len(pt):
        return dict(zip(en, pt, strict=True))
    onde = {n: i for i, n in enumerate(pt)}
    saida, i, j = {}, -1, -1
    for k, nome in [*enumerate(en), (len(en), None)]:
        m = len(pt) if nome is None else onde.get(certos.get(nome, ""), -1)
        if m <= j:
            continue
        if k - i == m - j:
            saida.update(zip(en[i + 1:k], pt[j + 1:m], strict=True))
        if nome is not None:
            saida[nome] = pt[m]
        i, j = k, m
    return saida


SITES = {"pt": "br", "es": "es"}  # idioma -> subdomínio do trade oficial
itens: dict[str, dict] = {}
trocas = {"en": baixar("www", "static")} | {l: baixar(s, "static") for l, s in SITES.items()}
nomes = {l: {e["id"]: e["text"] for g in trocas[l].values() for e in g} for l in SITES}
for grupo, lista in trocas["en"].items():
    for e in lista:
        if e.get("image") or grupo in ("UncutGems", "Waystones"):  # sem imagem é título de grupo
            itens[e["text"]] = {**{l: nomes[l].get(e["id"], e["text"]) for l in SITES}, "tipo": grupo, "troca": e["id"]}

gemas = {l: {k: g["n"] for k, g in json.loads((DADOS / f"traducao_{l}.json").read_text(encoding="utf-8"))["gemas"].items()}
         for l in SITES}
listas = {"en": baixar("www", "items")} | {l: baixar(s, "items") for l, s in SITES.items()}
sem_par = 0
for categoria in ("currency", "map", "sanctum", "wombgift", "gem"):
    comuns = {l: [e["type"] for e in x[categoria] if not e.get("flags", {}).get("unique")] for l, x in listas.items()}
    pares = {l: casar(comuns["en"], comuns[l], gemas[l]) for l in SITES}
    for nome in comuns["en"]:
        sem_par += nome not in pares["pt"] and nome not in gemas["pt"]
        itens.setdefault(nome, {**{l: pares[l].get(nome) or gemas[l].get(nome, nome) for l in SITES}, "tipo": categoria, "troca": None})
    unicos = {l: [e for e in x[categoria] if e.get("flags", {}).get("unique")] for l, x in listas.items()}
    for i, a in enumerate(unicos["en"]):
        # sem o mesmo número de únicos nos dois sites, o nome fica em inglês nesse idioma
        itens[a["name"]] = {**{l: unicos[l][i]["name"] if len(unicos[l]) == len(unicos["en"]) else a["name"] for l in SITES},
                            "tipo": categoria, "troca": None, "base": a["type"]}

destino = DADOS / "itens_avulsos.json"
destino.write_text(json.dumps(itens, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"{len(itens)} itens gravados em {destino}; {sem_par} sem nome em português")
