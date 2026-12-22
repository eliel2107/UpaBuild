"""Versão nova do programa: aviso, download conferido e instalação só depois de fechar."""
import hashlib
import json
import time
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, versao

ARQUIVO = b"instalador de mentira" * 50_000
TEXTO = """## Baixe um destes

- isto não é novidade

## O que mudou

- **Criar build.** Desmarque a [skill](https://exemplo.com) de `mapa`
  ou de chefe.
- Segunda.

Já usa uma versão anterior? Feche.

## What changed

- **Create build.** Unselect the skill.
"""


def _release(tag="v9.9.9", nome="UpaBuild-Setup.exe", **arquivo):
    return {"tag_name": tag, "draft": False, "prerelease": False, "body": TEXTO, "assets": [{
        "name": nome, "size": len(ARQUIVO), "digest": "sha256:" + hashlib.sha256(ARQUIVO).hexdigest(),
        "browser_download_url": f"{versao.DOWNLOADS}{tag}/{nome}", **arquivo}]}


@pytest.fixture
def site(tmp_path, monkeypatch):
    """O GitHub de mentira. `resposta` é a última versão; `corpo`, o que o download entrega."""
    s = {"resposta": _release(), "corpo": ARQUIVO, "pedidos": []}
    monkeypatch.setattr(config, "VERSAO", "1.0.0")
    for nome, valor in {"MODO": "instalado", "PASTA": tmp_path / "atualizacao", "ESCOLHAS": tmp_path / "versao.json",
                        "_nova": None, "_fase": "aviso", "_falha": None, "_baixados": 0, "_reabrir": False,
                        "_vista": None, "_sem_resposta": False, "_pausa_ate": None, "_pedida": False}.items():
        monkeypatch.setattr(versao, nome, valor)
    versao.fechar.clear()

    def responder(pedido: httpx.Request) -> httpx.Response:
        s["pedidos"].append(str(pedido.url))
        if s["resposta"] is None:
            raise httpx.ConnectError("sem internet")
        if s.get("limite"):
            return httpx.Response(403, headers=s["limite"], json={"message": "API rate limit exceeded"})
        if str(pedido.url) == versao.ULTIMA:
            return httpx.Response(200, json=s["resposta"])
        return httpx.Response(200, content=s["corpo"])

    cliente = httpx.Client(transport=httpx.MockTransport(responder))
    monkeypatch.setattr(versao.httpx, "get", cliente.get)
    monkeypatch.setattr(versao.httpx, "stream", cliente.stream)
    yield s
    versao.fechar.clear()


def _esperar(saiu_de="baixando"):
    limite = time.monotonic() + 10
    while versao.estado()["fase"] == saiu_de and time.monotonic() < limite:
        time.sleep(0.01)
    return versao.estado()


def test_compara_versoes_por_numero():
    assert versao.mais_nova("1.10.0", "1.9.9") and versao.mais_nova("v2.0.0", "1.99.0")
    assert not versao.mais_nova("1.7.1", "1.7.1") and not versao.mais_nova("1.7.0", "1.7.1")
    assert not versao.mais_nova("lixo", "1.0.0") and not versao.mais_nova("2.0.0", "?")


def test_novidades_por_idioma_sem_formatacao():
    n = versao.ler_novidades(TEXTO.replace("\n", "\r\n"))
    assert n == {"pt": ["Criar build. Desmarque a skill de mapa ou de chefe.", "Segunda."],
                 "en": ["Create build. Unselect the skill."]}


def test_avisa_sem_baixar_nada(site):
    assert versao.verificar()
    e = versao.estado()
    assert (e["fase"], e["versao"], e["tamanho"]) == ("aviso", "9.9.9", len(ARQUIVO))
    assert site["pedidos"] == [versao.ULTIMA]


@pytest.mark.parametrize("resposta", [
    _release("v1.0.0"), _release("v0.9.0"), _release(digest=None), _release(nome="outro.exe"),
    _release(browser_download_url="https://exemplo.com/UpaBuild-Setup.exe"), _release(size=10**12),
    {**_release(), "draft": True}, {**_release(), "assets": []},
])
def test_o_que_nao_serve_nao_vira_aviso(site, resposta):
    site["resposta"] = resposta
    versao.verificar()
    assert versao.estado()["fase"] == "nada"


def test_sem_internet_fica_quieto(site):
    site["resposta"] = None
    assert not versao.verificar()
    assert versao.estado()["fase"] == "nada"


def test_baixa_confere_e_fica_pronta(site):
    versao.verificar()
    versao.baixar()
    assert _esperar()["fase"] == "pronta"
    assert versao._arquivo(versao._nova).read_bytes() == ARQUIVO
    versao._fase = "aviso"  # abriu de novo: o arquivo já conferido não é baixado outra vez
    versao.verificar()
    assert versao.estado()["fase"] == "pronta"


@pytest.mark.parametrize("corpo", [ARQUIVO[:-1], ARQUIVO + b"x", b"y" + ARQUIVO[1:]])
def test_arquivo_diferente_do_publicado_e_jogado_fora(site, corpo):
    site["corpo"] = corpo
    versao.verificar()
    versao.baixar()
    e = _esperar()
    assert (e["fase"], e["falha"]) == ("falhou", "download")
    assert list(versao.PASTA.iterdir()) == []
    with pytest.raises(versao.SemVersao):
        versao.instalar(True)


def test_cancelar_volta_ao_aviso(site, monkeypatch):
    versao.verificar()
    monkeypatch.setattr(versao._cancelar, "clear", versao._cancelar.set)  # como se clicasse logo no começo
    versao.baixar()
    assert _esperar()["fase"] == "aviso"
    assert list(versao.PASTA.iterdir()) == []
    versao._cancelar.__class__.clear(versao._cancelar)


def _preparar_saida(site, monkeypatch):
    chamadas = []
    versao.verificar()
    versao.baixar()
    _esperar()
    monkeypatch.setattr(versao.subprocess, "run", lambda c, **k: (versao.PASTA / "UpaBuild.msi").write_bytes(b"msi"))
    monkeypatch.setattr(versao.subprocess, "Popen", lambda c, **k: chamadas.append(k["env"]))
    return chamadas


def test_so_instala_depois_de_mandar(site, monkeypatch):
    chamadas = _preparar_saida(site, monkeypatch)
    assert versao.instalar_ao_sair() is False and chamadas == []
    versao.instalar(False)
    assert not versao.fechar.is_set() and versao.estado()["fase"] == "aofechar"
    assert versao.instalar_ao_sair() is True
    assert chamadas[0]["UPA_REABRIR"] == "0"
    (versao.PASTA / "instalar.cmd").read_text(encoding="ascii")


def test_instalar_agora_fecha_e_reabre(site, monkeypatch):
    chamadas = _preparar_saida(site, monkeypatch)
    versao.instalar(True)
    assert versao.fechar.is_set()
    versao.instalar_ao_sair()
    assert chamadas[0]["UPA_REABRIR"] == "1"
    # abriu já na nova: mostra o que mudou até o jogador fechar
    monkeypatch.setattr(config, "VERSAO", "9.9.9")
    assert versao.estado()["fase"] == "feita" and versao.estado()["novidades"][1] == "Segunda."
    versao.entendi()
    assert "instalando" not in json.loads(versao.ESCOLHAS.read_text(encoding="utf-8"))


def test_instalacao_que_nao_terminou_e_avisada_uma_vez(site, monkeypatch):
    _preparar_saida(site, monkeypatch)
    versao.instalar(True)
    versao.instalar_ao_sair()
    pedido = versao._guardado()["instalando"]  # e já faz tempo: não é mais a instalação rodando
    versao._guardar(instalando={**pedido, "quando": (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")})
    versao._fase = "aviso"  # abriu de novo e continua na antiga
    versao.verificar()
    assert (versao.estado()["fase"], versao.estado()["falha"]) == ("falhou", "instalacao")
    versao.baixar()
    assert _esperar()["fase"] == "pronta"
    versao.verificar()
    assert versao.estado()["fase"] == "pronta"


def test_arquivo_trocado_depois_do_download_nao_roda(site, monkeypatch):
    chamadas = _preparar_saida(site, monkeypatch)
    versao.instalar(True)
    versao._arquivo(versao._nova).write_bytes(b"z" * len(ARQUIVO))
    with pytest.raises(OSError):
        versao.instalar_ao_sair()
    assert chamadas == []


def test_prefere_o_msi_e_instala_sem_abrir_o_setup(site, monkeypatch):
    msi = _release(nome="UpaBuild.msi")
    site["resposta"] = {**msi, "assets": [*_release()["assets"], *msi["assets"]]}
    chamadas = _preparar_saida(site, monkeypatch)
    monkeypatch.setattr(versao.subprocess, "run", lambda *a, **k: pytest.fail("não há o que extrair"))
    assert site["pedidos"][-1].endswith("/UpaBuild.msi")
    versao.instalar(True)
    assert versao.instalar_ao_sair() is True and len(chamadas) == 1
    assert (versao.PASTA / "UpaBuild.msi").read_bytes() == ARQUIVO


def test_portatil_so_avisa(site, monkeypatch):
    monkeypatch.setattr(versao, "MODO", "portatil")
    site["resposta"] = _release(nome="UpaBuild-Portable.zip")
    versao.verificar()
    assert versao.estado()["fase"] == "aviso" and versao.estado()["link"].endswith("UpaBuild-Portable.zip")
    with pytest.raises(versao.SemVersao):
        versao.baixar()


def test_pela_api_da_para_desligar(site):
    from app.main import app
    versao.verificar()
    cliente = TestClient(app, base_url="http://127.0.0.1")
    assert cliente.get("/api/versao").json()["fase"] == "aviso"
    d = cliente.post("/api/versao", json={"acao": "nao-avisar"}).json()
    assert (d["ligado"], d["fase"]) == (False, "nada")
    assert cliente.post("/api/versao", json={"acao": "avisar"}).json()["fase"] == "aviso"
    assert cliente.post("/api/versao", json={"acao": "instalar"}).status_code == 409
    fora = cliente.post("/api/versao", json={"acao": "baixar"}, headers={"origin": "https://exemplo.com"})
    assert fora.status_code == 403


def test_diz_se_esta_em_dia(site):
    assert (versao.estado()["em_dia"], versao.estado()["vista"]) == (False, None)
    versao.verificar()
    assert not versao.estado()["em_dia"]  # saiu a 9.9.9
    site["resposta"] = _release(tag="v1.0.0")
    versao.verificar()
    assert versao.estado()["em_dia"]
    site["resposta"] = None
    versao.verificar()
    d = versao.estado()
    assert (d["em_dia"], d["sem_resposta"]) == (False, True) and d["vista"]


def test_resposta_velha_nao_garante_que_esta_em_dia(site, monkeypatch):
    site["resposta"] = _release(tag="v1.0.0")
    versao.verificar()
    monkeypatch.setattr(versao, "_vista", versao._vista - versao.VALE_POR)
    assert not versao.estado()["em_dia"]


def test_procurar_mostra_a_versao_mesmo_com_o_aviso_desligado(site):
    from app.main import app
    cliente = TestClient(app, base_url="http://127.0.0.1")
    cliente.post("/api/versao", json={"acao": "nao-avisar"})
    d = cliente.post("/api/versao", json={"acao": "procurar"}).json()
    assert (d["ligado"], d["fase"], d["versao"]) == (False, "aviso", "9.9.9")
    assert cliente.post("/api/versao", json={"acao": "nao-avisar"}).json()["fase"] == "nada"


def test_registra_a_troca_uma_vez_e_diz_como_foi(site, monkeypatch):
    versao.anotar_troca()
    versao.anotar_troca()
    assert [(r["de"], r["para"], r["pelo_app"]) for r in versao.registro()] == [(None, "1.0.0", False)]
    monkeypatch.setattr(config, "VERSAO", "1.1.0")
    versao.anotar_troca()
    versao._guardar(instalando={"versao": "1.2.0", "de": "1.1.0", "quando": "2026-01-02T03:04:05"})
    monkeypatch.setattr(config, "VERSAO", "1.2.0")
    versao.anotar_troca()
    novas = versao.estado()["registro"][:2]
    assert [(r["de"], r["para"], r["deu"], r["pelo_app"]) for r in novas] == [("1.1.0", "1.2.0", True, True), ("1.0.0", "1.1.0", True, False)]
    assert novas[0]["quando"] == "2026-01-02T03:04:05"


def test_quem_vem_da_172_pelo_app_entra_no_registro(site, monkeypatch):
    versao._guardar(instalando={"versao": "1.7.3", "novidades": {}})  # como a 1.7.2 deixa
    monkeypatch.setattr(config, "VERSAO", "1.7.3")
    versao.anotar_troca()
    r = versao.registro()[0]
    assert (r["de"], r["para"], r["pelo_app"]) == ("1.7.2", "1.7.3", True)


def test_instalacao_que_falhou_entra_no_registro_uma_vez(site):
    versao._guardar(instalando={"versao": "9.9.9", "novidades": {}})
    versao.verificar()
    versao.verificar()
    assert [(r["de"], r["para"], r["deu"]) for r in versao.registro()] == [("1.0.0", "9.9.9", False)]


def test_registro_estragado_ou_comprido_nao_atrapalha(site):
    versao._guardar(registro="lixo")
    assert versao.registro() == []
    versao._guardar(registro=[{"para": str(n)} for n in range(versao.MAIOR_REGISTRO)])
    versao.anotar_troca()
    assert len(versao.registro()) == versao.MAIOR_REGISTRO and versao.registro()[0]["para"] == "1.0.0"


def test_limite_do_github_mostra_a_hora_e_espera_por_ela(site):
    reset = int(time.time()) + 600
    site["limite"] = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(reset)}
    assert not versao.verificar()
    e = versao.estado()
    assert e["sem_resposta"] and e["pausa_ate"] == datetime.fromtimestamp(reset).isoformat(timespec="seconds")
    antes = len(site["pedidos"])
    versao.procurar()  # antes da hora não pergunta de novo
    assert len(site["pedidos"]) == antes
    site["limite"] = None
    versao._pausa_ate = datetime.now() - timedelta(seconds=1)  # passou a hora
    assert versao.verificar()
    e = versao.estado()
    assert not e["sem_resposta"] and e["pausa_ate"] is None and e["versao"] == "9.9.9"


def test_recusa_sem_ser_limite_e_so_sem_resposta(site):
    site["limite"] = {"x-ratelimit-remaining": "12"}
    assert not versao.verificar()
    assert versao.estado()["pausa_ate"] is None and versao._pausa_ate is None


def test_pausa_absurda_fica_em_duas_horas(site):
    site["limite"] = {"retry-after": "999999"}
    versao.verificar()
    assert versao._pausa_ate - datetime.now() <= timedelta(seconds=versao.MAIOR_PAUSA)


def test_versao_antiga_aberta_no_meio_da_instalacao_nao_e_falha(site, monkeypatch):
    agora = datetime.now().isoformat(timespec="seconds")
    versao._guardar(instalando={"versao": "9.9.9", "novidades": {}, "de": "1.0.0", "quando": agora})
    versao.verificar()  # abriram a antiga enquanto o instalador roda
    assert versao.registro() == [] and versao._guardado()["instalando"]["versao"] == "9.9.9"
    assert versao.estado()["fase"] != "falhou"
    monkeypatch.setattr(config, "VERSAO", "9.9.9")  # o instalador terminou e abriu a nova
    versao.anotar_troca()
    r = versao.registro()[0]
    assert (r["de"], r["para"], r["deu"], r["pelo_app"], r["quando"]) == ("1.0.0", "9.9.9", True, True, agora)


def test_pedido_antigo_que_nao_instalou_e_falha(site):
    antes = (datetime.now() - timedelta(seconds=versao.EM_ANDAMENTO + 60)).isoformat(timespec="seconds")
    versao._guardar(instalando={"versao": "9.9.9", "novidades": {}, "de": "1.0.0", "quando": antes})
    versao.verificar()
    assert versao.estado()["fase"] == "falhou" and [r["deu"] for r in versao.registro()] == [False]
