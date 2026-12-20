"""Skill que o painel usa para medir dano, escolhida pelo jogador (a da build vem de como ela foi salva ou importada).

Fica em estado/principal.json, pelo nome da skill: ao reimportar o personagem a ordem das skills pode mudar.
O arquivo do PoB2 não é alterado.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import config

ESTADO = config.ESTADO / "principal.json"


def _tudo() -> dict:
    try:
        d = json.loads(ESTADO.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def escolhida(caminho: Path) -> tuple[int, str] | None:
    """(posição, nome em inglês) da skill escolhida para esta build."""
    e = _tudo().get(caminho.name)
    return (int(e["grupo"]), str(e["nome"])) if e else None


def escolher(caminho: Path, grupo: int, nome: str) -> None:
    tudo = _tudo()
    tudo[caminho.name] = {"grupo": grupo, "nome": nome}
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(json.dumps(tudo, indent=1, ensure_ascii=False), encoding="utf-8")
