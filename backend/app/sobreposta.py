"""A janelinha do modo campanha: fica por cima do jogo, só com o jogo na frente e o jogador na campanha.

É uma janela comum do Windows, sem moldura e que nunca recebe o foco: clicar nela não tira o jogador do jogo. Não toca no
processo do jogo, só olha o título da janela que está na frente, como o atalho. Escondida, ela fica fora da tela, porque
o WebView2 não desenha janela oculta. O jogador arrasta para onde quiser e escolhe a transparência. Vem desligada.
"""
from __future__ import annotations

import contextlib
import ctypes
import json
import threading
import time
from ctypes import wintypes as w

from . import config, rota
from .atalho import TITULO_DO_JOGO

ESTADO = config.ESTADO / "janelinha.json"
TITULO = "UpaBuild: campanha"
LARGURA, LARGURA_DA_LINHA, ALTURA = 340, 440, 52  # em uma linha ela é mais larga, para o texto não quebrar
LADOS = ("esquerda", "direita")
TRANSPARENCIAS = (0, 15, 30, 45, 60)  # em %; acima disso o texto some no fundo do jogo
PADRAO = 15
AMOSTRA = 4  # segundos à vista, mesmo sem o jogo, quando se troca a transparência em Ajustes
_FORA = -20000
# Em relação ao tamanho do jogo: abaixo dos efeitos ativos, no alto à esquerda, e ao lado do minimapa, à direita
_TOPO, _BORDA, _MINIMAPA = 0.12, 0.01, 0.24
_SEM_FOCO, _SEM_BARRA, _ESTILO = 0x08000000, 0x80, -20
_COM_ALFA, _LWA_ALPHA = 0x80000, 2
_NAO_ATIVAR, _SEM_TAMANHO, _POR_CIMA = 0x0010, 0x0001, -1
_MAIS_PERTO = 2  # MONITOR_DEFAULTTONEAREST

Retangulo = tuple[int, int, int, int]  # esquerda, topo, direita, base


def lugar(jogo: Retangulo, tamanho: tuple[int, int], lado: str, posicao: dict | None = None) -> tuple[int, int]:
    """Canto da janelinha em relação à janela do jogo: onde o jogador deixou ou, sem isso, no lado escolhido."""
    esq, topo, dir_, base = jogo
    alto = base - topo
    if posicao:
        dx, dy = round(alto * posicao["x"]), round(alto * posicao["y"])
        return (dir_ - dx - tamanho[0] if posicao["direita"] else esq + dx), (base - dy - tamanho[1] if posicao["baixo"] else topo + dy)
    y = topo + round(alto * _TOPO)
    x = esq + round(alto * _BORDA) if lado == "esquerda" else dir_ - round(alto * _MINIMAPA) - tamanho[0]
    return max(esq, x), y


def posicao_de(jogo: Retangulo, janela: Retangulo) -> dict:
    """Onde ela foi solta, pela distância às bordas mais próximas: assim cresce para dentro da tela e serve em outra resolução."""
    alto = max(1, jogo[3] - jogo[1])
    direita, baixo = janela[0] + janela[2] > jogo[0] + jogo[2], janela[1] + janela[3] > jogo[1] + jogo[3]
    return {"x": round((jogo[2] - janela[2] if direita else janela[0] - jogo[0]) / alto, 4), "direita": direita,
            "y": round((jogo[3] - janela[3] if baixo else janela[1] - jogo[1]) / alto, 4), "baixo": baixo}


def dentro(tela: Retangulo, canto: tuple[int, int], tamanho: tuple[int, int]) -> tuple[int, int]:
    """O canto mais perto do pedido com a janelinha inteira na tela."""
    return tuple(max(tela[i], min(canto[i], tela[i + 2] - tamanho[i])) for i in (0, 1))


def _posicao_lida(d: object) -> dict | None:
    if not isinstance(d, dict) or not all(isinstance(d.get(k), int | float) and abs(d[k]) < 20 for k in ("x", "y")):
        return None
    return {"x": d["x"], "direita": d.get("direita") is True, "y": d["y"], "baixo": d.get("baixo") is True}


class _Info(ctypes.Structure):
    _fields_ = (("cbSize", w.DWORD), ("rcMonitor", w.RECT), ("rcWork", w.RECT), ("dwFlags", w.DWORD))


def _lados(r: w.RECT) -> Retangulo:
    return r.left, r.top, r.right, r.bottom


def _tela(u: ctypes.WinDLL, r: w.RECT) -> Retangulo:
    """O monitor em que o retângulo está, ou o mais perto dele."""
    info = _Info(cbSize=ctypes.sizeof(_Info))
    u.GetMonitorInfoW(w.HMONITOR(u.MonitorFromRect(ctypes.byref(r), _MAIS_PERTO)), ctypes.byref(info))
    return _lados(info.rcMonitor)


class _Ponte:
    def __init__(self, dona: Sobreposta) -> None:
        self._dona = dona

    def altura(self, valor: float) -> None:
        """A tela diz quanto ocupa, e a janela acompanha."""
        self._dona.altura = max(40, min(900, int(valor)))
        self._dona.mudou.set()

    def pegar(self) -> None:
        """O jogador começou a arrastar: a janela segue o mouse até ele soltar."""
        self._dona.pega = True
        self._dona.mudou.set()

    def soltar(self) -> None:
        self._dona.pega = False


class Sobreposta:
    def __init__(self) -> None:
        self.mudou = threading.Event()
        self.altura = ALTURA
        self.pega = False
        self._amostra = 0.0  # até quando ela aparece sem o jogo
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
                "completa": d.get("completa") is True, "posicao": _posicao_lida(d.get("posicao")),
                "transparencia": d["transparencia"] if d.get("transparencia") in TRANSPARENCIAS else PADRAO}

    def estado(self) -> dict:
        """`disponivel`: só com a janela própria do programa; no navegador não há como ficar por cima do jogo."""
        return {**self._config, "disponivel": self._url is not None}

    def configurar(self, **muda: bool | str | int | dict | None) -> None:
        """Troca só o que vier: Ajustes cuida de ligar, do lado e da transparência; a janelinha, de abrir completa e do lugar."""
        if muda.get("lado", LADOS[0]) not in LADOS:
            raise ValueError("Lado desconhecido")
        if muda.get("transparencia", PADRAO) not in TRANSPARENCIAS:
            raise ValueError("Transparência desconhecida")
        if "lado" in muda:  # escolher um lado desfaz o lugar em que ela foi solta
            muda["posicao"] = None
        if "transparencia" in muda:
            self._amostra = time.monotonic() + AMOSTRA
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
        u.SetWindowLongW(h, _ESTILO, u.GetWindowLongW(h, _ESTILO) | _SEM_FOCO | _SEM_BARRA | _COM_ALFA)

    def _arrastar(self, u: ctypes.WinDLL, h: w.HWND, jogo: Retangulo) -> None:
        """Acompanha o mouse até o jogador soltar, e guarda o lugar."""
        r, antes, agora = w.RECT(), w.POINT(), w.POINT()
        u.GetWindowRect(h, ctypes.byref(r))
        u.GetCursorPos(ctypes.byref(antes))
        limite = time.monotonic() + 60  # se o aviso de soltar se perder, ela não fica presa ao mouse
        while self.pega and not self._fim and time.monotonic() < limite:
            u.GetCursorPos(ctypes.byref(agora))
            u.SetWindowPos(h, w.HWND(_POR_CIMA), r.left + agora.x - antes.x, r.top + agora.y - antes.y, 0, 0, _NAO_ATIVAR | _SEM_TAMANHO)
            time.sleep(0.008)
        self.pega = False
        u.GetWindowRect(h, ctypes.byref(r))
        self.configurar(posicao=posicao_de(jogo, _lados(r)))

    def _laco(self) -> None:
        u = ctypes.WinDLL("user32")
        u.GetForegroundWindow.restype, u.MonitorFromRect.restype = w.HWND, w.HMONITOR
        titulo, r, onde, antes, alfa = ctypes.create_unicode_buffer(64), w.RECT(), None, None, None
        jogo: Retangulo | None = None  # em relação a quem ela está à vista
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
                    onde = alfa = None
                    if self._janela is None:
                        return
                h = w.HWND(self._janela.native.Handle.ToInt32())
                agora = u.GetForegroundWindow()
                if agora == h.value:  # nascendo, às vezes ela toma o foco: devolve a quem estava com ele
                    u.SetForegroundWindow(w.HWND(antes))
                else:
                    antes = agora
                if alfa != c["transparencia"]:
                    alfa = c["transparencia"]
                    u.SetLayeredWindowAttributes(h, 0, round(255 * (100 - alfa) / 100), _LWA_ALPHA)
                if self.pega and jogo:
                    self._arrastar(u, h, jogo)
                    continue
                escala = (u.GetDpiForWindow(h) or 96) / 96
                tamanho = round((LARGURA if c["completa"] else LARGURA_DA_LINHA) * escala), round(self.altura * escala)
                novo, jogo = (_FORA, _FORA, *tamanho), None
                if rota.na_campanha() if no_jogo else time.monotonic() < self._amostra:
                    u.GetWindowRect(w.HWND(frente), ctypes.byref(r))
                    jogo = _lados(r) if no_jogo else _tela(u, r)
                    x, y = lugar(jogo, tamanho, c["lado"], c["posicao"])
                    novo = (*dentro(_tela(u, w.RECT(x, y, x + tamanho[0], y + tamanho[1])), (x, y), tamanho), *tamanho)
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
