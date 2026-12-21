"""Figuras do fundo das telas: respondem sem o motor do PoB2."""
from fastapi.testclient import TestClient

from app import main


def test_fundo_marca_a_figura_do_personagem(tmp_path, monkeypatch):
    build = tmp_path / "x.xml"
    build.write_text(
        '<PathOfBuilding2><Build level="60" className="Druid" ascendClassName="Shaman"/></PathOfBuilding2>', encoding="utf-8")
    monkeypatch.setattr(main, "_arquivo_da_build", lambda _: build)
    monkeypatch.setattr(main.motor, "_executar", lambda *a, **k: 1 / 0)  # o motor não pode ser chamado
    r = TestClient(main.app, base_url="http://127.0.0.1", cookies={"idioma": "es"}).get("/api/fundo?build=x.xml").json()
    minha = [s for s in r["galeria"] if s["atual"]]
    assert [(s["nome"], s["nome_pt"]) for s in minha] == [("Shaman", "Chamán")]
    assert all(s["img"] in r["sprites"] for s in r["galeria"])


def test_folhas_da_galeria_existem_no_pob2():
    pasta = main._ARTE / main._GALERIA["versao"]
    if pasta.is_dir():  # se a árvore do PoB2 mudar de versão, refazer com ferramentas/gerar_galeria.py
        assert all((pasta / f[0]).is_file() for f in main._GALERIA["figuras"].values())
