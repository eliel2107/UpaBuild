"""Tradução para português dos mods de item e das gemas (dados/traducao_pt.json).

O jogo e o PoB2 ficam em inglês; o painel mostra o que cada coisa faz em português.
O que não tem tradução conhecida fica como veio.
"""
from __future__ import annotations

import html
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from urllib.parse import quote

import httpx

from . import config

_COM_SINAL = re.compile(r"[+-]?\d+(?:\.\d+)?")
_SEM_SINAL = re.compile(r"\d+(?:\.\d+)?")
_GUARDADAS = config.ESTADO / "gemas_pt.json"
_AGENTE = {"User-Agent": "Mozilla/5.0 (painel local de uso pessoal)"}
_TROCAS = (("reduced", "increased", (("aumentad", "reduzid"),)), ("less", "more", ((" mais ", " menos "), ("mais ", "menos "))))


@lru_cache(maxsize=1)
def _dados() -> dict:
    try:
        return json.loads((config.DADOS / "traducao_pt.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"mods": {}, "gemas": {}}


def _encaixar(modelo: str, numeros: list[str]) -> str:
    fila = iter(numeros)
    return re.sub("#", lambda _m: next(fila, "#"), modelo)


def _tentar(linha: str) -> str | None:
    mods = _dados()["mods"]
    for padrao in (_COM_SINAL, _SEM_SINAL):
        modelo = mods.get(padrao.sub("#", linha))
        if modelo:
            return _encaixar(modelo, padrao.findall(linha))
    return None


@lru_cache(maxsize=4096)
def mod(linha: str) -> str:
    """Um mod em inglês ("+20 to maximum Mana") em português ("+20 de mana máximo")."""
    limpa = linha.replace(" (Local)", "").strip()
    achado = _tentar(limpa)
    if achado:
        return achado
    # o trade só lista a forma "increased"/"more"; "reduced"/"less" é a mesma frase com o sentido trocado
    for de, para, ajustes in _TROCAS:
        if f" {de} " in f" {limpa} ":
            achado = _tentar(re.sub(rf"\b{de}\b", para, limpa))
            if achado:
                for a, b in ajustes:
                    if a in achado:
                        return achado.replace(a, b, 1)
    concede = re.fullmatch(r"Grants Skill: Level (\d+) (.+)", limpa)
    if concede:
        return f"Concede a habilidade: {gema(concede.group(2))} nível {concede.group(1)}"
    return linha


def gema(nome: str) -> str:
    """Nome da gema em português; sem tradução conhecida, devolve o nome em inglês."""
    nome = nome.strip()
    g = _dados()["gemas"].get(nome)
    if g:
        return g["n"]
    # fora das listagens (skills de arma, de item e de ascendência): tenta a página própria da skill
    return (_pagina_pt(nome) if nome else None) or nome


def _entrada(nome: str) -> dict | None:
    """A gema nas listagens; um grau que falte ("Bleed III") usa a imagem e o texto de outro grau da mesma gema."""
    gemas = _dados()["gemas"]
    nome = nome.strip()
    if nome in gemas:
        return gemas[nome]
    familia = re.sub(r" (I|II|III|IV|V)$", "", nome)
    return next((gemas[c] for c in (f"{familia} II", f"{familia} I", familia, f"{familia} III") if c in gemas), None)


_EXTRAS = config.ESTADO / "gemas_extra.json"
_IMG_SKILL = re.compile(r"https://cdn\.poe2db\.tw/image/art/2dart/skillicons/[^\"' <>]+?\.webp", re.I)
_IMG_ITEM = re.compile(r"https://cdn\.poe2db\.tw/image/Art/2DItems/Gems/[^\"' <>]+?\.webp", re.I)
_extras: dict[str, dict] | None = None


def _da_pagina(nome: str) -> dict:
    """Imagem e descrição tiradas da página própria da gema (para as que não estão nas listagens). Guardado no PC."""
    global _extras
    if _extras is None:
        try:
            _extras = json.loads(_EXTRAS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _extras = {}
    nome = nome.strip()
    if nome in _extras:
        return _extras[nome]
    try:
        r = httpx.get("https://poe2db.tw/pt/" + quote(nome.replace("'", "").replace(" ", "_")), headers=_AGENTE, timeout=15, follow_redirects=True)
    except httpx.HTTPError:
        return {}  # sem internet: tenta de novo depois
    achado: dict = {}
    if r.status_code == 200:
        img, peca = _IMG_SKILL.search(r.text), _IMG_ITEM.search(r.text)
        if peca and (not img or "blank" in img.group(0).lower()):
            img = peca  # suporte de linhagem: o ícone de skill é um círculo liso; a arte da gema é a imagem certa
        trecho = re.search(r'<div class="secDescrText">(.*?)</div>', r.text, re.S)
        if img:
            achado["i"] = img.group(0)
        if trecho:
            achado["d"] = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", trecho.group(1)))).strip()
    with _trava:
        _extras[nome] = achado
        _EXTRAS.parent.mkdir(parents=True, exist_ok=True)
        _EXTRAS.write_text(json.dumps(_extras, ensure_ascii=False), encoding="utf-8")
    return achado


def icone_da_gema(nome: str) -> str | None:
    """Endereço da imagem da gema (poe2db.tw): das listagens ou, se faltar, da página própria dela."""
    if not nome.strip():
        return None
    g = _entrada(nome)
    return g["i"] if g else _da_pagina(nome).get("i")


def descricao_da_gema(nome: str) -> str | None:
    """O que a gema faz, em português. Busca uma vez no poe2db.tw e guarda em estado/gemas_pt.json."""
    g = _entrada(nome)
    if not g:
        return (_da_pagina(nome).get("d") or None) if nome.strip() else None
    try:
        guardadas = json.loads(_GUARDADAS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        guardadas = {}
    if nome in guardadas:
        return guardadas[nome] or None
    try:
        pagina = httpx.get(g["d"], headers=_AGENTE, timeout=15).text
    except httpx.HTTPError:
        return None
    trecho = re.search(r'<div class="secDescrText">(.*?)</div>', pagina, re.S)
    texto = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", trecho.group(1)))).strip() if trecho else ""
    with _trava:  # relê antes de gravar: outra busca em paralelo pode ter guardado a dela
        try:
            guardadas = json.loads(_GUARDADAS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            guardadas = {}
        guardadas[nome] = texto
        _GUARDADAS.parent.mkdir(parents=True, exist_ok=True)
        _GUARDADAS.write_text(json.dumps(guardadas, ensure_ascii=False), encoding="utf-8")
    return texto or None


def traduzir_resposta(obj):
    """Percorre uma resposta da API e traduz os campos de mod ("mods", "implicitos", "texto")."""
    if isinstance(obj, dict):
        for chave, valor in obj.items():
            if chave in ("mods", "implicitos") and isinstance(valor, list) and all(isinstance(v, str) for v in valor):
                obj[chave] = [mod(v) for v in valor]
            elif chave == "texto" and isinstance(valor, str):
                obj[chave] = mod(valor)
            else:
                traduzir_resposta(valor)
    elif isinstance(obj, list):
        for v in obj:
            traduzir_resposta(v)
    return obj


# ---- Nome e base dos itens (página de cada um no poe2db.tw, guardada em estado/itens_pt.json) ----
_ITENS = config.ESTADO / "itens_pt.json"
_trava = threading.Lock()
_itens: dict[str, str] | None = None


def _guardados() -> dict[str, str]:
    global _itens
    if _itens is None:
        try:
            _itens = json.loads(_ITENS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _itens = {}
    return _itens


def _pagina_pt(nome: str) -> str | None:
    """Título em português da página do item; "" quando não existe. Guarda o resultado."""
    guardados = _guardados()
    if nome in guardados:
        return guardados[nome] or None
    try:
        r = httpx.get("https://poe2db.tw/pt/" + quote(nome.replace("'", "").replace(" ", "_")), headers=_AGENTE, timeout=15, follow_redirects=True)
    except httpx.HTTPError:
        return None  # sem internet: tenta de novo depois
    titulo = re.search(r"<title>(.*?) - PoE2DB", r.text) if r.status_code == 200 else None
    achado = html.unescape(titulo.group(1)).strip() if titulo else ""
    with _trava:
        guardados[nome] = achado
        _ITENS.parent.mkdir(parents=True, exist_ok=True)
        _ITENS.write_text(json.dumps(guardados, ensure_ascii=False), encoding="utf-8")
    return achado or None


def nome_da_base(base: str) -> str:
    return _pagina_pt(base) or base


def nomes_do_item(item: dict) -> None:
    """Acrescenta base_pt (e nome_pt nos únicos) ao item. Nome de item raro é sorteado pelo jogo e fica como está."""
    nome, base, raridade = item.get("nome", ""), item.get("base", ""), item.get("raridade", "")
    if raridade == "MAGIC":
        # "Glinting Lazuli Ring of Talent": tira o sufixo e vai cortando o prefixo até achar a base
        palavras = base.split(" of ")[0].split()
        for i in range(0, min(3, len(palavras))):
            achado = _pagina_pt(" ".join(palavras[i:]))
            if achado:
                item["base_pt"] = achado
                return
        return
    base_pt = _pagina_pt(base)
    if base_pt:
        item["base_pt"] = base_pt
    if raridade == "UNIQUE" and nome and nome != base:
        titulo = (_pagina_pt(nome) or "").replace("_", " ")  # sem tradução, a página traz o nome do endereço
        if titulo:
            item["nome_pt"] = (titulo[: -len(base_pt)] if base_pt and titulo.endswith(base_pt) else titulo).strip() or titulo


def nomes_dos_itens(itens: list[dict]) -> None:
    """Vários itens de uma vez (as buscas novas correm em paralelo)."""
    with ThreadPoolExecutor(max_workers=6) as grupo:
        list(grupo.map(nomes_do_item, itens))


def nomes_da_galeria(salas: list[dict]) -> None:
    """Nome em português de cada classe e ascendência da galeria do fundo (nome_pt, classe_pt)."""
    nomes = {s["nome"] for s in salas} | {s["classe"] for s in salas}
    with ThreadPoolExecutor(max_workers=6) as grupo:
        achados = dict(zip(nomes, grupo.map(_pagina_pt, nomes), strict=True))
    for s in salas:
        s["nome_pt"] = achados.get(s["nome"]) or s["nome"]
        s["classe_pt"] = achados.get(s["classe"]) or s["classe"]
