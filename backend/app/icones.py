"""Imagem do item pelo nome da base, buscada uma vez no poe2db.tw e guardada em estado/icones.

Só o nome da base do item sai do computador (nada da conta nem do personagem).
Arte dos itens © Grinding Gear Games; uso pessoal e local.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

import httpx

from . import config

PASTA = config.ESTADO / "icones"
_ARTE = re.compile(r"https://cdn\.poe2db\.tw/image/Art/2DItems/[^\"' <>]+?\.webp")
_AGENTE = {"User-Agent": "Mozilla/5.0 (painel local de uso pessoal)"}


def _candidatos(nome: str, base: str, raridade: str) -> list[str]:
    """Nomes de página a tentar. Item mágico vem como "Prefixo Base of Sufixo": corta até achar a base."""
    lista = [nome] if raridade == "UNIQUE" else []
    lista.append(base)
    if raridade == "MAGIC":
        sem_sufixo = base.split(" of ")[0]
        palavras = sem_sufixo.split()
        lista += [" ".join(palavras[i:]) for i in range(0, min(3, len(palavras) - 1))]
    vistos, saida = set(), []
    for c in lista:
        c = c.strip()
        if c and c not in vistos:
            vistos.add(c)
            saida.append(c)
    return saida


def icone(nome: str, base: str, raridade: str) -> Path | None:
    PASTA.mkdir(parents=True, exist_ok=True)
    chave = re.sub(r"[^A-Za-z0-9]+", "_", f"{raridade}_{nome}_{base}" if raridade != "RARE" else base)[:120]
    arquivo, falta = PASTA / f"{chave}.webp", PASTA / f"{chave}.sem"
    if arquivo.exists():
        return arquivo
    if falta.exists():
        return None
    try:
        with httpx.Client(headers=_AGENTE, timeout=15, follow_redirects=True) as c:
            for cand in _candidatos(nome, base, raridade):
                r = c.get("https://poe2db.tw/us/" + quote(cand.replace("'", "").replace(" ", "_")))
                achado = _ARTE.search(r.text) if r.status_code == 200 else None
                if achado:
                    img = c.get(achado.group(0))
                    if img.status_code == 200 and img.content:
                        arquivo.write_bytes(img.content)
                        return arquivo
    except httpx.HTTPError:
        return None  # sem internet: tenta de novo na próxima vez
    falta.write_text("", encoding="utf-8")
    return None
