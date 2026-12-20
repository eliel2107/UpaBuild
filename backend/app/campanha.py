"""Bônus permanentes da campanha: quais o jogador já pegou, onde ficam os outros e como pegar.

O site do jogo devolve o personagem sem essas recompensas, e aí resistência, vida e espírito saem mais
baixos do que no jogo. O jogador marca o que já pegou; a marcação fica em estado/campanha.json, por
personagem, e entra na build importada como um bloco de mods do PoB2, refeito a cada importação.

A lista segue o jogo atual (conferida no poe2db.tw): a do PoB2 ainda cita missões que mudaram de lugar.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import arvore, config, pob
from .motor import motor
from .idioma import t

ESTADO = config.ESTADO / "campanha.json"


def _op(texto: str, *mods: str, **res: int) -> dict:
    return {"texto": texto, "mods": mods, "res": res}


def _r(id: str, ato: int, area: str, nivel: int, como: str, *opcoes: dict) -> dict:
    return {"id": id, "ato": ato, "area": area, "nivel": nivel, "como": como, "opcoes": opcoes}


# ato 7 = depois da campanha
RECOMPENSAS = (
    _r("beira", 1, "Clearfell", 2, "Mate Beira da Matilha Podre e use a Cabeça do Lobo Invernal que cai.",
       _op("+10% de resistência a gelo", "+10% to Cold Resistance", ColdResist=10)),
    _r("rei-nas-brumas", 1, "Freythorn", 11, "Mate O Rei nas Brumas e use o Crânio Gema-flor.",
       _op("+30 de espírito", "+30 to Spirit")),
    _r("candelario", 1, "Mansão de Ogham", 15, "Mate Candelário, o Ritual Vivo, e use a Essência de Candelário.",
       _op("+20 de vida máxima", "+20 to maximum Life")),
    _r("medalhao", 2, "Vale dos Titãs", 22,
       "Ache a Relíquia do Clã Kabala (em Keth) e a Relíquia do Clã do Sol (em Os Fossos de Ossos) e leve ao altar do Medalhão. Você escolhe um bônus.",
       _op("+1 espaço de patuá e 30% mais cargas de patuá", "30% increased Charm Charges Gained", "+1 Charm Slot"),
       _op("+1 espaço de patuá e 30% mais duração de patuá", "30% increased Charm Effect Duration", "+1 Charm Slot")),
    _r("garukhan", 2, "As Torres de Deshar", 30, "Ache o santuário das Irmãs de Garukhan e clique nele. Não precisa matar chefe.",
       _op("+10% de resistência a raio", "+10% to Lightning Resistance", LightningResist=10)),
    _r("tonico", 3, "As Criptas Venenosas", 35, "Ache o veneno na toca da Sacerdotisa-serpente e entregue para Servi. Você escolhe um tônico.",
       _op("25% mais limite de atordoamento", "25% increased Stun Threshold"),
       _op("30% mais limite de afecções elementais", "30% increased Elemental Ailment Threshold"),
       _op("25% mais regeneração de mana", "25% increased Mana Regeneration Rate")),
    _r("bocarra", 3, "Maquinário de Jiquani", 37, "Mate Bocarra Negra, o Remanescente, e use O Núcleo Flamejante.",
       _op("+10% de resistência a fogo", "+10% to Fire Resistance", FireResist=10)),
    _r("ignagduk", 3, "O Charco Azak", 40, "Mate Ignagduk, a Bruxa do Pântano, e use o Crânio Gema-podre.",
       _op("+30 de espírito", "+30 to Spirit")),
    _r("grande-branco", 4, "Ilha Whakapanu", 46, "Cace O Grande Branco, no Poço do Tubarão. Você escolhe uma lição.",
       _op("30% mais armadura, evasão e escudo de energia", "30% increased Global Armour, Evasion and Energy Shield"),
       _op("+15% da armadura vale para dano elemental, deflexão e recarga de escudo", "+15% of Armour also applies to Elemental Damage",
           "Gain Deflection Rating equal to 12% of Evasion Rating", "12% faster start of Energy Shield Recharge")),
    _r("navali", 4, "Olho de Hinekora", 46, "Fale com Navali, no Refúgio de Navali.",
       _op("5% mais mana máxima", "5% increased maximum Mana")),
    _r("justica", 4, "Prisão Abandonada", 46, "Ache a Deusa da Justiça, na Capela. Você escolhe um bônus.",
       _op("30% mais vida recuperada de frascos", "30% increased Life Recovery from Flasks"),
       _op("30% mais mana recuperada de frascos", "30% increased Mana Recovery from Flasks")),
    _r("ngamahu", 4, "Salão dos Mortos", 47, "Complete a provação de Ngamahu. Você escolhe uma tatuagem.",
       _op("+5% de resistência a fogo", "+5% to Fire Resistance", FireResist=5), _op("+5 de Força", "+5 to Strength")),
    _r("tasalio", 4, "Salão dos Mortos", 47, "Complete a provação de Tasalio. Você escolhe uma tatuagem.",
       _op("+5% de resistência a gelo", "+5% to Cold Resistance", ColdResist=5), _op("+5 de Inteligência", "+5 to Intelligence")),
    _r("tawhoa", 4, "Salão dos Mortos", 47, "Complete a provação de Tawhoa. Você escolhe uma tatuagem.",
       _op("+5% de resistência a raio", "+5% to Lightning Resistance", LightningResist=5), _op("+5 de Destreza", "+5 to Dexterity")),
    _r("cisternas", 5, "As Cisternas", 55, "Desobstrua a Roda d'Água e beba o Frasco Misterioso.",
       _op("5% mais vida máxima", "5% increased maximum Life")),
    _r("cripta", 5, "Cripta Infestada", 58, "Mate o Coração da Praga, no Núcleo Empestado, e use o Crânio Incrustado de Gemas.",
       _op("+40 de espírito", "+40 to Spirit")),
    _r("vorana", 7, "Expedição", 65, "Complete encontros com Remanescentes de Expedição até ganhar a Dádiva de Vorana e use-a.",
       _op("+5% a todas as resistências elementais", "+5% to all Elemental Resistances", FireResist=5, ColdResist=5, LightningResist=5)),
    _r("uhtred", 7, "Expedição", 65, "Complete encontros com Remanescentes de Expedição até ganhar a Dádiva de Uhtred e use-a.",
       _op("+10 de espírito", "+10 to Spirit")),
    _r("medved", 7, "Expedição", 65, "Complete encontros com Remanescentes de Expedição até ganhar a Dádiva de Medved e use-a.",
       _op("5% mais vida e mana máximas", "5% increased maximum Life", "5% increased maximum Mana")),
)
_POR_ID = {r["id"]: r for r in RECOMPENSAS}


def _tudo() -> dict:
    try:
        lido = json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return lido if isinstance(lido, dict) else {}


def _validas(marcas: dict) -> dict[str, int]:
    """Só recompensa conhecida, com opção que existe: id -> número da opção."""
    return {i: n for i, n in marcas.items() if i in _POR_ID and type(n) is int and 0 <= n < len(_POR_ID[i]["opcoes"])}


def marcadas(personagem: str) -> dict[str, int]:
    return _validas(_tudo().get(personagem.lower()) or {})


def _linhas(marcas: dict[str, int]) -> str:
    return "\n".join(m for r in RECOMPENSAS if r["id"] in marcas for m in r["opcoes"][marcas[r["id"]]]["mods"])


def aplicar(xml: str, personagem: str) -> str:
    """Põe na build recém-importada o que o jogador já marcou. Sem marcação, devolve como veio."""
    marcas = marcadas(personagem)
    return motor.por_bonus(xml, _linhas(marcas), personagem) if marcas else xml


def salvar(caminho: Path, marcas: dict) -> None:
    """Guarda a marcação e refaz a build importada com ela. Arquivo do próprio PoB2 nunca é alterado."""
    if caminho.parent != pob.IMPORTADAS:
        raise ValueError(t("Esta build é um arquivo do PoB2, que o UpaBuild não altera."))
    marcas = _validas(marcas)
    nome = pob.personagem_do_arquivo(caminho)
    antes = caminho.stat().st_mtime
    xml = motor.por_bonus(caminho.read_text(encoding="utf-8"), _linhas(marcas), caminho.stem)
    temporario = caminho.with_suffix(".tmp")
    temporario.write_text(xml, encoding="utf-8")
    os.replace(temporario, caminho)
    arvore.manter_marcas(caminho, antes)  # as passivas não mudaram: os pontos marcados continuam valendo
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(json.dumps({**_tudo(), nome: marcas}, indent=1), encoding="utf-8")


def montar(caminho: Path, nivel: int) -> dict:
    editavel = caminho.parent == pob.IMPORTADAS
    marcas = marcadas(pob.personagem_do_arquivo(caminho)) if editavel else {}
    return {
        "editavel": editavel,
        "recompensas": [
            {**{k: r[k] for k in ("id", "ato", "area", "nivel", "como")},
             "opcoes": [{"texto": o["texto"], "res": o["res"]} for o in r["opcoes"]],
             "marcada": marcas.get(r["id"]), "ao_alcance": r["nivel"] <= nivel}
            for r in RECOMPENSAS
        ],
    }
