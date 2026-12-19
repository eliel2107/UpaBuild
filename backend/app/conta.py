"""Atualização automática da build pela conta do jogador. Desligada até ele ligar no painel.

Quem faz login é o jogador, no Path of Building 2 (PoB2). Com a opção ligada, o painel usa esse login, que o
PoB2 guarda no Settings.xml deste computador, para ler o personagem na API do Path of Exile (as mesmas chamadas
de leitura do PoB2). Quando o acesso vence, renova e grava os campos novos no mesmo arquivo, senão o PoB2
perderia o login. O login não é mostrado, registrado, copiado nem mandado a outro lugar.

As builds importadas ficam na pasta de dados do painel: as que o jogador salvou no PoB2 não são tocadas.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
import time
from urllib.parse import quote

import httpx

from . import config, pob, registro
from .motor import MotorIndisponivel, motor

SETTINGS = config.PASTA_BUILDS.parent / "Settings.xml"
ESCOLHAS = config.ESTADO / "conta.json"
INTERVALO = 30 * 60  # segundos entre as verificações
_API = "https://api.pathofexile.com"
_TOKEN = "https://www.pathofexile.com/oauth/token"
_AGENTE = {"User-Agent": f"UpaBuild/{config.VERSAO}"}
_CAMPOS = ("lastToken", "lastRefreshToken", "tokenExpiry")
_CONTAS = re.compile(r"<Accounts\b[^>]*>")
_COMPARA = ("class", "level", "equipment", "skills", "jewels", "passives")  # o que conta como mudança

_trava = threading.RLock()  # uma conversa com a conta por vez
_acordar = threading.Event()
_lista: dict = {"quando": 0.0, "personagens": None}


class ContaIndisponivel(Exception):
    """Mensagem pronta para mostrar ao jogador."""


# --- o que o jogador escolheu -------------------------------------------------
def estado() -> dict:
    try:
        guardado = json.loads(ESCOLHAS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        guardado = {}
    return {"ligada": guardado.get("ligada") is True, "personagem": guardado.get("personagem"),
            "vistos": guardado.get("vistos") or {}, "ultimo": guardado.get("ultimo")}


def _guardar(**mudancas) -> dict:
    with _trava:
        e = {**estado(), **mudancas}
        ESCOLHAS.parent.mkdir(parents=True, exist_ok=True)
        ESCOLHAS.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
        return e


def ligar() -> None:
    _guardar(ligada=True, ultimo=None)
    _acordar.set()


def desligar() -> None:
    _guardar(ligada=False, ultimo=None)
    _lista.update(quando=0.0, personagens=None)


def acompanhar(nome: str | None) -> None:
    """Personagem a manter atualizado; None = o último visto no log do jogo."""
    _guardar(personagem=nome or None)
    _acordar.set()


def _exigir_ligada() -> None:
    if not estado()["ligada"]:
        raise ContaIndisponivel("A atualização automática está desligada.")


# --- login guardado pelo PoB2 -------------------------------------------------
def _ler_login() -> dict[str, str]:
    try:
        texto = SETTINGS.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise ContaIndisponivel("Não achei o Path of Building 2. Instale, abra uma vez e autorize a sua conta em Import/Export Build.") from None
    contas = _CONTAS.search(texto)
    login = {c: m.group(1) for c in _CAMPOS if contas and (m := re.search(rf'\b{c}="([^"]*)"', contas.group(0)))}
    if not login.get("lastToken") or not login.get("lastRefreshToken"):
        raise ContaIndisponivel("O PoB2 não está ligado à sua conta. Abra o PoB2, vá em Import/Export Build e clique em Authorize.")
    return login


def _gravar_login(antigo: dict[str, str], novo: dict[str, str]) -> None:
    """Troca só os três campos do login. Grava por arquivo temporário, para nunca deixar o original pela metade."""
    texto = SETTINGS.read_bytes().decode("utf-8")
    contas = _CONTAS.search(texto)
    if not contas or antigo["lastRefreshToken"] not in contas.group(0):
        return  # o PoB2 gravou um login mais novo enquanto isso: vale o dele
    linha = contas.group(0)
    for campo, valor in novo.items():
        linha = re.sub(rf'\b{campo}="[^"]*"', lambda _m, c=campo, v=valor: f'{c}="{v}"', linha)
    temporario = SETTINGS.with_name("Settings.xml.upabuild")
    temporario.write_bytes((texto[:contas.start()] + linha + texto[contas.end():]).encode("utf-8"))
    os.replace(temporario, SETTINGS)


def _pob_aberto() -> bool:
    try:
        saida = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, timeout=15,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return b"Building-PoE2" in saida


def _cliente() -> httpx.Client:
    return httpx.Client(headers=_AGENTE, timeout=30)


def _renovar(c: httpx.Client, login: dict[str, str]) -> dict[str, str]:
    # Renovar invalida o login anterior. Com o PoB2 aberto, ele ficaria com o antigo na memória e o gravaria por cima.
    if _pob_aberto():
        raise ContaIndisponivel("O acesso à conta venceu e o PoB2 está aberto. Feche o PoB2 para o UpaBuild renovar.")
    r = c.post(_TOKEN, data={"client_id": "pob", "grant_type": "refresh_token", "refresh_token": login["lastRefreshToken"]})
    if r.status_code in (400, 401):
        raise ContaIndisponivel("O login do PoB2 venceu. Abra o PoB2, vá em Import/Export Build e clique em Authorize de novo.")
    if r.status_code != 200:
        raise ContaIndisponivel(f"O site do Path of Exile não renovou o acesso (erro {r.status_code}). Tento de novo mais tarde.")
    d = r.json()
    novo = {"lastToken": d["access_token"], "lastRefreshToken": d["refresh_token"],
            "tokenExpiry": str(int(time.time()) + int(d["expires_in"]))}
    _gravar_login(login, novo)
    return novo


def _pedir(caminho: str) -> dict:
    _exigir_ligada()
    login = _ler_login()
    try:
        vence = float(login.get("tokenExpiry") or 0)
    except ValueError:
        vence = 0.0
    try:
        with _cliente() as c:
            renovado = vence < time.time() + 60
            if renovado:
                login = _renovar(c, login)
            r = c.get(_API + caminho, headers={"Authorization": "Bearer " + login["lastToken"]})
            if r.status_code == 401 and not renovado:
                login = _renovar(c, login)
                r = c.get(_API + caminho, headers={"Authorization": "Bearer " + login["lastToken"]})
    except httpx.HTTPError:
        raise ContaIndisponivel("Sem resposta do site do Path of Exile. Confira a internet.") from None
    if r.status_code == 429:
        raise ContaIndisponivel("O site do Path of Exile pediu para esperar. Tento de novo mais tarde.")
    if r.status_code == 404:
        raise ContaIndisponivel("Personagem não encontrado na conta.")
    if r.status_code != 200:
        raise ContaIndisponivel(f"O site do Path of Exile respondeu com erro {r.status_code}.")
    return r.json()


# --- personagens e importação -------------------------------------------------
def personagens() -> list[dict]:
    """Personagens de PoE2 da conta. A lista vale por 2 minutos, para não repetir chamadas."""
    with _trava:
        _exigir_ligada()
        if _lista["personagens"] is None or time.time() - _lista["quando"] > 120:
            bruto = _pedir("/character/poe2").get("characters", [])
            lista = [{"nome": p.get("name", ""), "classe": re.sub(r"\d+$", "", p.get("class", "")),
                      "nivel": p.get("level", 0), "liga": p.get("league") or ""} for p in bruto]
            _lista.update(quando=time.time(), personagens=sorted(lista, key=lambda p: -p["nivel"]))
        return _lista["personagens"]


def _alvo() -> str:
    nome = estado()["personagem"]
    if not nome:
        p = registro.resumir().personagem
        nome = p.nome if p else None
    if not nome:
        raise ContaIndisponivel("Escolha o personagem a acompanhar: ainda não vi nenhum no log do jogo.")
    if not re.fullmatch(r"[^\\/:*?\"<>|.]{1,40}", nome):
        raise ContaIndisponivel("Nome de personagem inválido.")
    return nome


def atualizar() -> dict:
    """Baixa o personagem acompanhado e refaz a build dele, se algo mudou. Guarda e devolve o resultado."""
    with _trava:
        _exigir_ligada()
        agora = int(time.time())
        try:
            nome = _alvo()
            dados = _pedir("/character/poe2/" + quote(nome)).get("character")
            if not dados:
                raise ContaIndisponivel("O site não devolveu os dados do personagem.")
            marca = hashlib.sha256(json.dumps({c: dados.get(c) for c in _COMPARA}, sort_keys=True).encode()).hexdigest()
            destino = pob.IMPORTADAS / f"{nome}{pob.SUFIXO}.xml"
            vistos = estado()["vistos"]
            if destino.is_file() and vistos.get(nome) == marca:
                ultimo = {"quando": agora, "ok": True, "texto": f"{nome}: nada mudou no site desde a última vez."}
            else:
                # Parte da última importada ou, na primeira vez, da build do PoB2 com o nome do personagem:
                # assim a skill principal e as configurações escolhidas continuam.
                base = next((p for p in (destino, config.PASTA_BUILDS / f"{nome}.xml") if p.is_file()), None)
                xml = motor.importar_personagem(dados, base.read_text(encoding="utf-8") if base else None, nome)
                destino.parent.mkdir(parents=True, exist_ok=True)
                temporario = destino.with_suffix(".tmp")
                temporario.write_text(xml, encoding="utf-8")
                os.replace(temporario, destino)
                _guardar(vistos={**vistos, nome: marca})
                ultimo = {"quando": agora, "ok": True, "texto": f"{nome} atualizado: nível {dados.get('level')}.", "arquivo": destino.name}
        except (ContaIndisponivel, MotorIndisponivel) as e:
            ultimo = {"quando": agora, "ok": False, "texto": str(e)}
        _guardar(ultimo=ultimo)
        return ultimo


def _jogou_desde(quando: float) -> bool:
    """O log do jogo mudou desde a última verificação? Com folga de 10 minutos, o tempo de o site receber os dados."""
    marca = registro.assinatura()
    return marca is None or marca[1] > quando - 600


def acompanhar_sempre() -> None:
    """Laço da atualização automática (roda numa thread própria enquanto o programa está aberto)."""
    pedido = True  # ao abrir o programa verifica logo
    while True:
        e = estado()
        if e["ligada"]:
            ultimo = e["ultimo"] or {}
            if pedido or not ultimo.get("ok") or _jogou_desde(ultimo.get("quando", 0)):
                try:
                    atualizar()
                except Exception as erro:  # uma falha inesperada não pode parar as próximas verificações
                    _guardar(ultimo={"quando": int(time.time()), "ok": False, "texto": f"Não deu para atualizar ({type(erro).__name__})."})
        pedido = _acordar.wait(INTERVALO)
        _acordar.clear()


def iniciar() -> None:
    threading.Thread(target=acompanhar_sempre, daemon=True, name="conta").start()
