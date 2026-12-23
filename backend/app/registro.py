"""Leitor do Client.txt do PoE2.

Só lê o arquivo. Linhas de chat são ignoradas: os padrões abaixo exigem a linha inteira
e não aceitam ':' no nome, que é o que toda mensagem de chat tem.
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from . import config

_PREFIXO = re.compile(r"^(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) \d+ [0-9a-f]+ \[\w+ Client \d+\] (.*)$")
_ABERTURA = re.compile(r"^(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) \*+ LOG FILE OPENING \*+")
_AREA = re.compile(r'^Generating level (\d+) area "([^"]+)"')
_NIVEL = re.compile(r"^: ([^:#@$%&\s][^:]*?) \(([^():]+)\) (?:chegou ao nível|is now level) (\d+)$")
_MORTE = re.compile(r"^: ([^:#@$%&\s][^:]*?) (?:morreu\.|has been slain\.)$")
_ID_ATO = re.compile(r"^[GP](\d+)_(.+)$")

LIMITE_LEITURA = 3_000_000  # bytes do fim do arquivo; cobre várias sessões


@dataclass
class Visita:
    area_id: str
    nome: str
    nome_conhecido: bool
    nivel_area: int
    inicio: datetime
    fim: datetime | None = None
    cidade: bool = False


@dataclass
class Sessao:
    inicio: datetime | None = None
    ultima_linha: datetime | None = None
    mortes: int = 0
    niveis_ganhos: int = 0
    visitas: list[Visita] = field(default_factory=list)
    encerrada: bool = False


@dataclass
class Personagem:
    nome: str
    classe: str
    nivel: int


@dataclass
class Resumo:
    encontrado: bool
    personagem: Personagem | None = None
    sessao: Sessao = field(default_factory=Sessao)
    escrito_em: datetime | None = None


@lru_cache(maxsize=1)
def _areas() -> dict:
    with open(config.DADOS / "areas.json", encoding="utf-8") as f:
        return json.load(f)


def nome_da_area(area_id: str) -> tuple[str, bool, bool]:
    """(nome, nome conhecido?, é cidade ou refúgio?)"""
    dado = _areas().get(area_id)
    cidade = area_id.endswith("_town") or "Hideout" in area_id
    if dado:
        return dado.get("baseName") or dado.get("name") or area_id, True, cidade or bool(dado.get("isHideout"))
    m = _ID_ATO.match(area_id)
    if m:
        ato = m.group(1)
        return (f"Cidade do Ato {ato}" if cidade else f"Ato {ato}, área {m.group(2).replace('_', '.')}"), False, cidade
    return area_id, False, cidade


def _hora(texto: str) -> datetime:
    return datetime.strptime(texto, "%Y/%m/%d %H:%M:%S")


def resumir_linhas(linhas: list[str]) -> Resumo:
    resumo = Resumo(encontrado=True)
    sessao = Sessao()
    personagem: Personagem | None = None
    for linha in linhas:
        linha = linha.rstrip("\r\n")
        abertura = _ABERTURA.match(linha)
        if abertura:  # esta linha vem sem o prefixo [INFO Client ...]
            sessao = Sessao(inicio=_hora(abertura.group(1)))
            sessao.ultima_linha = sessao.inicio
            continue
        m = _PREFIXO.match(linha)
        if not m:
            continue
        quando, msg = _hora(m.group(1)), m.group(2)
        if msg.startswith("Closing game"):
            sessao.encerrada = True
        if sessao.inicio is None:
            sessao.inicio = quando
        sessao.ultima_linha = quando

        a = _AREA.match(msg)
        if a:
            if sessao.visitas:
                sessao.visitas[-1].fim = quando
            nome, conhecido, cidade = nome_da_area(a.group(2))
            sessao.visitas.append(Visita(a.group(2), nome, conhecido, int(a.group(1)), quando, cidade=cidade))
            continue
        n = _NIVEL.match(msg)
        if n:
            personagem = Personagem(n.group(1), n.group(2), int(n.group(3)))
            sessao.niveis_ganhos += 1
            continue
        d = _MORTE.match(msg)
        if d and personagem and d.group(1) == personagem.nome:
            sessao.mortes += 1
    resumo.sessao = sessao
    resumo.personagem = personagem
    return resumo


# Trechos que aparecem em toda linha que interessa a `resumir_linhas`. O resto (a maior parte do arquivo)
# é descartado ainda em bytes, sem passar pelas expressões regulares.
_INTERESSA = tuple(t.encode("utf-8") for t in (
    "LOG FILE OPENING", "Generating level", "chegou ao nível", "is now level", "morreu.", "has been slain.", "Closing game"))


class _Acompanhado:
    """Client.txt lido aos poucos: durante o jogo ele cresce o tempo todo, então só o trecho novo é lido."""

    def __init__(self, caminho: Path) -> None:
        self.caminho = caminho
        self.lido = 0  # até que byte do arquivo já foi lido
        self.resto = b""  # última linha, ainda incompleta
        self.primeira: bytes | None = None
        self.linhas: list[bytes] = []
        self.ultima: bytes | None = None  # última linha com data que não está em `linhas`

    def ler(self) -> list[str]:
        with open(self.caminho, "rb") as f:
            tamanho = f.seek(0, 2)
            if tamanho < self.lido:  # o jogo recomeçou o arquivo
                self.__init__(self.caminho)
            comeco = self.lido or max(0, tamanho - LIMITE_LEITURA)
            cortada = not self.lido and comeco > 0
            f.seek(comeco)
            dados = f.read()
            self.lido = comeco + len(dados)
        partes = (self.resto + dados).split(b"\n")
        self.resto = partes.pop()
        for linha in partes[1:] if cortada else partes:
            if any(t in linha for t in _INTERESSA):
                self.linhas.append(linha)
                self.ultima = None
            elif linha[:2] == b"20":  # começa com a data
                if self.primeira is None and not self.linhas:
                    self.primeira = linha
                self.ultima = linha
        todas = [self.primeira, *self.linhas, self.ultima]
        return [b.decode("utf-8", errors="replace") for b in todas if b is not None]


_trava = threading.Lock()
_acompanhado: _Acompanhado | None = None
_pronto: tuple[Path, tuple[int, float] | None, Resumo] | None = None


def resumir(caminho: Path | None = None) -> Resumo:
    global _acompanhado, _pronto
    caminho = caminho or config.CLIENT_TXT
    with _trava:
        marca = assinatura(caminho)
        if marca is None:
            return Resumo(encontrado=False)
        if _pronto and _pronto[:2] == (caminho, marca):
            return _pronto[2]
        if _acompanhado is None or _acompanhado.caminho != caminho:
            _acompanhado = _Acompanhado(caminho)
        linhas = _acompanhado.ler()
        resumo = resumir_linhas(linhas)
        if resumo.personagem is None:
            # A sessão atual ainda não teve subida de nível: procura a última em sessões antigas.
            for linha in reversed(linhas):
                m = _PREFIXO.match(linha.rstrip("\r\n"))
                n = _NIVEL.match(m.group(2)) if m else None
                if n:
                    resumo.personagem = Personagem(n.group(1), n.group(2), int(n.group(3)))
                    break
        resumo.escrito_em = datetime.fromtimestamp(marca[1])
        _pronto = (caminho, marca, resumo)
        return resumo


def eventos(caminho: Path | None = None) -> list[tuple[datetime, str, object]]:
    """O que o modo campanha acompanha, em ordem: ("abriu", None), ("area", (id, nível)), ("nivel", (nome, nível)) e ("morte", nome)."""
    global _acompanhado
    caminho = caminho or config.CLIENT_TXT
    with _trava:
        if assinatura(caminho) is None:
            return []
        if _acompanhado is None or _acompanhado.caminho != caminho:
            _acompanhado = _Acompanhado(caminho)
        linhas = _acompanhado.ler()
    saida: list[tuple[datetime, str, object]] = []
    for linha in linhas:
        linha = linha.rstrip("\r\n")
        abertura = _ABERTURA.match(linha)
        if abertura:
            saida.append((_hora(abertura.group(1)), "abriu", None))
            continue
        m = _PREFIXO.match(linha)
        if not m:
            continue
        quando, msg = _hora(m.group(1)), m.group(2)
        if a := _AREA.match(msg):
            saida.append((quando, "area", (a.group(2), int(a.group(1)))))
        elif n := _NIVEL.match(msg):
            saida.append((quando, "nivel", (n.group(1), int(n.group(3)))))
        elif d := _MORTE.match(msg):
            saida.append((quando, "morte", d.group(1)))
    return saida


def assinatura(caminho: Path | None = None) -> tuple[int, float] | None:
    caminho = caminho or config.CLIENT_TXT
    try:
        st = caminho.stat()
    except OSError:
        return None
    return st.st_size, st.st_mtime
