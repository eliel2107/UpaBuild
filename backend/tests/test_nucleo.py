import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from app import diagnostico, mods, pob, registro, trade

XML = """<?xml version="1.0" encoding="UTF-8"?>
<PathOfBuilding2>
<Build ascendClassName="Master-at-Arms" className="Duelist" level="59" mainSocketGroup="1">
  <PlayerStat stat="FireResist" value="-10"/>
  <PlayerStat stat="ColdResist" value="75"/>
  <PlayerStat stat="LightningResist" value="60"/>
  <PlayerStat stat="ChaosResist" value="0"/>
  <PlayerStat stat="Str" value="80"/><PlayerStat stat="ReqStr" value="95"/>
  <PlayerStat stat="Dex" value="70"/><PlayerStat stat="ReqDex" value="57"/>
  <PlayerStat stat="Int" value="20"/><PlayerStat stat="ReqInt" value="10"/>
  <PlayerStat stat="Spirit" value="100"/><PlayerStat stat="SpiritUnreserved" value="-30"/>
</Build>
<Items activeItemSet="1">
  <Item id="1">
    Rarity: RARE
Rapture Span
Wrapped Sandals
Energy Shield: 69
Unique ID: abc
Item Level: 60
Quality: 0
LevelReq: 12
Implicits: 0
+43% to Fire Resistance
{range:0.5}+7% to Lightning Resistance
    <ModRange id="1" range="0.5"/>
  </Item>
  <Item id="2">
    Rarity: MAGIC
Glinting Lazuli Ring of Talent
Item Level: 17
Implicits: 1
+24 to maximum Mana
12% increased Cast Speed
  </Item>
  <ItemSet id="1" title="Default">
    <Slot itemId="1" name="Boots"/>
    <Slot itemId="2" name="Ring 1"/>
    <Slot itemId="0" name="Helmet"/>
  </ItemSet>
</Items>
<Skills activeSkillSet="1"><SkillSet id="1">
  <Skill enabled="true"><Gem nameSpec="Cyclone" level="12" gemId="Metadata/Items/Gems/SkillGemCyclone" enabled="true"/>
  <Gem nameSpec="Zenith I" level="1" gemId="Metadata/Items/Gem/SupportGemZenith" enabled="true"/></Skill>
</SkillSet></Skills>
</PathOfBuilding2>
"""


@pytest.fixture
def build(tmp_path: Path) -> pob.Build:
    arq = tmp_path / "Espadachim.xml"
    arq.write_text(XML, encoding="utf-8")
    return pob.ler_build(arq)


def test_le_build(build):
    assert (build.classe, build.ascensao, build.nivel) == ("Duelist", "Master-at-Arms", 59)
    botas = build.slots["Boots"]
    assert botas.nome == "Rapture Span" and botas.base == "Wrapped Sandals"
    assert botas.mods == ["+43% to Fire Resistance", "+7% to Lightning Resistance"]
    anel = build.slots["Ring 1"]
    assert anel.implicitos == ["+24 to maximum Mana"] and anel.mods == ["12% increased Cast Speed"]
    assert build.slots["Helmet"] is None
    assert [g.suporte for g in build.skills[0].gemas] == [False, True]


def test_nao_le_settings(tmp_path):
    arq = tmp_path / "Settings.xml"
    arq.write_text(XML, encoding="utf-8")
    with pytest.raises(PermissionError):
        pob.ler_build(arq)
    assert pob.listar_builds(tmp_path) == []


def test_tier_t1_e_o_melhor():
    rec = mods.base().reconhecer("+43% to Fire Resistance", {"boots", "armour"}, 85)
    assert rec.tier == 1 and rec.mod.hash_trade == "3372524247"
    fraco = mods.base().reconhecer("+7% to Fire Resistance", {"boots", "armour"}, 85)
    assert fraco.tier == fraco.total_tiers and fraco.qualidade < 0.2


def test_problemas(build):
    ids = [p.id for p in diagnostico.problemas(build)]
    assert "res-fogo" in ids and "res-raio" in ids and "res-gelo" not in ids
    assert "attr-str" in ids and "attr-dex" not in ids
    assert "spirit" in ids and "botas-velocidade" in ids
    assert ids.index("res-fogo") < ids.index("botas-velocidade")


def test_slot_mais_fraco_e_o_vazio(build):
    slots = diagnostico.avaliar_slots(build)
    assert diagnostico.mais_fraco(slots).item is None  # slot vazio é sempre o pior
    botas = next(s for s in slots if s.slot == "Boots")
    assert botas.afixos_livres == 4 and 0 < botas.nota < 40


def test_busca_de_upgrade(build):
    slots = diagnostico.avaliar_slots(build)
    elmo = next(s for s in slots if s.slot == "Helmet")
    busca = trade.montar_busca(build, elmo, "Conquerors of Wraeclast")
    assert busca.url.startswith("https://www.pathofexile.com/trade2/search/poe2/Conquerors%20of%20Wraeclast?q=")
    q = json.loads(parse_qs(urlparse(busca.url).query)["q"][0])
    filtros = q["query"]["stats"][0]["filters"]
    ids = [f["id"] for f in filtros]
    assert ids[0] == "explicit.stat_3372524247"  # fogo é a maior falta
    assert all(i.startswith("explicit.stat_") for i in ids) and len(ids) == 3
    assert q["query"]["filters"]["type_filters"]["filters"]["category"]["option"] == "armour.helmet"
    assert q["query"]["filters"]["req_filters"]["filters"]["lvl"]["max"] == 59
    arma = diagnostico.SlotAvaliado("Weapon 1", "Arma", None, {"weapon"}, None, 0, "")
    assert trade.montar_busca(build, arma).url is None


LOG = """2026/12/17 10:00:00 1 aa [DEBUG Client 1] Generating level 9 area "G1_2" with seed 1
2026/12/18 15:19:00 ***** LOG FILE OPENING *****
2026/12/18 15:19:38 2 aa [DEBUG Client 1] Generating level 60 area "G5_town" with seed 1
2026/12/18 15:21:10 3 aa [DEBUG Client 1] Generating level 54 area "G1_town" with seed 4
2026/12/18 15:28:21 4 aa [INFO Client 1] : Espadachim (Mestre de Armas) chegou ao nível 57
2026/12/18 15:29:00 5 aa [INFO Client 1] : Fulano: Espadachim (Mestre de Armas) chegou ao nível 99
2026/12/18 15:30:00 6 aa [INFO Client 1] : Espadachim morreu.
2026/12/18 15:30:30 7 aa [INFO Client 1] : Outro morreu.
2026/12/18 15:31:10 8 aa [INFO Client 1] : #Global Espadachim: morreu.
""".splitlines()


def test_log():
    r = registro.resumir_linhas(LOG)
    assert (r.personagem.nome, r.personagem.classe, r.personagem.nivel) == ("Espadachim", "Mestre de Armas", 57)
    assert r.sessao.mortes == 1 and r.sessao.niveis_ganhos == 1
    v1, v2 = r.sessao.visitas  # a visita do dia 17 é de outra sessão
    assert r.sessao.inicio.day == 18 and not r.sessao.encerrada
    # os dados do PoB2 0.26.0 já trazem o nome das áreas do ato 5
    assert v1.nome == "The Hideaway" and v1.nome_conhecido and v1.cidade
    assert v2.nome_conhecido and v1.fim == v2.inicio


def test_log_lido_aos_poucos(tmp_path):
    """Ler o arquivo conforme ele cresce tem de dar o mesmo que ler tudo de uma vez."""
    arq = tmp_path / "Client.txt"
    dados = ("\n".join(LOG) + "\n").encode("utf-8")
    inteiro = registro.resumir_linhas(LOG)
    for corte in range(0, len(dados), 97):  # corta em pontos quaisquer, inclusive no meio de uma linha
        arq.write_bytes(dados[:corte])
        registro.resumir(arq)
    arq.write_bytes(dados)
    r = registro.resumir(arq)
    assert r.personagem == inteiro.personagem and r.sessao == inteiro.sessao
    arq.write_bytes(dados[: len(dados) // 3])  # o jogo recomeçou o arquivo
    assert registro.resumir(arq).sessao == registro.resumir_linhas(dados[: len(dados) // 3].decode("utf-8", "ignore").rsplit("\n", 1)[0].splitlines()).sessao


def test_mod_que_so_sai_nos_tiers_altos_e_media_dos_mods_de_dano():
    from app import busca, mods
    bd = mods.base()
    espada = {"default", "sword", "two_hand_weapon", "twohand", "weapon"}
    niveis = bd.familias["GlobalMeleeSkillGemLevelTwoHandWeapon"]
    assert not niveis[0].sai_em(espada) and niveis[1].sai_em(espada)
    assert not any(m.sai_em(espada) for m in bd.familias["GlobalMeleeSkillGemLevelWeapon"])  # arma de uma mão
    raio = bd.familias["LocalAddedLightningDamageTwoHand"][0]
    texto, valor = busca._linha_de_teste(raio)
    de, ate = [float(n) for n in mods.numeros(texto)]
    assert valor == (de + ate) / 2


def test_moeda_e_teto_de_preco_no_link():
    from app import busca

    def preco(*escolha):
        link = busca.link_com_preco({"query": {"filters": {}}}, *escolha)
        filtros = json.loads(parse_qs(urlparse(link).query)["q"][0])["query"]["filters"]
        return filtros.get("trade_filters", {}).get("filters", {}).get("price")

    assert preco(None, "chaos") == {"option": "chaos"}
    assert preco(5, "divine") == {"max": 5, "option": "divine"}
    assert preco(100, "qualquer") == {"max": 100}
    assert preco(None, "qualquer") is None and preco(None, "inventada") is None
