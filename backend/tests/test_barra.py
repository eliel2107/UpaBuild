"""A janela do programa e a identidade dela na barra de tarefas."""
import ctypes

from app import barra, janela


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
