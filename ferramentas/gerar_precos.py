"""Gera o arquivo de preços que o UpaBuild lê: um por liga, com o que o poe.ninja publica, só nos campos usados.

Roda de hora em hora no GitHub (.github/workflows/precos.yml), para que cada programa instalado leia um arquivo pronto
em vez de consultar o poe.ninja. Se qualquer lista falhar, não grava nada e o arquivo anterior continua valendo.
Liga nova: acrescente em LIGAS.
    python ferramentas/gerar_precos.py <pasta de saída>
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LIGAS = ("Conquerors of Wraeclast",)
TROCA = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
ITENS = "https://poe.ninja/poe2/api/economy/stash/current/item/overview"
TIPOS = {
    TROCA: ("Currency", "Fragments", "Runes", "Essences", "SoulCores", "Idols", "UncutGems", "LineageSupportGems", "Ritual",
            "Expedition", "Delirium", "Breach", "Abyss", "Verisium"),
    ITENS: ("UniqueWeapons", "UniqueArmours", "UniqueAccessories", "UniqueFlasks", "UniqueCharms", "UniqueJewels", "UniqueTablets",
            "UniqueSanctumRelics", "PrecursorTablets"),
}
CAMPOS = ("id", "primaryValue", "volumePrimaryValue", "name", "baseType", "variant", "listingCount")
PAUSA = 1.0  # segundos entre pedidos
AGENTE = {"User-Agent": "UpaBuild-precos/1.0 (+https://github.com/eliel2107/UpaBuild)"}


def nome_do_arquivo(liga: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", liga.lower()).strip("-") + ".json"


def baixar(endereco: str, liga: str, tipo: str) -> dict:
    url = f"{endereco}?{urllib.parse.urlencode({'league': liga, 'type': tipo})}"
    for tentativa in range(3):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=AGENTE), timeout=30).read())
        except (OSError, ValueError) as e:
            if tentativa == 2 or isinstance(e, urllib.error.HTTPError) and e.code in (400, 403, 404):
                raise SystemExit(f"{tipo}: {e}") from e
            time.sleep(10 * (tentativa + 1))
    raise AssertionError


def enxugar(bruto: dict, com_imagem: bool) -> dict:
    linhas = []
    for x in bruto.get("lines", []):
        if not x.get("primaryValue"):
            continue
        linha = {k: x[k] for k in CAMPOS if x.get(k) is not None}
        linha["variacao"] = (x.get("sparkline") or x.get("sparkLine") or {}).get("totalChange")
        linhas.append(linha)
    saida = {"lines": linhas}
    if itens := bruto.get("items"):
        saida["items"] = [{"id": i["id"], "name": i["name"], **({"image": i.get("image")} if com_imagem else {})} for i in itens]
    return saida


def gerar(liga: str) -> dict:
    listas, taxa = {}, None
    for endereco, tipos in TIPOS.items():
        for tipo in tipos:
            bruto = baixar(endereco, liga, tipo)
            if tipo == "Currency":
                taxa = ((bruto.get("core") or {}).get("rates") or {}).get("exalted")
            listas[tipo] = enxugar(bruto, com_imagem=tipo == "Currency")
            time.sleep(PAUSA)
    if not taxa or not listas["Currency"]["lines"]:
        raise SystemExit(f"{liga}: sem a cotação das moedas")
    return {"versao": 1, "fonte": "https://poe.ninja", "liga": liga, "gerado_em": int(time.time()), "exalted_por_divine": taxa, "listas": listas}


if __name__ == "__main__":
    pasta = Path(sys.argv[1])
    prontos = {nome_do_arquivo(liga): gerar(liga) for liga in LIGAS}
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, dados in prontos.items():
        (pasta / nome).write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{nome}: {sum(len(x['lines']) for x in dados['listas'].values())} preços, {(pasta / nome).stat().st_size // 1024} KB")
