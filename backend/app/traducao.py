"""Tradução dos mods de item, das gemas e dos nomes de itens para o idioma do painel (dados/traducao_<idioma>.json).

O jogo e o PoB2 ficam em inglês; o painel mostra o que cada coisa faz em português ou em espanhol. Em inglês, o
texto fica como veio. Os campos `pt`, `base_pt` e `nome_pt` das respostas trazem o nome no idioma escolhido.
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

from . import config, idioma
from .idioma import t

_COM_SINAL = re.compile(r"[+-]?\d+(?:\.\d+)?")
_SEM_SINAL = re.compile(r"\d+(?:\.\d+)?")
_PASTA_DB = {"pt": "pt", "es": "sp", "en": "us"}  # pasta de cada idioma no poe2db.tw
_AGENTE = {"User-Agent": "Mozilla/5.0 (painel local de uso pessoal)"}
_TROCAS = (("reduced", "increased", (("aumentad", "reduzid"),)), ("less", "more", ((" mais ", " menos "), ("mais ", "menos "))))


def _lingua() -> str:
    return idioma.atual()


def _guardado(nome: str, lingua: str):
    """Arquivo do PC onde fica o que foi buscado uma vez no poe2db.tw (o português mantém os nomes de antes)."""
    return config.ESTADO / (f"{nome}.json" if lingua == "pt" else f"{nome}_{lingua}.json")


@lru_cache(maxsize=3)
def _dados(lingua: str = "pt") -> dict:
    try:
        return json.loads((config.DADOS / f"traducao_{lingua}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"mods": {}, "gemas": {}}


def _encaixar(modelo: str, numeros: list[str]) -> str:
    fila = iter(numeros)
    return re.sub("#", lambda _m: next(fila, "#"), modelo)


def _tentar(linha: str, lingua: str) -> str | None:
    mods = _dados(lingua)["mods"]
    for padrao in (_COM_SINAL, _SEM_SINAL):
        modelo = mods.get(padrao.sub("#", linha))
        if modelo:
            return _encaixar(modelo, padrao.findall(linha))
    return None


def mod(linha: str) -> str:
    """Um mod em inglês ("+20 to maximum Mana") no idioma do painel ("+20 de mana máximo")."""
    lingua = _lingua()
    return linha if lingua == "en" else _mod(linha, lingua)


@lru_cache(maxsize=8192)
def _mod(linha: str, lingua: str) -> str:
    limpa = linha.replace(" (Local)", "").strip()
    achado = _tentar(limpa, lingua)
    if achado:
        return achado
    # o trade só lista a forma "increased"/"more"; "reduced"/"less" é a mesma frase com o sentido trocado
    for de, para, ajustes in _TROCAS:
        if f" {de} " in f" {limpa} ":
            achado = _tentar(re.sub(rf"\b{de}\b", para, limpa), lingua)
            if achado:
                for a, b in ajustes:
                    if a in achado:
                        return achado.replace(a, b, 1)
    concede = re.fullmatch(r"Grants Skill: Level (\d+) (.+)", limpa)
    if concede:
        return t("Concede a habilidade: {0} nível {1}", gema(concede.group(2)), concede.group(1))
    return linha


def gema(nome: str) -> str:
    """Nome da gema no idioma do painel; sem tradução conhecida, devolve o nome em inglês."""
    nome, lingua = nome.strip(), _lingua()
    if lingua == "en":
        return nome
    g = _dados(lingua)["gemas"].get(nome)
    if g:
        return g["n"]
    # fora das listagens (skills de arma, de item e de ascendência): tenta a página própria da skill
    return (_pagina(nome, lingua) if nome else None) or nome


def _entrada(nome: str, lingua: str = "pt") -> dict | None:
    """A gema nas listagens; um grau que falte ("Bleed III") usa a imagem e o texto de outro grau da mesma gema."""
    gemas = _dados(lingua)["gemas"]
    nome = nome.strip()
    if nome in gemas:
        return gemas[nome]
    familia = re.sub(r" (I|II|III|IV|V)$", "", nome)
    return next((gemas[c] for c in (f"{familia} II", f"{familia} I", familia, f"{familia} III") if c in gemas), None)


_IMG_SKILL = re.compile(r"https://cdn\.poe2db\.tw/image/art/2dart/skillicons/[^\"' <>]+?\.webp", re.I)
_IMG_ITEM = re.compile(r"https://cdn\.poe2db\.tw/image/Art/2DItems/Gems/[^\"' <>]+?\.webp", re.I)
_extras: dict[str, dict[str, dict]] = {}


def _da_pagina(nome: str, lingua: str = "pt") -> dict:
    """Imagem e descrição tiradas da página própria da gema (para as que não estão nas listagens). Guardado no PC."""
    arquivo = _guardado("gemas_extra", lingua)
    if lingua not in _extras:
        try:
            _extras[lingua] = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _extras[lingua] = {}
    extras, nome = _extras[lingua], nome.strip()
    if nome in extras:
        return extras[nome]
    try:
        r = httpx.get(f"https://poe2db.tw/{_PASTA_DB[lingua]}/" + quote(nome.replace("'", "").replace(" ", "_")), headers=_AGENTE, timeout=15, follow_redirects=True)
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
        extras[nome] = achado
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(extras, ensure_ascii=False), encoding="utf-8")
    return achado


def icone_da_gema(nome: str) -> str | None:
    """Endereço da imagem da gema (poe2db.tw): das listagens ou, se faltar, da página própria dela."""
    if not nome.strip():
        return None
    g = _entrada(nome)
    return g["i"] if g else _da_pagina(nome).get("i")


def descricao_da_gema(nome: str) -> str | None:
    """O que a gema faz, no idioma do painel. Busca uma vez no poe2db.tw e guarda em estado/gemas_<idioma>.json."""
    lingua = _lingua()
    g = _entrada(nome, lingua) if lingua != "en" else None
    if not g:
        return (_da_pagina(nome, lingua).get("d") or None) if nome.strip() else None
    arquivo = _guardado("gemas_pt" if lingua == "pt" else "gemas", lingua)
    try:
        guardadas = json.loads(arquivo.read_text(encoding="utf-8"))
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
            guardadas = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            guardadas = {}
        guardadas[nome] = texto
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(guardadas, ensure_ascii=False), encoding="utf-8")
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


# ---- Nome e base dos itens (página de cada um no poe2db.tw, guardada em estado/itens_<idioma>.json) ----
_trava = threading.Lock()
_itens: dict[str, dict[str, str]] = {}


def _guardados(lingua: str) -> dict[str, str]:
    if lingua not in _itens:
        try:
            _itens[lingua] = json.loads(_guardado("itens_pt" if lingua == "pt" else "itens", lingua).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _itens[lingua] = {}
    return _itens[lingua]


def _pagina(nome: str, lingua: str | None = None) -> str | None:
    """Título da página do item no idioma (português ou espanhol); "" quando não existe. Em inglês, nada: o nome do
    PoB2 já é o do jogo. Guarda o resultado."""
    lingua = lingua or _lingua()
    if lingua == "en":
        return None
    guardados = _guardados(lingua)
    if nome in guardados:
        return guardados[nome] or None
    try:
        r = httpx.get(f"https://poe2db.tw/{_PASTA_DB[lingua]}/" + quote(nome.replace("'", "").replace(" ", "_")), headers=_AGENTE, timeout=15, follow_redirects=True)
    except httpx.HTTPError:
        return None  # sem internet: tenta de novo depois
    titulo = re.search(r"<title>(.*?) - PoE2DB", r.text) if r.status_code == 200 else None
    achado = html.unescape(titulo.group(1)).strip() if titulo else ""
    with _trava:
        guardados[nome] = achado
        arquivo = _guardado("itens_pt" if lingua == "pt" else "itens", lingua)
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(guardados, ensure_ascii=False), encoding="utf-8")
    return achado or None


def nome_da_base(base: str) -> str:
    return _pagina(base) or base


def nomes_do_item(item: dict, lingua: str | None = None) -> None:
    """Acrescenta base_pt (e nome_pt nos únicos) ao item, no idioma do painel. Nome de item raro é sorteado pelo jogo e
    fica como está. `lingua` vem de fora quando roda em outra thread, que não vê o idioma do pedido."""
    lingua = lingua or _lingua()
    if lingua == "en":
        return
    nome, base, raridade = item.get("nome", ""), item.get("base", ""), item.get("raridade", "")
    if raridade == "MAGIC":
        # "Glinting Lazuli Ring of Talent": tira o sufixo e vai cortando o prefixo até achar a base
        palavras = base.split(" of ")[0].split()
        for i in range(0, min(3, len(palavras))):
            achado = _pagina(" ".join(palavras[i:]), lingua)
            if achado:
                item["base_pt"] = achado
                return
        return
    base_pt = _pagina(base, lingua)
    if base_pt:
        item["base_pt"] = base_pt
    if raridade == "UNIQUE" and nome and nome != base:
        titulo = (_pagina(nome, lingua) or "").replace("_", " ")  # sem tradução, a página traz o nome do endereço
        if titulo:
            item["nome_pt"] = (titulo[: -len(base_pt)] if base_pt and titulo.endswith(base_pt) else titulo).strip() or titulo


def nomes_dos_itens(itens: list[dict]) -> None:
    """Vários itens de uma vez (as buscas novas correm em paralelo)."""
    lingua = _lingua()
    with ThreadPoolExecutor(max_workers=6) as grupo:
        list(grupo.map(lambda item: nomes_do_item(item, lingua), itens))


def nomes_da_galeria(salas: list[dict]) -> None:
    """Nome de cada classe e ascendência da galeria do fundo no idioma do painel (nome_pt, classe_pt)."""
    nomes, lingua = {s["nome"] for s in salas} | {s["classe"] for s in salas}, _lingua()
    with ThreadPoolExecutor(max_workers=6) as grupo:
        achados = dict(zip(nomes, grupo.map(lambda n: _pagina(n, lingua), nomes), strict=True))
    for s in salas:
        s["nome_pt"] = achados.get(s["nome"]) or s["nome"]
        s["classe_pt"] = achados.get(s["classe"]) or s["classe"]
