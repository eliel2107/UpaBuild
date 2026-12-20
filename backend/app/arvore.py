"""Árvore de passivas: o que está alocado, quantos pontos sobram e onde pôr o próximo.

A árvore e as contas vêm do motor do PoB2. O painel nunca mexe no jogo: o jogador aloca
o ponto lá e marca aqui. As marcas ficam em estado/arvore.json e valem até a build ser
salva de novo no PoB2 (o XML novo já traz os pontos).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import config, idioma
from .motor import motor

ESTADO = config.ESTADO / "arvore.json"
ALCANCE = 5  # até quantos pontos de distância um notável entra na lista
QUANTOS = 8


def _pt(lingua: str | None = None) -> dict:
    """Nomes e efeitos dos nós no idioma do painel (dados/arvore_<idioma>.json, de ferramentas/baixar_arvore_pt.py).
    Em inglês, vazio: ficam os textos do PoB2."""
    lingua = lingua or idioma.atual()
    return {} if lingua == "en" else _textos(lingua)


@lru_cache(maxsize=2)
def _textos(lingua: str) -> dict:
    try:
        texto = (config.DADOS / f"arvore_{lingua}.json").read_text(encoding="utf-8")
        # a fonte traz marcação do jogo (<underline>{Nome}) e um espaço invisível no começo de algumas linhas
        return json.loads(re.sub(r"<\w+>\{([^{}]*)\}", r"\1", texto).replace("\u3164", ""))["nos"]
    except (OSError, ValueError, KeyError):
        return {}


def em_portugues(r: dict) -> dict:
    """Troca nome e efeitos de um nó medido pelos textos do idioma do painel, quando existem."""
    t = _pt().get(str(r.get("id")))
    if t:
        r["nome"] = t["n"]
        if t["s"]:
            r["efeitos"] = t["s"]
    return r


def _tudo() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _estado(caminho: Path) -> dict:
    e = _tudo().get(caminho.name)
    if not e or e.get("salvo_em") != caminho.stat().st_mtime:
        e = {"salvo_em": caminho.stat().st_mtime, "grupos": [], "ajuste": 0}
    return e


def _gravar(caminho: Path, e: dict) -> None:
    tudo = _tudo()
    tudo[caminho.name] = e
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(json.dumps(tudo, indent=1), encoding="utf-8")


def manter_marcas(caminho: Path, salvo_em: float) -> None:
    """O arquivo foi regravado sem mexer nas passivas: as marcas que valiam continuam valendo."""
    e = _tudo().get(caminho.name)
    if e and e.get("salvo_em") == salvo_em:
        _gravar(caminho, {**e, "salvo_em": caminho.stat().st_mtime})


def _aplicar(caminho: Path, e: dict) -> None:
    motor.marcar_alocados(caminho, tuple(i for grupo in e["grupos"] for i in grupo), {int(i): w for i, w in e.get("sets", {}).items()})


ASC_TOTAL = 8


def aplicar_marcas(caminho: Path) -> None:
    """Deixa o motor com os pontos que o jogador marcou no painel."""
    _aplicar(caminho, _estado(caminho))


def _pontos(pt: dict, ajuste: int, nivel_no_jogo: int | None) -> dict:
    nivel = max(pt["nivel"], nivel_no_jogo or 0)
    total = (nivel - 1) + pt["missoes"] + ajuste
    return {
        "usados": pt["usados"], "asc_usados": pt["asc_usados"], "asc_total": ASC_TOTAL,
        "nivel_build": pt["nivel"], "nivel_no_jogo": nivel_no_jogo, "nivel": nivel,
        "por_nivel": nivel - 1, "missoes": pt["missoes"], "ajuste": ajuste,
        "total": total, "livres": total - pt["usados"],
    }


def ajuste(caminho: Path) -> int:
    return _estado(caminho)["ajuste"]


def com_marcas(caminho: Path, nivel_no_jogo: int | None = None) -> dict:
    """A árvore com os pontos marcados no painel, sem medir sugestões."""
    e = _estado(caminho)
    _aplicar(caminho, e)
    a = motor.arvore(caminho)
    a["pontos"] = _pontos(a["pontos"], e["ajuste"], nivel_no_jogo)
    return a


def montar(caminho: Path, nivel_no_jogo: int | None = None) -> dict:
    e = _estado(caminho)
    _aplicar(caminho, e)
    a = motor.arvore(caminho)
    pt = _pt()
    for n in a["nos"]:
        t = pt.get(str(n["id"]))
        if t:
            n["n"] = t["n"]
    a["em_portugues"] = bool(pt)
    proximos = [em_portugues(p) for p in motor.proximos_pontos(caminho, ALCANCE) if p["dano"] + p["defesa"] > 0.05]
    for p in proximos:
        p["por_ponto"] = (p["dano"] + p["defesa"]) / p["pontos"]
    proximos.sort(key=lambda p: p["por_ponto"], reverse=True)

    # Ascendência: cada provação dá 2 pontos. O painel não sabe quantas o jogador fez,
    # então mostra sempre o que dá para pegar com até 2 pontos.
    ascendencia = []
    if a.get("ascensao"):
        ascendencia = [em_portugues(p) for p in motor.proximos_de_ascendencia(caminho, 2)]
        for p in ascendencia:
            p["por_ponto"] = (p["dano"] + p["defesa"]) / p["pontos"]
        ascendencia.sort(key=lambda p: (p["por_ponto"], -p["pontos"]), reverse=True)
    a["ascendencia"] = ascendencia[:6]

    a["pontos"] = _pontos(a["pontos"], e["ajuste"], nivel_no_jogo)
    a["disponivel"] = True
    a["build"] = caminho.name
    a["marcados"] = [i for grupo in e["grupos"] for i in grupo]
    a["proximos"] = proximos[:QUANTOS]
    return a


def medir(caminho: Path, no: int) -> dict | None:
    _aplicar(caminho, _estado(caminho))
    r = motor.medir_no(caminho, no)
    return em_portugues(r) if r else None


def marcar(caminho: Path, no: int) -> None:
    e = _estado(caminho)
    _aplicar(caminho, e)
    r = motor.medir_no(caminho, no)
    if r and r["caminho"]:
        e["grupos"].append(r["caminho"])
        _gravar(caminho, e)


def marcar_caminho(caminho: Path, nos: list[int], sets: dict[int, int]) -> None:
    """Marca estas passivas, do ponto já alocado até a última. `sets`: as que valem só num set de armas."""
    e = _estado(caminho)
    ja = {i for grupo in e["grupos"] for i in grupo}
    novos = [i for i in nos if i not in ja]
    if novos:
        e["grupos"].append(novos)
        e["sets"] = {**e.get("sets", {}), **{str(i): sets[i] for i in novos if sets.get(i)}}
        _gravar(caminho, e)


def desfazer(caminho: Path) -> None:
    e = _estado(caminho)
    if e["grupos"]:
        for i in e["grupos"].pop():
            e.get("sets", {}).pop(str(i), None)
        _gravar(caminho, e)


def ajustar(caminho: Path, delta: int) -> None:
    e = _estado(caminho)
    e["ajuste"] = max(-30, min(30, e["ajuste"] + delta))
    _gravar(caminho, e)
