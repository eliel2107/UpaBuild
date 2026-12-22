"""Seguir build: leitura do arquivo e do código, e os passos medidos no motor."""
import base64
import io
import json
import os
import shutil
import time
import xml.etree.ElementTree as ET
import zipfile
import zlib
from urllib.parse import parse_qs, urlparse

import pytest

from app import arvore, config, economia, guia, guia_leitura, pob
from app.guia_leitura import GuiaInvalido
from app.motor import motor

BUILD = config.PASTA_BUILDS / os.environ.get("POE2CC_BUILD_TESTE", "teste.xml")
com_motor = pytest.mark.skipif(not (motor.instalado() and BUILD.is_file()), reason="precisa de motor/pob2 e da build de exemplo")


def _etapa(nome, passivas=("a1", "a2"), **mais):
    return {"name": nome, "author": "Alguém", "link": "https://exemplo.com/build", "ascendancy": "Duelist1",
            "passives": [{"id": p} for p in passivas], "skills": [], "inventory_slots": [], **mais}


def _zip(*etapas):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for i, e in enumerate(etapas):
            z.writestr(f"{i}.build", "\ufeff" + json.dumps(e))
    return b.getvalue()


def _codigo(xml: str) -> str:
    return base64.urlsafe_b64encode(zlib.compress(xml.encode())).decode()


XML = """<PathOfBuilding2><Build level="90" className="Duelist" ascendClassName="None" mainSocketGroup="1"/>
<Tree activeSpec="2"><Spec title="^xFF0000Act 1" nodes="1,2"/><Spec title="Final" nodes="1,2,3"><WeaponSet2 nodes="3"/></Spec></Tree>
<Skills activeSkillSet="2"><SkillSet id="1" title="Act 1"><Skill enabled="true"><Gem gemId="A" level="3"/></Skill></SkillSet>
<SkillSet id="2" title="Final"><Skill enabled="true"><Gem gemId="B" level="19"/><Gem gemId="C" level="1"/></Skill></SkillSet></Skills>
<Items activeItemSet="1"><Item id="1">Rarity: RARE
Nome
Sapphire Ring
LevelReq: 8
Implicits: 1
+25% to Cold Resistance
+40 to maximum Life</Item><ItemSet id="1"><Slot name="Ring 1" itemId="1"/><Slot name="Flask 1" itemId="1"/></ItemSet></Items>
<Notes>^1Primeiro faça isto</Notes></PathOfBuilding2>""" + " " * 50


def test_zip_vira_etapas_em_ordem():
    g = guia_leitura.ler_arquivo("[1.0] Tempestade (1).zip", _zip(
        _etapa("Uber Endgame - Tempestade"), _etapa("Endgame - Tempestade"), _etapa("Act 10 - Tempestade"), _etapa("Act 2 - Tempestade")))
    assert [e["nome"] for e in g["etapas"]] == ["Act 2", "Act 10", "Endgame", "Uber Endgame"]
    assert (g["titulo"], g["autor"], g["link"]) == ("Tempestade", "Alguém", "https://exemplo.com/build")


def test_arquivo_separa_itens_e_sets():
    e = _etapa("X", passives=[{"id": "a1"}, {"id": "a2", "weapon_set": 2}, {"id": 3}], inventory_slots=[
        {"inventory_id": "Ring1", "additional_text": "Sapphire Ring\n1. +40 to maximum Life"},
        {"inventory_id": "Weapon2", "additional_text": "Shortsword"}, {"inventory_id": "Belt1", "unique_name": "Headhunter"}])
    lida = guia_leitura.ler_arquivo("x.build", json.dumps(e).encode())["etapas"][0]
    assert lida["nos"] == ["a1", "a2"] and lida["sets"] == {"a2": 2}
    # a arma do segundo set vai à parte, no lugar que ocupa com esse set na mão
    assert lida["itens"] == {"Ring 1": {"base": "Sapphire Ring", "implicitos": [], "mods": ["+40 to maximum Life"]}, "Belt": {"unico": "Headhunter"}}
    assert lida["itens2"] == {"Weapon 1": {"base": "Shortsword", "implicitos": [], "mods": []}}




def test_frascos_e_patuas_do_arquivo_e_do_codigo():
    e = _etapa("X", inventory_slots=[
        {"inventory_id": "Charm1", "slot_x": 1, "unique_name": "Arakaali's Gift"},
        {"inventory_id": "Charm1", "slot_x": 0, "additional_text": "Thawing Charm\n1. Recover 150 Mana when Used"},
        {"inventory_id": "Flask1", "slot_x": 0, "additional_text": "Ultimate Life Flask"}, {"inventory_id": "Flask1", "slot_x": "1", "additional_text": "Ruby Charm"}])
    lida = guia_leitura.ler_arquivo("x.build", json.dumps(e).encode())["etapas"][0]
    assert lida["itens"] == {} and lida["cinto"] == {
        "Charm 1": {"base": "Thawing Charm", "implicitos": [], "mods": ["Recover 150 Mana when Used"]}, "Charm 2": {"unico": "Arakaali's Gift"},
        "Flask 1": {"base": "Ultimate Life Flask", "implicitos": [], "mods": []}}
    # no código, o item mágico traz a base no meio do nome
    xml = XML.replace("</Item>", """</Item><Item id="2">Rarity: MAGIC
Medic's Thawing Charm of the Fool
Implicits: 1
Used when you become Frozen
Recover 150 Mana when Used</Item>""").replace('<Slot name="Flask 1"', '<Slot name="Charm 1" itemId="2"/><Slot name="Flask 1"')
    patua = guia_leitura.ler_codigo(_codigo(xml))["etapas"][1]["cinto"]["Charm 1"]
    assert (patua["base"], patua["mods"]) == ("Thawing Charm", ["Recover 150 Mana when Used"])


def test_patua_vai_ao_trade_pela_base():
    item = {"base": "Grounding Charm", "implicitos": [], "mods": ["Gains 0.15 Charges per Second", "Also grants 85 Guard", "20% reduced Charges per use"]}
    lista = guia._procurar(item)
    assert [(m["id"], m["minimo"]) for m in lista] == [
        ("explicit.stat_1873752457", 0.13), ("explicit.stat_2676834156", 72), ("explicit.stat_388617051", 17)]
    for exigidos in ({}, {m["id"]: m["minimo"] for m in lista}):
        q = json.loads(parse_qs(urlparse(guia.link_da_peca("Charm 1", item["base"], exigidos, None, None, "qualquer")).query)["q"][0])["query"]
        assert q["type"] == "Grounding Charm" and "category" not in q["filters"]["type_filters"]["filters"]
        # o "reduced" vai negativo, como o site guarda
        assert [f["value"] for f in q["stats"][0]["filters"]] == [{"min": 0.13}, {"min": 72}, {"max": -17}][:len(exigidos)]


def test_trazer_de_novo_para_ver_os_patuas_mantem_o_id():
    etapa = {"nome": "X", "nos": [1], "itens": {}}
    antes = {"autor": "A", "classe": "B", "etapas": [etapa]}
    assert guia._id(antes) == guia._id({**antes, "etapas": [{**etapa, "cinto": {"Charm 1": {"base": "Ruby Charm"}}}]})


def test_arquivo_acha_o_terceiro_set_no_fim():
    """O arquivo não marca o set III: os pontos dele vêm depois da ascendência, sem repetir ninguém da lista principal."""
    e = _etapa("X", passives=[{"id": "a1"}, {"id": "forca1"}, {"id": "b1", "weapon_set": 1}, {"id": "c1", "weapon_set": 2},
                              {"id": "AscendancyDuelist1Notable"}, {"id": "forca1"}, {"id": "forca9"}, {"id": "b1"}])
    lida = guia_leitura.ler_arquivo("x.build", json.dumps(e).encode())["etapas"][0]
    assert lida["sets"] == {"b1": 1, "c1": 2}  # sem a passiva do terceiro set, o que sobra no fim não é set nenhum
    e["passives"].insert(4, {"id": "AscendancyDuelist1ThreeWeaponSetsNode_"})
    lida = guia_leitura.ler_arquivo("x.build", json.dumps(e).encode())["etapas"][0]
    assert lida["sets"] == {"b1": 1, "c1": 2, "forca9": 3}


@pytest.mark.parametrize("dados", [b"", b"nada", b'{"passives": 3}', b"[]", _zip(), b"PK\x05\x06" + b"\0" * 18])
def test_arquivo_que_nao_e_build(dados):
    with pytest.raises(GuiaInvalido):
        guia_leitura.ler_arquivo("x.zip", dados)


def test_endereco_estranho_do_arquivo_nao_passa():
    g = guia_leitura.ler_arquivo("x.build", json.dumps(_etapa("X", link="javascript:alert(1)")).encode())
    assert g["link"] is None


def test_codigo_com_varias_arvores_vira_etapas():
    g = guia_leitura.ler_codigo(_codigo(XML))
    assert [(e["nome"], e["nivel"], e["nos"]) for e in g["etapas"]] == [("Act 1", None, ["1", "2"]), ("Final", 90, ["1", "2", "3"])]
    assert g["etapas"][1]["sets"] == {"3": 2}
    assert [e["skills"][0]["id"] for e in g["etapas"]] == ["A", "B"]
    assert (g["principal"], g["notas"], g["ascensao"]) == ("B", "Primeiro faça isto", "")
    anel = g["etapas"][1]["itens"]["Ring 1"]
    assert anel["base"] == "Sapphire Ring" and anel["implicitos"] == ["+25% to Cold Resistance"] and anel["mods"] == ["+40 to maximum Life"]


@pytest.mark.parametrize("codigo", [
    "", "https://mobalytics.gg/poe-2/builds/x", "a" * 300, _codigo(XML)[:-60], _codigo(XML.replace("PathOfBuilding2", "PathOfBuilding")),
    _codigo('<!DOCTYPE x [<!ENTITY a "b">]>' + XML)])
def test_codigo_ruim(codigo):
    with pytest.raises(GuiaInvalido):
        guia_leitura.ler_codigo(codigo)


def test_link_baixa_so_dos_sites_conhecidos(monkeypatch):
    pedidos = []
    monkeypatch.setattr(guia_leitura, "_baixar", lambda url: pedidos.append(url) or _codigo(XML))
    g = guia_leitura.ler_link_ou_codigo(" https://pobb.in/AbC_123-x?utm=1 ")
    assert (g["link"], len(g["etapas"])) == ("https://pobb.in/AbC_123-x", 2)
    assert guia_leitura.ler_link_ou_codigo("https://maxroll.gg/poe2/pob/abcd1234")["link"] == "https://maxroll.gg/poe2/pob/abcd1234"
    assert pedidos == ["https://pobb.in/pob/AbC_123-x", "https://maxroll.gg/poe2/api/pob/abcd1234"]
    for ruim in ("https://poe.ninja/poe2/pob/30105", "https://mobalytics.gg/poe-2/builds/x", "https://pobb.in.mau.com/abcd", "https://pobb.in/../abcd",
                 "http://localhost/pobb.in/abcd", "https://pobb.in@mau.com/abcd"):
        with pytest.raises(GuiaInvalido):
            guia_leitura.ler_link_ou_codigo(ruim)
        assert not guia_leitura.pagina_de_codigo(ruim)
    assert len(pedidos) == 2 and guia_leitura.ler_link_ou_codigo(_codigo(XML))["link"] is None


def test_versao_final_guardada_antes_das_de_upar():
    def lida(*arvores, sets='<ItemSet id="1"><Slot name="Ring 1" itemId="1"/></ItemSet>'):
        specs = "".join(f'<Spec title="{t}" nodes="{",".join(map(str, range(1, n + 1)))}"/>' for t, n in arvores)
        return guia_leitura.ler_codigo(_codigo(f"""<PathOfBuilding2><Build level="90" className="Ranger" mainSocketGroup="1"/><Tree activeSpec="1">{specs}</Tree>
<Items activeItemSet="1"><Item id="1">Rarity: RARE
Nome
Sapphire Ring
Implicits: 0
+40 to maximum Life</Item>{sets}</Items></PathOfBuilding2>""" + " " * 99))["etapas"]
    e = lida(("Final", 100), ("35 pontos", 35), ("90 pontos", 90))
    assert [(x["nome"], bool(x["itens"])) for x in e] == [("35 pontos", False), ("90 pontos", True), ("Final", True)]
    # diferença pequena é variação da mesma build: fica na ordem de quem fez
    assert [x["nome"] for x in lida(("A", 100), ("B", 96), ("C", 104))] == ["A", "B", "C"]


def test_codigo_que_abre_em_texto_gigante(monkeypatch):
    monkeypatch.setattr(guia_leitura, "MAX_ABERTO", 1000)
    with pytest.raises(GuiaInvalido, match="grande demais"):
        guia_leitura.ler_codigo(_codigo(XML + " " * 200_000))


def test_baixados_so_mostra_build_recente(tmp_path):
    (tmp_path / "guia.zip").write_bytes(_zip(_etapa("Act 1 - Tempestade"), _etapa("Act 2 - Tempestade")))
    (tmp_path / "fotos.zip").write_bytes(_zip())
    (tmp_path / "velho.build").write_text(json.dumps(_etapa("X")), encoding="utf-8")
    os.utime(tmp_path / "velho.build", (time.time() - 9 * 86400,) * 2)
    assert [(a["arquivo"], a["etapas"]) for a in guia_leitura.baixados(tmp_path)] == [("guia.zip", 2)]
    for nome in ("velho.build", "../guia.zip", "fotos.zip"):
        with pytest.raises(GuiaInvalido):
            guia_leitura.abrir_baixado(nome, tmp_path)


def test_suporte_de_grau_maior_atende():
    assert guia._serve({"Brutality II"}, "Brutality I") and guia._serve({"Brutality"}, "Brutality I")
    assert not guia._serve({"Brutality I"}, "Brutality II") and not guia._serve(set(), "Brutality I")


def test_textos_da_arvore_sem_marcacao_do_jogo():
    nos = arvore._pt()
    textos = [x for n in nos.values() for x in (n["n"], *n["s"])]
    assert len(nos) > 1000 and "Concede a Habilidade: Temperar Arma" in textos
    assert not [x for x in textos if "<" in x or "{" in x or "\u3164" in x]


# --- builds guardadas e quem segue cada uma ------------------------------------------
def _guia_de(titulo, classe, **mais):
    return {"origem": "arquivo", "titulo": titulo, "autor": "", "link": None, "notas": "", "classe": classe, "fora": 0, "principal": None,
            "etapas": [{"nome": titulo}], **mais}


@pytest.fixture
def casa(tmp_path, monkeypatch):
    """Dois Duelistas e uma Feiticeira, esta com a build do PoB2 e a automática."""
    monkeypatch.setattr(guia, "ESTADO", tmp_path / "guias.json")
    pasta = tmp_path / "Builds"
    pasta.mkdir()
    monkeypatch.setattr(pob, "IMPORTADAS", tmp_path / "nada")
    monkeypatch.setattr(pob.config, "PASTA_BUILDS", pasta)
    for nome, classe in (("Um", "Duelist"), ("Dois", "Duelist"), ("Maga", "Sorceress"), ("Maga (automática)", "Sorceress")):
        (pasta / f"{nome}.xml").write_text(f'<PathOfBuilding2><Build level="5" className="{classe}" ascendClassName="None"/></PathOfBuilding2>', encoding="utf-8")

    def guardar(titulo, classe):
        g = _guia_de(titulo, classe)
        guia._salvar({**guia._tudo(), "builds": {**guia._tudo()["builds"], guia._id(g): g}})
        return guia._id(g)
    return pasta, guardar


def test_liga_sozinho_so_quando_a_classe_nao_deixa_duvida(casa):
    pasta, guardar = casa
    aberta = pasta / "Um.xml"
    gelo, golpe, monge = guardar("Gelo", "Sorceress"), guardar("Golpe", "Duelist"), guardar("Sino", "Monk")
    assert guia.ligar_pela_classe(aberta, gelo).startswith("Maga")
    assert guia.ligar_pela_classe(aberta, golpe) is None and guia.ligar_pela_classe(aberta, monge) is None
    lista = guia.listar()
    assert sorted(p["nome"] for p in lista["personagens"]) == ["Dois", "Maga", "Um"]
    assert [(b["titulo"], len(b["seguem"])) for b in lista["builds"]] == [("Sino", 0), ("Golpe", 0), ("Gelo", 1)]
    # a build salva no PoB2 e a automática são do mesmo personagem
    assert guia._seguido(pasta / "Maga.xml")["id"] == guia._seguido(pasta / "Maga (automática).xml")["id"] == gelo
    assert guia._seguido(aberta) is None


def test_cada_personagem_tem_o_seu_progresso(casa):
    pasta, guardar = casa
    um, dois, golpe, outra = pasta / "Um.xml", pasta / "Dois.xml", guardar("Golpe", "Duelist"), guardar("Outra", "Duelist")
    guia.seguir(um, golpe)
    guia.seguir(dois, golpe)
    guia.feito(um, "passo", True)
    assert (guia._guia(um)["feitos"], guia._guia(dois)["feitos"]) == (["passo"], [])
    guia.seguir(um, outra)
    assert guia._guia(um)["feitos"] == []
    guia.seguir(um, golpe)
    assert guia._guia(um)["feitos"] == ["passo"]
    guia.apagar(golpe)
    assert guia._seguido(um) is None and guia._seguido(dois) is None and len(guia.listar()["builds"]) == 1
    for acao in (lambda: guia.seguir(um, golpe), lambda: guia.apagar(golpe)):
        with pytest.raises(GuiaInvalido):
            acao()


def test_formato_antigo_continua_valendo(casa):
    pasta, _ = casa
    guia.ESTADO.write_text(json.dumps({"Um.xml": _guia_de("Golpe", "Duelist", feitos=["a"], principal="Cleave")}), encoding="utf-8")
    g = guia._guia(pasta / "Um.xml")
    assert (g["titulo"], g["feitos"], g["principal"]) == ("Golpe", ["a"], "Cleave")
    guia.feito(pasta / "Um.xml", "b", True)
    assert guia._guia(pasta / "Um.xml")["feitos"] == ["a", "b"] and "personagens" in json.loads(guia.ESTADO.read_text(encoding="utf-8"))


# --- com o motor -----------------------------------------------------------------
@pytest.fixture
def minha(tmp_path, monkeypatch):
    """Cópia da build de teste, seguindo ela mesma com menos passivas: o que foi tirado tem de aparecer como passo."""
    monkeypatch.setattr(guia, "ESTADO", tmp_path / "guias.json")
    monkeypatch.setattr(guia, "PASTA", tmp_path / "guia")
    monkeypatch.setattr(arvore, "ESTADO", tmp_path / "arvore.json")
    monkeypatch.setattr(economia, "precos_dos_unicos", lambda *_: {})
    monkeypatch.setattr(economia, "exalted_por_divine", lambda *_: 100.0)
    completa = tmp_path / "completa.xml"
    shutil.copy(BUILD, completa)
    return completa


@com_motor
def test_seguir_a_propria_build_nao_da_passivas(minha):
    guia.seguir(minha, guia.trazer(minha, guia_leitura.ler_codigo(_codigo(minha.read_text(encoding="utf-8")))))
    g = guia.montar(minha)
    assert g["etapas"][0]["tem"]["pct"] == 100 and g["etapas"][0]["tem"]["sobram"] == 0 and not g["outra_classe"]
    r = guia.etapa(minha, g["proxima"])
    assert not [p for p in r["passos"] if p["tipo"] == "no"]
    # a mesma peça no mesmo lugar não muda nada
    assert all(abs(p["dano"]) < 0.5 and abs(p["vida"]) < 0.5 for p in r["nao_copiar"])


@com_motor
def test_etapa_traz_frascos_e_patuas(minha):
    lido = guia_leitura.ler_codigo(_codigo(minha.read_text(encoding="utf-8")))
    lido["etapas"][-1]["cinto"] = {"Charm 2": {"unico": "Arakaali's Gift"}, "Flask 1": {"unico": "Peça que não existe"},
                                   "Charm 1": {"base": "Thawing Charm", "implicitos": [], "mods": ["16% increased Duration"]}}
    guia.seguir(minha, guia.trazer(minha, lido))
    gelo, aranha = guia.etapa(minha, len(lido["etapas"]) - 1)["cinto"]
    assert (gelo["slot"], len(gelo["efeito"]), gelo["mods"]) == ("Charm 1", 2, [gelo["procurar"][0]["texto"]])
    assert aranha["item"]["unico"] and "Arakaali" in aranha["trade"] and not aranha["igual"]
    # build guardada por uma versão que não lia essa parte
    tudo = guia._tudo()
    for e in tudo["builds"][guia._guia(minha)["id"]]["etapas"]:
        del e["cinto"]
    guia._salvar(tudo)
    assert guia.etapa(minha, len(lido["etapas"]) - 1)["cinto"] is None


@com_motor
def test_ascendencia_que_o_personagem_nao_tem_aparece(minha):
    """A árvore do personagem só traz a ascendência dele: a do guia precisa vir à parte, e não sumir."""
    raiz = ET.fromstring(minha.read_text(encoding="utf-8"))
    de, meus = guia._dados(minha)["asc"], {n["id"] for n in motor.arvore(minha)["nos"]}
    no = next(i for i, n in de.items() if i not in meus and n.get("forte"))
    for spec in raiz.findall("Tree/Spec"):
        spec.set("nodes", f'{spec.get("nodes")},{no}')
    guia.seguir(minha, guia.trazer(minha, guia_leitura.ler_codigo(_codigo(ET.tostring(raiz, encoding="unicode")))))
    outra = guia.montar(minha)["outra_ascendencia"]
    assert outra["nome"] and all(len(e) == 1 and e[0]["nome"] for e in outra["etapas"])
    # a própria build não tem nada de fora
    guia.seguir(minha, guia.trazer(minha, guia_leitura.ler_codigo(_codigo(minha.read_text(encoding="utf-8")))))
    assert guia.montar(minha)["outra_ascendencia"] is None


@com_motor
def test_passiva_que_falta_vira_passo_e_some_ao_marcar(minha):
    a = motor.arvore(minha)
    nos = {n["id"]: n for n in a["nos"]}
    # um notável na ponta da árvore: tirá-lo não desliga nenhum outro
    vizinhos = {}
    for e in a["elos"]:
        vizinhos.setdefault(e[0], set()).add(e[1])
        vizinhos.setdefault(e[1], set()).add(e[0])
    ponta = next(i for i, n in nos.items() if n["a"] and n["t"] == "Notable" and not n["asc"] and not n.get("w")
                 and sum(bool(nos[v]["a"]) for v in vizinhos.get(i, ()) if v in nos) == 1)
    guia.seguir(minha, guia.trazer(minha, guia_leitura.ler_codigo(_codigo(minha.read_text(encoding="utf-8")))))
    raiz = ET.fromstring(minha.read_text(encoding="utf-8"))
    for spec in raiz.findall("Tree/Spec"):
        spec.set("nodes", ",".join(x for x in spec.get("nodes").split(",") if x != str(ponta)))
    minha.write_text(ET.tostring(raiz, encoding="unicode"), encoding="utf-8")

    g = guia.montar(minha)
    tem = g["etapas"][0]["tem"]["passivas"]
    assert tem[1] - tem[0] == 1
    medicao = guia._Medicao(minha, guia._guia(minha), 0, None)
    assert medicao.caminho_ate(ponta) == [ponta]
    with pytest.raises(GuiaInvalido):
        guia.marcar(minha, 0, [999999])
    guia.marcar(minha, 0, [ponta])
    tem = guia.montar(minha)["etapas"][0]["tem"]["passivas"]
    assert tem[0] == tem[1]
    arvore.desfazer(minha)
    assert guia.montar(minha)["etapas"][0]["tem"]["passivas"][0] == tem[0] - 1


@com_motor
def test_ponto_de_set_de_armas_fica_no_set(minha):
    livre = next(p for p in motor.proximos_pontos(minha, 5) if p["pontos"] <= 3)
    arvore.marcar_caminho(minha, livre["caminho"], dict.fromkeys(livre["caminho"], 2))
    a = arvore.com_marcas(minha)
    assert {n["id"] for n in a["nos"] if n.get("w") == 2} >= set(livre["caminho"])
    arvore.desfazer(minha)
    assert "sets" not in arvore._estado(minha) or not arvore._estado(minha)["sets"]


@com_motor
def test_feito_e_esquecer(minha):
    guia.seguir(minha, guia.trazer(minha, guia_leitura.ler_codigo(_codigo(minha.read_text(encoding="utf-8")))))
    guia.feito(minha, "item:Belt:1", True)
    assert guia.montar(minha)["feitos"] == ["item:Belt:1"]
    guia.feito(minha, "item:Belt:1", False)
    assert guia.montar(minha)["feitos"] == []
    guia.feito(minha, "item:Belt:1", True)
    id_ = guia.montar(minha)["id"]
    guia.seguir(minha, None)
    assert guia.montar(minha) is None
    guia.seguir(minha, id_)
    assert guia.montar(minha)["feitos"] == ["item:Belt:1"]  # parar e voltar não perde o que foi feito


@com_motor
def test_renomear_fica_mesmo_trazendo_de_novo(minha):
    lido = guia_leitura.ler_codigo(_codigo(minha.read_text(encoding="utf-8")))
    id_ = guia.trazer(minha, lido)
    guia.seguir(minha, id_)
    original = guia.montar(minha)["titulo"]
    guia.renomear(id_, "  Meu   veneno ")
    assert guia.trazer(minha, lido) == id_
    assert (guia.montar(minha)["titulo"], guia.listar()["builds"][0]["original"]) == ("Meu veneno", original)
    guia.renomear(id_, "")
    assert guia.listar()["builds"][0]["titulo"] == original
    with pytest.raises(GuiaInvalido):
        guia.renomear("nada", "x")


def test_item_com_modrange_antes_do_texto():
    # o Mobalytics e o PoB2 novo põem <ModRange> antes do texto do item
    g = guia_leitura.ler_codigo(_codigo(XML.replace('<Item id="1">Rarity: RARE', '<Item id="1"><ModRange id="1" range="0.5" />\n\t\t\tRarity: RARE')))
    assert g["etapas"][1]["itens"]["Ring 1"]["mods"] == ["+40 to maximum Life"]


def test_peca_rara_do_guia_procura_por_mods_obrigatorios():
    item = {"base": "Sapphire Ring", "implicitos": [], "mods": [
        "+40 to maximum Life", "Adds 10 to 20 Cold damage to Attacks", "35% reduced Attribute Requirements", "+30% to Fire Resistance"]}
    lista = guia._procurar(item, {"+30% to Fire Resistance": (0.0, 9.0)})
    # o que mais rende vem primeiro; "reduced", que o site guarda ao contrário, fica fora
    assert [m["minimo"] for m in lista] == [25, 34, 12]
    link = guia.link_da_peca("Ring 1", item["base"], {m["id"]: m["minimo"] for m in lista[:2]}, 40, 5, "divine")
    q = json.loads(parse_qs(urlparse(link).query)["q"][0])["query"]
    assert [(g["type"], [f["value"] for f in g["filters"]]) for g in q["stats"]] == [("and", [{"min": 25}, {"min": 34}])]
    f = q["filters"]
    assert f["type_filters"]["filters"]["category"] == {"option": "accessory.ring"}
    assert (f["req_filters"]["filters"]["lvl"], f["trade_filters"]["filters"]["price"]) == ({"max": 40}, {"max": 5, "option": "divine"})
    assert guia.link_da_peca("Ring 1", "Base que não existe", {}, None, None, "qualquer") is None
    assert guia._procurar({"unico": "Mageblood"}) == []
