"""Atalho para avaliar sem sair do jogo: Ctrl+C na peça (o jogo copia o texto) e depois Ctrl+D.

O atalho só existe enquanto a janela do jogo está na frente (RegisterHotKey do Windows): fora dela a tecla volta a ser
de quem era. Cada toque lê a área de transferência uma vez; texto que não é de item é descartado na hora.

Com a tela Avaliar aberta, o Ctrl+C basta: o painel percebe que o jogo copiou algo (pelo contador do Windows, sem ler o
conteúdo) e então lê uma vez. Isso também só vale com o jogo na frente. O painel não
aperta tecla nenhuma, não lê a memória do jogo e não abre o processo dele: só olha o título da janela que está na frente.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import threading
import time

from . import config

ESTADO = config.ESTADO / "atalho.json"
TITULO_DO_JOGO = "Path of Exile 2"
TECLAS = {  # nome -> (modificadores, código da tecla)
    "Ctrl+D": (2, 0x44), "Ctrl+E": (2, 0x45), "Ctrl+G": (2, 0x47), "Ctrl+B": (2, 0x42),
    "F6": (0, 0x75), "F7": (0, 0x76), "F8": (0, 0x77), "F9": (0, 0x78),
}
PADRAO = "Ctrl+D"
MAIOR_TEXTO = 4000
_ITEM = re.compile(r"\s*(Classe do Item|Item Class|Raridade|Rarity)\s*:", re.I)
_SEM_REPETIR, _WM_HOTKEY, _CF_UNICODETEXT, _ID = 0x4000, 0x0312, 13, 1


class _Copias:
    """Diz quando ler: uma vez por cópia nova, depois que o contador do Windows assenta (copiar mexe nele várias vezes)."""

    def __init__(self) -> None:
        self._lida: int | None = None  # None: não está olhando; o que já estava copiado antes não conta
        self._vista: int | None = None

    def nova(self, olhando: bool, contador: int) -> bool:
        if not olhando or self._lida is None:
            self._lida = self._vista = contador if olhando else None
            return False
        assentou, self._vista = contador == self._vista, contador
        if contador == self._lida or not assentou:
            return False
        self._lida = contador
        return True


def parece_item(texto: str | None) -> bool:
    return bool(texto and len(texto) <= MAIOR_TEXTO and _ITEM.match(texto))


class Atalho:
    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._thread: threading.Thread | None = None
        self._mudou = threading.Event()
        self.numero = 0  # sobe a cada toque; quem acompanha vê que há um novo
        self.toque: dict | None = None
        self.ocupada = False  # outro programa já usa a tecla
        self.telas = 0  # telas Avaliar abertas agora
        self._config = self._ler()

    # --- escolhas do jogador ---------------------------------------------
    @staticmethod
    def _ler() -> dict:
        try:
            d = json.loads(ESTADO.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        return {"ligado": d.get("ligado", True) is True, "tecla": d["tecla"] if d.get("tecla") in TECLAS else PADRAO,
                "direto": d.get("direto", True) is True}

    def estado(self) -> dict:
        return {**self._config, "teclas": list(TECLAS), "ocupada": self.ocupada, "disponivel": os.name == "nt"}

    def configurar(self, ligado: bool, tecla: str, direto: bool = True) -> None:
        if tecla not in TECLAS:
            raise ValueError("Tecla desconhecida")
        self._config = {"ligado": ligado, "tecla": tecla, "direto": direto}
        ESTADO.parent.mkdir(parents=True, exist_ok=True)
        ESTADO.write_text(json.dumps(self._config, indent=1), encoding="utf-8")
        self.ocupada = False
        self._mudou.set()

    # --- toque -----------------------------------------------------------
    def receber(self, texto: str | None) -> None:
        """Guarda o texto só se for de um item; qualquer outra coisa copiada não sai daqui."""
        with self._trava:
            self.toque = {"texto": texto.strip() if texto and parece_item(texto) else None}
            self.numero += 1

    def copiou(self, texto: str | None) -> None:
        """Cópia feita no jogo com a tela Avaliar aberta: o que não é item passa em silêncio."""
        if parece_item(texto):
            self.receber(texto)

    def iniciar(self) -> None:
        if os.name == "nt" and self._thread is None:
            self._thread = threading.Thread(target=self._laco, daemon=True, name="atalho")
            self._thread.start()

    def _laco(self) -> None:
        from ctypes import wintypes

        u = ctypes.WinDLL("user32")
        u.GetForegroundWindow.restype = wintypes.HWND
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        msg, titulo = wintypes.MSG(), ctypes.create_unicode_buffer(64)
        registrada: str | None = None
        copias = _Copias()
        while True:
            titulo.value = ""
            u.GetWindowTextW(u.GetForegroundWindow(), titulo, 64)
            c = self._config
            no_jogo = c["ligado"] and titulo.value.strip() == TITULO_DO_JOGO
            quer = c["tecla"] if no_jogo else None
            if quer != registrada:
                if registrada:
                    u.UnregisterHotKey(None, _ID)
                    registrada = None
                if quer:
                    modificador, tecla = TECLAS[quer]
                    if u.RegisterHotKey(None, _ID, modificador | _SEM_REPETIR, tecla):
                        registrada, self.ocupada = quer, False
                    else:
                        self.ocupada = True
            while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message == _WM_HOTKEY:
                    self.receber(_area_de_transferencia())
            olhando = no_jogo and c["direto"] and self.telas > 0
            if copias.nova(olhando, u.GetClipboardSequenceNumber() if olhando else 0):
                self.copiou(_area_de_transferencia())
            # com o jogo na frente responde logo; fora dele, uma olhada por segundo basta
            self._mudou.wait(0.05 if registrada or olhando else 1)
            self._mudou.clear()


def _area_de_transferencia() -> str | None:
    from ctypes import wintypes

    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    u.OpenClipboard.argtypes = [wintypes.HWND]
    u.GetClipboardData.argtypes, u.GetClipboardData.restype = [wintypes.UINT], wintypes.HANDLE
    k.GlobalLock.argtypes, k.GlobalLock.restype = [wintypes.HGLOBAL], wintypes.LPVOID
    k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    for _ in range(5):  # outro programa pode estar com ela aberta
        if u.OpenClipboard(None):
            break
        time.sleep(0.03)
    else:
        return None
    try:
        dado = u.GetClipboardData(_CF_UNICODETEXT)
        ponteiro = k.GlobalLock(dado) if dado else None
        if not ponteiro:
            return None
        try:
            return ctypes.wstring_at(ponteiro)
        finally:
            k.GlobalUnlock(dado)
    finally:
        u.CloseClipboard()


atalho = Atalho()
