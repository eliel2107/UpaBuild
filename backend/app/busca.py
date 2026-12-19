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


def conjunto_do_slot(slot: str) -> int:
    """Set de armas do slot, pelo nome que o PoB2 usa ("Weapon 1 Swap" = 2, "Weapon 1 Set 3" = 3)."""
    return 2 if slot.endswith(" Swap") else 3 if slot.endswith(" Set 3") else 1


SLOTS_DOS_SETS = ("Weapon 1 Swap", "Weapon 2 Swap", "Weapon 1 Set 3", "Weapon 2 Set 3")


@lru_cache(maxsize=1)
def _bases() -> dict[str, dict]:
    with open(config.DADOS / "bases.json", encoding="utf-8") as f:
        bruto = json.load(f)
    return {v["name"]: v for v in bruto.values()}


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


def _categoria(slot: str, dados_base: dict) -> str | None:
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


def _soma_do_item(build: Build, slot: str, pesados: list[ModPesado], tags: set[str]) -> float:
    """A soma que o site daria à peça equipada. Não é o ganho medido: no motor os mods se multiplicam; no site, só somam."""
    item = build.slots.get(slot)
    pesos = {m.id_trade: m.peso for m in pesados}
    total = 0.0
    for linha in item.mods if item else []:
        achado, valores = base().reconhecer(linha, tags, build.nivel), numeros(linha)
        if achado and valores:
            faixa = _DE_X_A_Y.search(linha)
            valor = sum(float(n) for n in faixa.groups()) / 2 if faixa else valores[0]
            total += pesos.get(f"explicit.stat_{achado.mod.hash_trade}", 0.0) * valor
    return total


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
        return BuscaPesada(slot, observacao="Equipe algo neste slot no PoB2 para eu saber que tipo de item buscar.")
    categoria = _categoria(slot, dados_base)
    if categoria is None:
        return BuscaPesada(slot, observacao=f"Ainda não sei buscar itens do tipo {dados_base['type']}.")

    tags = set(dados_base["tags"])
    bd = base()
    candidatos: dict[str, Mod] = {}
    # Tier por tier: há família em que só os tiers altos saem no item (o de +nível de skill, por exemplo)
    for membros in bd.familias.values():
        for mod in membros:
            if not mod.hash_trade or mod.nivel > build.nivel or not mod.sai_em(tags):
                continue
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
            return BuscaPesada(slot, observacao=f"O PoB2 não reconheceu a base {dados_base['name']}.")
        grupo, skill = escolhida

        def testar(textos: list[str]) -> dict:
            return motor.testar_itens_no_set(caminho, conjunto, grupo, slot, textos)
    r = testar([cabecalho] + [cabecalho + texto for texto, _ in linhas])
    vazio = r["testes"][0]
    if vazio is None:
        return BuscaPesada(slot, observacao=f"O PoB2 não reconheceu a base {dados_base['name']}.")

    # Tudo é medido contra a base sem mods: assim o ganho é o do mod, não o do item atual saindo.
    pesados: list[ModPesado] = []
    for mod, (texto, valor), saida in zip(mods, linhas, r["testes"][1:], strict=True):
        if saida is None:
            continue
        dano, defesa = _nota(saida, vazio)
        ganho = dano + defesa
        if ganho <= 0.01:
            continue
        maior = bd.familias[mod.familia][-1].n
        pesados.append(ModPesado(
            texto, valor, round(dano, 2), round(defesa, 2),
            round(ESCALA * ganho / valor / 100, 4), f"explicit.stat_{mod.hash_trade}", maior - mod.n + 1,
            mod.tipo, mod.familia,
        ))
    pesados.sort(key=lambda m: m.peso * m.valor, reverse=True)
    pesados = pesados[:MAX_MODS]
    if not pesados:
        return BuscaPesada(slot, categoria=categoria, base_testada=dados_base["name"], testados=len(mods),
                           observacao="Nenhum mod deste slot melhorou dano ou vida efetiva no cálculo do PoB2.")

    dano_atual, defesa_atual = _nota(r["base"], vazio)
    item_atual = max(0.0, dano_atual + defesa_atual)
    melhor = pesados[0].peso * pesados[0].valor
    # Só interessa o que soma mais que o item de hoje, na conta do site; num slot vazio, pelo menos o melhor mod sozinho.
    minimo = round(max(_soma_do_item(build, slot, pesados, tags), melhor), 2)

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
                            consulta=consulta, conjunto=conjunto, skill=skill, base_do_set1=base_do_set1)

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
            # Busca "itens assim": exige metade dos mods recomendados e uma soma perto da do item recomendado.
            # O site lista por preço (ignora a ordem por soma vinda no link): sem esse piso, os fracos viriam primeiro.
            soma = sum(m.peso * m.valor for m in prefixos + sufixos)
            assim = json.loads(json.dumps(consulta))
            assim["query"]["stats"][0]["filters"] = assim["query"]["stats"][0]["filters"][:20]
            assim["query"]["stats"][0]["value"] = {"min": round(max(minimo, soma * PISO), 2)}
            assim["query"]["stats"].append({
                "type": "count", "value": {"min": max(1, (len(prefixos) + len(sufixos)) // 2)},
                "filters": [{"id": m.id_trade, "value": {"min": max(1, int(m.valor * PISO))}, "disabled": False}
                            for m in prefixos + sufixos], "disabled": False,
            })
            resultado.recomendado = ItemRecomendado(
                prefixos, sufixos,
                {k: round(r["base"].get(k, 0), 2) for k in chaves}, {k: round(teste.get(k, 0), 2) for k in chaves},
                motor.item_por_skill(caminho, slot, texto_item, conjunto), endereco(assim), assim,
            )
    return resultado


MOEDAS_DO_TRADE = ("exalted", "chaos", "divine")


def link_com_preco(consulta: dict, maximo: float | None, moeda: str, liga: str | None = None) -> str:
    """Link do trade para a consulta, com teto de preço quando o jogador informa um orçamento."""
    c = json.loads(json.dumps(consulta))
    if maximo and maximo > 0 and moeda in MOEDAS_DO_TRADE:
        c["query"]["filters"]["trade_filters"] = {"disabled": False, "filters": {"price": {"max": maximo, "option": moeda}}}
    return (f"https://www.pathofexile.com/trade2/search/poe2/{quote(liga or config.LIGA)}"
            f"?q={quote(json.dumps(c, separators=(',', ':')))}")
