"""Atualização automática, com um site de mentira: nenhum teste usa conta ou login de verdade."""
import json
import os
import time

import httpx
import pytest

from app import conta, pob

XML = '<?xml version="1.0"?>\r\n<PathOfBuilding2>\r\n\t<Mode mode="LIST"/>\r\n\t<Accounts lastRealm="PoE2" lastRefreshToken="{r}" lastToken="{t}" tokenExpiry="{e}"/>\r\n\t<Misc nota="ação"/>\r\n</PathOfBuilding2>\r\n'


@pytest.fixture
def site(tmp_path, monkeypatch):
    """PoB2 autorizado com um login falso e um site que aceita só o acesso em vigor."""
    s = {"pedidos": [], "acesso": "acesso-1", "personagem": {"name": "Teste", "class": "Monk1", "level": 10, "equipment": []},
         "conta": [("Teste", 10, "L"), ("Outro", 7, "L"), ("Velho", 90, "Antiga")]}
    monkeypatch.setattr(conta, "SETTINGS", tmp_path / "Settings.xml")
    monkeypatch.setattr(conta, "ESCOLHAS", tmp_path / "estado" / "conta.json")
    monkeypatch.setattr(pob, "IMPORTADAS", tmp_path / "importadas")
    monkeypatch.setattr(conta.config, "PASTA_BUILDS", tmp_path / "Builds")
    monkeypatch.setattr(conta, "_pob_aberto", lambda: False)
    monkeypatch.setattr(conta.registro, "resumir", lambda: type("SemLog", (), {"personagem": None})())
    monkeypatch.setattr(conta, "_lista", {"quando": 0.0, "personagens": None})
    monkeypatch.setattr(conta.motor, "importar_personagem", lambda d, base, nome: f"<build nivel='{d['level']}' base='{bool(base)}'/>")
    conta.SETTINGS.write_bytes(XML.format(r="renova-1", t="acesso-1", e=int(time.time()) + 3600).encode("utf-8"))

    def responder(p: httpx.Request) -> httpx.Response:
        s["pedidos"].append(str(p.url))
        if p.url.path == "/oauth/token":
            s["acesso"] = "acesso-2"
            return httpx.Response(200, json={"access_token": "acesso-2", "refresh_token": "renova-2", "expires_in": 3600})
        if p.headers["authorization"] != f"Bearer {s['acesso']}":
            return httpx.Response(401)
        if p.url.path == "/character/poe2":
            return httpx.Response(200, json={"characters": [{"name": n, "class": "Monk1", "level": v, "league": g} for n, v, g in s["conta"]]})
        return httpx.Response(200, json={"character": {**s["personagem"], "name": p.url.path.rsplit("/", 1)[1]}})

    monkeypatch.setattr(conta, "_cliente", lambda: httpx.Client(transport=httpx.MockTransport(responder)))
    return s


def test_desligada_nao_toca_no_login_nem_no_site(site, monkeypatch):
    monkeypatch.setattr(conta, "_ler_login", lambda: pytest.fail("leu o login com a opção desligada"))
    assert conta.estado()["ligada"] is False  # é assim que vem de fábrica
    for acao in (conta.personagens, conta.atualizar):
        with pytest.raises(conta.ContaIndisponivel):
            acao()
    assert site["pedidos"] == []


def test_atualiza_so_quando_muda(site):
    conta.ligar()
    conta.acompanhar("Teste")
    assert conta.personagens()[0]["classe"] == "Monk"
    r = conta.atualizar()
    # primeira conexão: traz também o outro da mesma liga, e não o de liga antiga
    assert "Também trouxe Outro" in r["texto"] and sorted(a.name for a in pob.IMPORTADAS.iterdir()) == ["Outro (automática).xml", "Teste (automática).xml"]
    assert "Também" not in conta.atualizar()["texto"]
    arquivo = pob.IMPORTADAS / r["arquivo"]
    assert r["ok"] and "nivel='10'" in arquivo.read_text(encoding="utf-8") and pob.personagem_do_arquivo(arquivo) == "teste"
    antes = arquivo.stat().st_mtime_ns
    site["personagem"]["experience"] = 999  # só experiência não refaz a build
    assert "nada mudou" in conta.atualizar()["texto"] and arquivo.stat().st_mtime_ns == antes
    site["personagem"]["level"] = 11
    assert conta.atualizar()["ok"] and "nivel='11' base='True'" in arquivo.read_text(encoding="utf-8")
    assert not conta.config.PASTA_BUILDS.exists()  # a pasta do PoB2 não é tocada
    assert "acesso-" not in conta.ESCOLHAS.read_text(encoding="utf-8")


def test_renova_o_login_sem_estragar_o_arquivo(site, monkeypatch):
    conta.SETTINGS.write_bytes(XML.format(r="renova-1", t="acesso-1", e=1).encode("utf-8"))  # vencido
    conta.ligar()
    monkeypatch.setattr(conta, "_pob_aberto", lambda: True)
    with pytest.raises(conta.ContaIndisponivel, match="Feche o PoB2"):
        conta.personagens()
    assert site["pedidos"] == [] and b"renova-1" in conta.SETTINGS.read_bytes()
    monkeypatch.setattr(conta, "_pob_aberto", lambda: False)
    assert conta.personagens()
    novo = conta.SETTINGS.read_bytes().decode("utf-8")
    validade = novo.split('tokenExpiry="')[1].split('"')[0]
    assert int(validade) > time.time() and novo == XML.format(r="renova-2", t="acesso-2", e=validade)


def test_pela_api_exige_o_aceite(site):
    from fastapi.testclient import TestClient

    from app.main import app
    c = TestClient(app, base_url="http://127.0.0.1:8420")
    assert c.get("/api/conta").json()["ligada"] is False
    assert c.get("/api/conta/personagens").status_code == 409
    assert c.post("/api/conta/ligar", json={"aceito": False}).status_code == 422
    assert c.post("/api/conta/ligar", json={"aceito": True}).json()["ligada"] is True
    assert "acesso-" not in json.dumps([c.get("/api/conta").json(), c.get("/api/conta/personagens").json()])
    assert c.post("/api/conta/desligar").json()["ligada"] is False
    assert c.get("/api/conta/personagens").status_code == 409


def test_guia_o_authorize_e_percebe_o_login(site):
    autorizado = conta.SETTINGS.read_bytes()
    conta.SETTINGS.write_bytes(b'<PathOfBuilding2>\n\t<Accounts lastRealm="PoE2"/>\n</PathOfBuilding2>')
    conta.ligar()
    r = conta.atualizar()
    assert r["passo"] == "autorizar" and site["pedidos"] == [] and not conta._autorizou(r)
    conta.SETTINGS.write_bytes(autorizado)  # o jogador clicou em Authorize no PoB2
    os.utime(conta.SETTINGS, (r["login_de"] + 5, r["login_de"] + 5))
    assert conta._autorizou(r)
    r = conta.atualizar()  # sem personagem no log: acompanha o de maior nível
    assert r["ok"] and "passo" not in r and conta.estado()["personagem"] == "Velho"


def test_acompanha_a_build_aberta_no_painel(site):
    conta.acompanhar_build("Teste.xml")
    assert conta.estado()["personagem"] is None and site["pedidos"] == []  # desligada: não faz nada
    conta.ligar()
    conta.acompanhar_build("outro (automática).xml")
    assert conta.estado()["personagem"] == "Outro" and conta.arquivo_do_acompanhado() is None
    conta.atualizar()
    assert conta.arquivo_do_acompanhado() == "Outro (automática).xml"
    conta.acompanhar_build("build de teste.xml")  # não é personagem da conta
    assert conta.estado()["personagem"] == "Outro"
    conta.acompanhar_build(None)
    assert conta.estado()["personagem"] is None


def test_verifica_na_volta_so_se_jogou(site, monkeypatch):
    agora = int(time.time())
    for ligada, quando, log, passo, verifica in (
        (True, agora - 400, agora - 10, None, True), (True, agora - 60, agora - 10, None, False),  # acabou de verificar
        (True, agora - 4000, agora - 9000, None, False),  # não jogou
        (True, agora - 400, agora - 10, "autorizar", False), (False, agora - 400, agora - 10, None, False),
    ):
        conta._acordar.clear()
        conta._guardar(ligada=ligada, ultimo={"quando": quando, "ok": True, "texto": "", **({"passo": passo} if passo else {})})
        monkeypatch.setattr(conta.registro, "assinatura", lambda log=log: (1, log))
        conta.voltou()
        assert conta._acordar.is_set() is verifica
    conta._acordar.clear()
