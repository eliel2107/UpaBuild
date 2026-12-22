"""Versão nova do UpaBuild: avisa, baixa e instala.

Só pergunta à página de versões do projeto no GitHub qual é a última. Baixar e instalar dependem de um clique do
jogador, e o arquivo só é usado se o SHA-256 for o que o GitHub informa. A instalação em si roda depois que o programa
fecha (`instalar_ao_sair`, chamado por `painel.py`), porque ele não pode trocar os próprios arquivos aberto.
Na versão portátil há só o aviso e o link; rodando pelo código-fonte, nada.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

import httpx

from . import config, idioma

ULTIMA = "https://api.github.com/repos/eliel2107/UpaBuild/releases/latest"
PAGINA = "https://github.com/eliel2107/UpaBuild/releases/latest"
DOWNLOADS = "https://github.com/eliel2107/UpaBuild/releases/download/"
AGENTE = f"UpaBuild/{config.VERSAO}"
# O .msi é o instalador. O Setup.exe, uma embalagem dele, serve às versões até a 1.8.2 e a quem publicar sem o .msi.
INSTALADORES, ZIP = ("UpaBuild.msi", "UpaBuild-Setup.exe"), "UpaBuild-Portable.zip"
MODO: Literal["instalado", "portatil", "codigo"] = (
    "codigo" if not config.INSTALADO else "portatil" if (config.RAIZ / "portatil.txt").is_file() else "instalado")
MAIOR_ARQUIVO = 500_000_000
INTERVALO = 6 * 3600  # segundos entre uma pergunta e outra, com o programa aberto
ESPERA_DO_ERRO = 1800
EM_ANDAMENTO = 600  # segundos depois do pedido em que a instalação ainda pode estar rodando
MAIOR_PAUSA = 2 * 3600  # o GitHub não pede pausa maior que isso; se pedir, o programa pergunta antes
VALE_POR = timedelta(hours=24)  # depois disso a última resposta não garante mais que esta é a versão mais recente

PASTA = config.ESTADO / "atualizacao"
ESCOLHAS = config.ESTADO / "versao.json"
# O título da lista de novidades, no texto da versão, em cada idioma
NOVIDADES = {"pt": "O que mudou", "en": "What changed", "es": "Qué cambió"}

MAIOR_REGISTRO = 30  # atualizações guardadas no registro

_trava = threading.RLock()
_acordar = threading.Event()
_cancelar = threading.Event()
fechar = threading.Event()  # o jogador mandou instalar agora: `painel.py` fecha a janela
_nova: dict | None = None  # versao, tamanho, sha256, link e notas da versão que saiu
_fase: Literal["aviso", "baixando", "pronta", "aofechar", "falhou"] = "aviso"
_falha: Literal["download", "instalacao"] | None = None
_baixados = 0
_reabrir = False
_vista: datetime | None = None  # última vez que o GitHub respondeu
_sem_resposta = False
_pausa_ate: datetime | None = None  # o GitHub limitou as consultas deste computador até essa hora
_pedida = False  # o jogador mandou procurar: mostra o que achar mesmo com o aviso desligado


class SemVersao(Exception):
    """O pedido não vale no estado atual. A mensagem é para o jogador."""


def _guardado() -> dict:
    try:
        d = json.loads(ESCOLHAS.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar(**mudancas) -> None:
    with _trava:
        d = {k: v for k, v in {**_guardado(), **mudancas}.items() if v is not None}
        ESCOLHAS.parent.mkdir(parents=True, exist_ok=True)
        temporario = ESCOLHAS.with_suffix(".tmp")
        temporario.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporario, ESCOLHAS)


def ligado() -> bool:
    return _guardado().get("avisar") is not False


def _registrar(de: str | None, para: str, deu: bool, pelo_app: bool, quando: str | None = None) -> list[dict]:
    """O registro de atualizações, com mais uma linha no começo."""
    linha = {"quando": quando or datetime.now().isoformat(timespec="seconds"), "de": de, "para": para, "deu": deu, "pelo_app": pelo_app}
    return [linha, *registro()][:MAIOR_REGISTRO]


def registro() -> list[dict]:
    r = _guardado().get("registro")
    return [x for x in r if isinstance(x, dict)] if isinstance(r, list) else []


def anotar_troca() -> None:
    """Ao abrir: se a versão não é a da última vez, anota a troca."""
    with _trava:
        d = _guardado()
        antes, pedida = d.get("ultima"), d.get("instalando") or {}
        if antes == config.VERSAO:
            return
        pelo_app = pedida.get("versao") == config.VERSAO
        # a 1.7.2, primeira que instala pelo programa, ainda não anotava de qual versão saiu
        de = antes or (pedida.get("de", "1.7.2") if pelo_app else None)
        _guardar(ultima=config.VERSAO, registro=_registrar(de, config.VERSAO, True, pelo_app, pedida.get("quando") if pelo_app else None))


def _numeros(versao: str) -> tuple[int, ...] | None:
    m = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})", versao.strip())
    return tuple(int(n) for n in m.groups()) if m else None


def mais_nova(versao: str, que: str) -> bool:
    a, b = _numeros(versao), _numeros(que)
    return bool(a and b and a > b)


def ler_novidades(texto: str) -> dict[str, list[str]]:
    """As listas de novidades do texto da versão, por idioma, sem a formatação do GitHub."""
    saida = {}
    for lingua, titulo in NOVIDADES.items():
        m = re.search(rf"^##\s+{re.escape(titulo)}\s*$(.*?)(?=^##?\s|\Z)", texto.replace("\r\n", "\n"), re.M | re.S)
        if not m:
            continue
        linhas = []
        for linha in re.findall(r"^[-*] +(.+(?:\n {2,}\S.*)*)", m.group(1), re.M):
            limpa = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", re.sub(r"\s+", " ", linha))
            limpa = re.sub(r"\*\*|`", "", limpa).strip()
            linhas.append(limpa if len(limpa) <= 240 else limpa[:239].rstrip() + "…")
        if linhas:
            saida[lingua] = linhas[:6]
    return saida


def _ler_versao(d: dict) -> dict | None:
    """O que interessa da resposta do GitHub. Sem o arquivo, o tamanho ou o SHA-256 (versão ainda sendo publicada), None."""
    versao = str(d.get("tag_name") or "").removeprefix("v")
    if d.get("draft") or d.get("prerelease") or not _numeros(versao):
        return None
    por_nome = {a.get("name"): a for a in d.get("assets") or []}
    nome = next((n for n in ((ZIP,) if MODO == "portatil" else INSTALADORES) if n in por_nome), None)
    if not nome:
        return None
    arquivo = por_nome[nome]
    sha, tamanho = re.fullmatch(r"sha256:([0-9a-f]{64})", str(arquivo.get("digest") or "")), arquivo.get("size")
    link = f"{DOWNLOADS}v{versao}/{nome}"
    if not sha or not isinstance(tamanho, int) or not 0 < tamanho <= MAIOR_ARQUIVO or arquivo.get("browser_download_url") != link:
        return None
    return {"versao": versao, "tamanho": tamanho, "sha256": sha.group(1), "link": link,
            "novidades": ler_novidades(str(d.get("body") or ""))}


def _pausa_pedida(r: httpx.Response) -> datetime | None:
    """Até quando o GitHub não aceita mais consultas deste computador, quando a resposta é o limite de consultas."""
    if r.status_code not in (403, 429):
        return None
    agora = datetime.now()
    try:
        if r.headers.get("retry-after"):
            ate = agora + timedelta(seconds=int(r.headers["retry-after"]))
        elif r.headers.get("x-ratelimit-remaining") == "0" and r.headers.get("x-ratelimit-reset"):
            ate = datetime.fromtimestamp(int(r.headers["x-ratelimit-reset"]))
        else:
            return None
    except (ValueError, OverflowError, OSError):
        return None
    return min(max(ate, agora + timedelta(seconds=30)), agora + timedelta(seconds=MAIOR_PAUSA))


def _em_andamento(tentada: dict) -> bool:
    """Se o pedido de instalação é recente: a versão antiga aberta no meio dela não é sinal de falha."""
    try:
        return datetime.now() - datetime.fromisoformat(tentada["quando"]) < timedelta(seconds=EM_ANDAMENTO)
    except (KeyError, TypeError, ValueError):
        return False


def verificar() -> bool:
    """Pergunta ao GitHub qual é a última versão. Falso quando não deu para saber (sem internet, por exemplo)."""
    global _nova, _fase, _falha, _vista, _sem_resposta, _pausa_ate
    if _pausa_ate and datetime.now() < _pausa_ate:
        return False  # perguntar antes da hora só aumenta a espera
    try:
        r = httpx.get(ULTIMA, headers={"User-Agent": AGENTE, "Accept": "application/vnd.github+json"}, timeout=15)
        if pausa := _pausa_pedida(r):
            _sem_resposta, _pausa_ate = True, pausa
            return False
        r.raise_for_status()
        achada = _ler_versao(r.json())
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        _sem_resposta = True
        return False
    if achada and not mais_nova(achada["versao"], config.VERSAO):
        achada = None
    pronta = bool(achada) and MODO == "instalado" and _conferido(achada)
    with _trava:
        _vista, _sem_resposta, _pausa_ate = datetime.now(), False, None
        if _fase in ("baixando", "aofechar"):
            return True  # não troca a versão no meio do caminho
        mesma = bool(_nova and achada and _nova["versao"] == achada["versao"])
        _nova = achada
        if _fase == "falhou" and mesma:
            return True
        tentada = _guardado().get("instalando") or {}
        if achada and tentada.get("versao") == achada["versao"] and not _em_andamento(tentada):
            _fase, _falha = "falhou", "instalacao"  # mandou instalar e continua na antiga
            _guardar(instalando=None, registro=_registrar(config.VERSAO, achada["versao"], False, True, tentada.get("quando")))
        else:
            _fase, _falha = ("pronta" if pronta else "aviso"), None
    return True


def _arquivo(nova: dict) -> Path:
    return PASTA / f"UpaBuild-{nova['versao']}{Path(nova['link']).suffix}"


def _conferido(nova: dict) -> bool:
    """O arquivo baixado é, byte a byte, o que o GitHub informa?"""
    try:
        if _arquivo(nova).stat().st_size != nova["tamanho"]:
            return False
        with _arquivo(nova).open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest() == nova["sha256"]
    except OSError:
        return False


def _limpar() -> None:
    for a in PASTA.glob("*") if PASTA.is_dir() else ():
        with contextlib.suppress(OSError):  # ainda em uso: sai na próxima vez
            a.unlink()


def baixar() -> None:
    """Começa o download, em segundo plano."""
    global _fase, _falha, _baixados
    with _trava:
        if MODO != "instalado" or not _nova:
            raise SemVersao("Não há versão nova para baixar.")
        if _fase not in ("aviso", "falhou"):
            return
        _cancelar.clear()
        _fase, _falha, _baixados = "baixando", None, 0
        nova = _nova
    threading.Thread(target=_baixar, args=(nova,), daemon=True).start()


def _baixar(nova: dict) -> None:
    global _fase, _falha, _baixados
    destino = _arquivo(nova)
    parcial = destino.with_suffix(".parte")
    try:
        if not _conferido(nova):
            PASTA.mkdir(parents=True, exist_ok=True)
            _limpar()
            conta = hashlib.sha256()
            with httpx.stream("GET", nova["link"], headers={"User-Agent": AGENTE}, follow_redirects=True, timeout=30) as r:
                r.raise_for_status()
                if any(p.url.scheme != "https" for p in (*r.history, r)):
                    raise ValueError("endereço sem https")
                with parcial.open("wb") as f:
                    for pedaco in r.iter_bytes(1 << 18):
                        if _cancelar.is_set():
                            break
                        _baixados += len(pedaco)
                        if _baixados > nova["tamanho"]:
                            raise ValueError("arquivo maior que o informado")
                        conta.update(pedaco)
                        f.write(pedaco)
            if not _cancelar.is_set():
                if _baixados != nova["tamanho"] or conta.hexdigest() != nova["sha256"]:
                    raise ValueError("arquivo incompleto ou diferente do publicado")
                os.replace(parcial, destino)
        fase, falha = ("aviso" if _cancelar.is_set() else "pronta"), None
    except (httpx.HTTPError, OSError, ValueError) as e:
        logging.getLogger("upabuild").warning("versão %s não baixada: %s", nova["versao"], e)
        fase, falha = ("aviso", None) if _cancelar.is_set() else ("falhou", "download")
    if fase != "pronta":
        parcial.unlink(missing_ok=True)
    with _trava:
        _fase, _falha = fase, falha


def cancelar() -> None:
    _cancelar.set()


def instalar(agora: bool) -> None:
    """Marca a instalação para quando o programa fechar. `agora`: também pede para fechar, e abre de novo depois."""
    global _fase, _reabrir
    with _trava:
        if MODO != "instalado" or not _nova or _fase not in ("pronta", "aofechar"):
            raise SemVersao("A versão nova ainda não foi baixada.")
        _fase, _reabrir = "aofechar", agora
    if agora:
        fechar.set()


# Roda depois que o programa fecha. Só texto simples: os caminhos, que podem ter acento, chegam por variáveis.
# O instalador tira a versão antiga antes de pôr a nova; se parar no meio, abre o assistente normal para terminar.
_ROTEIRO = r"""@echo off
set /a n=0
:espera
"%SystemRoot%\System32\tasklist.exe" /nh /fi "PID eq %UPA_PID%" 2>nul | "%SystemRoot%\System32\find.exe" " %UPA_PID% " >nul || goto instala
set /a n+=1
if %n% geq 60 exit /b 1
"%SystemRoot%\System32\ping.exe" -n 2 127.0.0.1 >nul
goto espera
:instala
"%SystemRoot%\System32\msiexec.exe" /i UpaBuild.msi /passive /norestart /lew instalacao.log TARGETDIR="%UPA_PASTA%"
if not exist "%UPA_PROGRAMA%" "%SystemRoot%\System32\msiexec.exe" /i UpaBuild.msi TARGETDIR="%UPA_PASTA%"
if "%UPA_REABRIR%"=="1" if exist "%UPA_PROGRAMA%" start "" /d "%UPA_PASTA%" "%UPA_PROGRAMA%"
"""


def instalar_ao_sair() -> bool:
    """Chamado com a janela já fechada: confere o arquivo outra vez e deixa a instalação rodando por fora."""
    with _trava:
        if _fase != "aofechar" or not _nova:
            return False
        nova = _nova
    if not _conferido(nova):
        raise OSError("o arquivo baixado sumiu ou mudou")
    _guardar(instalando={"versao": nova["versao"], "novidades": nova["novidades"], "de": config.VERSAO,
                         "quando": datetime.now().isoformat(timespec="seconds")})
    msi = PASTA / "UpaBuild.msi"
    msi.unlink(missing_ok=True)
    if _arquivo(nova).suffix == ".msi":
        shutil.copyfile(_arquivo(nova), msi)
    else:  # o Setup.exe é um pacote do IExpress com o .msi dentro: /C só extrai
        subprocess.run([str(_arquivo(nova)), "/Q", "/C", f"/T:{PASTA}"], cwd=PASTA, timeout=120, check=True)
    if not msi.is_file():
        raise OSError("o instalador não trouxe o .msi")
    (PASTA / "instalar.cmd").write_text(_ROTEIRO, encoding="ascii", newline="\r\n")
    programa = config.RAIZ / "UpaBuild.exe"
    ambiente = {**os.environ, "UPA_PID": str(os.getpid()), "UPA_PASTA": str(config.RAIZ), "UPA_PROGRAMA": str(programa),
                "UPA_REABRIR": "1" if _reabrir else "0"}
    cmd = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
    subprocess.Popen([str(cmd), "/d", "/c", r".\instalar.cmd"], cwd=PASTA, env=ambiente, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return True


def entendi() -> None:
    """O jogador viu que a versão nova está instalada."""
    _guardar(instalando=None)


def procurar() -> None:
    """O jogador clicou em Procurar agora."""
    global _pedida
    _pedida = True
    verificar()


def ligar(sim: bool) -> None:
    global _pedida
    _pedida = False
    _guardar(avisar=sim)
    if sim:
        _acordar.set()


def estado() -> dict:
    """O que a tela mostra. `fase`: nada, aviso, baixando, pronta, aofechar, falhou ou feita."""
    def notas(d: dict) -> list[str]:
        todas = d.get("novidades") or {}
        return todas.get(idioma.atual()) or todas.get("pt") or []

    with _trava:
        base = {"modo": MODO, "ligado": ligado(), "atual": config.VERSAO, "pagina": PAGINA, "registro": registro(),
                "vista": _vista.isoformat(timespec="seconds") if _vista else None, "sem_resposta": _sem_resposta,
                "pausa_ate": _pausa_ate.isoformat(timespec="seconds") if _pausa_ate and _pausa_ate > datetime.now() else None,
                "em_dia": bool(_vista and not _sem_resposta and not _nova and datetime.now() - _vista < VALE_POR)}
        instalada = _guardado().get("instalando")
        if isinstance(instalada, dict) and instalada.get("versao") == config.VERSAO:
            return {**base, "fase": "feita", "versao": config.VERSAO, "novidades": notas(instalada)}
        if not _nova or (not base["ligado"] and not _pedida and _fase == "aviso"):
            return {**base, "fase": "nada"}
        return {**base, "fase": _fase, "falha": _falha, "versao": _nova["versao"], "tamanho": _nova["tamanho"],
                "baixados": _baixados, "link": _nova["link"], "novidades": notas(_nova)}


def _vigiar() -> None:
    while True:
        _acordar.clear()
        deu = verificar() if ligado() else True
        espera = INTERVALO if deu else ESPERA_DO_ERRO
        if not deu and _pausa_ate:  # o GitHub disse a hora: volta logo depois dela
            espera = max(5, (_pausa_ate - datetime.now()).total_seconds() + 5)
        _acordar.wait(espera)


def iniciar() -> None:
    if MODO == "codigo":
        return
    try:
        anotar_troca()
    except OSError as e:  # sem o registro o programa funciona igual
        logging.getLogger("upabuild").warning("troca de versão não anotada: %s", e)
    if (_guardado().get("instalando") or {}).get("versao") == config.VERSAO:
        _limpar()  # já instalada: o arquivo baixado não serve mais
    threading.Thread(target=_vigiar, daemon=True).start()

