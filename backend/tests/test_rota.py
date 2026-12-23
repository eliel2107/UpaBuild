"""Modo campanha: a parte da campanha pelo log, os passos marcados e o que a build pede."""
import json
from datetime import datetime, timedelta

import pytest

from app import campanha, idioma, registro, rota, sobreposta

INICIO = datetime(2026, 1, 1, 12)


def _eventos(*lista):
    """(minuto, tipo, valor) -> eventos com data. A área vai só com o id: o nível é o do jogo."""
    areas = registro._areas()

    def cheio(tipo, valor):
        return (valor, areas.get(valor, {}).get("level", 1)) if tipo == "area" and isinstance(valor, str) else valor
    return [(INICIO + timedelta(minutes=m), tipo, cheio(tipo, valor)) for m, tipo, valor in lista]


def _por(*areas, e=None, inicio=0):
    """Uma caminhada de um minuto por área."""
    return _andar(*((inicio + i, "area", a) for i, a in enumerate(areas)), e=e)


def _andar(*lista, e=None):
    e = rota.avancar(e or rota._novo(), _eventos(*lista))
    return e, rota._atual(e)


@pytest.fixture
def guardado(tmp_path, monkeypatch):
    monkeypatch.setattr(rota, "ESTADO", tmp_path / "rota.json")
    monkeypatch.setattr(campanha, "ESTADO", tmp_path / "campanha.json")
    monkeypatch.setattr(rota, "_lido", None)
    monkeypatch.setattr(rota, "_build", lambda *_: None)
    fila = []
    monkeypatch.setattr(registro, "eventos", lambda: list(fila))
    monkeypatch.setattr(registro, "assinatura", lambda: (len(fila), 0.0))
    return fila


def test_areas_da_rota_existem_com_o_nivel_do_jogo():
    areas = registro._areas()
    for p in rota.PARTES:
        assert areas[p["area"]]["act"] == p["ato"] and areas[p["area"]]["level"] == p["nivel"]
        assert all(s["figura"] in rota._FIGURAS for s in p["passos"])
    assert [p["ato"] for p in rota.PARTES] == sorted(p["ato"] for p in rota.PARTES)


def test_bonus_da_rota_sao_todos_os_da_campanha():
    assert {s["bonus"] for p in rota.PARTES for s in p["passos"] if s["bonus"]} == {r["id"] for r in campanha.RECOMPENSAS if r["ato"] <= 6}


def test_todo_texto_da_rota_tem_traducao():
    textos = {x for p in rota.PARTES for x in (p["nome"], p["sai"], p["como"])}
    textos |= {s[k] for p in rota.PARTES for s in p["passos"] for k in ("texto", "ganho", "dica") if s[k]}
    textos |= {x for c in rota.CIDADES.values() for x in c} | set(rota._VOLTA.values()) | {"A entrada fica nesta área."}
    for lingua in ("en", "es"):
        assert textos - idioma.dicionario(lingua).keys() == set()


def test_mesma_area_na_volta_e_outra_parte():
    ida = [(0, "area", "G1_1"), (5, "area", "G1_2"), (10, "area", "G1_4")]
    assert _andar(*ida)[1]["parte"] == 2
    assert _andar(*ida, (15, "area", "G1_5"), (20, "area", "G1_4"))[1]["parte"] == 4
    # só um dos dois túmulos: o cemitério ainda é o da ida
    assert _andar(*ida, (15, "area", "G1_7"), (20, "area", "G1_9"), (25, "area", "G1_7"))[1]["parte"] == 6
    assert _andar(*ida, (15, "area", "G1_7"), (20, "area", "G1_9"), (25, "area", "G1_8"), (30, "area", "G1_7"))[1]["parte"] == 9


def test_cidade_mantem_a_parte():
    _, p = _andar((0, "area", "G1_1"), (5, "area", "G1_2"), (9, "area", "G1_town"))
    assert p["parte"] == 1


def test_tempo_sem_as_paradas_e_mortes():
    _, p = _andar((0, "area", "G1_1"), (6, "nivel", ("Ana", 2)), (8, "morte", "Ana"), (9, "morte", "Outro"), (10, "area", "G1_2"), (90, "area", "G1_4"))
    assert p["segundos"] == {"G1_1": 600} and p["mortes"] == {"G1_1": 1}
    assert (p["nome"], p["nivel"]) == ("Ana", 2)


def test_morrer_na_primeira_area_nao_recomeca():
    e, _ = _andar((0, "area", "G1_1"), (2, "nivel", ("Ana", 2)), (3, "area", "G1_1"))
    assert len(e["passagens"]) == 1


def test_personagem_novo_e_volta_ao_antigo():
    e, _ = _andar((0, "area", "G1_1"), (2, "nivel", ("Ana", 2)), (5, "area", "G1_2"), (8, "area", "G1_1"), (9, "nivel", ("Bia", 2)))
    assert [p["nome"] for p in e["passagens"]] == ["Ana", "Bia"]
    e, p = _andar((20, "area", "G1_4"), (21, "nivel", ("Ana", 4)), e=e)
    assert p["nome"] == "Ana" and p["parte"] == 2 and len(e["passagens"]) == 2


def test_personagem_avancado_nao_mexe_na_rota():
    antes, _ = _andar((0, "area", "G1_1"), (2, "nivel", ("Ana", 2)))
    e, p = _andar((9, "area", "MapBastille"), (12, "nivel", ("Zeca", 80)), (13, "morte", "Zeca"), e=json.loads(json.dumps(antes)))
    assert p["nome"] == "Ana" and p["mortes"] == {} and len(e["passagens"]) == 1


def test_log_lido_de_novo_nao_conta_duas_vezes():
    lista = [(0, "area", "G1_1"), (3, "morte", "Ana"), (5, "area", "G1_2")]
    e, _ = _andar(*lista)
    _, p = _andar(*lista, e=e)
    assert p["mortes"] == {"G1_1": 1} and p["segundos"] == {"G1_1": 300}


def test_seis_atos_na_ordem_do_guia():
    e, p = _por(*(x["area"] for x in rota.PARTES))
    assert p["parte"] == len(rota.PARTES) - 1 and p["vistas"] == list(range(len(rota.PARTES))) and len(e["passagens"]) == 1


def test_saida_com_a_ordem_livre():
    def saida(*areas):
        e, p = _por(*areas)
        return rota._saida(p, p["parte"], e["area"])
    assert saida("G4_1_1")[0] == "Galerias Vulcânicas"
    assert saida("G4_7", "G4_1_1", "G4_1_2")[0] == "Baía Ancoreta"
    # fez na ordem contrária: a próxima é a primeira que falta, não a que o guia sugere
    assert saida("G4_2_1", "G4_2_2", "G4_1_1", "G4_1_2") == ("Ilha Whakapanu", "Volte ao navio e navegue para outra ilha.")
    ilhas = [x["area"] for x in rota.PARTES if x["ato"] == 4 and x["livre"]]
    assert saida(*ilhas[2:], *ilhas[:2])[0] == "Arastas"
    assert saida("G6_1", "G6_3", "G6_1") == ("Sonho de Asala", "Os três sonhos podem ser em qualquer ordem.")
    assert saida("G6_1", "G6_3", "G6_4", "G6_2") == ("Extensão Corrompida", "Fale com O Encapuzado de novo.")
    assert saida("G6_1", "G6_3", "G6_4", "G6_2", "G6_1")[0] == "Sonho de Oriana"
    # os três desertos do Ato 2 acabam na trombeta, seja qual for o último
    assert saida("G2_3", "G2_6", "G2_7", "G2_4_1", "G2_4_2", "G2_4_3", "G2_5_1", "G2_5_2") == (
        "Deshar", "Fale com Zarka. Nos Portões Halani, toque a Trombeta no alto da caravana.")
    assert saida("G2_3a", "G2_10_1", "G2_10_2") == ("Estreito da Traidora", "Os portões estão fechados: volte à caravana.")
    assert saida("G2_3a", "G2_2")[0] == "Os Portões Halani"
    assert saida("G3_3", "G3_4", "G3_3") == ("Terras Infestadas", "A entrada fica nesta área.")
    assert saida("G6_1", "G6_2", "G6_1") == ("Sonho de Doryani", "Os três sonhos podem ser em qualquer ordem.")


def test_nenhuma_parte_manda_para_ela_mesma():
    e = rota._novo()
    for n, x in enumerate(rota.PARTES):
        e, p = _por(x["area"], e=e, inicio=n)
        assert rota._saida(p, p["parte"], e["area"])[0] != x["nome"]


def test_chegar_a_cidade_do_ato(guardado):
    guardado += _eventos((0, "area", "G1_15"), (1, "nivel", ("Ana", 15)), (2, "area", "G2_1"), (3, "area", "G2_town"))
    r = rota.montar()
    assert (r["ato"], r["sai"], r["trilha"][:2]) == (2, "Pedreira Mawdun", ["aqui", ""])
    assert r["passos"][0]["feito"] and rota.na_campanha()


def test_obrigatorio_de_ordem_livre_nao_se_marca_sozinho(guardado):
    guardado += _eventos((0, "area", "G4_1_1"), (1, "area", "G4_3_1"), (2, "area", ("G4_1_1", 49)))
    r = rota.montar()
    assert not r["passos"][0]["feito"] and r["nivel_area"] == 49
    guardado += _eventos((3, "area", "G4_8a"), (4, "area", "G4_1_1"))
    assert rota.montar()["passos"][0]["feito"]


def test_cidade_de_outro_ato_e_depois_do_fim(guardado):
    guardado += _eventos((0, "area", "G1_1"), (1, "nivel", ("Ana", 2)), (2, "area", "G4_town"))
    assert not rota.na_campanha()
    guardado += _eventos((3, "area", "G6_6_2"), (4, "area", "G6_town"))
    assert not rota.na_campanha()
    guardado += _eventos((5, "area", "G2_9_2"))  # voltou para pegar um bônus que faltava
    assert rota.na_campanha()


def test_passagem_gravada_antes_dos_outros_atos(guardado):
    velha = {"nome": "Ana", "nivel": 15, "parte": 15, "maior": 15, "areas": ["G1_1", "G1_15"], "segundos": {}, "mortes": {},
             "feitos": {"15.0": True}}
    rota.ESTADO.write_text(json.dumps({"lido": "", "ultimo": "", "area": "G1_15", "atual": 0, "passagens": [velha]}), encoding="utf-8")
    r = rota.montar()
    assert r["ato"] == 1 and r["trilha"] == ["foi"] * 15 + ["aqui"] and [s["feito"] for s in r["passos"]] == [True, False]
    guardado += _eventos((1, "area", "G2_1"))
    assert rota.montar()["ato"] == 2


def test_atos_da_etapa_do_guia():
    casos = {"ACT 1": {1}, "ACT 5&6": {5, 6}, "Atos 1-3": {1, 2, 3}, "Ato 2 a 4": {2, 3, 4}, "Acto II": {2}, "Act 4 Boss": {4},
             "ENDGAME": set(), "Late Endgame": set(), "Act 10": set(), "": set()}
    assert {k: rota.atos_da_etapa(k) for k in casos} == casos


def test_marcar_passo_e_bonus_ja_pego(guardado):
    assert rota.montar() == {"passagem": False} and not rota.na_campanha()
    with pytest.raises(ValueError):
        rota.marcar(0, 0, True)
    guardado += _eventos((0, "area", "G1_1"), (2, "nivel", ("Ana", 2)), (5, "area", "G1_2"))
    assert rota.na_campanha()
    r = rota.montar()
    assert r["nome"] == "Clearfell" and [s["feito"] for s in r["passos"]] == [False, False, False]
    rota.marcar(1, 1, True)
    campanha.ESTADO.write_text(json.dumps({"ana": {"beira": 0}}), encoding="utf-8")
    assert [s["feito"] for s in rota.montar()["passos"]] == [True, True, False]
    rota.marcar(1, 0, False)  # o que o jogador diz vale mais
    assert not rota.montar()["passos"][0]["feito"]
    with pytest.raises(ValueError):
        rota.marcar(1, 9, True)


def test_nivel_baixo_e_fora_da_campanha(guardado):
    guardado += _eventos((0, "area", "G1_1"), (2, "nivel", ("Ana", 2)), (5, "area", "G1_4"))
    assert rota.montar()["nivel_baixo"] and rota.montar()["abaixo"] == 2
    guardado += _eventos((6, "area", "MapBastille"))
    assert not rota.na_campanha()


def test_conselho_da_build():
    def gema(nome, id_, *suportes):
        return {"nome": nome, "id": "Metadata/Items/Gems/SkillGem" + id_, "suportes": [{"nome": s} for s in suportes]}
    etapa = {"skills": [gema("Blade of Night", "BladeOfNight"), gema("Viper Strike", "ViperStrike", "Brutality I")], "nos": [10364, 49220]}
    assert rota.abre_no_nivel(etapa["skills"][0]["id"]) == 6
    c = rota.conselho(etapa, {"Viper Strike": {"Brutality I"}}, {10364}, 4)
    assert c["dica"]["texto"] == "No nível 6, faça Lâmina da Noite" and c["ponto"]["nome"] == "Flua como a Água"
    assert rota.conselho(etapa, {"Viper Strike": set()}, set(), 4)["dica"]["texto"] == "Falta o suporte Brutalidade I em Golpe da Víbora"
    pronta = rota.conselho(etapa, {"Viper Strike": {"Brutality I"}, "Blade of Night": set()}, {10364, 49220}, 9)
    assert pronta["dica"] is None and pronta["ponto"] is None


def test_eventos_do_log_sem_chat(tmp_path):
    log = tmp_path / "Client.txt"
    p = "2026/01/01 12:00:0{} 1 a [INFO Client 1] {}\n"
    log.write_text("2026/01/01 12:00:00 ***** LOG FILE OPENING *****\n" + p.format(1, 'Generating level 2 area "G1_2" with seed 1')
                   + p.format(2, ": Ana (Sombra) chegou ao nível 3") + p.format(3, "#Zeca: Ana (Sombra) chegou ao nível 9")
                   + p.format(4, ": Ana morreu."), encoding="utf-8")
    assert [x[1:] for x in registro.eventos(log)] == [("abriu", None), ("area", ("G1_2", 2)), ("nivel", ("Ana", 3)), ("morte", "Ana")]


def test_lugar_da_janelinha():
    tela = (0, 0, 2560, 1440)
    x, y = sobreposta.lugar(tela, (340, 52), "esquerda")
    assert 0 <= x < 50 and y > 100
    assert sobreposta.lugar(tela, (340, 52), "direita")[0] + 340 < 2560 - 300
    assert sobreposta.lugar((-1080, 0, 0, 1920), (340, 52), "esquerda")[0] >= -1080


def test_janelinha_vem_desligada(tmp_path, monkeypatch):
    monkeypatch.setattr(sobreposta, "ESTADO", tmp_path / "janelinha.json")
    s = sobreposta.Sobreposta()
    assert s.estado() == {"ligada": False, "lado": "esquerda", "completa": False, "posicao": None, "transparencia": 15, "disponivel": False}
    s.configurar(completa=True)
    s.configurar(ligada=True, lado="direita")  # não desfaz o que a janelinha escolheu
    assert sobreposta.Sobreposta().estado() == {"ligada": True, "lado": "direita", "completa": True, "posicao": None, "transparencia": 15, "disponivel": False}
    with pytest.raises(ValueError):
        s.configurar(lado="meio")
    with pytest.raises(ValueError):
        s.configurar(transparencia=99)


def test_janelinha_fica_onde_foi_solta(tmp_path, monkeypatch):
    monkeypatch.setattr(sobreposta, "ESTADO", tmp_path / "janelinha.json")
    jogo = (0, 0, 2560, 1440)
    s = sobreposta.Sobreposta()
    s.configurar(posicao=sobreposta.posicao_de(jogo, (2000, 1300, 2440, 1352)), transparencia=30)
    lido = sobreposta.Sobreposta().estado()
    assert lido["transparencia"] == 30
    assert sobreposta.lugar(jogo, (440, 52), "esquerda", lido["posicao"]) == (2000, 1300)
    # perto da base e da direita, abrir completa cresce para cima e para a esquerda, e outra resolução mantém o canto
    assert sobreposta.lugar(jogo, (340, 500), "esquerda", lido["posicao"]) == (2100, 852)
    assert sobreposta.lugar((0, 0, 1280, 720), (440, 52), "esquerda", lido["posicao"]) == (780, 624)
    s.configurar(lado="direita")
    assert s.estado()["posicao"] is None


def test_janelinha_nunca_fica_fora_da_tela(tmp_path, monkeypatch):
    tela = (-1920, 0, 0, 1080)
    assert sobreposta.dentro(tela, (-2100, 1050), (440, 52)) == (-1920, 1028)
    assert sobreposta.dentro(tela, (-200, -30), (440, 52)) == (-440, 0)
    monkeypatch.setattr(sobreposta, "ESTADO", tmp_path / "janelinha.json")
    sobreposta.ESTADO.write_text(json.dumps({"posicao": {"x": "a", "y": 1e9}, "transparencia": 77}), encoding="utf-8")
    lido = sobreposta.Sobreposta().estado()
    assert lido["posicao"] is None and lido["transparencia"] == 15
