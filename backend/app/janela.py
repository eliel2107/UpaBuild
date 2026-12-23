"""A janela do programa: uma janela do Windows que é do próprio UpaBuild, com a tela desenhada pelo WebView2.

O WebView2 já vem no Windows 11 e na maioria dos Windows 10. Onde ele falta, `painel.py` abre a tela no Edge ou no
Chrome em modo aplicativo.
"""
from __future__ import annotations

import contextlib
import ctypes
import os
import re
import shutil
import sys
import threading
import time
from ctypes import wintypes as w
from pathlib import Path

from . import config
from .sobreposta import sobreposta

TITULO = "UpaBuild"
PASTA = config.ESTADO / "webview"
_DO_NAVEGADOR = config.ESTADO / "janela" / "Default" / "Local Storage"  # onde a janela do Edge guardava as preferências


# A barra de título acompanha a cor de fundo do tema, também quando o jogador troca
_COR_DO_TEMA = """(() => {
  const raiz = document.documentElement;
  const avisar = () => window.pywebview.api.cor(getComputedStyle(raiz).getPropertyValue("--fundo").trim());
  avisar();
  new MutationObserver(avisar).observe(raiz, { attributeFilter: ["data-tema"] });
})()"""


def trazer_preferencias() -> None:
    """Tema, idioma, orçamento e o resto do que a tela guarda vêm da janela antiga, uma vez só."""
    destino = PASTA / "EBWebView" / "Default" / "Local Storage"
    if _DO_NAVEGADOR.is_dir() and not destino.exists():
        with contextlib.suppress(OSError):  # janela antiga ainda aberta: começa no padrão
            shutil.copytree(_DO_NAVEGADOR, destino, ignore=shutil.ignore_patterns("LOCK"))


def _programa_da_janela(h: int) -> str:
    k, dono = ctypes.windll.kernel32, w.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(w.HWND(h), ctypes.byref(dono))
    k.OpenProcess.restype = w.HANDLE
    processo = k.OpenProcess(0x1000, False, dono)
    if not processo or dono.value == os.getpid():
        return ""
    nome, tamanho = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
    achou = k.QueryFullProcessImageNameW(w.HANDLE(processo), 0, nome, ctypes.byref(tamanho))
    k.CloseHandle(w.HANDLE(processo))
    return nome.value if achou else ""


def mostrar_a_aberta() -> bool:
    """Abrir o programa de novo traz para a frente a janela que já existe."""
    u, eu, achada = ctypes.windll.user32, Path(sys.executable), []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def ver(h, _):
        titulo = ctypes.create_unicode_buffer(64)
        u.GetWindowTextW(w.HWND(h), titulo, 64)
        if titulo.value == TITULO and u.IsWindowVisible(w.HWND(h)) and Path(_programa_da_janela(h)) == eu:
            achada.append(h)
        return not achada
    u.EnumWindows(ver, 0)
    if achada:
        if u.IsIconic(w.HWND(achada[0])):
            u.ShowWindow(w.HWND(achada[0]), 9)
        u.SetForegroundWindow(w.HWND(achada[0]))
    return bool(achada)


def pintar_barra(h: int, cor: str) -> None:
    """Põe a barra de título e a borda na cor (#rrggbb). O Windows 10 não tem essa opção e deixa como está."""
    if re.fullmatch(r"#[0-9a-fA-F]{6}", cor):
        valor = w.DWORD(int(cor[5:7] + cor[3:5] + cor[1:3], 16))
        for atributo in (34, 35):  # borda e fundo da barra
            ctypes.windll.dwmapi.DwmSetWindowAttribute(w.HWND(h), atributo, ctypes.byref(valor), 4)


class _Ponte:
    """O que a tela pode pedir à janela."""

    def cor(self, cor: str) -> None:
        import webview
        pintar_barra(webview.windows[0].native.Handle.ToInt32(), str(cor))


def disponivel() -> bool:
    """Se este Windows tem o que a janela própria precisa."""
    try:
        import webview  # noqa: F401
        from webview.platforms import winforms
    except Exception as e:  # sem .NET ou sem a biblioteca
        print(f"janela própria indisponível: {e}")
        return False
    if winforms.renderer != "edgechromium":
        print("janela própria indisponível: falta o WebView2")
        return False
    return True


def abrir(url: str, fechar: threading.Event | None = None) -> bool:
    """Abre a janela e só volta quando ela é fechada, pelo jogador ou por `fechar`. Falso se este Windows não tem o que é
    preciso."""
    if not disponivel():
        return False
    import webview
    trazer_preferencias()
    tela = webview.screens[0]
    janela = webview.create_window(TITULO, url, width=min(1600, tela.width - 40), height=min(900, tela.height - 80),
                                   min_size=(420, 480), background_color="#0c0e12", text_select=True, zoomable=True,
                                   js_api=_Ponte())

    def ao_carregar(*_):
        with contextlib.suppress(Exception):
            janela.evaluate_js(_COR_DO_TEMA)
        # para colar com o botão direito, como em qualquer programa
        with contextlib.suppress(Exception):
            from System import Action
            tela_web = janela.native.browser.webview
            tela_web.Invoke(Action(lambda: setattr(tela_web.CoreWebView2.Settings, "AreDefaultContextMenusEnabled", True)))
    janela.events.loaded += ao_carregar

    def esperar_pedido():  # o programa mandou fechar: é o que a instalação de uma versão nova faz
        fechar.wait()
        time.sleep(1)  # dá tempo de a resposta chegar à tela
        with contextlib.suppress(Exception):  # já fechada pelo jogador
            janela.destroy()
    if fechar:
        threading.Thread(target=esperar_pedido, daemon=True).start()
    # a janelinha do modo campanha vive e morre com esta
    janela.events.shown += lambda *_: sobreposta.iniciar(url)
    janela.events.closed += lambda *_: threading.Thread(target=sobreposta.fechar, daemon=True).start()
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(PASTA))
    return True
