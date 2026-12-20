"""Idioma das respostas do painel (português, inglês ou espanhol).

A tela guarda a escolha num cookie; cada pedido define o idioma dele. O texto de origem é o português e serve de
chave nos dicionários de `dados/idiomas/`. O que não tem tradução fica em português.
"""
from __future__ import annotations

import json
import re
from contextvars import ContextVar
from functools import lru_cache

from . import config

IDIOMAS = ("pt", "en", "es")
_atual: ContextVar[str] = ContextVar("idioma", default="pt")
_VAGA = re.compile(r"\{(\d+)\}")


def atual() -> str:
    return _atual.get()


def definir(idioma: str | None):
    """Define o idioma do pedido em andamento. Valor desconhecido vale português."""
    return _atual.set(idioma if idioma in IDIOMAS else "pt")


@lru_cache(maxsize=4)
def dicionario(idioma: str) -> dict[str, str]:
    try:
        return json.loads((config.DADOS / "idiomas" / f"{idioma}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def t(texto: str, *valores) -> str:
    """O texto no idioma do pedido. `{0}`, `{1}`... são trocados pelos valores, na ordem; um valor que seja ele mesmo
    um texto conhecido (uma mensagem de outro módulo) também é traduzido."""
    idioma = atual()
    if idioma == "pt":
        modelo, dic = texto, None
    else:
        dic = dicionario(idioma)
        modelo = dic.get(texto, texto)
    if not valores:
        return modelo
    feitos = [dic.get(str(v), str(v)) if dic and isinstance(v, str | Exception) else v for v in valores]
    return _VAGA.sub(lambda m: str(feitos[int(m.group(1))]) if int(m.group(1)) < len(feitos) else m.group(0), modelo)


def traduzir_textos(obj):
    """Troca, numa resposta inteira, os textos que são chave do dicionário (listas fixas dos módulos, como os bônus da
    campanha). Em português não faz nada."""
    idioma = atual()
    if idioma == "pt":
        return obj
    dic = dicionario(idioma)

    def trocar(o):
        if isinstance(o, str):
            return dic.get(o, o)
        if isinstance(o, dict):
            return {k: trocar(v) for k, v in o.items()}
        if isinstance(o, list | tuple):
            return [trocar(v) for v in o]
        return o
    return trocar(obj)
