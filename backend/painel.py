"""Ponto de entrada do programa instalado: sobe o servidor local e abre a janela do painel.

A janela é o Edge (ou Chrome) em modo aplicativo, com um perfil só do painel. Fechar a janela
desliga o servidor. Se o painel já estiver aberto, só abre outra janela para ele. Se o jogador pediu para instalar uma
versão nova, ela é instalada depois disso, com o programa já fechado.
"""
from __future__ import annotations

import ctypes
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from app import config

PORTA = 8420
TITULO = "UpaBuild"


def avisar(texto: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, texto, TITULO, 0x10)


def navegador() -> Path | None:
    pf86, pf = os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")
    local = os.environ.get("LOCALAPPDATA", "")
    opcoes = [
        Path(pf86, "Microsoft/Edge/Application/msedge.exe"), Path(pf, "Microsoft/Edge/Application/msedge.exe"),
        Path(pf, "Google/Chrome/Application/chrome.exe"), Path(pf86, "Google/Chrome/Application/chrome.exe"),
        Path(local, "Google/Chrome/Application/chrome.exe"),
    ]
    return next((p for p in opcoes if p.is_file()), None)


def e_o_painel(porta: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/saude", timeout=2) as r:
            return b"upabuild" in r.read(200)
    except OSError:
        return False


def porta_livre() -> int:
    for porta in (PORTA, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", porta))
                return s.getsockname()[1]
            except OSError:
                continue
    raise OSError("nenhuma porta livre")


def abrir_janela(porta: int) -> subprocess.Popen | None:
    url, exe = f"http://127.0.0.1:{porta}", navegador()
    if exe is None:
        import webbrowser
        webbrowser.open(url)
        return None
    return subprocess.Popen([
        str(exe), f"--app={url}", "--window-size=1600,900", f"--user-data-dir={config.ESTADO / 'janela'}",
        "--no-first-run", "--no-default-browser-check",
        # perfil limpo: sem entrar na conta, sincronizar nem abrir páginas de extensão e boas-vindas, que
        # ficariam abertas em segundo plano e impediriam o programa de encerrar ao fechar a janela
        "--disable-extensions", "--disable-sync", "--disable-background-mode",
        "--disable-features=msImplicitSignin,msEdgeWelcomePage,msEdgeOnboarding,ImportOnLaunch,msEdgeSidebarV2",
    ])


def esperar_fechar(janela: subprocess.Popen | None) -> None:
    """A tela se fecha sozinha ao mandar instalar. Se não conseguir, fecha por aqui."""
    if janela is None:
        time.sleep(1)  # dá tempo de a resposta chegar à tela
        return
    try:
        janela.wait(timeout=5)
    except subprocess.TimeoutExpired:
        janela.terminate()
        janela.wait(timeout=5)


def main() -> None:
    config.ESTADO.mkdir(parents=True, exist_ok=True)
    so_servidor = "--sem-janela" in sys.argv
    if e_o_painel(PORTA) and not so_servidor:
        abrir_janela(PORTA)
        return

    # Sem console, stdout e stderr não existem: tudo vai para o registro
    registro = open(config.ESTADO / "painel.log", "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = registro

    import uvicorn
    from app import versao
    from app.main import app

    porta = porta_livre()
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning", use_colors=False))
    linha = threading.Thread(target=servidor.run, daemon=True)
    linha.start()
    limite = time.monotonic() + 30
    while not servidor.started and linha.is_alive() and time.monotonic() < limite:
        time.sleep(0.1)
    if not servidor.started:
        raise RuntimeError("o servidor local não subiu")
    print(f"no ar em http://127.0.0.1:{porta}")

    janela = None if so_servidor else abrir_janela(porta)
    # sem janela própria não há o que fechar: fica no ar até o jogador mandar instalar uma versão nova
    while linha.is_alive() if janela is None else janela.poll() is None:
        if versao.fechar.wait(0.5):
            esperar_fechar(janela)
            break
    servidor.should_exit = True
    linha.join(timeout=5)
    try:
        versao.instalar_ao_sair()
    except (OSError, subprocess.SubprocessError):
        import traceback
        traceback.print_exc()
        avisar("Não deu para instalar a versão nova. A que você já tem continua funcionando: abra o UpaBuild de novo.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # sem console, o erro precisa aparecer em algum lugar
        import traceback
        traceback.print_exc()
        avisar(f"O painel não abriu: {e}\n\nDetalhes em:\n{config.ESTADO / 'painel.log'}")
        sys.exit(1)
    os._exit(0)  # a thread do motor do PoB2 não termina sozinha
