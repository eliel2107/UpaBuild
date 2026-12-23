"""Preços de moedas, de itens que se trocam em pilha e de únicos, tirados do poe.ninja.

O programa não consulta o poe.ninja: lê um arquivo pronto, com a liga inteira, que o repositório do UpaBuild atualiza
de hora em hora (`ferramentas/gerar_precos.py` e `.github/workflows/precos.yml`). O valor base é em Divine.
"""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import httpx

from . import config
from .idioma import t

AGENTE = f"UpaBuild/{config.VERSAO}"
FORMATO = 1  # o campo "versao" do arquivo
VALIDADE = 900  # segundos até perguntar de novo se o arquivo mudou
ESPERA_DO_ERRO = 60  # sem resposta, não tenta de novo antes disso
MINIMO_DE_ANUNCIOS = 5  # com menos que isso o preço não diz nada
MINIMO_DE_VOLUME = 5.0  # Divine negociados, nos itens de troca: abaixo disso o preço do site erra por várias vezes
TABULETAS = "PrecursorTablets"  # azul e normal: o preço depende da base e da raridade


@dataclass
class _Precos:
    """O arquivo de uma liga, como foi lido."""
    conferido: float = 0.0
    tentado: float = 0.0
    etag: str | None = None
    dados: dict | None = None
    erro: str | None = None

    @property
    def taxa(self) -> float | None:
        return (self.dados or {}).get("exalted_por_divine")

    @property
    def gerado_em(self) -> float | None:
        return (self.dados or {}).get("gerado_em")

    def linhas(self, tipo: str) -> list[dict]:
        return self._listas().get(tipo, {}).get("lines", [])

    def itens(self, tipo: str) -> list[dict]:
        return self._listas().get(tipo, {}).get("items", [])

    def tipos_de_unico(self) -> list[str]:
        return [t for t in self._listas() if t.startswith("Unique")]

    def tipos_de_troca(self) -> list[str]:
        return [t for t in self._listas() if not t.startswith("Unique") and t != TABULETAS]

    def _listas(self) -> dict:
        return (self.dados or {}).get("listas", {})


_cache: dict[str, _Precos] = {}
_trava = threading.Lock()


@dataclass
class Moeda:
    id: str
    nome: str
    imagem: str | None
    em_exalted: float
    em_divine: float
    variacao_7d: float | None
    volume: float


@dataclass
class Economia:
    liga: str
    moedas: list[Moeda] = field(default_factory=list)
    exalted_por_divine: float | None = None
    atualizado_em: float | None = None
    erro: str | None = None


def nome_do_arquivo(liga: str) -> str:
    """O mesmo nome que `ferramentas/gerar_precos.py` dá."""
    return re.sub(r"[^a-z0-9]+", "-", liga.lower()).strip("-") + ".json"


def _ler(p: _Precos, liga: str) -> None:
    nome = nome_do_arquivo(liga)
    if not config.PRECOS.startswith("https://"):  # pasta no computador, para testar
        dados, etag = json.loads((Path(config.PRECOS) / nome).read_text(encoding="utf-8")), None
    else:
        cabecalhos = {"User-Agent": AGENTE, **({"If-None-Match": p.etag} if p.etag else {})}
        r = httpx.get(f"{config.PRECOS.rstrip('/')}/{nome}", headers=cabecalhos, timeout=10)
        if r.status_code == 304:
            return
        r.raise_for_status()
        dados, etag = r.json(), r.headers.get("ETag")
    if not isinstance(dados, dict) or dados.get("versao") != FORMATO:
        raise ValueError("formato desconhecido")
    p.dados, p.etag = dados, etag


def _precos(liga: str | None = None) -> _Precos:
    liga = liga or config.LIGA
    with _trava:
        p, agora = _cache.setdefault(liga, _Precos()), time.time()
        if agora - p.conferido < VALIDADE or agora - p.tentado < ESPERA_DO_ERRO:
            return p
        p.tentado = agora
        try:
            _ler(p, liga)
            p.conferido, p.erro = agora, None
        except (httpx.HTTPError, OSError, ValueError) as e:
            sem_liga = isinstance(e, FileNotFoundError) or isinstance(e, httpx.HTTPStatusError) and e.response.status_code == 404
            p.erro = (t("ainda não há arquivo de preços para a liga {0}", liga) if sem_liga
                      else t("não deu para ler o arquivo de preços ({0})", type(e).__name__))
        return p


def moedas(liga: str | None = None, limite: int = 12) -> Economia:
    liga = liga or config.LIGA
    p = _precos(liga)
    if p.dados is None:
        return Economia(liga=liga, erro=p.erro or t("sem dado"))
    nomes = {i["id"]: i for i in p.itens("Currency")}
    lista: list[Moeda] = []
    for linha in p.linhas("Currency"):
        info = nomes.get(linha.get("id"), {})
        divine = float(linha.get("primaryValue") or 0)
        lista.append(Moeda(
            id=linha.get("id", "?"),
            nome=info.get("name", linha.get("id", "?")),
            imagem=info.get("image"),
            em_exalted=divine * p.taxa if p.taxa else 0.0,
            em_divine=divine,
            variacao_7d=linha.get("variacao"),
            volume=float(linha.get("volumePrimaryValue") or 0),
        ))
    lista.sort(key=lambda m: m.volume, reverse=True)
    return Economia(liga, lista[:limite], p.taxa, p.gerado_em, p.erro)


def exalted_por_divine(liga: str | None = None) -> float | None:
    return _precos(liga).taxa


def preparar_unicos(liga: str | None = None) -> None:
    """Lê o arquivo antes de o jogador precisar dele."""
    _precos(liga)


def _sem_preco(p: _Precos, motivo: str) -> tuple[None, str]:
    if p.dados is None:
        erro = p.erro or t("sem arquivo de preços")
        return None, f"{erro[0].upper()}{erro[1:]}."
    return None, motivo


def _referencia(p: _Precos, linha: dict, quantidade: int, volume: float | None) -> tuple[dict | None, str | None]:
    if not p.taxa:
        return None, t("O poe.ninja não informou a cotação do Divine.")
    cada, anuncios = float(linha["primaryValue"]), linha.get("listingCount")
    return {"divine": cada * quantidade, "exalted": round(cada * p.taxa * quantidade, 2), "cada": round(cada * p.taxa, 4),
            "anuncios": anuncios,
            "fraco": volume < MINIMO_DE_VOLUME if volume is not None else (anuncios or 0) < MINIMO_DE_ANUNCIOS,
            "variacao_7d": linha.get("variacao"),
            "atualizado_em": datetime.fromtimestamp(p.gerado_em).isoformat(timespec="seconds")}, None


def quando_dos_precos(liga: str | None = None) -> str | None:
    """De quando são os preços que estão valendo."""
    gerado = _precos(liga).gerado_em
    return datetime.fromtimestamp(gerado).astimezone().isoformat() if gerado else None


def preco_avulso(nome: str, raridade: str, quantidade: int = 1, liga: str | None = None) -> tuple[dict | None, str | None]:
    """(preço da pilha, por que não tem), pelo nome em inglês."""
    p = _precos(liga)
    for tipo in p.tipos_de_troca():
        id_ = next((i["id"] for i in p.itens(tipo) if i.get("name") == nome), None)
        linha = next((x for x in p.linhas(tipo) if id_ and x.get("id") == id_ and x.get("primaryValue")), None)
        if linha:
            return _referencia(p, linha, quantidade, float(linha.get("volumePrimaryValue") or 0))
    linha = next((x for x in p.linhas(TABULETAS)
                  if x.get("baseType") == nome and (x.get("variant") or "").upper() == raridade and x.get("primaryValue")), None)
    if linha:
        return _referencia(p, linha, quantidade, None)
    return _sem_preco(p, t("O poe.ninja não tem preço para este item agora."))


def _unicos(p: _Precos) -> list[dict]:
    return [x for t in p.tipos_de_unico() for x in p.linhas(t) if x.get("primaryValue")]


def preco_do_unico(nome: str, base: str, liga: str | None = None) -> tuple[dict | None, str | None]:
    """(preço de referência do único, por que não tem). Nome e base (em inglês) são comparados aqui no PC, na lista
    inteira: ninguém fica sabendo qual item está sendo avaliado."""
    p = _precos(liga)
    achados = [x for x in _unicos(p) if (x.get("name") or "").lower() == nome.lower()]
    # o mesmo único pode existir em bases diferentes, com preços bem diferentes
    na_base = [x for x in achados if x.get("baseType") == base]
    if achados and not na_base:
        return None, t("O poe.ninja tem esse único em outra base, mas não nesta.")
    if not na_base:
        return _sem_preco(p, t("O poe.ninja não tem preço para esse único agora."))
    return _referencia(p, max(na_base, key=lambda x: x.get("listingCount") or 0), 1, None)


def precos_dos_unicos(liga: str | None = None) -> dict[tuple[str, str], float]:
    """Preço em Exalted de todos os únicos com anúncios suficientes: {(nome, base): valor}. Vazio sem o arquivo."""
    p = _precos(liga)
    saida: dict[tuple[str, str], tuple[int, float]] = {}
    for linha in _unicos(p) if p.taxa else []:
        chave, quantos = (linha.get("name") or "", linha.get("baseType") or ""), linha.get("listingCount") or 0
        if quantos >= MINIMO_DE_ANUNCIOS and quantos > saida.get(chave, (0, 0))[0]:
            saida[chave] = (quantos, round(float(linha["primaryValue"]) * p.taxa, 2))
    return {k: v for k, (_, v) in saida.items()}
