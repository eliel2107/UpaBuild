"""Item que não entra na conta da build: moeda, runa, essência, gema, pedra-guia, tabuleta, relíquia.

O texto copiado do jogo é reconhecido pelo nome, em português, espanhol ou inglês (dados/itens_avulsos.json).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import quote

from . import config, idioma
from .colar import _norma

_NIVEL = re.compile(r"^(?:n[ií]vel|level)\s*:\s*(\d+)", re.I | re.M)
_PILHA = re.compile(r"^[^:\n]*(?:stack|pilha|pila)[^:\n]*:\s*([\d.,]+)\s*/", re.I | re.M)
_RARIDADE = {"magico": "MAGIC", "magic": "MAGIC", "raro": "RARE", "rare": "RARE", "unico": "UNIQUE", "unique": "UNIQUE"}


@dataclass
class Avulso:
    nome: str  # em inglês
    nome_pt: str  # no idioma do painel
    tipo: str
    troca: str | None  # id na troca em massa do trade oficial
    base: str = ""
    raridade: str = "NORMAL"
    quantidade: int = 1
    linhas: list[str] = field(default_factory=list)


@lru_cache(maxsize=1)
def _itens() -> dict[str, dict]:
    return json.loads((config.DADOS / "itens_avulsos.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _nomes() -> dict[str, str]:
    """Nome sem acento, em português, espanhol ou inglês -> nome em inglês."""
    saida = {_norma(d["es"]): en for en, d in _itens().items() if d.get("es")}
    return saida | {_norma(d["pt"]): en for en, d in _itens().items()} | {_norma(en): en for en in _itens()}


def _no_idioma(en: str, d: dict) -> str:
    """O nome no idioma do painel; em inglês, o próprio nome."""
    lingua = idioma.atual()
    return en if lingua == "en" else d.get(lingua) or d.get("pt", en)


def conhecido(nome: str) -> bool:
    return nome in _itens()


def nomes_pt() -> dict[str, str]:
    """Nome em inglês -> nome no idioma do painel."""
    return {en: _no_idioma(en, d) for en, d in _itens().items()}


def por_nome(nome: str) -> Avulso:
    """Um destes itens pelo nome em inglês. Fora da lista, vale o nome: o link vira busca comum."""
    d = _itens().get(nome, {})
    return Avulso(nome, _no_idioma(nome, d) if d else nome, d.get("tipo", ""), d.get("troca"), d.get("base", nome))


def _achar(titulos: list[str], texto: str, raridade: str) -> str | None:
    nomes = _nomes()
    for t in titulos if raridade == "UNIQUE" else reversed(titulos):
        nivel = _NIVEL.search(texto)  # a gema bruta pode trazer o nível fora do nome
        if nivel and (en := nomes.get(_norma(f"{t} (Level {nivel.group(1)})")) or nomes.get(_norma(f"{t} (Nível {nivel.group(1)})"))):
            return en
        if en := nomes.get(_norma(t)):
            return en
    if raridade == "MAGIC" and titulos:  # o nome traz os afixos em volta
        limpo = f" {_norma(titulos[-1])} "
        dentro = [(len(n), en) for n, en in nomes.items() if f" {n} " in limpo and "base" not in _itens()[en]]
        return max(dentro)[1] if dentro else None
    return None


def ler(texto: str) -> Avulso | None:
    """None quando o texto não é de um destes itens (equipamento, joia, frasco e patuá são do `colar.py`)."""
    partes = re.split(r"^-{3,}\s*$", texto.replace("\r", ""), flags=re.M)
    cabeca = [x.strip() for x in partes[0].split("\n") if x.strip()]
    if not any(re.match(r"(raridade|rareza|rarity)\s*:", x, re.I) for x in cabeca):
        return None
    rotulos = {_norma(a): _norma(b) for a, d, b in (x.partition(":") for x in cabeca) if d}
    raridade = _RARIDADE.get(rotulos.get("raridade") or rotulos.get("rareza") or rotulos.get("rarity") or "", "NORMAL")
    titulos = [x for x in cabeca if not re.match(r"(raridade|rareza|rarity|classe do item|clase de objeto|item class)\s*:", x, re.I)]
    en = _achar(titulos, texto, raridade)
    if not en:
        return None
    d, pilha = _itens()[en], _PILHA.search(texto)
    quantos = int(re.sub(r"\D", "", pilha.group(1)) or 1) if pilha else 1
    return Avulso(en, _no_idioma(en, d), d["tipo"], d["troca"], d.get("base", en), raridade, max(1, quantos),
                  [x.strip() for p in partes[2:] for x in p.split("\n") if x.strip()][:8])


def link(a: Avulso) -> str:
    """Troca em massa para o que se empilha; busca comum para o resto. O painel só monta o link."""
    liga = quote(config.LIGA)
    if a.troca:
        tem = "divine" if a.troca == "exalted" else "exalted"
        troca = {"exchange": {"status": {"option": "online"}, "have": [tem], "want": [a.troca]}}
        return f"https://www.pathofexile.com/trade2/exchange/poe2/{liga}?q={quote(json.dumps(troca, separators=(',', ':')))}"
    busca: dict = {"status": {"option": "securable"}, "type": a.base, "stats": [{"type": "and", "filters": []}], "filters": {}}
    if a.raridade == "UNIQUE":
        busca["name"] = a.nome
    elif a.raridade != "NORMAL":
        busca["filters"] = {"type_filters": {"filters": {"rarity": {"option": a.raridade.lower()}}}}
    return f"https://www.pathofexile.com/trade2/search/poe2/{liga}?q={quote(json.dumps({'query': busca, 'sort': {'price': 'asc'}}, separators=(',', ':')))}"
