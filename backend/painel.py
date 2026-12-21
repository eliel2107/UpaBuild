"""Ponto de entrada do programa instalado: sobe o servidor local e abre a janela do painel.

A janela é do próprio programa (`app/janela.py`). Num Windows sem o WebView2, é o Edge (ou Chrome) em modo
aplicativo, com um perfil só do painel. Fechar a janela desliga o servidor. Se o painel já estiver aberto, só traz a
janela dele para a frente.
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

from app import barra, config, janela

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


def main() -> None:
    config.ESTADO.mkdir(parents=True, exist_ok=True)
    so_servidor = "--sem-janela" in sys.argv
    if e_o_painel(PORTA) and not so_servidor:
        if not janela.mostrar_a_aberta():
            abrir_janela(PORTA)
        return

    # Sem console, stdout e stderr não existem: tudo vai para o registro
    registro = open(config.ESTADO / "painel.log", "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = registro

    import uvicorn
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

    if not so_servidor and janela.abrir(f"http://127.0.0.1:{porta}"):
        servidor.should_exit = True
        linha.join(timeout=5)
        return
    navegador_aberto = None if so_servidor else abrir_janela(porta)
    if navegador_aberto is None:
        linha.join()  # sem janela não há o que fechar: fica no ar
    else:
        if getattr(sys, "frozen", False):  # pelo código-fonte não há UpaBuild.exe para a barra de tarefas abrir
            threading.Thread(target=barra.acompanhar, args=(navegador_aberto, sys.executable), daemon=True).start()
        navegador_aberto.wait()
        servidor.should_exit = True
        linha.join(timeout=5)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # sem console, o erro precisa aparecer em algum lugar
        import traceback
        traceback.print_exc()
        avisar(f"O painel não abriu: {e}\n\nDetalhes em:\n{config.ESTADO / 'painel.log'}")
        sys.exit(1)
    os._exit(0)  # a thread do motor do PoB2 não termina sozinha
