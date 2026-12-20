"""Avaliar item: veredito, preço de único, lista de venda, atalho e skill que mede o dano."""
import json
import os
import time

import pytest

from app import arvore, avaliar, avulsos, colar, config, economia, pob, principal, venda
from app import atalho as modulo_do_atalho
from app.motor import motor

BUILD = config.PASTA_BUILDS / os.environ.get("POE2CC_BUILD_TESTE", "teste.xml")
com_motor = pytest.mark.skipif(not (motor.instalado() and BUILD.is_file()), reason="precisa de motor/pob2 e da build de exemplo")

HOJE = {"CombinedDPS": 1000, "TotalEHP": 10000, "FireResist": 75, "ColdResist": 60, "LightningResist": 75}


def _v(falta=None, **muda):
    return avaliar.veredito(HOJE, {**HOJE, **muda}, falta)


def test_veredito_da_build():
    assert _v(CombinedDPS=1030)["id"] == "usa"
    assert _v(CombinedDPS=1029)["id"] == "igual"
    assert _v(TotalEHP=9710)["id"] == "igual"
    assert _v(TotalEHP=9700)["id"] == "deixa"
    caiu = _v(CombinedDPS=1100, LightningResist=67)
    assert caiu["id"] == "arruma" and caiu["caem"] == ["LightningResist"]
    # gelo já estava abaixo do limite e não piorou: não é culpa deste item
    assert _v(CombinedDPS=1100, ColdResist=60)["id"] == "usa"
    assert _v(CombinedDPS=1100, falta=[{"atributo": "Str"}])["id"] == "arruma"


def test_sem_dano_na_build_nao_divide_por_zero():
    assert avaliar.veredito({**HOJE, "CombinedDPS": 0}, HOJE)["dano"] == 0


def _preco(exalted, fraco=False):
    return {"exalted": exalted, "fraco": fraco}


def test_usar_vem_antes_de_vender():
    assert avaliar.decidir("deixa", _preco(900, fraco=True), "Unique", 5) == "ver_preco"  # preço sem lastro não vira "Vende"
    assert avaliar.decidir("usa", _preco(900), "Unique", 5) == "usa"
    assert avaliar.decidir("deixa", _preco(5), "Unique", 5) == "vende"
    assert avaliar.decidir("igual", _preco(4.9), "Unique", 5) == "deixa"
    assert avaliar.decidir("deixa", None, "Rare", 5) == "ver_preco"
    assert avaliar.decidir("deixa", None, "Magic", 5) == "deixa"


def _arquivo(**listas):
    """O arquivo de preços da liga "L", já lido."""
    return {"L": economia._Precos(conferido=time.time(), dados={
        "versao": 1, "gerado_em": 1_700_000_000, "exalted_por_divine": 300.0, "listas": listas})}


@pytest.fixture
def precos(monkeypatch):
    linhas = [
        {"name": "Hoghunt", "baseType": "Felled Greatclub", "primaryValue": 0.01, "listingCount": 900},
        {"name": "Hoghunt", "baseType": "Runeforged Felled Greatclub", "primaryValue": 2.0, "listingCount": 12},
    ]
    monkeypatch.setattr(economia, "_cache", _arquivo(UniqueWeapons={"lines": linhas}))


def test_preco_do_unico_separa_as_bases(precos):
    assert economia.preco_do_unico("Hoghunt", "Felled Greatclub", "L")[0]["exalted"] == 3
    assert economia.preco_do_unico("Hoghunt", "Runeforged Felled Greatclub", "L")[0]["exalted"] == 600
    preco, motivo = economia.preco_do_unico("Hoghunt", "Outra", "L")
    assert preco is None and "outra base" in motivo
    preco, motivo = economia.preco_do_unico("Não existe", "Outra", "L")
    assert preco is None and "não tem preço" in motivo


def test_lista_de_venda(tmp_path, monkeypatch):
    monkeypatch.setattr(venda, "ESTADO", tmp_path / "x" / "venda.json")
    assert venda.listar() == []
    venda.por({"titulo": "A", "preco": 2})
    dois = venda.por({"titulo": "B", "preco": 3})
    assert [i["titulo"] for i in dois] == ["A", "B"]
    assert [i["titulo"] for i in venda.tirar(dois[0]["id"])] == ["B"] == [i["titulo"] for i in venda.listar()]


def test_atalho_descarta_o_que_nao_e_item(tmp_path, monkeypatch):
    monkeypatch.setattr(modulo_do_atalho, "ESTADO", tmp_path / "atalho.json")
    a = modulo_do_atalho.Atalho()
    assert a.estado()["ligado"] and a.estado()["tecla"] == "Ctrl+D"
    a.receber("minha senha secreta")
    assert a.numero == 1 and a.toque == {"texto": None}
    a.receber("Classe do Item: Cintos\r\nRaridade: Raro\r\nX")
    assert a.numero == 2 and a.toque["texto"].startswith("Classe do Item")
    a.receber("Item Class: Belts\n" + "x" * 5000)
    assert a.toque == {"texto": None}
    a.configurar(False, "F8")
    assert modulo_do_atalho.Atalho().estado()["tecla"] == "F8"
    with pytest.raises(ValueError):
        a.configurar(True, "Ctrl+C")


def test_copiar_com_a_tela_aberta(tmp_path, monkeypatch):
    monkeypatch.setattr(modulo_do_atalho, "ESTADO", tmp_path / "atalho.json")
    c = modulo_do_atalho._Copias()
    assert not c.nova(True, 5)  # já estava copiado antes de o jogo vir para a frente
    assert not c.nova(True, 7)  # ainda mudando
    assert c.nova(True, 7) and not c.nova(True, 7)  # uma leitura por cópia
    assert not c.nova(False, 0) and not c.nova(True, 9) and not c.nova(True, 9)  # copiou fora do jogo: não conta
    a = modulo_do_atalho.Atalho()
    a.copiou("minha senha secreta")
    assert a.numero == 0 and a.toque is None
    a.copiou("Classe do Item: Cintos\r\nRaridade: Raro")
    assert a.numero == 1
    a.configurar(True, "Ctrl+D", direto=False)
    assert modulo_do_atalho.Atalho().estado()["direto"] is False


@pytest.fixture
def estado(tmp_path, monkeypatch):
    monkeypatch.setattr(arvore, "ESTADO", tmp_path / "arvore.json")
    monkeypatch.setattr(principal, "ESTADO", tmp_path / "principal.json")


ANEL = """Item Class: Rings
Rarity: Rare
Teste
Ruby Ring
--------
Item Level: 80
--------
+25% to Fire Resistance (implicit)
--------
+90 to maximum Life
+40% to Cold Resistance"""


@com_motor
def test_anel_e_testado_nos_dois_dedos(estado):
    r = avaliar.avaliar(BUILD, ANEL)
    s = r["simulacao"]
    outro = avaliar.simular(BUILD, "Ring 2" if s["slot"] == "Ring 1" else "Ring 1", ANEL)
    assert s["veredito"]["soma"] >= outro["veredito"]["soma"]
    assert r["preco"] is None and r["decisao"] in ("usa", "arruma", "ver_preco")
    assert len(s["por_mod"]) == 3 and "_r" not in s


@com_motor
def test_joia_tem_so_preco(estado):
    r = avaliar.avaliar(BUILD, "Item Class: Jewels\nRarity: Rare\nX\nRuby\n--------\nItem Level: 80\n--------\n10% increased Fire Damage")
    assert r["simulacao"] is None and r["decisao"] == "ver_preco"


@com_motor
def test_texto_de_outra_coisa():
    with pytest.raises(colar.NaoEntendi):
        avaliar.avaliar(BUILD, "oi, tudo bem?")


@com_motor
def test_escolher_a_skill_muda_o_dano(estado):
    antes, skills = motor.base(BUILD), motor.skills(BUILD)["skills"]
    outra = next(s for s in skills if not s["principal"] and s["dano"] > 0 and abs(s["dano"] - antes["CombinedDPS"]) > 1)
    nome = motor.nome_da_skill(BUILD, outra["grupo"])
    principal.escolher(BUILD, outra["grupo"], nome)
    assert motor.base(BUILD)["CombinedDPS"] == pytest.approx(outra["dano"], rel=0.01)
    # a posição mudou depois de reimportar: acha pelo nome
    principal.escolher(BUILD, 99, nome)
    assert motor.base(BUILD)["CombinedDPS"] == pytest.approx(outra["dano"], rel=0.01)
    # a skill saiu da build: volta para a que ela já usava
    principal.escolher(BUILD, 1, "Skill que não existe")
    assert motor.base(BUILD)["CombinedDPS"] == pytest.approx(antes["CombinedDPS"], rel=0.01)
    assert pob.ler_build(BUILD).nivel  # o arquivo continua como estava


def _consulta(link):
    from urllib.parse import parse_qs, urlparse
    assert link.startswith("https://www.pathofexile.com/trade2/search/poe2/")
    return json.loads(parse_qs(urlparse(link).query)["q"][0])["query"]


def test_busca_de_parecidos():
    unico = _consulta(avaliar.link_parecidos(colar.ler("Item Class: Belts\nRarity: Unique\nMageblood\nUtility Belt\n--------\n+45 to Dexterity")))
    assert (unico["name"], unico["type"]) == ("Mageblood", "Utility Belt")
    raro = _consulta(avaliar.link_parecidos(colar.ler(
        "Item Class: Belts\nRarity: Rare\nDread Cord\nPlate Belt\n--------\n+100 to maximum Life\n+40% to Fire Resistance\n+20 to Strength")))
    assert raro["filters"]["type_filters"]["filters"]["category"] == {"option": "accessory.belt"}
    grupo = raro["stats"][0]
    assert grupo["type"] == "count" and grupo["value"] == {"min": 2}
    assert sorted(f["value"]["min"] for f in grupo["filters"]) == [17, 34, 85]
    assert all(f["id"].startswith("explicit.stat_") for f in grupo["filters"])


@pytest.mark.parametrize(("texto", "nome", "raridade", "quantidade"), [
    ("Item Class: Stackable Currency\nRarity: Currency\nExalted Orb\n--------\nStack Size: 1,200/20\n--------\nx", "Exalted Orb", "NORMAL", 1200),
    ("Classe do Item: Moedas\r\nRaridade: Moeda\r\nOrbe Divino\r\n--------\r\nTamanho da Pilha: 3/10", "Divine Orb", "NORMAL", 3),
    ("Item Class: Gems\nRarity: Currency\nUncut Skill Gem\n--------\nLevel: 19", "Uncut Skill Gem (Level 19)", "NORMAL", 1),
    ("Item Class: Gems\nRarity: Currency\nGema de Habilidade Bruta (Nível 19)\n--------\nx", "Uncut Skill Gem (Level 19)", "NORMAL", 1),
    ("Item Class: Waystones\nRarity: Rare\nAlgo Estranho\nWaystone (Tier 15)\n--------\nx", "Waystone (Tier 15)", "RARE", 1),
    ("Item Class: Tablet\nRarity: Magic\nBrimming Delirium Tablet of Foo\n--------\nx", "Delirium Tablet", "MAGIC", 1),
    ("Item Class: Tablet\nRarity: Unique\nThe Grand Project\nIrradiated Tablet\n--------\nx", "The Grand Project", "UNIQUE", 1),
])
def test_item_que_nao_se_equipa(texto, nome, raridade, quantidade):
    a = avulsos.ler(texto)
    assert (a.nome, a.raridade, a.quantidade) == (nome, raridade, quantidade)


def test_equipamento_nao_vira_avulso():
    assert avulsos.ler("Item Class: Belts\nRarity: Rare\nDread Cord\nPlate Belt\n--------\n+100 to maximum Life") is None
    assert avulsos.ler("+100 to maximum Life") is None


def test_preco_da_pilha(monkeypatch):
    monkeypatch.setattr(economia, "_cache", _arquivo(
        Runes={"items": [{"id": "r", "name": "Adept Rune"}], "lines": [{"id": "r", "primaryValue": 0.01, "volumePrimaryValue": 0.4}]},
        PrecursorTablets={"lines": [{"baseType": "Delirium Tablet", "variant": "Magic", "primaryValue": 0.02, "listingCount": 9}]}))
    preco = economia.preco_avulso("Adept Rune", "NORMAL", 4, "L")[0]
    assert (preco["cada"], preco["exalted"], preco["fraco"]) == (3, 12, True)
    assert economia.preco_avulso("Delirium Tablet", "MAGIC", 1, "L")[0]["exalted"] == 6
    assert economia.preco_avulso("Delirium Tablet", "RARE", 1, "L")[0] is None


def test_azul_que_pode_valer():
    forte = colar.ler("Item Class: Belts\nRarity: Magic\nX Utility Belt of Y\n--------\nItem Level: 82\n--------\n+45% to Fire Resistance")
    textos, fortes, nivel = avaliar.sinais(forte)
    assert len(textos) == len(fortes) == 1 and nivel is None
    consulta = _consulta(avaliar.link_parecidos(forte, fortes, nivel))
    assert consulta["type"] == "Utility Belt" and consulta["stats"][0]["filters"][0]["value"] == {"min": 38}
    fraco = colar.ler("Item Class: Belts\nRarity: Magic\nX Rawhide Belt of Y\n--------\nItem Level: 10\n--------\n+8% to Fire Resistance")
    assert avaliar.sinais(fraco)[0] == []
    base = colar.ler("Item Class: Body Armours\nRarity: Normal\nWarlord Cuirass\n--------\nItem Level: 82")
    assert avaliar.sinais(base)[2] == 82
    assert avaliar.decidir("deixa", None, "Magic", 5, True) == "ver_preco"
