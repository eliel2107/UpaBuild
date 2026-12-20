"""Avaliação de um item: o que ele muda na build (motor do PoB2), se compensa usar e se vale a pena vender.

Ganho = % de dano + % de vida efetiva, a mesma conta das outras telas.
"""
from __future__ import annotations

import math
from pathlib import Path

from . import avulsos, busca, colar, config, economia, mods, pob, traducao
from .motor import motor
from .idioma import t

COMPENSA = 3.0  # a partir de quantos pontos de ganho vale trocar
VENDE_DE = 5.0  # Exalted
NIVEL_ALTO = 75  # nível de item a partir do qual os mods mais fortes começam a sair
PARECIDO = 0.85  # um item parecido tem pelo menos isto do valor de cada mod
_ELEMENTOS = ("FireResist", "ColdResist", "LightningResist")


def diferenca(antes: dict, depois: dict) -> dict:
    """Só o que mudou: chave -> depois - antes."""
    return {k: round(depois.get(k, 0) - v, 4) for k, v in antes.items() if abs(depois.get(k, 0) - v) > 0.005}


def pct(antes: dict, depois: dict, chave: str) -> float:
    hoje = antes.get(chave) or 0
    return round((depois.get(chave, 0) - hoje) / hoje * 100, 1) if hoje else 0.0


def veredito(antes: dict, depois: dict, falta: list | None = None) -> dict:
    """usa | arruma (compensa, mas derruba resistência ou pede o que falta) | igual | deixa."""
    dano, vida = pct(antes, depois, "CombinedDPS"), pct(antes, depois, "TotalEHP")
    caem = [k for k in _ELEMENTOS if depois.get(k, 0) < min(config.CAP_RESISTENCIA, antes.get(k, 0))]
    soma = round(dano + vida, 1)
    if soma >= COMPENSA:
        resposta = "arruma" if caem or falta else "usa"
    else:
        resposta = "igual" if soma > -COMPENSA else "deixa"
    return {"id": resposta, "dano": dano, "vida": vida, "soma": soma, "caem": caem}


def decidir(na_build: str | None, preco: dict | None, raridade: str, vende_de: float, sinais: bool = False) -> str:
    """usa | arruma | vende | ver_preco | deixa. Azul e branco só pedem olhar o preço quando há `sinais` de que valem."""
    if na_build in ("usa", "arruma"):
        return na_build
    if preco:
        return "deixa" if preco["exalted"] < vende_de else "ver_preco" if preco["fraco"] else "vende"
    return "ver_preco" if sinais or raridade in ("Rare", "Unique") else "deixa"


def _mods_fortes(item: colar.Item) -> list[colar.Linha]:
    """Mods no melhor tier que a base aceita, ou no seguinte."""
    tags, bd, saida = set(colar.base(item.base).get("tags", {})), mods.base(), []
    for linha in item.mods:
        if linha.marca in ("rune", "enchant", "implicit"):
            continue
        achado = bd.reconhecer(linha.ingles, tags, 100)
        if not achado or not mods.numeros(linha.ingles):
            continue
        saem = [m for m in bd.familias[achado.mod.familia] if m.sai_em(tags)]
        if len(saem) >= 4 and sum(m.n > achado.mod.n for m in saem) <= 1:
            saida.append(linha)
    return saida


def _base_do_topo(nome: str) -> bool:
    """A base comum de maior nível entre as do mesmo tipo e dos mesmos atributos."""
    def grupo(b: dict) -> tuple:
        return b["type"], b.get("subType"), tuple(sorted(a for a in ("str", "dex", "int") if b.get("req", {}).get(a)))

    def nivel(b: dict) -> int:
        return b.get("req", {}).get("level") or 0
    esta = colar.base(nome)
    if esta["type"] in ("Ring", "Amulet", "Belt", "Quiver") or not (esta.get("weapon") or esta.get("armour")):
        return False  # nestas a base se escolhe pelo implícito, não pelo nível
    irmas = [b for b in colar.todas_as_bases() if grupo(b) == grupo(esta) and not b.get("hidden")]
    return len(irmas) > 1 and nivel(esta) >= 45 and nivel(esta) >= max(map(nivel, irmas), default=0)


def sinais(item: colar.Item) -> tuple[list[str], list[colar.Linha], int | None]:
    """(por que o item pode valer mesmo sem servir na build, os mods fortes, nível de item se a base é boa para criar)."""
    if item.raridade == "Unique" or "Corrupted" in item.estados and item.raridade != "Rare":
        return [], [], None
    fortes = _mods_fortes(item)
    textos = [t("Mod entre os melhores que saem nesta base: {0}", traducao.mod(m.ingles)) for m in fortes]
    veio = "".join(c for c in item.campos.get("Item Level", "") if c.isdigit())
    nivel = int(veio) if veio else 0
    boa = item.raridade in ("Magic", "Normal") and nivel >= NIVEL_ALTO and _base_do_topo(item.base)
    if boa:
        textos.append(t("Base do topo, com nível de item {0}: serve para criar um item forte", nivel))
    return textos, fortes, nivel if boa else None


def link_parecidos(item: colar.Item, fortes: list[colar.Linha] | None = None, nivel: int | None = None) -> str | None:
    """Busca do trade para ver por quanto itens assim são anunciados. O painel só monta o link."""
    if item.raridade == "Unique":
        consulta = {"name": item.nome, "type": item.base, "stats": [{"type": "and", "filters": []}], "filters": {}}
    else:
        dados, filtros, simples = colar.base(item.base), {}, item.raridade in ("Magic", "Normal")
        # em azul e branco, quem compra quer a base e o mod forte para criar em cima
        for linha in (fortes or []) if simples else item.mods:
            if linha.marca in ("rune", "enchant", "implicit"):
                continue
            achado, numeros = mods.base().reconhecer(linha.ingles, set(dados.get("tags", {})), 100), mods.numeros(linha.ingles)
            if achado and achado.mod.hash_trade and numeros:
                # o site usa a média em "Adds # to #"
                filtros[f"explicit.stat_{achado.mod.hash_trade}"] = math.floor(sum(numeros) / len(numeros) * PARECIDO)
        if simples:
            tipo = {"rarity": {"option": item.raridade.lower()}, **({"ilvl": {"min": nivel}} if nivel else {})}
            return busca.link_com_preco({"query": {
                "status": {"option": "securable"}, "type": item.base,
                "stats": [{"type": "and", "filters": [{"id": i, "value": {"min": v}} for i, v in filtros.items()]}],
                "filters": {"type_filters": {"filters": tipo}}}, "sort": {"price": "asc"}}, None)
        if not filtros:
            return None
        categoria = busca.categoria_do_item(item.slot("Weapon 1") if item.equipavel() else "", dados)
        tipo = {"type_filters": {"filters": {"category": {"option": categoria}, "rarity": {"option": "nonunique"}}}} if categoria else {}
        consulta = {
            "stats": [{"type": "count", "value": {"min": math.ceil(len(filtros) * 2 / 3)},
                       "filters": [{"id": i, "value": {"min": v}} for i, v in filtros.items()]}],
            "filters": tipo, **({} if categoria else {"type": item.base}),
        }
    return busca.link_com_preco({"query": {"status": {"option": "securable"}, **consulta}, "sort": {"price": "asc"}}, None)


def _testar(caminho: Path, slot: str, item: colar.Item | None, texto: str, nivel: int) -> dict:
    r = motor.trocar(caminho, slot, item.montar() if item else texto)
    falta = []
    for atributo, pede in (item.requisitos() if item else {}).items():
        tem = nivel if atributo == "Level" else int(r["novo"].get(atributo, 0))
        if pede > tem:
            falta.append({"atributo": atributo, "pede": pede, "tem": tem})
    return {"nome": r["nome"], "tipo": r["tipo"], "antes": r["base"], "depois": r["novo"], "mudou": diferenca(r["base"], r["novo"]),
            "slot": slot, "falta": falta, "veredito": veredito(r["base"], r["novo"], falta)}


def _completar(s: dict, caminho: Path, item: colar.Item | None) -> dict:
    """Acrescenta quanto cada mod rende (o item inteiro contra ele sem aquele mod) e os avisos de leitura."""
    mods = []
    if item:
        testes = motor.testar_itens(caminho, s["slot"], [item.montar(sem=i) for i in range(len(item.mods))])["testes"]
        for linha, sem in zip(item.mods, testes, strict=True):
            ganho = {}
            for nome, chave in (("dano", "CombinedDPS"), ("vida", "TotalEHP")):
                hoje = s["antes"].get(chave) or 0
                ganho[nome] = round((s["depois"].get(chave, 0) - sem.get(chave, 0)) / hoje * 100, 1) if sem and hoje else None
            mods.append({"mod": traducao.mod(linha.ingles), "marca": linha.marca, **ganho})
    return {**s, "por_mod": mods, "nao_lidas": item.nao_lidas if item else [],
            "base_deduzida": traducao.nome_da_base(item.base) if item and item.base_deduzida else None,
            "base_emprestada": traducao.nome_da_base(item.base) if item and item.so_mods else None}


def simular(caminho: Path, slot: str, texto: str, nivel_no_jogo: int | None = None) -> dict:
    """O item colado no lugar da peça do slot pedido (ou do slot do tipo dele)."""
    build = pob.ler_build(caminho)
    atual = build.slots.get(slot)
    item = colar.ler(texto, (atual.base, atual.implicitos) if atual else None)
    if item:
        slot = item.slot(slot)
    return _completar(_testar(caminho, slot, item, texto, nivel_no_jogo or build.nivel), caminho, item)


def _slots_possiveis(item: colar.Item, build: pob.Build) -> list[str]:
    """Anel entra nos dois dedos; arma de uma mão também na segunda mão, quando já há arma nela."""
    base = colar.base(item.base)
    if base["type"] == "Ring":
        return ["Ring 1", "Ring 2"]
    slot = item.slot("Weapon 1")
    segunda = build.slots.get("Weapon 2")
    if slot == "Weapon 1" and segunda and "onehand" in base.get("tags", {}) and colar.e_arma(segunda.base):
        return ["Weapon 1", "Weapon 2"]
    return [slot]


def _avaliar_avulso(a: avulsos.Avulso, vende_de: float) -> dict:
    unico = a.raridade == "UNIQUE"
    preco, sem_preco = economia.preco_do_unico(a.nome, a.base) if unico else economia.preco_avulso(a.nome, a.raridade, a.quantidade)
    lido = {"nome": a.nome, "nome_pt": a.nome_pt, "base": a.base, "base_pt": a.nome_pt if a.base == a.nome else a.base, "raridade": a.raridade,
            "corrompido": False, "mods": a.linhas, "quantidade": a.quantidade, "avulso": True}
    if not preco:
        decisao = "ver_preco"
    elif preco["exalted"] < vende_de or a.troca in ("exalted", "divine", "chaos"):
        decisao = "vale"
    else:
        decisao = "ver_preco" if preco["fraco"] else "vende"
    return {"item": lido, "simulacao": None, "preco": preco, "sem_preco": sem_preco, "trade": avulsos.link(a), "sinais": [], "decisao": decisao}


def avaliar(caminho: Path, texto: str, nivel_no_jogo: int | None = None, vende_de: float = VENDE_DE) -> dict:
    if avulso := avulsos.ler(texto):
        return _avaliar_avulso(avulso, vende_de)
    item = colar.ler(texto)
    if item is None:
        raise colar.NaoEntendi(t("Copie o item dentro do jogo (Ctrl+C, com o mouse em cima dele) ou no site de trade."))
    build, unico = pob.ler_build(caminho), item.raridade == "Unique"
    preco, sem_preco = economia.preco_do_unico(item.nome, item.base) if unico else (None, None)
    simulacao = None
    if item.equipavel():  # joia, frasco e patuá não entram na conta da build: só o preço
        nivel = nivel_no_jogo or build.nivel
        opcoes = [_testar(caminho, s, item, texto, nivel) for s in _slots_possiveis(item, build)]
        simulacao = _completar(max(opcoes, key=lambda o: o["veredito"]["soma"]), caminho, item)
    lido = {"nome": item.nome or item.base, "base": item.base, "raridade": item.raridade.upper(), "corrompido": "Corrupted" in item.estados,
            "mods": [traducao.mod(m.ingles) for m in item.mods]}
    traducao.nomes_do_item(lido)
    if not item.nome and lido.get("base_pt"):
        lido["nome_pt"] = lido["base_pt"]
    pode_valer, fortes, nivel_da_base = sinais(item)
    return {
        "item": lido,
        "simulacao": simulacao, "preco": preco, "sem_preco": sem_preco, "trade": link_parecidos(item, fortes, nivel_da_base), "sinais": pode_valer,
        "decisao": decidir(simulacao["veredito"]["id"] if simulacao else None, preco, item.raridade, vende_de, bool(pode_valer)),
    }
