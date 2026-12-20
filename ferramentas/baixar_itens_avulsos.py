"""Baixa os itens que não se equipam (moedas, runas, essências, gemas, pedras-guia, tabuletas...) e grava dados/itens_avulsos.json.

Cada item: nome em inglês e em português, categoria e, nos que se trocam em pilha, o id da troca do trade oficial.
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


itens: dict[str, dict] = {}
trocas = [baixar(s, "static") for s in ("www", "br")]
nomes_pt = {e["id"]: e["text"] for g in trocas[1].values() for e in g}
for grupo, lista in trocas[0].items():
    for e in lista:
        if e.get("image") or grupo in ("UncutGems", "Waystones"):  # sem imagem é título de grupo
            itens[e["text"]] = {"pt": nomes_pt.get(e["id"], e["text"]), "tipo": grupo, "troca": e["id"]}

gemas = {k: g["n"] for k, g in json.loads((DADOS / "traducao_pt.json").read_text(encoding="utf-8"))["gemas"].items()}
listas = [baixar(s, "items") for s in ("www", "br")]
sem_par = 0
for categoria in ("currency", "map", "sanctum", "wombgift", "gem"):
    en, pt = ([e for e in lista[categoria]] for lista in listas)
    comum = [[e["type"] for e in x if not e.get("flags", {}).get("unique")] for x in (en, pt)]
    pares = casar(*comum, gemas)
    for nome in comum[0]:
        sem_par += nome not in pares and nome not in gemas
        itens.setdefault(nome, {"pt": pares.get(nome) or gemas.get(nome, nome), "tipo": categoria, "troca": None})
    unicos = [[e for e in x if e.get("flags", {}).get("unique")] for x in (en, pt)]
    for a, b in zip(*unicos, strict=True):
        itens[a["name"]] = {"pt": b["name"], "tipo": categoria, "troca": None, "base": a["type"]}

destino = DADOS / "itens_avulsos.json"
destino.write_text(json.dumps(itens, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"{len(itens)} itens gravados em {destino}; {sem_par} sem nome em português")
