"""Rotas de Criar build e Evolução. `main.py` as inclui antes da entrega da tela."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import criar, evolucao, pecas
from .idioma import t
from .motor import MotorIndisponivel


def _do_painel(nome: str) -> Path:
    from .main import _arquivo_da_build
    return _arquivo_da_build(nome)


rotas = APIRouter(prefix="/api/criar")


@contextmanager
def _erros():
    try:
        yield
    except criar.Recusado as e:
        raise HTTPException(422, str(e)) from e
    except MotorIndisponivel as e:
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e


class Nova(BaseModel):
    classe: str
    arma: str
    mapa: str
    chefe: str
    ato: int = Field(1, ge=1, le=criar.FIM)
    ideia: str = Field("", max_length=600)


class Mudanca(BaseModel):
    nome: str | None = Field(None, max_length=80)
    ideia: str | None = Field(None, max_length=600)
    asc: str | None = None
    nivel: int | None = Field(None, ge=1, le=100)
    nota: tuple[int, str] | None = None
    personagem: str | None = Field(None, max_length=200)  # a build do jogo que este plano acompanha; vazio desliga


class Escolha(BaseModel):
    tipo: Literal["no", "suporte", "arma"]
    no: int | None = None
    suporte: str | None = None
    papel: Literal["mapa", "chefe"] = "mapa"
    motivo: str | None = Field(None, max_length=200)


class Passo(BaseModel):
    passo: Literal[-1, 1]


class Tirar(BaseModel):
    papel: Literal["mapa", "chefe"]
    gema: str = Field(max_length=200)


class OutraSkill(BaseModel):
    papel: Literal["mapa", "chefe"]
    skill: str = Field(max_length=200)


class Peca(BaseModel):
    slot: str | None = Field(None, max_length=30)
    texto: str | None = Field(None, max_length=6000)  # a peça copiada do jogo; sem ela, vale a sugerida


class Volta(BaseModel):
    ato: int = Field(ge=1, le=7)


@rotas.get("/inicio")
def inicio() -> dict:
    with _erros():
        return {"classes": criar.classes(), "armas": {k: t(v) for k, v in criar.ARMAS.items()}, "atos": criar.atos(), "nivel_da_lista": criar.NIVEL_DA_LISTA, "builds": criar.listar()}


@rotas.get("/descricao")
def descricao(nome: str) -> dict:
    """O que uma skill faz, para ler antes de escolher."""
    with _erros():
        return {"descricao": criar.descricao(nome)}


@rotas.get("/skills")
def skills(classe: str, arma: str) -> list[dict]:
    with _erros():
        return criar.skills(classe, arma)


@rotas.post("")
def nova(p: Nova) -> dict:
    with _erros():
        return criar.nova(p.classe, p.arma, p.mapa, p.chefe, p.ato, p.ideia)


@rotas.get("/{id_}")
def ver(id_: str) -> dict:
    with _erros():
        return criar.ver(id_)


@rotas.post("/{id_}")
def mudar(id_: str, p: Mudanca) -> dict:
    if p.personagem:
        _do_painel(p.personagem)
    with _erros():
        return criar.mudar(id_, **p.model_dump())


@rotas.delete("/{id_}")
def apagar(id_: str) -> list[dict]:
    with _erros():
        criar.apagar(id_)
        return criar.listar()


@rotas.get("/{id_}/aula")
def aula(id_: str, papel: str) -> dict:
    with _erros():
        return criar.aula(id_, papel)


@rotas.get("/{id_}/ascendencias")
def ascendencias(id_: str) -> list[dict]:
    with _erros():
        return criar.ascendencias(id_)


@rotas.get("/{id_}/passos")
def passos(id_: str) -> dict:
    with _erros():
        return criar.passos(id_)


@rotas.get("/{id_}/suportes")
def suportes(id_: str) -> dict:
    with _erros():
        return criar.suportes(id_)


@rotas.post("/{id_}/escolher")
def escolher(id_: str, p: Escolha) -> dict:
    with _erros():
        if p.tipo == "no" and p.no is not None:
            return criar.escolher_no(id_, p.no, p.motivo)
        if p.tipo == "suporte" and p.suporte:
            return criar.escolher_suporte(id_, p.papel, p.suporte)
        if p.tipo == "arma":
            return criar.trocar_arma(id_)
    raise HTTPException(422, t("Diga o que escolheu"))


@rotas.post("/{id_}/desfazer")
def desfazer(id_: str) -> dict:
    with _erros():
        return criar.desfazer(id_)


@rotas.post("/{id_}/ato")
def ato(id_: str, p: Passo) -> dict:
    with _erros():
        return criar.ir_para_o_ato(id_, p.passo)


@rotas.get("/{id_}/ato/{n}")
def ver_ato(id_: str, n: int) -> dict:
    with _erros():
        return criar.ver_ato(id_, n)


@rotas.post("/{id_}/tirar")
def tirar(id_: str, p: Tirar) -> dict:
    with _erros():
        return criar.tirar_suporte(id_, p.papel, p.gema)


@rotas.post("/{id_}/skill")
def trocar_skill(id_: str, p: OutraSkill) -> dict:
    with _erros():
        return criar.trocar_skill(id_, p.papel, p.skill)


@rotas.get("/{id_}/pecas")
def ver_pecas(id_: str) -> dict:
    with _erros():
        return pecas.pecas(id_)


@rotas.post("/{id_}/peca")
def vestir(id_: str, p: Peca) -> dict:
    with _erros():
        return pecas.vestir(id_, p.slot, p.texto)


@rotas.post("/{id_}/sem-peca")
def tirar_peca(id_: str, p: Peca) -> dict:
    with _erros():
        return pecas.tirar(id_, p.slot or "")


@rotas.post("/{id_}/voltar")
def voltar(id_: str, p: Volta) -> dict:
    with _erros():
        return criar.voltar_para(id_, p.ato)


@rotas.post("/{id_}/pob")
def para_o_pob(id_: str) -> dict:
    with _erros():
        return {"arquivo": criar.para_o_pob(id_)}


evol = APIRouter(prefix="/api/evolucao")


def _de_quem(build: str | None, criar: str | None) -> tuple[Path | None, str | None]:
    if not build and not criar:
        raise HTTPException(422, t("Diga de qual build é a evolução"))
    return None if criar else _do_painel(build), criar


@evol.get("")
def resumo(build: str | None = None, criar: str | None = None) -> dict:
    """As fotos da build por ato, com os números de cada uma."""
    with _erros():
        return evolucao.resumo(*_de_quem(build, criar))


@evol.get("/comparar")
def comparar(de: str, ate: str, build: str | None = None, criar: str | None = None) -> dict:
    """O que mudou de uma foto para a outra e quanto cada mudança rendeu (alguns segundos na 1ª vez)."""
    with _erros():
        return evolucao.comparar(*_de_quem(build, criar), de, ate)
