"""Criar em cima de um item: se a base serve, até onde os mods chegam nela, o caminho e os crafts que ainda cabem.

O painel não calcula chances, porque o jogo não as publica: monta o link do simulador do Craft of Exile, com o item e
o craft escolhidos, e quem abre é o jogador.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import quote

from . import avaliar, avulsos, busca, colar, config, economia, mods, traducao
from .idioma import t

SIMULADOR = "https://beta.craftofexile.com/?game=poe2&eimport="
NIVEL_MINIMO = 65  # abaixo disto os mods bons ainda não saem
LADO_CHEIO = 3  # um raro tem até 3 prefixos e 3 sufixos
FORTE = 3  # os três melhores tiers da base

# O que mais pesa em cada peça, na ordem em que aparece; vale o que a base aceita.
_PROCURADOS = (
    "MovementVelocity", "IncreasedSpirit", "MoreSpellDamageOnWeapon", "MoreSpellDamageOnFocus", "DamageWithBows",
    "LocalIncreasedPhysicalDamagePercent", "LocalAddedPhysicalDamage", "LocalAddedPhysicalDamageTwoHand", "LocalIncreasedAttackSpeed",
    "LocalIncreasedCriticalStrikeChance", "LocalCriticalMultiplier", "WeaponElementalDamage", "WeaponElementalDamageOnTwohandWeapon",
    "IncreasedLife", "LocalIncreasedPhysicalDamageReductionRatingPercent", "LocalIncreasedEvasionRatingPercent",
    "LocalIncreasedEnergyShieldPercent", "LocalIncreasedArmourAndEvasion", "LocalIncreasedArmourAndEnergyShield",
    "LocalIncreasedEvasionAndEnergyShield", "IncreasedCastSpeed", "SpellCriticalStrikeChance", "SpellCriticalStrikeMultiplier",
    "AttackCriticalStrikeChance", "AttackCriticalStrikeMultiplier", "AddedPhysicalDamage", "FireResist", "ChaosResist",
    "CriticalMultiplier", "IncreasedMana", "IncreasedAccuracy",
)
_ELEMENTOS = ("FireResist", "ColdResist", "LightningResist")

_TRANSMUTACAO, _AMPLIACAO, _REGIO = "Greater Orb of Transmutation", "Greater Orb of Augmentation", "Regal Orb"
_EXALTADO, _EXALTADO_MAIOR = "Exalted Orb", "Greater Exalted Orb"
_ORDEM_DA_GARANTIA = ("Greater Essence of the Body", "Greater Essence of Abrasion", "Greater Essence of Sorcery", "Greater Essence of Battle")

# Códigos do simulador para cada craft. As essências corrompidas e perfeitas tiram um mod do raro e garantem outro.
_ESSENCIAS = {
    "Essence of Hysteria": "2,4,48", "Essence of Horror": "2,4,50", "Essence of Insanity": "2,4,51", "Essence of the Breach": "2,4,57",
    "Perfect Essence of the Body": "2,3,36", "Perfect Essence of the Mind": "2,3,37", "Perfect Essence of Enhancement": "2,3,38",
    "Perfect Essence of Abrasion": "2,3,39", "Perfect Essence of Flames": "2,3,40", "Perfect Essence of Ice": "2,3,41",
    "Perfect Essence of Electricity": "2,3,42", "Perfect Essence of Ruin": "2,3,43", "Perfect Essence of Battle": "2,3,44",
    "Perfect Essence of Sorcery": "2,3,45", "Perfect Essence of Haste": "2,3,46", "Perfect Essence of the Infinite": "2,3,47",
    "Perfect Essence of Seeking": "2,3,55", "Perfect Essence of Insulation": "2,3,61", "Perfect Essence of Thawing": "2,3,65",
    "Perfect Essence of Grounding": "2,3,69", "Perfect Essence of Alacrity": "2,3,73", "Perfect Essence of Opulence": "2,3,77",
    "Perfect Essence of Command": "2,3,81",
}
_OSSO_DA_JOIA, _OSSO_DA_ARMA, _OSSO_DA_ARMADURA = ("Preserved Collarbone", "3,7"), ("Preserved Jawbone", "3,9"), ("Preserved Rib", "3,10")
_DESTRA, _CANHOTA, _ECOS, _DESGASTE = (
    ("Omen of Dextral Necromancy", 37), ("Omen of Sinistral Necromancy", 36), ("Omen of Abyssal Echoes", 30), ("Omen of Whittling", 5))

_CLASSES = {"Staff": "Staves", "Focus": "Foci", "Boots": "Boots", "Gloves": "Gloves"}
_ESCUDOS = {"Armour": "TowerShield", "Evasion": "Buckler", "Armour/Evasion": "Targe", "Armour/Energy Shield": "CrestShield"}
_CABECA = re.compile(r"\{.*?\b(prefix|suffix|prefixo|sufixo|prefijo|sufijo)\b", re.I)
_VALOR = re.compile(r"\((-?[\d.]+)-(-?[\d.]+)\)")


@dataclass
class Afixo:
    """Um prefixo ou sufixo do item; pode ter mais de uma linha."""
    linhas: list[str]
    lado: str = ""  # Prefix | Suffix; vazio quando não dá para saber
    marca: str = ""
    id: str = ""
    tier: int | None = None  # 1 é o melhor que sai nesta base
    de: int = 0
    certo: bool = True  # falso quando a mesma linha poderia ser outro mod
    cru: list[str] = field(default_factory=list)  # como o jogo escreveu, em inglês, com o cabeçalho

    @property
    def forte(self) -> bool:
        return self.tier is not None and self.tier <= min(FORTE, max(1, self.de - 1))


@lru_cache(maxsize=1)
def _bruto() -> dict[str, dict]:
    return json.loads((config.DADOS / "mods_item.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _essencias() -> dict[str, dict[str, dict]]:
    return json.loads((config.DADOS / "essencias.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _por_modelos() -> dict[tuple[str, ...], list[str]]:
    """Os modelos das linhas de um mod, em ordem alfabética -> os ids dele."""
    saida: dict[tuple[str, ...], list[str]] = {}
    for id_, d in _bruto().items():
        saida.setdefault(tuple(sorted(mods.modelo(x) for x in _linhas_do_mod(d))), []).append(id_)
    return saida


def _linhas_do_mod(d: dict) -> list[str]:
    return [d[k] for k in ("1", "2", "3", "4") if k in d]


def _sai(d: dict, tags: set[str]) -> bool:
    return next((p for k, p in zip(d.get("weightKey", []), d.get("weightVal", []), strict=False) if k in tags), 0) > 0


def _na_faixa(d: dict, linhas: list[str]) -> bool:
    achadas = {mods.modelo(x): mods.numeros(x) for x in linhas}
    for texto in _linhas_do_mod(d):
        valores, faixas = achadas.get(mods.modelo(texto)), mods._faixas(texto)
        if valores is None or len(valores) != len(faixas) or not all(lo <= v <= hi for v, (lo, hi) in zip(valores, faixas, strict=True)):
            return False
    return True


def _tier(id_: str, tags: set[str]) -> tuple[int | None, int]:
    familia = re.sub(r"\d+_*$", "", id_)
    saem = [i for i, d in _irmaos(familia) if _sai(d, tags)]
    return (len(saem) - saem.index(id_), len(saem)) if id_ in saem else (None, len(saem))


@lru_cache(maxsize=512)
def _irmaos(familia: str) -> list[tuple[str, dict]]:
    lista = [(i, d) for i, d in _bruto().items() if re.sub(r"\d+_*$", "", i) == familia]
    return sorted(lista, key=lambda x: int((re.findall(r"\d+", x[0][len(familia):]) or ["1"])[0]))


def _identificar(linhas: list[str], tags: set[str], lado: str = "") -> tuple[str, str, bool]:
    """(id, lado, se só pode ser ele). Entre os que batem no valor, o que sai nesta base."""
    ids = [i for i in _por_modelos().get(tuple(sorted(mods.modelo(x) for x in linhas)), [])
           if _na_faixa(_bruto()[i], linhas) and (not lado or _bruto()[i]["type"] == lado)]
    saem = [i for i in ids if _sai(_bruto()[i], tags)]
    if not (saem or ids):
        return "", lado, bool(lado)
    escolhidos = saem or ids
    lados = {_bruto()[i]["type"] for i in escolhidos}
    return escolhidos[-1], _bruto()[escolhidos[-1]]["type"], len(lados) == 1


def _em_ingles(linha: str) -> str | None:
    limpa = colar._MARCA.sub("", colar._FAIXA.sub("", re.split(r" — (?:Valor|Unscalable)", linha)[0])).strip()
    return colar.mod_em_ingles(limpa) or (limpa if colar._ja_ingles(limpa) else None)


def _com_cabecalho(texto: str, tags: set[str]) -> list[Afixo]:
    """Os afixos do Ctrl+Alt+C, em que o jogo diz o que é prefixo e o que é sufixo."""
    saida: list[Afixo] = []
    atual: Afixo | None = None
    for crua in (x.strip() for x in texto.replace("\r", "").split("\n")):
        if crua.startswith("{"):
            m = _CABECA.match(crua)
            atual = None
            if m:
                c = colar._norma(crua)
                marca = next((v for k, v in colar._MARCAS.items() if re.search(rf"\b{k}", c)), "")
                atual = Afixo([], "Prefix" if m.group(1).lower().startswith("pre") else "Suffix", marca, cru=[crua])
                saida.append(atual)
        elif re.fullmatch(r"-{3,}", crua):
            atual = None
        elif crua and atual and not crua.startswith("("):
            atual.cru.append(crua)
            if en := _em_ingles(crua):
                atual.linhas.append(en)
    for a in saida:
        ingles = " Modifier" in a.cru[0]
        a.cru = a.cru if ingles else []
        a.id = _identificar(a.linhas, tags, a.lado)[0] if a.linhas else ""
    return saida


def afixos(item: colar.Item, texto: str) -> list[Afixo]:
    """Os prefixos e sufixos do item. No Ctrl+C simples o jogo não diz o lado: sai da base de mods."""
    tags = set(colar.base(item.base).get("tags", {}))
    lista = _com_cabecalho(texto, tags)
    if not lista:
        linhas = [m for m in item.mods if m.marca not in ("rune", "enchant", "implicit")]
        modelos = {mods.modelo(m.ingles) for m in linhas}
        # um mod de duas linhas aparece igual a dois mods de uma
        duplas = {x for chave, ids in _por_modelos().items() if len(chave) > 1 and set(chave) <= modelos
                  and any(_sai(_bruto()[i], tags) for i in ids) for x in chave}
        for m in linhas:
            id_, lado, so_ele = _identificar([m.ingles], tags)
            lista.append(Afixo([m.ingles], lado, m.marca, id_, certo=so_ele and bool(id_) and mods.modelo(m.ingles) not in duplas))
        lista += [Afixo([], certo=False) for _ in item.nao_lidas]
    for a in lista:
        if a.id:
            a.tier, a.de = _tier(a.id, tags)
    return lista


# --- texto para o simulador ------------------------------------------------------------
def _linha_com_faixa(modelo: str, valores: list[float]) -> str:
    """'+(100-119) to maximum Life' com 110 vira '+110(100-119) to maximum Life', como no Ctrl+Alt+C."""
    fila = iter(valores)

    def trocar(m: re.Match) -> str:
        v = next(fila, None)
        if v is None or m.group(1) is None:
            return m.group(0)
        return f"{v:g}({m.group(1)}-{m.group(2)})"
    return mods._FAIXA.sub(trocar, modelo)


def texto_do_simulador(item: colar.Item, lista: list[Afixo]) -> tuple[str, int]:
    """(o item no formato detalhado do jogo, em inglês, quantos mods ficaram de fora)."""
    tipo = colar.base(item.base)["type"]
    blocos = [[f"Item Class: {_CLASSES.get(tipo, tipo + 's')}", f"Rarity: {item.raridade}", *([item.nome or "Item"] if item.raridade == "Rare" else []), item.base],
              [f"Item Level: {_nivel(item) or 82}"]]
    corpo, fora = [], 0
    for a in lista:
        if a.cru:
            corpo += a.cru
        elif a.id:
            d = _bruto()[a.id]
            tier = f" (Tier: {a.tier})" if a.tier else ""
            tags = ", ".join(x.replace("_", " ").title() for x in d.get("modTags", []) if "_" not in x)
            marca = {"fractured": "Fractured ", "desecrated": "Desecrated "}.get(a.marca, "")
            corpo.append(f'{{ {marca}{d["type"]} Modifier "{d.get("affix", "")}"{tier}{f" — {tags}" if tags else ""} }}')
            valores = {mods.modelo(x): mods.numeros(x) for x in a.linhas}
            corpo += [_linha_com_faixa(x, valores.get(mods.modelo(x), [])) for x in _linhas_do_mod(d)]
        else:
            fora += 1
    if corpo:
        blocos.append(corpo)
    return "\n--------\n".join("\n".join(b) for b in blocos) + "\n", fora


# --- partes da resposta ------------------------------------------------------------------
def _moeda(nome: str) -> dict:
    preco = economia.preco_avulso(nome, "CURRENCY")[0]
    return {"id": nome, "nome": avulsos.por_nome(nome).nome_pt, "cada": preco["cada"] if preco else None, "fraco": bool(preco and preco["fraco"])}


def _nivel(item: colar.Item) -> int:
    return int("".join(c for c in item.campos.get("Item Level", "") if c.isdigit()) or 0)


def _com_valor(texto: str, maior: bool) -> str:
    """O mod com o maior (ou o menor) valor da faixa, no idioma do painel."""
    linha = _VALOR.sub(lambda m: m.group(2 if maior else 1), texto)
    if m := re.fullmatch(r"\+(\d+) to Strength, Dexterity or Intelligence", linha):
        return t("+{0} de Força, Destreza ou Inteligência", m.group(1))
    if m := re.fullmatch(r"(\d+)% increased Strength, Dexterity or Intelligence", linha):
        return t("{0}% a mais de Força, Destreza ou Inteligência", m.group(1))
    return traducao.mod(linha).strip("ㅤ ")


def _so_o_valor(texto: str) -> str:
    """'35%' ou '51-86': o valor mais alto do mod, sem a frase."""
    linha = _VALOR.sub(lambda m: m.group(2), texto)
    return "-".join(re.findall(r"\d+(?:\.\d+)?", linha)) + ("%" if "%" in linha else "")


def alcance(tags: set[str], nivel: int) -> list[dict]:
    """Os mods mais procurados que saem na base: até onde chegam neste nível e qual é o máximo."""
    saida = []
    for familia in _PROCURADOS:
        saem = [m for m in mods.base().familias.get(familia, []) if m.sai_em(tags)]
        cabem = [m for m in saem if m.nivel <= nivel]
        if not cabem:
            continue
        topo = saem[-1]
        saida.append({"id": familia, "mod": _com_valor(cabem[-1].texto, True), "cheio": cabem[-1] is topo, "topo": _so_o_valor(topo.texto),
                      "nivel_do_topo": topo.nivel, "tambem": t("gelo e raio também") if familia == "FireResist" else None})
    return saida[:6]


def _tipo_da_essencia(base: dict) -> str:
    if base["type"] == "Shield":
        return _ESCUDOS.get(base.get("subType") or "", "")
    if base["type"] == "Staff" and base.get("subType") == "Warstaff":
        return "Warstaff"
    return {"Trap": "TrapTool"}.get(base["type"], base["type"])


def _garantias(item: colar.Item, tags: set[str]) -> list[dict]:
    """As essências maiores que servem nesta peça, com o mod que cada uma garante."""
    tipo, saida = _tipo_da_essencia(colar.base(item.base)), []
    for nome, garante in _essencias().items():
        if nome.startswith("Greater ") and tipo in garante:
            saida.append({**_moeda(nome), "garante": _com_valor(garante[tipo]["texto"], False), "trade": _link_prontas(item, tags, garante[tipo])})
    ordem = {n: i for i, n in enumerate(_ORDEM_DA_GARANTIA)}
    return sorted(saida, key=lambda g: (ordem.get(g["id"], 9), g["nome"]))


def _link_prontas(item: colar.Item, tags: set[str], garantia: dict | None) -> str:
    """Peças raras parecidas com a que sairia do caminho: o mod garantido e mais dois dos procurados."""
    def filtro(hash_: str, texto: str) -> dict:
        numeros = mods.numeros(texto)
        return {"id": f"explicit.stat_{hash_}", **({"value": {"min": int(sum(numeros) / len(numeros))}} if numeros else {})}
    pedido = [filtro(garantia["trade"], garantia["texto"])] if garantia and garantia["trade"] and garantia["lado"] else []
    outros = []
    for familia in dict.fromkeys(f for p in _PROCURADOS for f in (_ELEMENTOS if p == "FireResist" else (p,))):
        saem = [m for m in mods.base().familias.get(familia, []) if m.sai_em(tags) and m.hash_trade]
        if saem and not any(p["id"].endswith("_" + saem[-1].hash_trade) for p in pedido):
            outros.append(filtro(saem[-min(FORTE, len(saem))].hash_trade, saem[-min(FORTE, len(saem))].texto))
    return busca.link_com_preco({"query": {
        "status": {"option": "securable"}, "type": item.base,
        "stats": [{"type": "and", "filters": pedido}, *([{"type": "count", "value": {"min": min(2, len(outros))}, "filters": outros[:8]}] if outros else [])],
        "filters": {"type_filters": {"filters": {"rarity": {"option": "nonunique"}}}}}, "sort": {"price": "asc"}}, None)


def _link_base(item: colar.Item, nivel: int) -> str:
    tipo = {"rarity": {"option": item.raridade.lower()}, **({"ilvl": {"min": nivel}} if nivel else {})}
    return busca.link_com_preco({"query": {"status": {"option": "securable"}, "type": item.base, "stats": [{"type": "and", "filters": []}],
                                           "filters": {"type_filters": {"filters": tipo}}}, "sort": {"price": "asc"}}, None)


def _base_simples(item: colar.Item, lista: list[Afixo], tags: set[str]) -> dict:
    """Base branca ou azul: se vale começar nela, e o caminho até o raro."""
    nivel, base = _nivel(item), colar.base(item.base)
    chega = alcance(tags, nivel or 82)
    presos = [a for a in chega if not a["cheio"]]
    joia = base["type"] in ("Ring", "Amulet", "Belt", "Quiver")
    pela_skill = base["type"] in ("Wand", "Sceptre") or base["type"] == "Staff" and base.get("subType") != "Warstaff"
    topo = joia or pela_skill or avaliar._base_do_topo(item.base)
    if nivel and nivel < NIVEL_MINIMO:
        placa, porque = "nao", t("O nível de item {0} trava os mods fortes. Procure uma base de nível 82, ou pelo menos {1}.", nivel, NIVEL_MINIMO)
    elif not nivel:
        placa, porque = "limite", t("O texto não traz o nível de item, e é ele que diz até onde os mods chegam. Copie de novo dentro do jogo.")
    elif not topo:
        placa, porque = "limite", t("Existe base mais forte deste tipo. Compensa só se esta for bem barata.")
    elif presos:
        placa = "limite"
        porque = t("A base é boa, mas o nível {0} deixa {1} dos {2} mods abaixo do máximo. Pague menos por ela.", nivel, len(presos), len(chega))
    else:
        placa, porque = "boa", (t("O nível {0} deixa sair o melhor de cada mod. Confira se o implícito é o que você quer.", nivel) if joia
                                else t("O nível {0} deixa sair o melhor de cada mod. Confira se a habilidade da base é a que você quer.", nivel) if pela_skill
                                else t("É a base do topo deste tipo, e o nível {0} deixa sair o melhor de cada mod.", nivel))
    tem = len(lista)
    if tem >= 2 and not any(a.forte for a in lista) and placa != "nao":
        placa, porque = "limite", t("Ela já tem dois mods, e nenhum é forte. Sai melhor começar de uma branca.")
    passos = []
    if item.raridade == "Normal":
        passos.append({**_moeda(_TRANSMUTACAO), "vezes": 1, "etapa": "azul", "texto": t("Vira azul com 1 mod. A Maior corta os mods mais fracos."), "pare": None})
    if item.raridade == "Normal" or tem < 2:
        velocidade = next((a["mod"] for a in chega if a["id"] == "MovementVelocity"), None)
        passos.append({**_moeda(_AMPLIACAO), "vezes": 1, "etapa": "azul", "texto": t("Põe o segundo mod: mais uma chance de sair um forte."),
                       "pare": t("Pare aqui se não saiu velocidade de movimento.") if velocidade else t("Pare aqui se nenhum dos dois é forte.")})
    garantias = _garantias(item, tags)
    if not garantias:
        passos.append({**_moeda(_REGIO), "vezes": 1, "etapa": "raro", "texto": t("Vira raro e ganha mais um mod aleatório."), "pare": None})
    return {"placa": placa, "porque": porque, "alcance": chega, "passos": passos, "garantias": garantias,
            "exaltados": [_moeda(_EXALTADO), _moeda(_EXALTADO_MAIOR)], "faltam": 3,
            "trade_base": _link_base(item, nivel), "trade_prontas": _link_prontas(item, tags, None)}


def _veredito_do_raro(total: int, fortes: int, certo: bool) -> tuple[str, str]:
    cheio = total >= 2 * LADO_CHEIO
    if fortes < max(2, total - 1):
        return "fraco", t("Só {0} dos {1} mods são fortes. Os crafts gastam caro e não consertam uma peça assim.", fortes, total)
    if not cheio:
        texto = t("Tem {0} mods fortes de {1}, e cabem até 6. Comece pelo que só acrescenta: Exaltado ou profanação.", fortes, total)
        return "terminar", texto if certo else texto + " " + t("Confira no jogo se ainda há espaço.")
    if fortes == total:
        return "pronto", t("Os 6 mods são fortes. Daqui em diante, quase todo craft só arrisca o que já está bom.")
    return "trocar", t("Está cheio, com {0} mods fortes de 6. Só compensa mexer se a troca do mod fraco valer o risco.", fortes)


def _presagio(par: tuple[str, int], rotulo: str, contra: str | None = None) -> dict:
    return {**_moeda(par[0]), "codigo": par[1], "rotulo": rotulo, "contra": contra}


def _crafts(item: colar.Item, lista: list[Afixo]) -> list[dict]:
    """Os crafts que esta peça rara ainda aceita, com o risco de cada um."""
    base, total = colar.base(item.base), len(lista)
    certo, cheio = all(a.certo for a in lista), total >= 2 * LADO_CHEIO
    lados = {lado: sum(a.lado == lado for a in lista) for lado in ("Prefix", "Suffix")}
    livre = {lado: not certo or cheio or n < LADO_CHEIO for lado, n in lados.items()}
    marcas = {a.marca for a in lista}
    acrescenta, perde = ("ok", t("Acrescenta 1 mod")), ("atencao", t("Pode perder um mod bom"))
    saida = []

    def por(id_: str, nome: str, moeda: str, metodo: str, risco: tuple[str, str], texto: str, presagios: list[dict] | None = None, garante: str | None = None):
        saida.append({"id": id_, "nome": nome, "moeda": _moeda(moeda), "metodo": metodo, "risco": risco[0], "resumo": risco[1], "texto": texto,
                      "presagios": presagios or [], "garante": garante})

    if "desecrated" not in marcas:
        osso, metodo = _OSSO_DA_JOIA if base["type"] in ("Ring", "Amulet", "Belt") else _OSSO_DA_ARMA if colar.e_arma(item.base) or base["type"] == "Quiver" else _OSSO_DA_ARMADURA
        texto = t("Põe um mod oculto na peça. Você leva ao Poço das Almas e escolhe o que revelar. Só dá para profanar uma vez.")
        texto += " " + (t("Como ela está cheia, um mod ao acaso sai.") if cheio else t("Ela tem espaço, então nada sai.") if certo else t("Se ela estiver cheia, um mod ao acaso sai."))
        por("profanacao", t("Profanação"), osso, metodo, perde if cheio else acrescenta, texto, [
            *([_presagio(_DESTRA, t("Só sufixo"), _CANHOTA[0])] if livre["Suffix"] else []),
            *([_presagio(_CANHOTA, t("Só prefixo"), _DESTRA[0])] if livre["Prefix"] else []),
            _presagio(_ECOS, t("Trocar as opções uma vez"))])
    if not cheio:
        por("exaltado", t("Exaltado"), _EXALTADO, "0,5,0", acrescenta, t("Põe um mod aleatório no espaço livre. É o mais simples, e pode sair um mod fraco."))
    por("caos", t("Caos"), "Chaos Orb", "0,4,0", perde, t("Tira um mod aleatório e põe outro no lugar."), [_presagio(_DESGASTE, t("Tirar o de menor nível"))])
    tipo = _tipo_da_essencia(base)
    for nome, metodo in _ESSENCIAS.items():
        if garante := _essencias().get(nome, {}).get(tipo):
            mod = _com_valor(garante["texto"], False)
            por("essencia:" + nome, avulsos.por_nome(nome).nome_pt, nome, metodo, perde, t("Tira um mod aleatório e garante este:"), garante=mod)
    por("anulacao", t("Anulação"), "Orb of Annulment", "0,6", ("erro", t("Perde 1 mod")), t("Só tira um mod aleatório. Serve para limpar um mod ruim."))
    if total >= 4 and "fractured" not in marcas:
        por("talhador", t("Talhador"), "Fracturing Orb", "0,8", ("atencao", t("Trava 1 mod ao acaso")), t("Trava um mod para sempre, sem você escolher qual. Pede pelo menos 4 mods."))
    por("vaal", "Vaal", "Vaal Orb", "0,9", ("erro", t("Não tem volta")), t("Muda o item de forma imprevisível e corrompe: depois disso, nada mais funciona nele."))
    return saida


def analisar(texto: str) -> dict:
    item = colar.ler(texto)
    if item is None or not item.equipavel():
        raise colar.NaoEntendi(t("Só dá para criar em cima de equipamento."))
    if item.raridade == "Unique":
        raise colar.NaoEntendi(t("Item único já vem com os mods dele: não dá para criar em cima."))
    tags, lista = set(colar.base(item.base).get("tags", {})), afixos(item, texto)
    comum = {"base": item.base, "base_pt": traducao.nome_da_base(item.base) or item.base, "raridade": item.raridade.upper(), "nivel": _nivel(item) or None,
             "precos_de": economia.quando_dos_precos()}
    if set(item.estados) & {"Corrupted", "Mirrored"}:
        return {**comum, "placa": "travado", "porque": t("Item corrompido ou espelhado não aceita mais craft."), "crafts": [], "simulador": None}
    para_o_site, fora = texto_do_simulador(item, lista)
    comum |= {"simulador": SIMULADOR + quote(para_o_site, safe=""), "fora": fora}
    if item.raridade != "Rare":
        return {**comum, **_base_simples(item, lista, tags)}
    total, certo = len(lista), all(a.certo for a in lista)
    placa, porque = _veredito_do_raro(total, sum(a.forte for a in lista), certo)
    return {**comum, "placa": placa, "porque": porque, "certo": certo, "crafts": _crafts(item, lista),
            "mods": [{"mod": " · ".join(traducao.mod(x) for x in a.linhas), "lado": a.lado if a.certo else None, "tier": a.tier if a.certo else None, "forte": a.forte} for a in lista if a.linhas]}


def link_do_simulador(url: str) -> bool:
    """Se o link é do simulador, com um item montado aqui."""
    return url.startswith(SIMULADOR) and len(url) <= 12000
