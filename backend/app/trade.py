"""Gera a busca de upgrade para o site oficial de trade.

O painel só MONTA o link; quem abre e consulta o trade é o jogador (ToS da GGG, 7i).
Formato confirmado em uma busca real do site e no TradeQueryGenerator do PoB2.
Filtros de stat usam explicit.stat_* (os pseudo contam runas no PoE2).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from urllib.parse import quote

from . import config
from .diagnostico import ELEMENTOS, SlotAvaliado
from .mods import base
from .pob import Build
from .idioma import t

MODELO_VIDA = "+# to maximum Life"
MODELO_RES = {
    "FireResist": "+#% to Fire Resistance",
    "ColdResist": "+#% to Cold Resistance",
    "LightningResist": "+#% to Lightning Resistance",
}
MAX_FILTROS_RES = 2  # um raro tem 3 sufixos; pedir 3 resistências zera os resultados


@dataclass
class FiltroBusca:
    rotulo: str
    minimo: int
    id_trade: str
    motivo: str


@dataclass
class Busca:
    url: str | None
    filtros: list[FiltroBusca]
    nivel_maximo: int
    observacao: str | None = None


def _minimo_do_tier(familia: str, nivel: int, recuo: int = 1) -> int:
    """Piso do tier logo abaixo do melhor que cabe no nível (mais resultados, ainda bom)."""
    bd = base()
    membros = [m for m in bd.familias[familia] if m.nivel <= nivel] or bd.familias[familia][:1]
    alvo = membros[max(0, len(membros) - 1 - recuo)]
    return int(alvo.faixas[0][0]) if alvo.faixas else 1


def montar_busca(build: Build, slot: SlotAvaliado, liga: str | None = None) -> Busca:
    liga = liga or config.LIGA
    if slot.categoria_trade is None:
        return Busca(None, [], build.nivel,
                     t("Arma: a busca por dano depende do motor do PoB2 e entra na fase 2."))
    bd = base()
    filtros: list[FiltroBusca] = []

    faltas = sorted(
        ((config.CAP_RESISTENCIA - build.stat(stat), stat, nome) for stat, nome, _ in ELEMENTOS),
        reverse=True,
    )
    for falta, stat, nome in faltas[:MAX_FILTROS_RES]:
        if falta <= 0:
            continue
        familia = bd.familia_por_modelo(MODELO_RES[stat], slot.tags)
        if not familia:
            continue
        hash_ = bd.familias[familia][0].hash_trade
        if not hash_:
            continue
        minimo = min(int(falta), _minimo_do_tier(familia, build.nivel))
        filtros.append(FiltroBusca(
            t("Resistência a {0}", nome.lower()), max(1, minimo), f"explicit.stat_{hash_}",
            t("faltam {0} pontos para {1}%", f'{falta:.0f}', config.CAP_RESISTENCIA),
        ))

    familia_vida = bd.familia_por_modelo(MODELO_VIDA, slot.tags)
    if familia_vida and slot.tags & set(bd.familias[familia_vida][0].tags_item):
        hash_ = bd.familias[familia_vida][0].hash_trade
        if hash_:
            filtros.append(FiltroBusca(
                t("Vida máxima"), _minimo_do_tier(familia_vida, build.nivel), f"explicit.stat_{hash_}",
                t("vida é o mod base de defesa em todo slot que aceita"),
            ))

    consulta = {
        "query": {
            "status": {"option": "securable"},
            "stats": [{
                "type": "and",
                "filters": [
                    {"id": f.id_trade, "value": {"min": f.minimo}, "disabled": False}
                    for f in filtros
                ],
                "disabled": False,
            }],
            "filters": {
                "type_filters": {"disabled": False, "filters": {
                    "category": {"option": slot.categoria_trade},
                    "rarity": {"option": "nonunique"},
                }},
                "req_filters": {"disabled": False, "filters": {"lvl": {"max": build.nivel}}},
            },
        },
        "sort": {"price": "asc"},
    }
    url = (
        f"https://www.pathofexile.com/trade2/search/poe2/{quote(liga)}"
        f"?q={quote(json.dumps(consulta, separators=(',', ':')))}"
    )
    return Busca(url, filtros, build.nivel)
