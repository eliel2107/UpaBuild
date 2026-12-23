"""Atributos: as contas que julgam cada ponto fraco e os avisos de efeito colateral."""
import os

import pytest

from app import atributos, config, pob
from app.motor import motor

BUILD = config.PASTA_BUILDS / os.environ.get("POE2CC_BUILD_TESTE", "teste.xml")
com_motor = pytest.mark.skipif(not (motor.instalado() and BUILD.is_file()), reason="precisa de motor/pob2 e da build de exemplo")

BASE = {"mana": -50.0, "mana_livre": 400.0, "vida_s": 40.0, "vida": 1000.0, "golpe": 1400.0, "dano": 1000.0, "espirito": 30,
        "fogo": 10, "gelo": 80, "raio": 60, "caos": 0, "forca": 90, "destreza": 60, "inteligencia": 7,
        "pede_forca": 80, "pede_destreza": 50, "pede_inteligencia": 10}


def com(**mudou):
    return {**BASE, **mudou}


def test_falta_so_ate_o_limite():
    f = atributos.faltas(BASE)
    assert (f["fogo"], f["gelo"], f["raio"]) == (65, 0, 15)
    assert (f["forca"], f["inteligencia"]) == (0, 3)
    assert atributos.faltas(BASE, {"fogo": 65})["fogo"] == 55


def test_passar_do_limite_nao_conta_como_ganho():
    assert atributos.recuperado(BASE, com(fogo=40, gelo=95), atributos.ELEMENTOS) == 30
    assert atributos.recuperado(BASE, com(raio=90), atributos.ELEMENTOS) == 15
    assert atributos.recuperado(BASE, com(inteligencia=20), atributos.ATRIBUTOS) == 3


def test_mana_que_nao_acaba_nao_tem_tempo():
    assert atributos.segundos_de_mana(BASE) == 8
    assert atributos.segundos_de_mana(com(mana=2.0)) is None
    assert atributos.situacao_da_mana(com(mana=2.0)) == "ok"
    assert atributos.situacao_da_mana(com(mana=-100.0)) == "erro"
    assert atributos.situacao_da_mana(BASE) == "atencao"
    assert atributos.situacao_da_mana(com(mana=-10.0)) == "neutra"


def test_avisa_o_que_piora_em_outro_lugar():
    tipos = lambda m, de: [a["tipo"] for a in atributos.alertas(BASE, m, de)]  # noqa: E731
    assert tipos(com(vida_s=-30.0), "mana") == ["vida_cai"]
    assert tipos(com(vida_s=10.0), "mana") == ["menos_regen"]  # ainda sobe, mas bem menos
    assert tipos(com(vida_s=35.0), "mana") == []
    assert tipos(com(mana=-90.0), "dano") == ["mais_mana"]
    assert tipos(com(mana=-90.0), "mana") == []
    assert tipos(com(vida=900.0, golpe=1300.0), "dano") == ["menos_vida", "menos_golpe"]
    falta = atributos.alertas(BASE, com(pede_forca=98), "dano")
    assert falta == [{"tipo": "falta", "de": "forca", "v": 8}]
    assert atributos.alertas(BASE, com(fogo=0), "res") == []  # a runa que troca um elemento por outro já mostra isso no valor


def test_selo_do_guia():
    assert atributos.selo_do_guia(None, 1, [1, 2]) is None
    assert atributos.selo_do_guia({1, 2}, 2, [1, 2])["tipo"] == "no"
    assert atributos.selo_do_guia({1}, 3, [1, 2, 3]) == {"tipo": "parte", "dentro": 1, "total": 3}
    assert atributos.selo_do_guia({9}, 3, [1, 2, 3])["tipo"] == "fora"


def test_as_melhores_primeiro_e_sem_repetir():
    medidas = [{"nome": "a", "pontos": 5, "m": com(mana=-40.0)}, {"nome": "b", "pontos": 2, "m": com(mana=-20.0)},
               {"nome": "b", "pontos": 2, "m": com(mana=-20.0)}, {"nome": "perde dano", "m": com(mana=0.0, dano=800.0)},
               {"nome": "pouco", "m": com(mana=-49.8)}]
    vistas, mais = atributos._opcoes("mana", BASE, {}, medidas)
    assert [x["nome"] for x in vistas] == ["b", "a"] and mais == []
    assert vistas[0]["valor"] == 30 and vistas[0]["tipo"] == "medido"


def test_regeneracao_que_cai_muito_vira_aviso():
    assert [a["tipo"] for a in atributos.alertas(BASE, com(vida_s=5.0), "dano")] == ["menos_regen"]
    assert atributos.alertas(BASE, com(vida_s=36.0), "dano") == []


def test_situacoes_so_pelos_numeros():
    b = {**BASE, "livre": 34, "teto": {}}
    assert atributos.situacoes(b) == {"res": "erro", "mana": "atencao", "golpe": "atencao", "atr": "erro", "esp": "atencao"}
    bem = {**b, "fogo": 75, "raio": 75, "inteligencia": 10, "mana": 1.0, "golpe": 3000.0, "livre": 0}
    assert atributos.situacoes(bem) == {"res": "ok", "mana": "ok", "golpe": "neutra", "atr": "ok", "esp": "neutra"}


@com_motor
def test_a_pagina_inteira_com_o_motor():
    """Nas duas situações, e a build volta a ser a mesma depois de medir em luta."""
    antes = motor.atributos(BUILD)
    for luta in (False, True):
        rapido = atributos.montar(BUILD, luta)
        for p in rapido["problemas"]:
            if p.get("pendente"):  # a parte demorada vem depois, com a mesma situação
                depois = atributos.montar(BUILD, luta, p["id"])["problema"]
                assert depois["id"] == p["id"] and depois["situacao"] == p["situacao"] and not depois.get("pendente")
        r = atributos.completa(BUILD, luta)
        assert r["luta"] is luta and not any(p.get("pendente") for p in r["problemas"])
        ids = [p["id"] for p in r["problemas"]]
        assert {"res", "mana", "golpe", "atr", "esp", "dano"} <= set(ids)
        ordem = [atributos.ORDEM[p["situacao"]] for p in r["problemas"]]
        assert ordem == sorted(ordem)
        for p in r["problemas"]:
            for a in p["abas"]:
                for o in [*a["opcoes"], *a["mais"]]:
                    assert o["tipo"] in ("medido", "explicado") and isinstance(o["alertas"], list)
                    assert "m" not in o  # a medição crua não vai para a tela
            if p.get("pacote"):
                assert len(p["pacote"]["linhas"]) >= 2
    assert motor.atributos(BUILD)["dano"] == antes["dano"]
    assert set(atributos.resumo(BUILD)) == {"urgentes", "atencao"}


def test_mana_sem_gasto_nao_diz_que_esta_tudo_certo():
    m = {"mana": 16.7, "mana_livre": 348}
    assert atributos.situacao_da_mana({**m, "gasta": 0}) == "neutra"
    assert atributos.situacao_da_mana({**m, "gasta": 5}) == "ok"


def test_skill_marcada_que_nao_mede():
    def build(nome, dano):
        grupo = pob.GrupoSkill(principal=True, gemas=[pob.Gema(nome=nome, nivel=1, suporte=False)])
        return pob.Build("x.xml", "", None, 1, {"CombinedDPS": dano}, {}, [grupo])
    assert build("Herald of Ash", 0.002).marcada_nao_mede() and build("Herald of Ice", 300).marcada_nao_mede()
    assert build("Eternal Rage", 0).marcada_nao_mede() and not build("Eviscerate", 2381).marcada_nao_mede()
