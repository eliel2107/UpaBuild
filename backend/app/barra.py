"""Num Windows sem o WebView2 a janela do painel é do Edge (ou do Chrome). Aqui ela se apresenta como UpaBuild.

Sem isso a barra de tarefas a junta às janelas do navegador, e fixá-la cria um atalho do navegador, que abre uma
página sem o programa por trás. São as propriedades que o Windows oferece para isso (System.AppUserModel), postas na
janela do processo que o próprio painel abriu; as outras janelas do navegador não são tocadas.
"""
from __future__ import annotations

import ctypes
import subprocess
import time
import uuid
from ctypes import wintypes as w

ID = "UpaBuild.Painel"
_JANELA_DO_NAVEGADOR = "Chrome_WidgetWin_1"
_VT_LPWSTR = 31


class _GUID(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]

    def __init__(self, texto: str):
        super().__init__((ctypes.c_ubyte * 16)(*uuid.UUID(texto).bytes_le))


class _Chave(ctypes.Structure):
    _fields_ = [("grupo", _GUID), ("numero", w.DWORD)]


class _Valor(ctypes.Structure):  # PROPVARIANT, só com texto
    _fields_ = [("tipo", w.WORD), ("_r", w.WORD * 3), ("texto", ctypes.c_wchar_p), ("_fim", ctypes.c_void_p)]


_GRUPO = "9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"
_COMANDO, _ICONE, _NOME, _ID = 2, 3, 4, 5


def _metodo(objeto, posicao: int, *tipos):
    tabela = ctypes.cast(objeto, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *tipos)(tabela[posicao])


def apresentar(janela: int, programa: str) -> None:
    """Põe nome, ícone e comando do UpaBuild na janela. Falha com OSError."""
    abrir = ctypes.oledll.shell32.SHGetPropertyStoreForWindow
    abrir.argtypes = [w.HWND, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
    loja = ctypes.c_void_p()
    abrir(janela, _GUID("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), ctypes.byref(loja))
    try:
        por = _metodo(loja, 6, ctypes.POINTER(_Chave), ctypes.POINTER(_Valor))
        # a identidade por último: é ela que faz a barra de tarefas reler as outras
        for numero, texto in ((_COMANDO, f'"{programa}"'), (_NOME, "UpaBuild"), (_ICONE, f"{programa},0"), (_ID, ID)):
            por(loja, _Chave(_GUID(_GRUPO), numero), _Valor(tipo=_VT_LPWSTR, texto=texto))
        _metodo(loja, 7)(loja)
    finally:
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
            ctypes.cast(loja, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[2])(loja)


def janelas_de(processo: int) -> list[int]:
    """As janelas visíveis do navegador que pertencem a esse processo."""
    u, achadas = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def ver(h, _):
        dono, classe = w.DWORD(), ctypes.create_unicode_buffer(64)
        u.GetWindowThreadProcessId(w.HWND(h), ctypes.byref(dono))
        if dono.value == processo and u.IsWindowVisible(w.HWND(h)):
            u.GetClassNameW(w.HWND(h), classe, 64)
            if classe.value == _JANELA_DO_NAVEGADOR:
                achadas.append(h)
        return True
    u.EnumWindows(ver, 0)
    return achadas


def acompanhar(navegador: subprocess.Popen, programa: str) -> None:
    """Enquanto o navegador do painel estiver aberto, apresenta cada janela nova dele. Roda numa thread própria."""
    ctypes.windll.ole32.CoInitializeEx(None, 2)
    feitas: set[int] = set()
    inicio = time.monotonic()
    while navegador.poll() is None:
        abertas = set(janelas_de(navegador.pid))
        for h in abertas - feitas:
            try:
                apresentar(h, programa)
            except OSError as e:  # a janela segue funcionando, só que com a cara do navegador
                print(f"barra de tarefas: {e}")
        feitas = abertas
        time.sleep(0.1 if time.monotonic() - inicio < 15 else 3)
