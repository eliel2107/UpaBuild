"""Diagnóstico da build: problemas e nota de cada slot.

Fase 1: usa só os números que o PoB2 já gravou no XML e os tiers dos mods.
Não mede ganho de dano; isso entra na fase 2, com o motor do PoB2.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import config
from .mods import ModReconhecido, base
from .pob import Build, Item
from .idioma import t

ELEMENTOS = [
    ("FireResist", "Fogo", "fogo"),
    ("ColdResist", "Gelo", "gelo"),
    ("LightningResist", "Raio", "raio"),
]
ATRIBUTOS = [("Str", "Força"), ("Dex", "Destreza"), ("Int", "Inteligência")]

# Slots avaliados: (nome no PoB, nome na tela, tags de item, categoria do trade)
SLOTS = [
    ("Weapon 1", "Arma principal", {"weapon"}, None),
    ("Weapon 2", "Mão secundária", {"weapon", "shield", "focus", "quiver"}, None),
    ("Helmet", "Elmo", {"helmet", "armour"}, "armour.helmet"),
    ("Body Armour", "Peitoral", {"body_armour", "armour"}, "armour.chest"),
    ("Gloves", "Luvas", {"gloves", "armour"}, "armour.gloves"),
    ("Boots", "Botas", {"boots", "armour"}, "armour.boots"),
    ("Amulet", "Amuleto", {"amulet"}, "accessory.amulet"),
    ("Ring 1", "Anel 1", {"ring"}, "accessory.ring"),
    ("Ring 2", "Anel 2", {"ring"}, "accessory.ring"),
    ("Belt", "Cinto", {"belt"}, "accessory.belt"),
]
OPCIONAIS_SE_VAZIOS = {"Weapon 2"}
MAX_AFIXOS = 6


@dataclass
class Problema:
    id: str
    gravidade: str  # critico | atencao | info
    titulo: str
    detalhe: str
    regra: str


@dataclass
class ModAvaliado:
    texto: str
    tier: int | None = None
    total_tiers: int | None = None
    tipo: str | None = None
    qualidade: float | None = None


@dataclass
class SlotAvaliado:
    slot: str
    rotulo: str
    categoria_trade: str | None
    tags: set[str]
    item: Item | None
    nota: float | None  # 0 a 100; None = não pontuado
    motivo: str
    mods: list[ModAvaliado] = field(default_factory=list)
    afixos_livres: int | None = None


def problemas(build: Build) -> list[Problema]:
    saida: list[Problema] = []
    cap = config.CAP_RESISTENCIA

    for stat, nome, chave in ELEMENTOS:
        valor = build.stat(stat)
        if valor < cap:
            falta = cap - valor
            saida.append(Problema(
                id=f"res-{chave}",
                gravidade="critico" if falta >= 30 else "atencao",
                titulo=t("Resistência a {0} em {1}%", nome.lower(), f'{valor:.0f}'),
                detalhe=t("Faltam {0} pontos para o limite de {1}%.", f'{falta:.0f}', cap),
                regra=t("Resistência elemental abaixo de {0}%, já com a penalidade da campanha.", cap),
            ))

    for stat, nome in ATRIBUTOS:
        tem, precisa = build.stat(stat), build.stat("Req" + stat)
        if tem < precisa:
            saida.append(Problema(
                id=f"attr-{stat.lower()}",
                gravidade="critico",
                titulo=t("{0} insuficiente: {1} de {2}", nome, f'{tem:.0f}', f'{precisa:.0f}'),
                detalhe=t("Faltam {0} pontos; alguma gema ou item fica desativado.", f'{precisa - tem:.0f}'),
                regra=t("Atributo menor que o maior requisito das gemas e itens equipados."),
            ))

    spirit = build.stat("SpiritUnreserved")
    if spirit < 0:
        saida.append(Problema(
            id="spirit",
            gravidade="critico",
            titulo=t("Spirit estourado em {0}", f'{abs(spirit):.0f}'),
            detalhe=f"As skills reservam mais Spirit do que os {build.stat('Spirit'):.0f} disponíveis.",
            regra=t("Spirit livre negativo no PoB2."),
        ))

    caos = build.stat("ChaosResist")
    if caos < 0:
        saida.append(Problema(
            id="res-caos",
            gravidade="info",
            titulo=t("Resistência a caos em {0}%", f'{caos:.0f}'),
            detalhe=t("Negativa. Caos não sofre a penalidade da campanha, então costuma ficar para depois."),
            regra=t("Resistência a caos abaixo de 0%."),
        ))

    botas = build.slots.get("Boots")
    if botas and not any("Movement Speed" in m for m in botas.mods + botas.implicitos):
        saida.append(Problema(
            id="botas-velocidade",
            gravidade="info",
            titulo=t("Botas sem velocidade de movimento"),
            detalhe=t("Velocidade de movimento só sai em botas e é o mod mais procurado nelas."),
            regra=t("Nenhum mod de Movement Speed nas botas."),
        ))

    ordem = {"critico": 0, "atencao": 1, "info": 2}
    saida.sort(key=lambda p: ordem[p.gravidade])
    return saida


def avaliar_slots(build: Build) -> list[SlotAvaliado]:
    bd = base()
    saida: list[SlotAvaliado] = []
    for slot, rotulo, tags, categoria in SLOTS:
        item = build.slots.get(slot)
        if item is None:
            if slot in OPCIONAIS_SE_VAZIOS:
                continue
            saida.append(SlotAvaliado(slot, rotulo, categoria, tags, None, 0.0, "Slot vazio"))
            continue
        if item.raridade == "UNIQUE":
            saida.append(SlotAvaliado(
                slot, rotulo, categoria, tags, item, None,
                t("Item único: não entra na nota por tiers"),
                mods=[ModAvaliado(m) for m in item.mods],
            ))
            continue

        avaliados: list[ModAvaliado] = []
        soma = 0.0
        for linha in item.mods[:MAX_AFIXOS]:
            rec: ModReconhecido | None = bd.reconhecer(linha, tags, build.nivel)
            if rec is None:
                avaliados.append(ModAvaliado(linha))
                soma += 0.5  # mod fora da base: conta como médio
            else:
                avaliados.append(ModAvaliado(
                    linha, rec.tier, rec.total_tiers, rec.mod.tipo, round(rec.qualidade, 2)
                ))
                soma += rec.qualidade
        livres = max(0, MAX_AFIXOS - len(item.mods))
        nota = round(100 * soma / MAX_AFIXOS, 0)
        if item.raridade != "RARE":
            motivo = t("Item mágico: só {0} de {1} mods" if item.raridade == "MAGIC" else "Item comum: só {0} de {1} mods", len(item.mods), MAX_AFIXOS)
        elif livres:
            motivo = t("{0} espaço(s) de mod sem uso", livres)
        else:
            motivo = t("6 mods; a nota vem dos tiers")
        saida.append(SlotAvaliado(slot, rotulo, categoria, tags, item, nota, motivo, avaliados, livres))
    return saida


def mais_fraco(slots: list[SlotAvaliado]) -> SlotAvaliado | None:
    pontuados = [s for s in slots if s.nota is not None]
    # No empate, vence o slot que já tem busca de trade pronta (armadura e acessórios).
    return min(pontuados, key=lambda s: (s.nota, s.categoria_trade is None)) if pontuados else None
