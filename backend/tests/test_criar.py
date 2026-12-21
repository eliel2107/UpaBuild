"""Criar build e Evolução: atos, nomes de arquivo, passivas em grupos e, com o motor, uma build criada do começo."""
import pytest
from fastapi import HTTPException

from app import criar, evolucao, main
from app.motor import motor

com_motor = pytest.mark.skipif(not motor.instalado(), reason="precisa de motor/pob2")


@com_motor
def test_atos_em_sequencia_ate_o_fim_de_jogo():
    atos = criar.atos()
    assert [a["ato"] for a in atos] == list(range(1, criar.FIM + 1))
    assert atos[0]["de"] == 1 and atos[-1]["nivel"] == criar.NIVEL_FINAL
    for antes, depois in zip(atos, atos[1:], strict=False):
        assert depois["de"] == antes["nivel"] < depois["nivel"]
        assert depois["penalidade"] == antes["penalidade"] - 10
    assert evolucao.ato_do_nivel(1) == 1 and evolucao.ato_do_nivel(99) == criar.FIM


@pytest.mark.parametrize("id_", ["../x", "abc", "12", "1234567/../9", ""])
def test_id_de_build_estranho_e_recusado(id_):
    with pytest.raises(criar.Recusado):
        criar._arquivo(id_)


def test_build_em_criacao_abre_como_build_do_painel(tmp_path, monkeypatch):
    monkeypatch.setattr(criar, "PASTA", tmp_path)
    (tmp_path / "1234567.xml").write_text("<PathOfBuilding2/>", encoding="utf-8")
    assert main._arquivo_da_build("1234567.xml") == tmp_path / "1234567.xml"
    for nome in ("../1234567.xml", "1234567-mapa.xml", "7654321.xml"):
        with pytest.raises(HTTPException):
            main._arquivo_da_build(nome)


def test_passivas_novas_em_grupos_ate_cada_notavel():
    def no(i, perto, tipo="Normal"):
        return {"id": i, "perto": perto, "tipo": tipo, "nome": f"n{i}", "efeitos": [], "asc": False}
    # começo 0 → 1 → 2 (notável) e 0 → 3 → 4 (notável) → 5 solto no fim
    nos = [no(0, {1, 3}, "ClassStart"), no(1, {0, 2}), no(2, {1}, "Notable"), no(3, {0, 4}), no(4, {3, 5}, "Notable"), no(5, {4})]
    grupos = evolucao.pedacos(nos, set())
    assert [g["id"] for g in grupos] == [2, 4, None]
    assert sorted(grupos[0]["nos"]) == [1, 2] and sorted(grupos[1]["nos"]) == [3, 4] and grupos[2]["nos"] == [5]


@com_motor
def test_criar_build_do_comeco(tmp_path, monkeypatch):
    monkeypatch.setattr(criar, "PASTA", tmp_path)
    classe = next(c for c in criar.classes() if c["armas"])
    lista = criar.skills(classe["nome"], classe["armas"][0])
    cedo = [s for s in lista if s["desde"] <= 1] or lista
    b = criar.nova(classe["nome"], classe["armas"][0], cedo[0]["id"], cedo[-1]["id"], 1, "  minha ideia  ")
    assert b["ideia"] == "minha ideia" and b["ato"] == 1
    assert (tmp_path / f"{b['id']}.json").is_file() and (tmp_path / b["arquivo"]).is_file()
    assert [x["id"] for x in criar.listar()] == [b["id"]]
    assert b["pontos"]["total"] >= b["pontos"]["usados"]
    criar.apagar(b["id"])
    assert criar.listar() == []
