"""Confere o motor do PoB2 contra os números que o próprio PoB2 gravou no XML."""
import pytest

import json
import os
from urllib.parse import parse_qs, urlparse

from app import busca, config, pob
from app.motor import ItemInvalido, motor

BUILD = config.PASTA_BUILDS / os.environ.get("POE2CC_BUILD_TESTE", "teste.xml")
pytestmark = pytest.mark.skipif(
    not (BUILD.is_file() and motor.instalado()), reason="precisa do motor/pob2 e de uma build de Feiticeira (POE2CC_BUILD_TESTE) na pasta do PoB2")
pytestmark = pytest.mark.skipif(
    not (motor.instalado() and BUILD.is_file()), reason="precisa de motor/pob2 e da build de exemplo"
)

BOTA = "Rarity: RARE\nTeste\nWrapped Sandals\nItem Level: 80\n+45% to Fire Resistance\n+90 to maximum Life"


def test_motor_bate_com_o_xml():
    xml = pob.ler_build(BUILD)
    r = motor.valor_dos_itens(BUILD, ["Boots"])
    for chave in ("Life", "EnergyShield", "FireResist", "ColdResist", "LightningResist"):
        assert r["base"][chave] == pytest.approx(xml.stat(chave)), chave
    # o XML foi salvo pelo PoB2 0.25.0 e o motor roda o 0.26.0: o dano muda um pouco entre versões
    assert r["base"]["CombinedDPS"] == pytest.approx(xml.stat("CombinedDPS"), rel=0.1)
    assert r["sem_item"]["Boots"]["EnergyShield"] < r["base"]["EnergyShield"]


def test_troca_de_item():
    r = motor.trocar(BUILD, "Boots", BOTA)
    assert r["novo"]["FireResist"] - r["base"]["FireResist"] == pytest.approx(45)
    assert r["novo"]["Life"] - r["base"]["Life"] == pytest.approx(90)
    with pytest.raises(ItemInvalido):
        motor.trocar(BUILD, "Boots", "Raridade: Raro\nBota\nSandálias")


def test_busca_com_pesos_para_arma():
    r = busca.montar(pob.ler_build(BUILD), BUILD, "Weapon 1")
    assert r.categoria == "weapon.wand" and 0 < len(r.mods) <= busca.MAX_MODS
    assert all(m.peso > 0 and m.id_trade.startswith("explicit.stat_") for m in r.mods)
    assert r.mods[0].ganho_dano > 0  # numa arma, o que mais pesa é dano
    q = json.loads(parse_qs(urlparse(r.url).query)["q"][0])
    grupo = q["query"]["stats"][0]
    assert grupo["type"] == "weight" and grupo["value"]["min"] >= r.item_atual
    assert q["sort"] == {"statgroup.0": "desc"}
    # complexidade do site: 54 + 4 + 3 + 4 por mod, no máximo 200
    assert 54 + 4 + 3 + 4 * len(grupo["filters"]) <= 200


def test_arvore_e_proximo_ponto(tmp_path, monkeypatch):
    from app import arvore
    monkeypatch.setattr(arvore, "ESTADO", tmp_path / "arvore.json")
    a = arvore.montar(BUILD)
    assert len(a["nos"]) > 3000 and len(a["elos"]) > 3000
    usados = a["pontos"]["usados"]
    assert usados == sum(1 for n in a["nos"] if n["a"] and n["t"] != "ClassStart")
    melhor = a["proximos"][0]
    assert melhor["pontos"] == len(melhor["caminho"]) >= 1 and melhor["por_ponto"] > 0
    assert a["proximos"] == sorted(a["proximos"], key=lambda p: -p["por_ponto"])

    # um nível a mais no jogo = um ponto livre a mais
    assert arvore.montar(BUILD, a["pontos"]["nivel"] + 1)["pontos"]["livres"] == a["pontos"]["livres"] + 1

    # marcar o nó recomendado gasta os pontos do caminho; desfazer devolve
    arvore.marcar(BUILD, melhor["id"])
    depois = arvore.montar(BUILD)
    assert depois["pontos"]["usados"] == usados + melhor["pontos"]
    assert set(melhor["caminho"]) <= set(depois["marcados"])
    assert all(p["id"] != melhor["id"] for p in depois["proximos"])
    arvore.desfazer(BUILD)
    assert arvore.montar(BUILD)["pontos"]["usados"] == usados


def test_maestria_gratis_nao_vira_ponto_livre(tmp_path):
    # Mestre de Armas: uma passiva no set I e outra no II gastam um ponto só; a maestria grátis de cada set, nenhum
    build = tmp_path / "Maestrias.xml"
    build.write_text(
        '<PathOfBuilding2><Build targetVersion="0_1" level="40" className="Duelist" ascendClassName="Master at Arms"/><Tree activeSpec="1">'
        '<Spec treeVersion="1_0" classId="3" classInternalId="3" ascendClassId="1" ascendancyInternalId="Duelist1" '
        'nodes="50986,62386,34463,50042,46444,8478,49122,59915,59779"><WeaponSet1 nodes="46444,59915"/>'
        '<WeaponSet2 nodes="8478,59779"/><WeaponSet3 nodes="49122"/></Spec></Tree></PathOfBuilding2>', encoding="utf-8")
    a = motor.arvore(build)
    assert {46444, 8478, 49122, 59915, 59779} <= {n["id"] for n in a["nos"] if n["a"]}
    assert (a["pontos"]["usados"], a["pontos"]["asc_usados"]) == (1, 2)


def test_item_recomendado_para_outro_set_de_armas():
    antes = motor.valor_dos_itens(BUILD, [])["base"]
    assert [busca.conjunto_do_slot(s) for s in ("Weapon 1", "Weapon 1 Swap", "Weapon 2 Set 3")] == [1, 2, 3]
    b = pob.ler_build(BUILD)
    b.slots["Weapon 1 Swap"] = None  # set vazio: testa o tipo de arma do set 1
    r = busca.montar(b, BUILD, "Weapon 1 Swap")
    assert r.conjunto == 2 and r.base_do_set1 and r.base_testada == b.slots["Weapon 1"].base
    assert r.skill and r.recomendado.depois["CombinedDPS"] > r.recomendado.antes["CombinedDPS"]
    # calcular com outro set na mão não pode deixar a build alterada
    assert motor.valor_dos_itens(BUILD, [])["base"] == antes


def test_subir_gema_de_skill():
    antes = motor.valor_dos_itens(BUILD, [])["base"]
    r = motor.skills(BUILD)
    principal = next(s for s in r["skills"] if s["principal"])
    assert principal["dano_principal"] > 0  # um nível a mais na skill principal aumenta o dano
    assert principal["pede_nivel"] >= 1
    bloqueadas = [s for s in r["skills"] if s.get("pede_nivel") and s["pede_nivel"] > r["nivel"]]
    assert all(not s["pode"] for s in bloqueadas)
    # medir não pode deixar a build alterada
    assert motor.valor_dos_itens(BUILD, [])["base"] == antes


def test_busca_so_com_os_mods_marcados():
    r = busca.montar(pob.ler_build(BUILD), BUILD, "Gloves")
    assert r.outros and all(m.peso == 0 and m.menor <= m.valor for m in r.outros)
    assert set(r.atributos) == {"Str", "Dex", "Int"}
    escolhidos = {r.mods[0].id_trade: r.mods[0].menor, r.outros[0].id_trade: 5}
    c = busca.consulta_exata(r.consulta, escolhidos, r.atributos)["query"]
    assert [g["type"] for g in c["stats"]] == ["and"]
    assert {f["id"]: f["value"]["min"] for f in c["stats"][0]["filters"]} == escolhidos
    assert c["filters"]["req_filters"]["filters"]["int"] == {"max": r.atributos["Int"]}
    assert r.consulta["query"]["stats"][0]["type"] == "weight"  # a busca guardada não muda


def test_busca_de_amuleto_anel_e_cinto_sai_sem_limite_de_atributo():
    for slot in ("Amulet", "Ring 1", "Belt"):
        r = busca.montar(pob.ler_build(BUILD), BUILD, slot)
        assert r.atributos == {}  # o trade esconderia todos: eles não pedem atributo
        c = busca.consulta_exata(r.consulta, {r.mods[0].id_trade: 1}, r.atributos)
        assert set(c["query"]["filters"]["req_filters"]["filters"]) == {"lvl"}
