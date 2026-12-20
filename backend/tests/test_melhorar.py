"""Runas, passiva do amuleto e joias nas peças de hoje: a escolha, os avisos e, com o motor, as medições."""
import json
import os
from urllib.parse import parse_qs, urlparse

import pytest

from app import config, economia, melhorar
from app.motor import motor

BUILD = config.PASTA_BUILDS / os.environ.get("POE2CC_BUILD_TESTE", "teste.xml")
com_motor = pytest.mark.skipif(not (motor.instalado() and BUILD.is_file()), reason="precisa de motor/pob2 e da build de exemplo")


def opcao(nome, dano=0.0, vida=0.0, exalted=1.0):
    return {"nome": nome, "n": 1, "dano": dano, "vida": vida, "exalted": exalted}


def test_vale_a_mais_barata_entre_as_que_chegam_perto_da_melhor():
    opcoes = [opcao("cara", 10, exalted=90), opcao("quase", 9, exalted=5), opcao("fraca", 5, exalted=1)]
    assert melhorar.escolher(opcoes, "dano", None)["nome"] == "quase"
    assert melhorar.escolher(opcoes, "dano", 3)["nome"] == "fraca"  # com o teto, a régua é a melhor que cabe nele
    assert melhorar.escolher(opcoes, "dano", None, {"quase"})["nome"] == "cara"


def test_nao_sugere_sem_preco_nem_o_que_tira_do_outro_lado():
    assert melhorar.escolher([opcao("sem preço", 10, exalted=None)], "dano", None) is None
    assert melhorar.escolher([opcao("troca vida por dano", 10, -3)], "dano", None) is None
    assert melhorar.escolher([opcao("não compensa", 0.5)], "dano", None) is None
    assert melhorar.escolher([opcao("só vida", 0, 8)], "dano", None) is None


def test_teto_maior_nunca_rende_menos_e_runa_unica_vai_em_uma_peca(tmp_path, monkeypatch):
    build = tmp_path / "a.xml"
    build.write_text("x", encoding="utf-8")
    so_uma = {**opcao("única", 8), "limite": 1}
    opcoes = {"Helmet": [opcao("barata", 5, exalted=5), opcao("cara", 9, exalted=90)], "Gloves": [so_uma], "Boots": [so_uma]}
    vazio = {"abre": False, "vagas": 1, "hoje": []}
    medida = {"alvos": {s: {**vazio, "opcoes": [{**x, "linhas": [], "saem": []} for x in o]} for s, o in opcoes.items()},
              "engastes": 0, "mods": [], "mana": {}, "juntos": {}}
    precos = {"barata": 5, "cara": 90, "única": 1}
    monkeypatch.setattr(melhorar, "ESTADO", tmp_path / "melhorias.json")
    monkeypatch.setattr(melhorar, "medir", lambda _: medida)
    monkeypatch.setattr(melhorar, "_preco", lambda nome: {"cada": precos[nome], "fraco": False})
    monkeypatch.setattr(melhorar.pob, "ler_build", lambda _: None)
    monkeypatch.setattr(melhorar.traducao, "nome_da_base", lambda n: n)
    # juntas, a barata rende mais que a cara
    monkeypatch.setattr(motor, "juntos", lambda _, pecas, joia: {"dano": 20 if pecas["Helmet"]["nome"] == "barata" else 15, "vida": 0})
    for teto in (20, 100, None):
        r = melhorar.montar(build, "dano", teto, {})
        assert r["total"]["dano"] == 20 and r["alvos"]["Helmet"]["escolhida"] == "barata|1"
    assert [r["alvos"][s]["escolhida"] for s in ("Gloves", "Boots")] == ["única|1", None]
    r = melhorar.montar(build, "dano", None, {"Boots": "única|1", "Helmet": "cara|1"})
    assert [r["alvos"][s]["escolhida"] for s in ("Gloves", "Boots", "Helmet")] == [None, "única|1", "cara|1"]
    assert r["alvos"]["Helmet"]["sugerida"] == "barata|1" and r["total"]["dano"] == 15


def test_joia_leva_dois_de_cada_lado_e_um_por_grupo():
    mod = lambda base, tipo, grupo, dano: {"base": base, "tipo": tipo, "grupo": grupo, "dano": dano, "vida": 0, "linhas": [grupo]}
    mods = [mod("Ruby", "Prefix", g, d) for g, d in (("a", 5), ("a", 4), ("b", 3), ("c", 2))] + [mod("Emerald", "Suffix", "d", 6)]
    joia = melhorar.joia_ideal(mods, "dano")
    assert joia["base"] == "Ruby" and [m["grupo"] for m in joia["mods"]] == ["a", "b"]
    assert melhorar.joia_ideal(mods, "vida") is None


def test_avisos_saem_do_texto_do_mod():
    x = {"linhas": ["10% of Damage is taken from Mana before Life"], "dano": -0.4, "vida": 12, "presa": True, "longe": 2}
    avisos = melhorar.contra(x, {"mana": 100, "gasta": 60, "volta": 10}, ["Runa velha (+12 à Força)"], True)
    texto = " ".join(avisos)
    for trecho in ("cerca de 2,0 s", "A runa de hoje se perde: Runa velha", "não dá para trocar", "a 2 pontos", "Pouca negociação", "Tira 0,4% do seu dano"):
        assert trecho in texto
    assert melhorar.contra({"linhas": ["+10 to maximum Life"], "dano": 0, "vida": 3}, {"mana": 1, "gasta": 0, "volta": 0}, [], False) == []


def test_toda_receita_tem_tres_emocoes_conhecidas():
    receitas = melhorar._receitas()
    assert len(receitas) > 500
    assert all(len(r["emocoes"]) == 3 and all(map(melhorar.avulsos.conhecido, r["emocoes"])) for r in receitas.values())


def test_feito_some_quando_a_build_e_salva_de_novo(tmp_path, monkeypatch):
    monkeypatch.setattr(melhorar, "ESTADO", tmp_path / "melhorias.json")
    build = tmp_path / "a.xml"
    build.write_text("x", encoding="utf-8")
    assert melhorar.marcar(build, "Helmet", True) == ["Helmet"]
    assert melhorar.marcar(build, "joias", True) == ["Helmet", "joias"]
    assert melhorar.marcar(build, "Helmet", False) == ["joias"]
    with pytest.raises(melhorar.NaoServe):
        melhorar.marcar(build, "Belt", True)
    os.utime(build, (1, 1))
    assert melhorar.feitos(build) == []


@com_motor
def test_mede_sem_mexer_na_build(tmp_path, monkeypatch):
    monkeypatch.setattr(melhorar, "ESTADO", tmp_path / "melhorias.json")
    monkeypatch.setattr(melhorar.traducao, "nome_da_base", lambda n: n)
    monkeypatch.setattr(economia, "preco_avulso", lambda nome, *_: ({"cada": 2.0, "fraco": False}, None))
    antes = motor.valor_dos_itens(BUILD, [])["base"]
    r = melhorar.montar(BUILD, "dois", None, {})
    escolhidas = {s: next(x for x in a["opcoes"] if x["id"] == a["escolhida"]) for s, a in r["alvos"].items() if a["escolhida"]}
    assert escolhidas and r["total"]["dano"] + r["total"]["vida"] > 0
    for s, x in escolhidas.items():
        assert x["exalted"] == pytest.approx(2 * sum(c["n"] for c in x["compras"]))
        assert (x["compras"][0]["nome"] == melhorar.ORBE) == r["alvos"][s]["abre"]
    if r["joia"]:
        q = json.loads(parse_qs(urlparse(r["joia"]["url"]).query)["q"][0])
        assert q["query"]["type"] == r["joia"]["base"] and q["query"]["stats"][0]["filters"]
    # cada uma sozinha dá o mesmo ganho que teve na medição em lote
    s, x = next(iter(escolhidas.items()))
    so = motor.juntos(BUILD, {s: {"nome": x["nome"], "n": x["n"]}}, None)
    assert so["dano"] == pytest.approx(x["dano"], abs=0.05) and so["vida"] == pytest.approx(x["vida"], abs=0.05)
    assert motor.valor_dos_itens(BUILD, [])["base"] == pytest.approx(antes)
