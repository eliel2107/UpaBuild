"""Busca de upgrade ordenada pelo ganho real, medido pelo motor do PoB2.

Mesma ideia do TradeQueryGenerator do PoB2: testar cada mod que pode sair no slot, medir
quanto ele melhora a build e mandar ao trade um grupo "weight" (soma ponderada dos mods),
ordenado por essa soma. O painel só monta o link; quem consulta o trade é o jogador.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from . import config
from .diagnostico import SLOTS
from .mods import Mod, base, numeros
from .motor import motor
from .pob import Build
from .idioma import t

# Limite do site: complexidade 200 por busca (54 do grupo de pesos, 4 de categoria e
# raridade, 3 do nível; cada mod custa 4). 30 mods ficam em 181.
MAX_MODS = 30
ESCALA = 100  # peso 1 = 1% de ganho; só deixa os números legíveis no site

CATEGORIA_POR_TIPO = {
    "Shield": "armour.shield", "Focus": "armour.focus", "Quiver": "armour.quiver",
    "Bow": "weapon.bow", "Crossbow": "weapon.crossbow", "Talisman": "weapon.talisman",
    "Staff": "weapon.staff", "Two Hand Sword": "weapon.twosword", "Two Hand Axe": "weapon.twoaxe",
    "Two Hand Mace": "weapon.twomace", "One Hand Sword": "weapon.onesword", "Spear": "weapon.spear",
    "Flail": "weapon.flail", "One Hand Axe": "weapon.oneaxe", "One Hand Mace": "weapon.onemace",
    "Sceptre": "weapon.sceptre", "Wand": "weapon.wand", "Dagger": "weapon.dagger", "Claw": "weapon.claw",
}
TIPO_PADRAO = {  # slot vazio: que tipo de base testar
    "Helmet": "Helmet", "Body Armour": "Body Armour", "Gloves": "Gloves", "Boots": "Boots",
    "Amulet": "Amulet", "Ring 1": "Ring", "Ring 2": "Ring", "Belt": "Belt",
}
_DE_X_A_Y = re.compile(r"(\d+(?:\.\d+)?) to (\d+(?:\.\d+)?)")
PISO = 0.6  # nos "itens assim", cada mod conta a partir desta parte do valor recomendado
_FAIXA = re.compile(r"\((-?\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)")


@dataclass
class ModPesado:
    texto: str  # com o valor testado
    valor: float
    ganho_dano: float  # em %
    ganho_defesa: float  # em %
    peso: float
    id_trade: str
    tier: int
    tipo: str = ""  # Prefix | Suffix
    familia: str = ""
    menor: float = 1.0  # o menor valor com que o mod sai neste slot
    atual: float | None = None  # o valor dele na peça equipada, se ela tiver


@dataclass
class ItemRecomendado:
    """O item que mais melhoraria o slot: os 3 melhores prefixos e os 3 melhores sufixos, testados juntos."""
    prefixos: list[ModPesado]
    sufixos: list[ModPesado]
    antes: dict[str, float]  # números da build hoje
    depois: dict[str, float]  # com o item recomendado no slot
    skills: list[dict]  # dano de cada skill antes e depois
    url: str | None = None
    consulta: dict | None = None  # a busca em si, para refazer o link com teto de preço


@dataclass
class BuscaPesada:
    slot: str
    url: str | None = None
    categoria: str | None = None
    base_testada: str | None = None
    mods: list[ModPesado] = field(default_factory=list)
    testados: int = 0
    minimo: float = 0.0
    item_atual: float = 0.0  # ganho do item equipado, na mesma medida
    observacao: str | None = None
    recomendado: ItemRecomendado | None = None
    consulta: dict | None = None
    conjunto: int = 1  # set de armas medido
    skill: str | None = None  # nos sets 2 e 3: a skill usada para medir o dano
    base_do_set1: bool = False  # o set está vazio: o tipo de arma testado é o do set 1
    outros: list[ModPesado] = field(default_factory=list)  # podem sair no slot, mas não mudam dano nem vida efetiva
    atributos: dict[str, int] = field(default_factory=dict)  # Str, Dex e Int sem contar a peça equipada; vazio se o tipo não pede


def conjunto_do_slot(slot: str) -> int:
    """Set de armas do slot, pelo nome que o PoB2 usa ("Weapon 1 Swap" = 2, "Weapon 1 Set 3" = 3)."""
    return 2 if slot.endswith(" Swap") else 3 if slot.endswith(" Set 3") else 1


SLOTS_DOS_SETS = ("Weapon 1 Swap", "Weapon 2 Swap", "Weapon 1 Set 3", "Weapon 2 Set 3")


@lru_cache(maxsize=1)
def _bases() -> dict[str, dict]:
    with open(config.DADOS / "bases.json", encoding="utf-8") as f:
        bruto = json.load(f)
    return {v["name"]: v for v in bruto.values()}


def _pede_atributo(tipo: str) -> bool:
    """Se alguma base deste tipo pede Força, Destreza ou Inteligência. Amuleto, anel, cinto e aljava não pedem."""
    return any((b.get("req") or {}).get(k) for b in _bases().values() if b["type"] == tipo for k in ("str", "dex", "int"))


def _base_para_o_slot(build: Build, slot: str) -> dict | None:
    item = build.slots.get(slot)
    tipo = TIPO_PADRAO.get(slot)
    if item and item.base in _bases():
        atual = _bases()[item.base]
        if item.raridade != "UNIQUE" or "weapon" not in atual:
            return atual
        # Arma única costuma ter base de nível baixo, e nela os mods de dano físico parecem fracos:
        # o raro que a substituiria viria na melhor base do mesmo tipo que cabe no nível.
        tipo = atual["type"]
    if not tipo:
        return None
    candidatas = [
        b for b in _bases().values()
        if b["type"] == tipo and (b.get("req") or {}).get("level", 1) <= build.nivel
        and "not_for_sale" not in b["tags"]
    ]
    return max(candidatas, key=lambda b: (b.get("req") or {}).get("level", 1)) if candidatas else None


def categoria_do_item(slot: str, dados_base: dict) -> str | None:
    fixa = next((c for s, _, _, c in SLOTS if s == slot), None)
    if fixa:
        return fixa
    if dados_base["type"] == "Staff" and dados_base.get("subType") == "Warstaff":
        return "weapon.warstaff"
    return CATEGORIA_POR_TIPO.get(dados_base["type"])


def _linha_de_teste(mod: Mod) -> tuple[str, float]:
    """Texto do mod no piso da faixa (o mínimo que a busca aceitaria) e esse valor."""
    primeiro: list[float] = []

    def troca(m: re.Match) -> str:
        primeiro.append(float(m.group(1)))
        return m.group(1)

    texto = _FAIXA.sub(troca, mod.texto)
    valor = primeiro[0] if primeiro else (mod.faixas[0][0] if mod.faixas else 1.0)
    if _DE_X_A_Y.search(texto):  # "Adds 10 to 15": o trade conta a média dos dois números
        valor = sum(float(n) for n in _DE_X_A_Y.search(texto).groups()) / 2
    return texto, valor or 1.0


def _valores_do_item(build: Build, slot: str, tags: set[str]) -> dict[str, float]:
    """Os mods da peça equipada, como o trade os conta: {id do mod: valor}."""
    item, saida = build.slots.get(slot), {}
    for linha in item.mods if item else []:
        achado, valores = base().reconhecer(linha, tags, build.nivel), numeros(linha)
        if achado and achado.mod.hash_trade and valores:
            faixa = _DE_X_A_Y.search(linha)
            id_trade = f"explicit.stat_{achado.mod.hash_trade}"
            saida[id_trade] = saida.get(id_trade, 0.0) + (sum(float(n) for n in faixa.groups()) / 2 if faixa else valores[0])
    return saida


def _soma_do_item(valores: dict[str, float], pesados: list[ModPesado]) -> float:
    """A soma que o site daria à peça equipada. Não é o ganho medido: no motor os mods se multiplicam; no site, só somam."""
    return sum(m.peso * valores.get(m.id_trade, 0.0) for m in pesados)


def _nota(saida: dict, ref: dict) -> tuple[float, float]:
    """Ganho em % sobre a build atual: (dano, defesa). Defesa = vida efetiva do PoB2."""
    def pct(chave: str) -> float:
        return 100 * (saida.get(chave, 0) - ref.get(chave, 0)) / ref[chave] if ref.get(chave) else 0.0
    return pct("CombinedDPS"), pct("TotalEHP")


def montar(build: Build, caminho: Path, slot: str, liga: str | None = None) -> BuscaPesada:
    liga = liga or config.LIGA
    conjunto = conjunto_do_slot(slot)
    dados_base = _base_para_o_slot(build, slot)
    base_do_set1 = False
    if dados_base is None and conjunto > 1 and slot.startswith("Weapon 1") and build.slots.get(slot) is None:
        dados_base = _base_para_o_slot(build, "Weapon 1")
        base_do_set1 = dados_base is not None
    if dados_base is None:
        return BuscaPesada(slot, observacao=t("Equipe algo neste slot no PoB2 para eu saber que tipo de item buscar."))
    categoria = categoria_do_item(slot, dados_base)
    if categoria is None:
        return BuscaPesada(slot, observacao=t("Ainda não sei buscar itens do tipo {0}.", dados_base['type']))

    tags = set(dados_base["tags"])
    bd = base()
    candidatos: dict[str, Mod] = {}
    menores: dict[str, float] = {}
    # Tier por tier: há família em que só os tiers altos saem no item (o de +nível de skill, por exemplo)
    for membros in bd.familias.values():
        for mod in membros:
            if not mod.hash_trade or mod.nivel > build.nivel or not mod.sai_em(tags):
                continue
            piso = _linha_de_teste(mod)[1]
            menores[mod.hash_trade] = min(menores.get(mod.hash_trade, piso), piso)
            atual = candidatos.get(mod.hash_trade)
            if atual is None or (mod.nivel, mod.n) > (atual.nivel, atual.n):
                candidatos[mod.hash_trade] = mod

    cabecalho = f"Rarity: RARE\nItem de teste\n{dados_base['name']}\nItem Level: 82\n"
    mods = list(candidatos.values())
    linhas = [_linha_de_teste(m) for m in mods]
    skill = None
    if conjunto == 1:
        def testar(textos: list[str]) -> dict:
            return motor.testar_itens(caminho, slot, textos)
    else:
        escolhida = motor.skill_do_set(caminho, conjunto, slot, cabecalho)
        if escolhida is None:
            return BuscaPesada(slot, observacao=t("O PoB2 não reconheceu a base {0}.", dados_base['name']))
        grupo, skill = escolhida

        def testar(textos: list[str]) -> dict:
            return motor.testar_itens_no_set(caminho, conjunto, grupo, slot, textos)
    r = testar([cabecalho] + [cabecalho + texto for texto, _ in linhas])
    vazio = r["testes"][0]
    if vazio is None:
        return BuscaPesada(slot, observacao=t("O PoB2 não reconheceu a base {0}.", dados_base['name']))

    # Tudo é medido contra a base sem mods: assim o ganho é o do mod, não o do item atual saindo.
    pesados: list[ModPesado] = []
    outros: list[ModPesado] = []
    na_peca = _valores_do_item(build, slot, tags)
    # O trade esconde o item que não pede atributo quando a busca tem limite deles: nesses tipos, sem limite.
    atributos = {k: int(vazio.get(k, 0)) for k in ("Str", "Dex", "Int")} if _pede_atributo(dados_base["type"]) else {}
    for mod, (texto, valor), saida in zip(mods, linhas, r["testes"][1:], strict=True):
        if saida is None:
            continue
        dano, defesa = _nota(saida, vazio)
        ganho = max(0.0, dano + defesa)
        maior = bd.familias[mod.familia][-1].n
        id_trade = f"explicit.stat_{mod.hash_trade}"
        (pesados if ganho > 0.01 else outros).append(ModPesado(
            texto, valor, round(dano, 2), round(defesa, 2),
            round(ESCALA * ganho / valor / 100, 4), id_trade, maior - mod.n + 1,
            mod.tipo, mod.familia, menores[mod.hash_trade], na_peca.get(id_trade),
        ))
    pesados.sort(key=lambda m: m.peso * m.valor, reverse=True)
    pesados, outros = pesados[:MAX_MODS], pesados[MAX_MODS:] + outros
    if not pesados:
        return BuscaPesada(slot, categoria=categoria, base_testada=dados_base["name"], testados=len(mods),
                           observacao=t("Nenhum mod deste slot melhorou dano ou vida efetiva no cálculo do PoB2."))

    dano_atual, defesa_atual = _nota(r["base"], vazio)
    item_atual = max(0.0, dano_atual + defesa_atual)
    melhor = pesados[0].peso * pesados[0].valor
    # Só interessa o que soma mais que o item de hoje, na conta do site; num slot vazio, pelo menos o melhor mod sozinho.
    minimo = round(max(_soma_do_item(na_peca, pesados), melhor), 2)

    consulta = {
        "query": {
            "status": {"option": "securable"},
            "stats": [{
                "type": "weight",
                "value": {"min": minimo},
                "filters": [{"id": m.id_trade, "value": {"weight": m.peso}, "disabled": False} for m in pesados],
                "disabled": False,
            }],
            "filters": {
                "type_filters": {"disabled": False, "filters": {
                    "category": {"option": categoria}, "rarity": {"option": "nonunique"},
                }},
                "req_filters": {"disabled": False, "filters": {"lvl": {"max": build.nivel}}},
            },
        },
        "sort": {"statgroup.0": "desc"},
    }
    def endereco(c: dict) -> str:
        return (f"https://www.pathofexile.com/trade2/search/poe2/{quote(liga)}"
                f"?q={quote(json.dumps(c, separators=(',', ':')))}")

    url = endereco(consulta)
    resultado = BuscaPesada(slot, url, categoria, dados_base["name"], pesados, len(mods), minimo, round(item_atual, 2),
                            consulta=consulta, outros=outros, atributos=atributos, conjunto=conjunto, skill=skill, base_do_set1=base_do_set1)

    # Item recomendado: um raro tem até 3 prefixos e 3 sufixos. Pega os melhores de cada lado (um por família),
    # testa os seis juntos no motor e mede a build inteira e cada skill, antes e depois.
    def melhores(tipo: str) -> list[ModPesado]:
        vistos, saida = set(), []
        for m in pesados:
            if m.tipo == tipo and m.familia not in vistos:
                vistos.add(m.familia)
                saida.append(m)
        return saida[:3]

    prefixos, sufixos = melhores("Prefix"), melhores("Suffix")
    if prefixos or sufixos:
        texto_item = cabecalho + "\n".join(m.texto for m in prefixos + sufixos)
        teste = testar([texto_item])["testes"][0]
        if teste is not None:
            chaves = ("CombinedDPS", "TotalEHP", "Life", "FireResist", "ColdResist", "LightningResist", "ChaosResist")
            # Busca "itens assim": só os mods recomendados, cada um com um mínimo, e o item precisa ter dois terços deles.
            assim = json.loads(json.dumps(consulta))
            assim["sort"] = {"price": "asc"}
            assim["query"]["stats"] = [{
                "type": "count", "value": {"min": max(1, round((len(prefixos) + len(sufixos)) * 2 / 3))},
                "filters": [{"id": m.id_trade, "value": {"min": max(1, int(m.valor * PISO))}, "disabled": False}
                            for m in prefixos + sufixos], "disabled": False,
            }]
            resultado.recomendado = ItemRecomendado(
                prefixos, sufixos,
                {k: round(r["base"].get(k, 0), 2) for k in chaves}, {k: round(teste.get(k, 0), 2) for k in chaves},
                motor.item_por_skill(caminho, slot, texto_item, conjunto), endereco(assim), assim,
            )
    return resultado


MOEDAS_DO_TRADE = ("exalted", "chaos", "divine")


def consulta_exata(consulta: dict, exigidos: dict[str, float], atributos: dict[str, int] | None = None) -> dict:
    """A busca do slot só com os mods que o jogador marcou, todos obrigatórios, e, se ele quiser, só o que dá para equipar."""
    c = json.loads(json.dumps(consulta))
    c["query"]["stats"] = [{"type": "and", "filters": [
        {"id": i, "value": {"min": v}, "disabled": False} for i, v in exigidos.items()], "disabled": False}]
    for k, v in (atributos or {}).items():
        c["query"]["filters"]["req_filters"]["filters"][k.lower()] = {"max": v}
    c["sort"] = {"price": "asc"}
    return c


def link_com_preco(consulta: dict, maximo: float | None, moeda: str = "qualquer", liga: str | None = None) -> str:
    """Link do trade para a consulta, com a moeda e o teto de preço que o jogador escolheu.

    No site, escolher a moeda mostra só os anúncios nela; teto sem moeda vale para todas, convertido em Exalted.
    """
    c = json.loads(json.dumps(consulta))
    preco = ({"max": maximo} if maximo and maximo > 0 else {}) | ({"option": moeda} if moeda in MOEDAS_DO_TRADE else {})
    if preco:
        c["query"]["filters"]["trade_filters"] = {"disabled": False, "filters": {"price": preco}}
    return (f"https://www.pathofexile.com/trade2/search/poe2/{quote(liga or config.LIGA)}"
            f"?q={quote(json.dumps(c, separators=(',', ':')))}")
