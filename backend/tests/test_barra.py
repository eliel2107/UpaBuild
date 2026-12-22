"""A janela do programa e a identidade dela na barra de tarefas."""
import ctypes
import io
import json

import painel
import pytest
from app import barra, config, janela


def test_texto_da_propriedade_no_formato_do_windows():
    assert ctypes.sizeof(barra._Chave) == 20
    assert barra._Valor.texto.offset == 8  # o valor do PROPVARIANT começa depois do tipo e do espaço reservado


def test_preferencias_da_janela_antiga_vem_uma_vez(tmp_path, monkeypatch):
    antiga = tmp_path / "janela" / "Default" / "Local Storage"
    (antiga / "leveldb").mkdir(parents=True)
    (antiga / "leveldb" / "000003.log").write_text("tema", encoding="utf-8")
    (antiga / "leveldb" / "LOCK").write_text("", encoding="utf-8")
    monkeypatch.setattr(janela, "_DO_NAVEGADOR", antiga)
    monkeypatch.setattr(janela, "PASTA", tmp_path / "webview")
    janela.trazer_preferencias()
    nova = tmp_path / "webview" / "EBWebView" / "Default" / "Local Storage" / "leveldb"
    assert (nova / "000003.log").read_text(encoding="utf-8") == "tema" and not (nova / "LOCK").exists()
    (nova / "000003.log").write_text("mudou", encoding="utf-8")
    janela.trazer_preferencias()  # da segunda vez não mexe no que já está lá
    assert (nova / "000003.log").read_text(encoding="utf-8") == "mudou"


@pytest.mark.parametrize(("resposta", "e"), [
    ({"app": "upabuild", "copia": "ESTA"}, True), ({"app": "upabuild", "copia": "outra"}, False),
    ({"app": "upabuild"}, False), (["upabuild"], False), (None, False)])
def test_outra_copia_do_programa_nao_e_esta(monkeypatch, resposta, e):
    if resposta and "copia" in resposta and resposta["copia"] == "ESTA":
        resposta["copia"] = config.copia()
    monkeypatch.setattr(painel.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(json.dumps(resposta).encode()))
    assert painel.e_o_painel(1) is e


def test_a_trava_e_de_cada_copia(monkeypatch):
    monkeypatch.setattr(config, "copia", lambda: "teste-um")
    assert painel.e_a_primeira() and not painel.e_a_primeira()
    monkeypatch.setattr(config, "copia", lambda: "teste-dois")
    assert painel.e_a_primeira()


def test_segunda_vez_mostra_a_janela_da_primeira(monkeypatch):
    abertas = []
    monkeypatch.setattr(painel.time, "sleep", lambda _: None)
    monkeypatch.setattr(painel, "abrir_janela", lambda *_: abertas.append("navegador"))
    monkeypatch.setattr(painel, "e_a_primeira", lambda: False)
    monkeypatch.setattr(janela, "disponivel", lambda: True)
    vezes = iter([False, False, True])
    monkeypatch.setattr(janela, "mostrar_a_aberta", lambda: next(vezes))
    assert not painel.pode_abrir() and not abertas
    # sem o WebView2 a janela é a do navegador
    monkeypatch.setattr(janela, "disponivel", lambda: False)
    monkeypatch.setattr(janela, "mostrar_a_aberta", lambda: False)
    monkeypatch.setattr(painel, "e_o_painel", lambda _: True)
    assert not painel.pode_abrir() and abertas == ["navegador"]
    # a primeira se fechou enquanto esta esperava: abre normalmente
    tentativas = iter([False, True])
    monkeypatch.setattr(painel, "e_a_primeira", lambda: next(tentativas))
    monkeypatch.setattr(painel, "e_o_painel", lambda _: False)
    assert painel.pode_abrir() and abertas == ["navegador"]
