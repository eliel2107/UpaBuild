"""Base de mods (dados/mods_item.json): reconhece a linha de um item e diz o tier.

No arquivo, o número no fim do id cresce com a força (FireResist8 é o mais forte).
Na tela, T1 é o melhor: tier = maior número da família - n + 1.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache

from . import config

_NUMERO = re.compile(r"\(?-?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?\)?")
_FAIXA = re.compile(r"\((-?\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)|(-?\d+(?:\.\d+)?)")
_FIM_NUMERICO = re.compile(r"^(.*?)(\d+)$")


def modelo(texto: str) -> str:
    """'+(41-45)% to Fire Resistance' e '+43% to Fire Resistance' viram '+#% to Fire Resistance'."""
    return _NUMERO.sub("#", texto).strip()


def numeros(texto: str) -> list[float]:
    return [float(_primeiro(m)) for m in _FAIXA.finditer(texto)]


def _primeiro(m: re.Match) -> str:
    return m.group(1) if m.group(1) is not None else m.group(3)


def _faixas(texto: str) -> list[tuple[float, float]]:
    saida = []
    for m in _FAIXA.finditer(texto):
        if m.group(1) is not None:
            saida.append((float(m.group(1)), float(m.group(2))))
        else:
            saida.append((float(m.group(3)), float(m.group(3))))
    return saida


@dataclass(frozen=True)
class Mod:
    id: str
    familia: str
    n: int  # posição na família; maior = mais forte
    tipo: str  # Prefix | Suffix
    texto: str
    faixas: tuple[tuple[float, float], ...]
    nivel: int  # nível de item mínimo
    tags_item: tuple[str, ...]
    hash_trade: str | None
    pesos: tuple[tuple[str, int], ...] = ()  # (tag, peso), na ordem do jogo

    def sai_em(self, tags: set[str]) -> bool:
        """Se o mod pode sair nesta base: vale a primeira tag da lista que a base tem, como no jogo."""
        return next((p for t, p in self.pesos if t in tags), 0) > 0


@dataclass(frozen=True)
class ModReconhecido:
    mod: Mod
    tier: int  # T1 = melhor
    total_tiers: int
    melhor_n_no_nivel: int  # mais forte que cabe no nível informado

    @property
    def qualidade(self) -> float:
        """0 a 1: quão perto está do melhor tier que cabe no nível do personagem."""
        return min(1.0, self.mod.n / max(1, self.melhor_n_no_nivel))


class BaseDeMods:
    def __init__(self, bruto: dict) -> None:
        self.por_modelo: dict[str, list[Mod]] = {}
        self.familias: dict[str, list[Mod]] = {}
        for id_, d in bruto.items():
            if "2" in d or "1" not in d:  # mods de duas linhas ficam fora por enquanto
                continue
            m = _FIM_NUMERICO.match(id_)
            familia, n = (m.group(1), int(m.group(2))) if m else (id_, 1)
            hashes = list((d.get("tradeHashes") or {}).keys())
            mod = Mod(
                id=id_,
                familia=familia,
                n=n,
                tipo=d.get("type", "?"),
                texto=d["1"],
                faixas=tuple(_faixas(d["1"])),
                nivel=int(d.get("level", 1)),
                tags_item=tuple(
                    k for k, v in zip(d.get("weightKey", []), d.get("weightVal", []), strict=False) if v
                ),
                hash_trade=hashes[0] if hashes else None,
                pesos=tuple(zip(d.get("weightKey", []), d.get("weightVal", []), strict=False)),
            )
            self.por_modelo.setdefault(modelo(mod.texto), []).append(mod)
            self.familias.setdefault(familia, []).append(mod)
        for lista in self.familias.values():
            lista.sort(key=lambda x: x.n)

    def melhor_no_nivel(self, familia: str, nivel: int) -> Mod:
        membros = self.familias[familia]
        cabem = [m for m in membros if m.nivel <= nivel]
        return cabem[-1] if cabem else membros[0]

    def reconhecer(self, linha: str, tags_slot: set[str], nivel: int) -> ModReconhecido | None:
        candidatos = self.por_modelo.get(modelo(linha))
        if not candidatos:
            return None
        valores = numeros(linha)
        valor = valores[0] if valores else 0.0

        def distancia(m: Mod) -> float:
            if not m.faixas:
                return 0.0
            lo, hi = m.faixas[0]
            return 0.0 if lo <= valor <= hi else min(abs(valor - lo), abs(valor - hi))

        # Entre os que batem no valor, prefira o que pode sair neste tipo de item.
        escolhido = min(
            candidatos,
            key=lambda m: (distancia(m), 0 if tags_slot & set(m.tags_item) else 1, m.n),
        )
        membros = self.familias[escolhido.familia]
        maior = membros[-1].n
        return ModReconhecido(
            mod=escolhido,
            tier=maior - escolhido.n + 1,
            total_tiers=maior,
            melhor_n_no_nivel=self.melhor_no_nivel(escolhido.familia, nivel).n,
        )

    def familia_por_modelo(self, modelo_texto: str, tags_slot: set[str]) -> str | None:
        candidatos = self.por_modelo.get(modelo_texto) or []
        for m in candidatos:
            if tags_slot & set(m.tags_item):
                return m.familia
        return candidatos[0].familia if candidatos else None


@lru_cache(maxsize=1)
def base() -> BaseDeMods:
    with open(config.DADOS / "mods_item.json", encoding="utf-8") as f:
        return BaseDeMods(json.load(f))
