"""Lista "Pra vender": itens que o jogador separou, com o preço em Exalted. Fica só neste PC, em estado/venda.json."""
from __future__ import annotations

import json
import threading
import uuid

from . import config
from .idioma import t

ESTADO = config.ESTADO / "venda.json"
LIMITE = 200
_trava = threading.Lock()


def listar() -> list[dict]:
    try:
        d = json.loads(ESTADO.read_text(encoding="utf-8"))
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _gravar(itens: list[dict]) -> None:
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(json.dumps(itens, indent=1, ensure_ascii=False), encoding="utf-8")


def por(item: dict) -> list[dict]:
    with _trava:
        itens = listar()
        if len(itens) >= LIMITE:
            raise ValueError(t("A lista já tem {0} itens: tire algum antes de pôr outro.", LIMITE))
        itens.append({"id": uuid.uuid4().hex[:12], **item})
        _gravar(itens)
        return itens


def tirar(id_: str) -> list[dict]:
    with _trava:
        itens = [i for i in listar() if i["id"] != id_]
        _gravar(itens)
        return itens
