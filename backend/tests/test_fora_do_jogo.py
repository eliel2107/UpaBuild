from app import fora_do_jogo


def test_gemas_que_sairam_na_versao_1_0():
    for nome in ("Bleed I", "Bleed III", "Bleed IV", "Poison II", "Rapid Attacks III", "Incision", "Volatility"):
        assert fora_do_jogo.fora(nome), nome


def test_gemas_que_continuam():
    for nome in ("Rapid Attacks I", "Rapid Attacks II", "Bleed", "Chaos Attunement", "Pin I", "Barbs I"):
        assert not fora_do_jogo.fora(nome), nome
