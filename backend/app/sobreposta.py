"""A janelinha do modo campanha: fica por cima do jogo, só com o jogo na frente e o jogador na campanha.

É uma janela comum do Windows, sem moldura e que nunca recebe o foco: clicar nela não tira o jogador do jogo. Não toca no
processo do jogo, só olha o título da janela que está na frente, como o atalho. Escondida, ela fica fora da tela, porque
o WebView2 não desenha janela oculta. Vem desligada.
"""
from __future__ import annotations

import contextlib
import ctypes
import json
import threading
from ctypes import wintypes as w

from . import config, rota
from .atalho import TITULO_DO_JOGO

ESTADO = config.ESTADO / "janelinha.json"
TITULO = "UpaBuild: campanha"
LARGURA, LARGURA_DA_LINHA, ALTURA = 340, 440, 52  # em uma linha ela é mais larga, para o texto não quebrar
LADOS = ("esquerda", "direita")
_FORA = -20000
# Em relação ao tamanho do jogo: abaixo dos efeitos ativos, no alto à esquerda, e ao lado do minimapa, à direita
_TOPO, _BORDA, _MINIMAPA = 0.12, 0.01, 0.24
_SEM_FOCO, _SEM_BARRA, _ESTILO = 0x08000000, 0x80, -20
_NAO_ATIVAR, _POR_CIMA = 0x0010, -1


def lugar(jogo: tuple[int, int, int, int], tamanho: tuple[int, int], lado: str) -> tuple[int, int]:
    """Canto da janelinha dentro da janela do jogo (esquerda, topo, direita, base)."""
    esq, topo, dir_, base = jogo
    alto = base - topo
    y = topo + round(alto * _TOPO)
    x = esq + round(alto * _BORDA) if lado == "esquerda" else dir_ - round(alto * _MINIMAPA) - tamanho[0]
    return max(esq, x), y


class _Ponte:
    def __init__(self, dona: Sobreposta) -> None:
        self._dona = dona

    def altura(self, valor: float) -> None:
        """A tela diz quanto ocupa, e a janela acompanha."""
        self._dona.altura = max(40, min(900, int(valor)))
        self._dona.mudou.set()


class Sobreposta:
    def __init__(self) -> None:
        self.mudou = threading.Event()
        self.altura = ALTURA
        self._url: str | None = None
        self._janela = None
        self._fim = False
        self._config = self._ler()

    @staticmethod
    def _ler() -> dict:
        try:
            d = json.loads(ESTADO.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        return {"ligada": d.get("ligada") is True, "lado": d["lado"] if d.get("lado") in LADOS else LADOS[0],
                "completa": d.get("completa") is True}

    def estado(self) -> dict:
        """`disponivel`: só com a janela própria do programa; no navegador não há como ficar por cima do jogo."""
        return {**self._config, "disponivel": self._url is not None}

    def configurar(self, **muda: bool | str) -> None:
        """Troca só o que vier: Ajustes cuida de ligar e do lado, e a janelinha, de abrir completa."""
        if muda.get("lado", LADOS[0]) not in LADOS:
            raise ValueError("Lado desconhecido")
        self._config = {**self._config, **muda}
        ESTADO.parent.mkdir(parents=True, exist_ok=True)
        ESTADO.write_text(json.dumps(self._config, indent=1), encoding="utf-8")
        self.mudou.set()

    # --- janela ----------------------------------------------------------
    def iniciar(self, url: str) -> None:
        self._url, self._fim = url, False
        threading.Thread(target=self._laco, daemon=True, name="janelinha").start()

    def fechar(self) -> None:
        """Junto com a janela principal: enquanto houver uma aberta, o programa não termina."""
        self._fim = True
        self._destruir()
        self.mudou.set()

    def _destruir(self) -> None:
        janela, self._janela = self._janela, None
        if janela:
            with contextlib.suppress(Exception):  # já fechada
                janela.destroy()

    def _criar(self) -> None:
        import webview
        nova = webview.create_window(TITULO, f"{self._url}/?janelinha", width=LARGURA, height=ALTURA, x=_FORA, y=_FORA,
                                     min_size=(100, 40), frameless=True, easy_drag=False, on_top=True, focus=False,
                                     background_color="#0b0e13", js_api=_Ponte(self))
        self._janela = nova
        if self._fim:  # o programa fechou enquanto ela nascia
            self._destruir()
            return
        nova.events.shown.wait(10)
        u, h = ctypes.windll.user32, w.HWND(nova.native.Handle.ToInt32())
        u.SetWindowLongW(h, _ESTILO, u.GetWindowLongW(h, _ESTILO) | _SEM_FOCO | _SEM_BARRA)

    def _laco(self) -> None:
        u = ctypes.WinDLL("user32")
        u.GetForegroundWindow.restype = w.HWND
        titulo, r, onde, antes = ctypes.create_unicode_buffer(64), w.RECT(), None, None
        while not self._fim:
            c = self._config
            try:
                if not c["ligada"]:
                    self._destruir()
                    onde = None
                    self.mudou.wait(5)
                    self.mudou.clear()
                    continue
                frente = u.GetForegroundWindow()
                titulo.value = ""
                u.GetWindowTextW(w.HWND(frente), titulo, 64)
                no_jogo = titulo.value.strip() == TITULO_DO_JOGO
                if self._janela is None:
                    if no_jogo:  # nascer tira o foco por um instante: espera o jogador sair do jogo
                        self.mudou.wait(1)
                        self.mudou.clear()
                        continue
                    antes = frente
                    self._criar()
                    onde = None
                    if self._janela is None:
                        return
                h = w.HWND(self._janela.native.Handle.ToInt32())
                agora = u.GetForegroundWindow()
                if agora == h.value:  # nascendo, às vezes ela toma o foco: devolve a quem estava com ele
                    u.SetForegroundWindow(w.HWND(antes))
                else:
                    antes = agora
                escala = (u.GetDpiForWindow(h) or 96) / 96
                tamanho = round((LARGURA if c["completa"] else LARGURA_DA_LINHA) * escala), round(self.altura * escala)
                novo = (_FORA, _FORA, *tamanho)
                if no_jogo and rota.na_campanha():
                    u.GetWindowRect(w.HWND(frente), ctypes.byref(r))
                    novo = (*lugar((r.left, r.top, r.right, r.bottom), tamanho, c["lado"]), *tamanho)
                if novo != onde:
                    u.SetWindowPos(h, w.HWND(_POR_CIMA), *novo, _NAO_ATIVAR)
                    onde = novo
            except Exception as e:  # a janelinha falhar não pode derrubar o painel
                if self._fim:
                    return
                print(f"janelinha: {e}")
                self.mudou.wait(5)
            self.mudou.wait(0.4)
            self.mudou.clear()


sobreposta = Sobreposta()
