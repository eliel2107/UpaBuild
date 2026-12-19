"""Bônus permanentes da campanha: marcação guardada por personagem e aplicada na build importada."""
import os

import pytest

from app import arvore, campanha, config, pob
from app.motor import motor

BUILD = config.PASTA_BUILDS / os.environ.get("POE2CC_BUILD_TESTE", "teste.xml")
com_motor = pytest.mark.skipif(not (motor.instalado() and BUILD.is_file()), reason="precisa de motor/pob2 e da build de exemplo")


@pytest.fixture
def importada(tmp_path, monkeypatch):
    monkeypatch.setattr(campanha, "ESTADO", tmp_path / "campanha.json")
    monkeypatch.setattr(arvore, "ESTADO", tmp_path / "arvore.json")
    monkeypatch.setattr(pob, "IMPORTADAS", tmp_path / "importadas")
    pob.IMPORTADAS.mkdir()
    return pob.IMPORTADAS / f"Teste{pob.SUFIXO}.xml"


def test_arquivo_do_pob2_nao_e_alterado(importada, tmp_path):
    do_pob = tmp_path / "Teste.xml"
    do_pob.write_text("<x/>", encoding="utf-8")
    with pytest.raises(ValueError):
        campanha.salvar(do_pob, {"beira": 0})
    assert do_pob.read_text(encoding="utf-8") == "<x/>" and not campanha.montar(do_pob, 65)["editavel"]


def test_sem_marcacao_a_build_fica_como_veio(importada):
    assert campanha.aplicar("<x/>", "Teste") == "<x/>"


@com_motor
def test_pob2_entende_todos_os_bonus():
    """Se o PoB2 deixar de entender a linha de um bônus, ele some das contas sem avisar."""
    lidos = motor.mods_lidos([m for r in campanha.RECOMPENSAS for o in r["opcoes"] for m in o["mods"]])
    assert [m for m, ok in lidos.items() if not ok] == []


@com_motor
def test_marcar_soma_uma_vez_e_desmarcar_volta(importada):
    importada.write_text(motor.por_bonus(BUILD.read_text(encoding="utf-8"), "", "Teste"), encoding="utf-8")
    antes = pob.ler_build(importada)
    arvore._gravar(importada, {"salvo_em": importada.stat().st_mtime, "grupos": [[1]], "ajuste": 2})
    marcas = {"beira": 0, "tasalio": 0, "garukhan": 0, "cripta": 0, "nao-existe": 0, "bocarra": 9}
    for _ in range(2):  # salvar de novo não soma duas vezes
        campanha.salvar(importada, marcas)
        b = pob.ler_build(importada)
        assert b.stat("ColdResist") == antes.stat("ColdResist") + 15
        assert b.stat("LightningResist") == antes.stat("LightningResist") + 10
        assert b.stat("FireResist") == antes.stat("FireResist")
        assert b.stat("Spirit") == 40  # sem nenhum, o PoB2 mostra 1
    assert arvore._estado(importada)["ajuste"] == 2  # os pontos marcados na árvore continuam
    assert campanha.marcadas("TESTE") == {"beira": 0, "tasalio": 0, "garukhan": 0, "cripta": 0}
    refeita = campanha.aplicar(BUILD.read_text(encoding="utf-8"), "Teste")  # nova importação
    importada.write_text(refeita, encoding="utf-8")
    assert pob.ler_build(importada).stat("ColdResist") == antes.stat("ColdResist") + 15
    campanha.salvar(importada, {})
    assert pob.ler_build(importada).stat("ColdResist") == antes.stat("ColdResist")
