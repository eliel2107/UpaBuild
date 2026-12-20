"""Arquivo de preços: de onde vem, quando é lido de novo e o que acontece quando falta."""
import json
import sys

import httpx
import pytest

from app import config, economia

sys.path.insert(0, str(config.RAIZ / "ferramentas"))
import gerar_precos  # noqa: E402

LIGA = "Conquerors of Wraeclast"
DADOS = {"versao": 1, "gerado_em": 1_700_000_000, "exalted_por_divine": 300.0,
         "listas": {"Currency": {"items": [{"id": "divine", "name": "Divine Orb"}],
                                 "lines": [{"id": "divine", "primaryValue": 1.0, "volumePrimaryValue": 900, "variacao": 2.5}]}}}


@pytest.fixture(autouse=True)
def sem_memoria(monkeypatch):
    monkeypatch.setattr(economia, "_cache", {})


def _passa_o_tempo():
    for p in economia._cache.values():
        p.conferido = p.tentado = 0


def test_gerador_e_programa_usam_o_mesmo_nome():
    for liga in (LIGA, "HC Liga d'Água (2)"):
        assert gerar_precos.nome_do_arquivo(liga) == economia.nome_do_arquivo(liga)
    assert economia.nome_do_arquivo(LIGA) == "conquerors-of-wraeclast.json"


def test_le_de_uma_pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PRECOS", str(tmp_path))
    (tmp_path / economia.nome_do_arquivo(LIGA)).write_text(json.dumps(DADOS), encoding="utf-8")
    e = economia.moedas(LIGA)
    assert (e.exalted_por_divine, e.atualizado_em, e.erro) == (300.0, 1_700_000_000, None)
    assert (e.moedas[0].nome, e.moedas[0].em_exalted, e.moedas[0].variacao_7d) == ("Divine Orb", 300.0, 2.5)
    assert "liga Outra" in economia.moedas("Outra").erro
    assert economia.preco_avulso("Divine Orb", "NORMAL", 1, "Outra")[1] == "Ainda não há arquivo de preços para a liga Outra."


def test_pela_internet(monkeypatch):
    pedidos, resposta = [], {"codigo": 200}

    def get(url, headers, timeout):
        pedidos.append((url, headers))
        if resposta["codigo"] == 0:
            raise httpx.ConnectError("sem internet")
        return httpx.Response(resposta["codigo"], json=resposta.get("json", DADOS), headers={"ETag": "x"}, request=httpx.Request("GET", url))

    monkeypatch.setattr(config, "PRECOS", "https://exemplo/precos")
    monkeypatch.setattr(economia.httpx, "get", get)
    assert economia.exalted_por_divine(LIGA) == economia.exalted_por_divine(LIGA) == 300.0
    assert [u for u, _ in pedidos] == ["https://exemplo/precos/conquerors-of-wraeclast.json"]

    _passa_o_tempo()
    resposta["codigo"] = 304
    assert economia.exalted_por_divine(LIGA) == 300.0 and pedidos[-1][1]["If-None-Match"] == "x"

    # sem internet, ou com um arquivo que este programa não entende, vale o último que foi lido
    for muda in ({"codigo": 0}, {"codigo": 200, "json": {**DADOS, "versao": 2}}):
        _passa_o_tempo()
        resposta.update(muda)
        e = economia.moedas(LIGA)
        assert e.moedas and "não deu para ler" in e.erro
    antes = len(pedidos)
    economia.moedas(LIGA)
    assert len(pedidos) == antes  # não insiste a cada clique


def test_gerador_guarda_so_o_que_o_programa_usa():
    bruto = {"core": {}, "lines": [{"id": "a", "primaryValue": 0.5, "sparkline": {"totalChange": 3, "data": [1]}, "maxVolumeCurrency": "x"},
                                   {"id": "b", "primaryValue": None}],
             "items": [{"id": "a", "name": "A", "image": "/a.png", "detailsId": "a"}]}
    assert gerar_precos.enxugar(bruto, com_imagem=False) == {
        "lines": [{"id": "a", "primaryValue": 0.5, "variacao": 3}], "items": [{"id": "a", "name": "A"}]}
