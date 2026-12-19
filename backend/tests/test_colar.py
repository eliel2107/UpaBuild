"""Item copiado do jogo em português: vira o texto em inglês que o PoB2 lê."""
import pytest

from app import colar

ESPADA = """Classe do Item: Espadas de Duas Mãos
Raridade: Raro
Grim Impaler
Espada Longa Pavorosa
--------
Qualidade: +20% (augmented)
Dano Físico: 189-391 (augmented)
--------
Requer: Nível 61, 60 (augmented) For, 42 (augmented) Des
--------
Encaixes: S S
--------
Nível do Item: 75
--------
Dano físico aumentado em 36% (rune)
--------
Intimida inimigos em sua presença ao matar (implicit)
--------
Dano físico aumentado em 155%
+134 de precisão
Uma linha que ninguém conhece
+3 ao nível de todas as habilidades de ataque (desecrated)
--------
Corrompido"""


def test_item_em_portugues():
    item = colar.ler(ESPADA)
    texto = item.montar()
    for linha in ("Rarity: Rare", "Dread Longsword", "Quality: +20%", "Requires: Level 61, 60 Str, 42 Dex", "Item Level: 75",
                  "36% increased Physical Damage (rune)", "155% increased Physical Damage", "+134 to Accuracy Rating",
                  "+3 to Level of all Attack Skills (desecrated)", "Corrupted"):
        assert linha in texto.split("\n"), linha
    assert item.nao_lidas == ["Uma linha que ninguém conhece"]
    assert "155%" not in item.montar(sem=[m.original for m in item.mods].index("Dano físico aumentado em 155%"))


def test_slot_vem_da_peca():
    assert colar.ler(ESPADA).slot("Boots") == "Weapon 1"
    anel = colar.ler("Raridade: Raro\nX\nAnel de Ouro\n--------\nNível do Item: 60\n--------\n+35% à resistência a dano de fogo")
    assert anel.slot("Ring 2") == "Ring 2" and anel.slot("Helmet") == "Ring 1"
    assert anel.mods[0].ingles == "+35% to Fire Resistance"


def test_copia_detalhada_e_mod_reduzido():
    item = colar.ler("Raridade: Mágico\nEspada Longa Pavorosa do Teste\n--------\nNível do Item: 60\n--------\n"
                     '{ Modificador de Prefixo "Cruel" (Nível: 3) — Dano, Físico }\nDano físico aumentado em 155(150-169)%\n'
                     "(Explicação de uma palavra)\nRequisitos de atributo reduzidos em 20%\nUma linha que ninguém conhece")
    assert item.base == "Dread Longsword" and item.raridade == "Magic"
    assert item.mods[0].ingles == "155% increased Physical Damage"
    assert item.mods[1].ingles == "20% reduced Attribute Requirements"
    assert item.nao_lidas == ["Uma linha que ninguém conhece"]  # não vira implícito da base


def test_ingles_do_jogo_e_texto_do_pob2():
    item = colar.ler("Item Class: Boots\nRarity: Rare\nX\nWrapped Sandals\n--------\nItem Level: 60\n--------\n+35% to Fire Resistance")
    assert item.slot("Weapon 1") == "Boots" and item.mods[0].ingles == "+35% to Fire Resistance"
    assert colar.ler("Rarity: RARE\nX\nWrapped Sandals\nItem Level: 60\n+35% to Fire Resistance") is None


@pytest.mark.parametrize("texto", ["qualquer coisa", "Raridade: Moeda\nOrbe Exaltado"])
def test_texto_que_nao_e_item(texto):
    with pytest.raises(colar.NaoEntendi):
        colar.ler(texto)


def test_so_os_mods():
    anel = ("Prismatic Ring", ["+8% to all Elemental Resistances"])
    mods = "Adds 10 to 15 Fire damage to Attacks\n+44 to Accuracy Rating\n+7% à resistência a dano de fogo"
    item = colar.ler(mods, anel)
    assert item.so_mods and item.base == "Prismatic Ring" and item.slot("Ring 2") == "Ring 2"
    assert [m.ingles for m in item.mods] == [*anel[1], "Adds 10 to 15 Fire damage to Attacks", "+44 to Accuracy Rating", "+7% to Fire Resistance"]
    assert item.nao_lidas == []
    for texto, peca in ((mods, None), ("qualquer coisa", anel)):
        with pytest.raises(colar.NaoEntendi):
            colar.ler(texto, peca)


def test_texto_do_site_de_trade_sem_nome_da_base():
    item = colar.ler("Gloves\nEnergy Shield: 34\nItem Level: 51\nRequires: Level 45, 56 Int\nAdds 4 to 5 Physical Damage to Attacks\n"
                     "Adds 10 to 15 Fire damage to Attacks\n+44 to Accuracy Rating\n+7% to Fire Resistance\nSum: 17.76", ("Prismatic Ring", []))
    b = colar._bases()[item.base]
    assert item.base_deduzida and b["type"] == "Gloves" and b["req"] == {"level": 45, "int": 56}
    assert item.slot("Ring 1") == "Gloves" and item.requisitos() == {"Level": 45, "Int": 56}
    assert len(item.mods) == 4 and item.nao_lidas == []


def test_texto_selecionado_no_site_de_trade():
    item = colar.ler("Havoc Impaler\nChieftain Sword\nTwo Hand Sword\nPhysical Damage: 89-165\nAttacks per Second: 1.25\nItem Level: 56\n"
                     "Requires: Level 47, 54 Str, 39 Dex\n129% increased Physical Damage\nP4\nAdds 39 to 62 Fire Damage\nP5\n"
                     "+2 to Level of all Melee Skills\nS4\nSum: 215.4\n~b/o 2 exalted\nDPS253.75\nPhysical DPS190.63")
    assert item.base == "Chieftain Sword" and item.slot("Boots") == "Weapon 1" and item.nao_lidas == []
    assert [m.ingles for m in item.mods] == ["129% increased Physical Damage", "Adds 39 to 62 Fire Damage", "+2 to Level of all Melee Skills"]
