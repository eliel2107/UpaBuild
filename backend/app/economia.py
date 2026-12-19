"""Preços de moedas pelo poe.ninja (API de economia do PoE2, documentada).

Cache de 5 minutos com ETag, como o poe.ninja pede. O valor base da API é em Divine.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import httpx

from . import config

BASE = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
AGENTE = "upabuild/0.1 (painel local de uso pessoal)"
VALIDADE = 300  # segundos


@dataclass
class _Cache:
    quando: float = 0.0
    etag: str | None = None
    dados: dict | None = None
    erro: str | None = None


_cache: dict[tuple[str, str], _Cache] = {}


@dataclass
class Moeda:
    id: str
    nome: str
    imagem: str | None
    em_exalted: float
    em_divine: float
    variacao_7d: float | None
    volume: float


@dataclass
class Economia:
    liga: str
    moedas: list[Moeda] = field(default_factory=list)
    exalted_por_divine: float | None = None
    atualizado_em: float | None = None
    erro: str | None = None


def _buscar(liga: str, tipo: str) -> _Cache:
    chave = (liga, tipo)
    c = _cache.setdefault(chave, _Cache())
    if c.dados is not None and time.time() - c.quando < VALIDADE:
        return c
    cabecalhos = {"User-Agent": AGENTE}
    if c.etag:
        cabecalhos["If-None-Match"] = c.etag
    try:
        r = httpx.get(BASE, params={"league": liga, "type": tipo}, headers=cabecalhos, timeout=10)
        if r.status_code == 304:
            c.quando = time.time()
        else:
            r.raise_for_status()
            c.dados, c.etag, c.quando = r.json(), r.headers.get("ETag"), time.time()
        c.erro = None
    except (httpx.HTTPError, ValueError) as e:
        c.erro = f"poe.ninja não respondeu ({type(e).__name__})"
    return c


def moedas(liga: str | None = None, limite: int = 12) -> Economia:
    liga = liga or config.LIGA
    c = _buscar(liga, "Currency")
    if c.dados is None:
        return Economia(liga=liga, erro=c.erro or "sem dado")
    taxa = (c.dados.get("core", {}).get("rates", {}) or {}).get("exalted")
    nomes = {i["id"]: i for i in c.dados.get("items", [])}
    lista: list[Moeda] = []
    for linha in c.dados.get("lines", []):
        info = nomes.get(linha.get("id"), {})
        divine = float(linha.get("primaryValue") or 0)
        lista.append(Moeda(
            id=linha.get("id", "?"),
            nome=info.get("name", linha.get("id", "?")),
            imagem=info.get("image"),
            em_exalted=divine * taxa if taxa else 0.0,
            em_divine=divine,
            variacao_7d=(linha.get("sparkline") or {}).get("totalChange"),
            volume=float(linha.get("volumePrimaryValue") or 0),
        ))
    lista.sort(key=lambda m: m.volume, reverse=True)
    return Economia(liga, lista[:limite], taxa, c.quando, c.erro)
