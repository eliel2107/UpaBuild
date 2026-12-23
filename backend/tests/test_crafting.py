"""Criar em cima: leitura dos prefixos e sufixos, veredito da base, crafts que cabem e o link do simulador."""
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from app import colar, crafting
from app.main import app


def _item(raridade, base, nivel, *linhas, nome="", fim=""):
    topo = [f"Rarity: {raridade}", *([nome] if nome else []), base]
    return "\n--------\n".join("\n".join(b) for b in (topo, [f"Item Level: {nivel}"], linhas, [fim]) if b and b[0]) + "\n"


BOTA = ("30% increased Movement Speed", "+110 to maximum Life", "+38% to Fire Resistance", "+37% to Cold Resistance")


def _rara(*linhas, base="Drakeskin Boots", **k):
    return crafting.analisar(_item("Rare", base, 82, *linhas, nome="Dusk Track", **k))


def test_mods_da_rara_e_o_texto_do_simulador():
    r = _rara(*BOTA)
    assert r["placa"] == "terminar" and r["certo"] and not r["fora"]
    assert [m["lado"] for m in r["mods"]] == ["Prefix", "Prefix", "Suffix", "Suffix"]
    assert [m["tier"] for m in r["mods"]] == [2, 3, 2, 2] and all(m["forte"] for m in r["mods"])
    texto = unquote(r["simulador"].removeprefix(crafting.SIMULADOR))
    assert "Item Class: Boots\nRarity: Rare\nDusk Track\nDrakeskin Boots" in texto
    assert "Prefix Modifier" in texto and "+110(" in texto


def test_cabecalho_do_jogo_diz_o_lado():
    texto = _item("Rare", "Drakeskin Boots", 82, '{ Prefix Modifier "Cheetah\'s" (Tier: 2) — Speed }', "30% increased Movement Speed",
                  '{ Desecrated Suffix Modifier "of X" (Tier: 1) }', "Mod que o painel nunca viu", nome="Dusk Track")
    r = crafting.analisar(texto)
    assert r["certo"] and r["fora"] == 0
    assert "Mod que o painel nunca viu" in unquote(r["simulador"])
    # só dá para profanar uma vez
    assert "profanacao" not in [c["id"] for c in r["crafts"]]


@pytest.mark.parametrize("base,osso,metodo", [
    ("Drakeskin Boots", "Preserved Rib", "3,10"), ("Ruby Ring", "Preserved Collarbone", "3,7"), ("Balanced Longsword", "Preserved Jawbone", "3,9")])
def test_o_osso_vai_pela_peca(base, osso, metodo):
    craft = next(c for c in _rara("+32 to Strength", base=base)["crafts"] if c["id"] == "profanacao")
    assert (craft["moeda"]["id"], craft["metodo"]) == (osso, metodo)


def test_presagio_so_do_lado_que_tem_espaco():
    r = _rara("170% increased Physical Damage", "27% increased Attack Speed", "+24% to Critical Damage Bonus", "+32 to Strength", base="Balanced Longsword")
    craft = next(c for c in r["crafts"] if c["id"] == "profanacao")
    assert [p["codigo"] for p in craft["presagios"]] == [36, 30]


def test_veredito_da_rara():
    casos = {(4, 4): "terminar", (4, 1): "fraco", (6, 6): "pronto", (6, 5): "trocar", (6, 3): "fraco"}
    assert {k: crafting._veredito_do_raro(*k, True)[0] for k in casos} == casos


@pytest.mark.parametrize("nivel,placa", [(82, "boa"), (78, "limite"), (60, "nao")])
def test_base_branca_vai_pelo_nivel(nivel, placa):
    r = crafting.analisar(_item("Normal", "Drakeskin Boots", nivel))
    assert r["placa"] == placa and [p["id"] for p in r["passos"]] == ["Greater Orb of Transmutation", "Greater Orb of Augmentation"]
    velocidade = r["alcance"][0]
    assert velocidade["id"] == "MovementVelocity" and velocidade["topo"] == "35%" and velocidade["cheio"] is (nivel == 82)
    assert r["garantias"][0]["id"] == "Greater Essence of the Body"


def test_azul_pula_a_transmutacao():
    r = crafting.analisar(_item("Magic", "Drakeskin Boots", 82, "+38% to Fire Resistance"))
    assert [p["id"] for p in r["passos"]] == ["Greater Orb of Augmentation"]


def test_o_que_nao_aceita_craft():
    r = _rara(*BOTA, fim="Corrupted")
    assert r["placa"] == "travado" and not r["crafts"] and r["simulador"] is None
    with pytest.raises(colar.NaoEntendi):
        crafting.analisar("Rarity: Unique\nWanderlust\nWrapped Sandals\n--------\nItem Level: 70\n")
    with pytest.raises(colar.NaoEntendi):
        crafting.analisar("Rarity: Currency\nExalted Orb\n")


def test_rotas(monkeypatch):
    abertos = []
    monkeypatch.setattr("webbrowser.open", lambda url, new=0: abertos.append(url) or True)
    c = TestClient(app, base_url="http://127.0.0.1:8420", headers={"Origin": "http://127.0.0.1:8420"})
    r = c.post("/api/avaliar/criar", json={"texto": _item("Rare", "Drakeskin Boots", 82, *BOTA, nome="Dusk Track")})
    assert r.status_code == 200
    link = r.json()["simulador"] + "&method=0%2C5%2C0"
    assert c.post("/api/abrir", json={"url": link}).status_code == 200 and abertos == [link]
    assert c.post("/api/abrir", json={"url": "https://beta.craftofexile.com.exemplo.com/?game=poe2&eimport=x"}).status_code == 422
    assert len(abertos) == 1
