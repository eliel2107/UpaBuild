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
from pathlib import Path
from urllib.parse import quote

import httpx

from . import campanha, config, pob, registro
from .motor import MotorIndisponivel, motor
from .idioma import t

SETTINGS = config.PASTA_BUILDS.parent / "Settings.xml"
ESCOLHAS = config.ESTADO / "conta.json"
INTERVALO = 15 * 60  # segundos entre as verificações
FOLGA = 5 * 60  # quem volta ao painel não dispara outra verificação antes disso
MAXIMO_INICIAL = 8  # personagens trazidos de uma vez na primeira conexão, além do acompanhado
_NOME = r"[^\\/:*?\"<>|.]{1,40}"
_API = "https://api.pathofexile.com"
_TOKEN = "https://www.pathofexile.com/oauth/token"
_AGENTE = {"User-Agent": f"UpaBuild/{config.VERSAO}"}
_CAMPOS = ("lastToken", "lastRefreshToken", "tokenExpiry")
_CONTAS = re.compile(r"<Accounts\b[^>]*>")
_COMPARA = ("class", "level", "equipment", "skills", "jewels", "passives")  # o que conta como mudança

TRAVA = threading.RLock()  # uma conversa com a conta por vez
_acordar = threading.Event()
_lista: dict = {"quando": 0.0, "personagens": None}


class ContaIndisponivel(Exception):
    """Mensagem pronta para mostrar ao jogador. `passo` diz o que ele precisa fazer no PoB2, quando é o caso."""

    def __init__(self, texto: str, passo: str | None = None):
        super().__init__(texto)
        self.passo = passo


# --- o que o jogador escolheu -------------------------------------------------
def estado() -> dict:
    try:
        guardado = json.loads(ESCOLHAS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        guardado = {}
    return {"ligada": guardado.get("ligada") is True, "personagem": guardado.get("personagem"),
            "vistos": guardado.get("vistos") or {}, "ultimo": guardado.get("ultimo"),
            "trazidos": guardado.get("trazidos") is True}


def _guardar(**mudancas) -> dict:
    with TRAVA:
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


def acompanhar_build(arquivo: str | None) -> None:
    """O jogador abriu outra build no painel: se ela é de um personagem da conta, passa a atualizar esse.
    None = a do personagem do jogo. Com a opção desligada não faz nada."""
    e = estado()
    if not e["ligada"]:
        return
    nome = None
    if arquivo:
        procurado = pob.personagem_do_arquivo(Path(arquivo))
        nome = next((n for n in e["vistos"] if n.lower() == procurado), None)
        if not nome:
            try:
                nome = next((p["nome"] for p in personagens() if p["nome"].lower() == procurado), None)
            except ContaIndisponivel:
                return
        if not nome:
            return  # build que não é de personagem da conta: segue com o de antes
    if nome != e["personagem"]:
        acompanhar(nome)


def voltou() -> None:
    """O jogador voltou ao painel: verifica logo, se jogou desde a última vez."""
    e = estado()
    ultimo = e["ultimo"] or {}
    quando = ultimo.get("quando", 0)
    if e["ligada"] and not ultimo.get("passo") and time.time() - quando > FOLGA and _jogou_desde(quando):
        _acordar.set()


def arquivo_do_acompanhado() -> str | None:
    """A build automática do personagem escolhido, se já chegou."""
    e = estado()
    destino = pob.IMPORTADAS / f"{e['personagem']}{pob.SUFIXO}.xml"
    return destino.name if e["ligada"] and e["personagem"] and destino.is_file() else None


def _exigir_ligada() -> None:
    if not estado()["ligada"]:
        raise ContaIndisponivel(t("A atualização automática está desligada."))


# --- login guardado pelo PoB2 -------------------------------------------------
def _ler_login() -> dict[str, str]:
    try:
        texto = SETTINGS.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise ContaIndisponivel(t("Não achei o Path of Building 2. Instale, abra uma vez e autorize a sua conta em Import/Export Build."), "instalar") from None
    contas = _CONTAS.search(texto)
    login = {c: m.group(1) for c in _CAMPOS if contas and (m := re.search(rf'\b{c}="([^"]*)"', contas.group(0)))}
    if not login.get("lastToken") or not login.get("lastRefreshToken"):
        raise ContaIndisponivel(t("O PoB2 não está ligado à sua conta. Abra o PoB2, vá em Import/Export Build e clique em Authorize."), "autorizar")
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
        raise ContaIndisponivel(t("O acesso à conta venceu e o PoB2 está aberto. Feche o PoB2 para o UpaBuild renovar."))
    r = c.post(_TOKEN, data={"client_id": "pob", "grant_type": "refresh_token", "refresh_token": login["lastRefreshToken"]})
    if r.status_code in (400, 401):
        raise ContaIndisponivel(t("O login do PoB2 venceu. Abra o PoB2, vá em Import/Export Build e clique em Authorize de novo."), "autorizar")
    if r.status_code != 200:
        raise ContaIndisponivel(t("O site do Path of Exile não renovou o acesso (erro {0}). Tento de novo mais tarde.", r.status_code))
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
        raise ContaIndisponivel(t("Sem resposta do site do Path of Exile. Confira a internet.")) from None
    if r.status_code == 429:
        raise ContaIndisponivel(t("O site do Path of Exile pediu para esperar. Tento de novo mais tarde."))
    if r.status_code == 404:
        raise ContaIndisponivel(t("Personagem não encontrado na conta."))
    if r.status_code != 200:
        raise ContaIndisponivel(t("O site do Path of Exile respondeu com erro {0}.", r.status_code))
    return r.json()


# --- personagens e importação -------------------------------------------------
def personagens() -> list[dict]:
    """Personagens de PoE2 da conta. A lista vale por 2 minutos, para não repetir chamadas."""
    with TRAVA:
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
        raise ContaIndisponivel(t("Escolha o personagem a acompanhar: ainda não vi nenhum no log do jogo."))
    if not re.fullmatch(_NOME, nome):
        raise ContaIndisponivel(t("Nome de personagem inválido."))
    return nome


def _importar(nome: str) -> dict:
    """Baixa um personagem e refaz a build dele, se algo mudou. Devolve o que aconteceu."""
    dados = _pedir("/character/poe2/" + quote(nome)).get("character")
    if not dados:
        raise ContaIndisponivel(t("O site não devolveu os dados do personagem."))
    marca = hashlib.sha256(json.dumps({c: dados.get(c) for c in _COMPARA}, sort_keys=True).encode()).hexdigest()
    destino = pob.IMPORTADAS / f"{nome}{pob.SUFIXO}.xml"
    vistos = estado()["vistos"]
    if destino.is_file() and vistos.get(nome) == marca:
        # Arquivo intacto: as passivas marcadas à mão na árvore continuam valendo.
        return {"ok": True, "texto": t("{0}: nada mudou no site desde a última vez.", nome)}
    # Parte da última importada ou, na primeira vez, da build do PoB2 com o nome do personagem:
    # assim a skill principal e as configurações escolhidas continuam.
    base = next((p for p in (destino, config.PASTA_BUILDS / f"{nome}.xml") if p.is_file()), None)
    xml = motor.importar_personagem(dados, base.read_text(encoding="utf-8") if base else None, nome)
    xml = campanha.aplicar(xml, nome)  # o site não informa os bônus permanentes da campanha
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(".tmp")
    temporario.write_text(xml, encoding="utf-8")
    os.replace(temporario, destino)
    _guardar(vistos={**vistos, nome: marca})
    return {"ok": True, "texto": t("{0} atualizado: nível {1}.", nome, dados.get('level')), "arquivo": destino.name}


def _trazer_os_outros(alvo: str) -> str:
    """Na primeira conexão: traz também os outros personagens da mesma liga do acompanhado."""
    lista = personagens()
    liga = next((p["liga"] for p in lista if p["nome"] == alvo), None)
    outros = [p["nome"] for p in lista if p["nome"] != alvo and p["liga"] == liga and re.fullmatch(_NOME, p["nome"])][:MAXIMO_INICIAL]
    trazidos = []
    for nome in outros:
        try:
            _importar(nome)
            trazidos.append(nome)
        except ContaIndisponivel:
            break  # o site pediu para esperar ou caiu: os que faltam ficam a um clique, na lista
    _guardar(trazidos=True)
    return t(" Também trouxe {0}.", ', '.join(trazidos)) if trazidos else ""


def atualizar() -> dict:
    """Atualiza o personagem acompanhado (e, na primeira vez, traz os outros). Guarda e devolve o resultado."""
    with TRAVA:
        _exigir_ligada()
        agora = int(time.time())
        try:
            try:
                nome = _alvo()
            except ContaIndisponivel:
                # Sem personagem no log do jogo: acompanha o de maior nível da conta
                lista = [p for p in personagens() if re.fullmatch(_NOME, p["nome"])]
                if not lista:
                    raise ContaIndisponivel(t("A conta não tem personagens de Path of Exile 2.")) from None
                nome = lista[0]["nome"]
                _guardar(personagem=nome)
            ultimo = {"quando": agora, **_importar(nome)}
            if not estado()["trazidos"]:
                ultimo["texto"] += _trazer_os_outros(nome)
        except ContaIndisponivel as e:
            ultimo = {"quando": agora, "ok": False, "texto": str(e)}
            if e.passo:
                ultimo.update(passo=e.passo, login_de=_marca_do_login())
        except MotorIndisponivel as e:
            ultimo = {"quando": agora, "ok": False, "texto": str(e)}
        _guardar(ultimo=ultimo)
        return ultimo


def _marca_do_login() -> float:
    try:
        return SETTINGS.stat().st_mtime
    except OSError:
        return 0.0


def _autorizou(ultimo: dict) -> bool:
    """O jogador fez no PoB2 o passo que faltava? (o PoB2 grava o login assim que a conta é autorizada)"""
    if _marca_do_login() == ultimo.get("login_de"):
        return False
    try:
        _ler_login()
    except ContaIndisponivel:
        return False
    return True


def _jogou_desde(quando: float) -> bool:
    """O log do jogo mudou desde a última verificação? Com folga de 10 minutos, o tempo de o site receber os dados."""
    marca = registro.assinatura()
    return marca is None or marca[1] > quando - 600


def acompanhar_sempre() -> None:
    """Laço da atualização automática (roda numa thread própria enquanto o programa está aberto)."""
    pedido = True  # ao abrir o programa verifica logo
    while True:
        e = estado()
        espera = INTERVALO
        if e["ligada"]:
            ultimo = e["ultimo"] or {}
            falta_passo = bool(ultimo.get("passo"))
            if pedido or (_autorizou(ultimo) if falta_passo else not ultimo.get("ok") or _jogou_desde(ultimo.get("quando", 0))):
                try:
                    ultimo = atualizar()
                except Exception as erro:  # uma falha inesperada não pode parar as próximas verificações
                    ultimo = {"quando": int(time.time()), "ok": False, "texto": t("Não deu para atualizar ({0}).", type(erro).__name__)}
                    _guardar(ultimo=ultimo)
            if ultimo.get("passo"):
                espera = 4  # esperando o jogador no PoB2: só olha a data do arquivo, sem falar com o site
        pedido = _acordar.wait(espera)
        _acordar.clear()


def iniciar() -> None:
    threading.Thread(target=acompanhar_sempre, daemon=True, name="conta").start()
