"""Item copiado do jogo (Ctrl+C), em português, espanhol ou inglês, no texto em inglês que o PoB2 lê.

O caminho contrário de `traducao.py`: as mesmas listas, do português (ou espanhol) para o inglês. Linha sem tradução conhecida não
é adivinhada: fica fora da conta e volta em `nao_lidas`, para a tela avisar.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import combinations

from . import config, traducao
from .idioma import t

_NUMERO = re.compile(r"(?<![\w#])[+-]?\d+(?:\.\d+)?")
# Ctrl+Alt+C mostra a faixa do mod ao lado do valor: 155(150-169)%
_FAIXA = re.compile(r"(?<=\d)\([+-]?[\d.]+(?:\s*[-–]\s*[+-]?[\d.]+)?\)")
# Sobras de quem seleciona o item com o mouse no site de trade: tier (P4), preço pedido, DPS
_SOBRA = re.compile(r"[PS]\d+(\s*\+\s*[PS]\d+)*|~.*|(Physical |Elemental )?DPS:?\s*[\d.,]+.*|Asking Price:?.*", re.I)
_MARCA = re.compile(r"\s*\(([^()\d]+)\)$")

_ROTULOS = {
    "classe do item": "Item Class", "raridade": "Rarity", "nivel do item": "Item Level", "encaixes": "Sockets",
    "qualidade": "Quality", "armadura": "Armour", "evasao": "Evasion Rating", "escudo de energia": "Energy Shield",
    "salvaguarda runica": "Runic Ward", "chance de bloqueio": "Block chance", "espirito": "Spirit", "requer": "Requires",
    "concede habilidade": "Grants Skill",
    # espanhol
    "clase de objeto": "Item Class", "rareza": "Rarity", "nivel de objeto": "Item Level", "engarces": "Sockets",
    "calidad": "Quality", "probabilidad de bloqueo": "Block chance", "espiritu": "Spirit", "requiere": "Requires",
    "otorga habilidad": "Grants Skill", "otorga la habilidad": "Grants Skill",
}
_INGLES = {v.lower(): v for v in _ROTULOS.values()} | {"evasion": "Evasion Rating"}
# O PoB2 calcula sozinho, ou não usa
_IGNORAR = {
    "dano fisico", "dano elemental", "dano eletrico", "dano de frio", "dano de fogo", "dano de caos", "nota",
    "chance de golpe critico", "ataques por segundo", "tempo de recarga", "requisitos", "physical damage", "note",
    "sum", "soma", "elemental damage", "lightning damage", "cold damage", "fire damage", "chaos damage", "critical hit chance",
    "attacks per second", "reload time", "requirements",
    "dano de rayo", "dano de fuego", "probabilidad de golpe critico", "tiempo de recarga", "suma",
}
_RARIDADES = {"normal": "Normal", "magico": "Magic", "raro": "Rare", "unico": "Unique", "magic": "Magic", "rare": "Rare", "unique": "Unique"}
_MARCAS = {
    "rune": "rune", "runa": "rune", "implicit": "implicit", "implicito": "implicit", "enchant": "enchant",
    "encantamento": "enchant", "melhoria": "enchant", "crafted": "crafted", "criado": "crafted", "fractured": "fractured",
    "rompido": "fractured", "desecrated": "desecrated", "profanado": "desecrated",
    "encantamiento": "enchant", "creado": "crafted", "fracturado": "fractured",
}
_ESTADOS = {
    "corrompido": "Corrupted", "espelhado": "Mirrored", "corrupted": "Corrupted", "mirrored": "Mirrored",
    "item rompido": "", "santificado": "", "nao modificavel": "", "fractured item": "", "sanctified": "", "unmodifiable": "",
    "corrupto": "Corrupted", "reflejado": "Mirrored", "objeto fracturado": "", "no modificable": "",
}
_ATRIBUTOS = (("nivel", "Level"), ("for", "Str"), ("fue", "Str"), ("des", "Dex"), ("int", "Int"))

_POR_TIPO = {
    "Helmet": "Helmet", "Body Armour": "Body Armour", "Gloves": "Gloves", "Boots": "Boots", "Amulet": "Amulet",
    "Belt": "Belt", "Shield": "Weapon 2", "Focus": "Weapon 2", "Quiver": "Weapon 2",
}
# Linha de tipo no texto copiado do site de trade, que nem sempre traz o nome da base
_TIPOS = {
    "gloves": "Gloves", "luvas": "Gloves", "boots": "Boots", "botas": "Boots", "helmet": "Helmet", "elmo": "Helmet",
    "body armour": "Body Armour", "peitoral": "Body Armour", "shield": "Shield", "escudo": "Shield", "focus": "Focus",
    "foco": "Focus", "quiver": "Quiver", "aljava": "Quiver", "ring": "Ring", "anel": "Ring", "amulet": "Amulet",
    "amuleto": "Amulet", "belt": "Belt", "cinto": "Belt",
    "guantes": "Gloves", "yelmo": "Helmet", "armadura corporal": "Body Armour", "carcaj": "Quiver", "anillo": "Ring",
    "cinturon": "Belt",
}
_LINGUAS = ("pt", "es")  # idiomas do jogo que o painel lê, além do inglês
_SEM_SLOT = {"Flask", "Charm", "Jewel", "Transcendent Limb"}


class NaoEntendi(ValueError):
    pass


@dataclass
class Linha:
    original: str
    ingles: str
    marca: str = ""

    @property
    def texto(self) -> str:
        return f"{self.ingles} ({self.marca})" if self.marca else self.ingles


@dataclass
class Item:
    raridade: str = "Rare"
    nome: str = ""
    base: str = ""
    campos: dict[str, str] = field(default_factory=dict)
    mods: list[Linha] = field(default_factory=list)
    estados: list[str] = field(default_factory=list)
    nao_lidas: list[str] = field(default_factory=list)
    so_mods: bool = False  # vieram só os mods: a base é a da peça equipada
    tipo: str = ""
    base_deduzida: bool = False

    def montar(self, sem: int | None = None) -> str:
        """O texto em inglês, no formato do jogo; `sem` deixa um dos mods de fora."""
        mods = [m for i, m in enumerate(self.mods) if i != sem]
        titulo = [f"Rarity: {self.raridade}"] + ([self.nome] if self.nome else []) + [self.base]
        campos = [f"{k}: {v}" for k, v in self.campos.items() if k not in ("Requires", "Sockets", "Item Level")]
        partes = [
            titulo, campos,
            *([f"{k}: {self.campos[k]}"] for k in ("Requires", "Sockets") if k in self.campos),
            [f"Item Level: {self.campos.get('Item Level', '80')}"],
            [m.texto for m in mods if m.marca in ("rune", "enchant")],
            [m.texto for m in mods if m.marca == "implicit"],
            [m.texto for m in mods if m.marca not in ("rune", "enchant", "implicit")],
            self.estados,
        ]
        return "\n--------\n".join("\n".join(p) for p in partes if p)

    def requisitos(self) -> dict[str, int]:
        """O que a peça pede, como veio no texto: {"Level": 61, "Str": 60}."""
        texto = self.campos.get("Requires", "")
        nivel = re.search(r"Level (\d+)", texto)
        return ({"Level": int(nivel.group(1))} if nivel else {}) | {a: int(n) for n, a in re.findall(r"(\d+) (Str|Dex|Int)", texto)}

    def equipavel(self) -> bool:
        return _bases()[self.base]["type"] not in _SEM_SLOT

    def slot(self, pedido: str) -> str:
        """O slot em que a peça entra: o pedido, se servir, ou o do tipo dela."""
        tipo = _bases()[self.base]["type"]
        if tipo in _SEM_SLOT:
            raise NaoEntendi(t("A simulação é só para equipamento: joia, frasco e patuá ainda não entram."))
        if tipo == "Ring":
            return pedido if pedido.startswith("Ring") else "Ring 1"
        if tipo in _POR_TIPO:
            return _POR_TIPO[tipo]
        return pedido if pedido.startswith("Weapon") else "Weapon 1"


def _norma(t: str) -> str:
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento).strip()


@lru_cache(maxsize=1)
def _bases() -> dict[str, dict]:
    return {b["name"]: b for b in json.loads((config.DADOS / "bases.json").read_text(encoding="utf-8")).values()}


@lru_cache(maxsize=1)
def do_cinto() -> set[str]:
    """As bases de frasco e de patuá."""
    return {n for n, b in _bases().items() if b["type"] in ("Flask", "Charm")}


def base(nome: str) -> dict | None:
    """A base pelo nome em inglês."""
    return _bases().get(nome)


def todas_as_bases() -> list[dict]:
    return list(_bases().values())


def e_arma(nome: str) -> bool:
    return _tipo_da(nome) in _tipos_de_arma()


@lru_cache(maxsize=1)
def _nomes() -> tuple[dict[str, str], dict[str, str]]:
    """(bases, únicos): nome em português, espanhol ou inglês, sem acento -> nome em inglês."""
    bases: dict[str, str] = {}
    unicos: dict[str, str] = {}
    for lingua in _LINGUAS:
        d = traducao._dados(lingua)
        bases.update({_norma(pt): en for pt, en in d.get("bases", {}).items() if en in _bases()})
        unicos.update({_norma(pt): en for pt, en in d.get("unicos", {}).items()})
        unicos.update({_norma(en): en for en in d.get("unicos", {}).values()})
    bases.update({_norma(b): b for b in _bases()})
    return bases, unicos


@lru_cache(maxsize=1)
def _mods() -> dict[str, str]:
    """Mod em português ou espanhol, sem acento e com # no lugar dos números -> o mesmo mod em inglês."""
    de_item = Counter(
        _NUMERO.sub("#", re.sub(r"\([\d.]+-[\d.]+\)", "1", linha)).lower()
        for m in json.loads((config.DADOS / "mods_item.json").read_text(encoding="utf-8")).values()
        for k, linha in m.items() if k.isdigit() and isinstance(linha, str)
    )
    saida: dict[str, str] = {}
    for en, pt in ((en, pt) for lingua in _LINGUAS for en, pt in traducao._dados(lingua)["mods"].items()):
        chave = _norma(pt)
        # duas formas em inglês com a mesma tradução: vale a que mais sai em item (a outra é de mapa ou de passiva)
        if chave not in saida or de_item[en.lower()] > de_item[saida[chave].lower()]:
            saida[chave] = en
    return saida


@lru_cache(maxsize=1)
def _em_ingles() -> set[str]:
    return {_norma(en) for en in traducao._dados()["mods"]}


def _ja_ingles(linha: str) -> bool:
    limpa = re.sub(r"\breduced\b", "increased", re.sub(r"\bless\b", "more", linha))
    return any(_norma(p.sub("#", limpa)) in _em_ingles() for p in (_NUMERO, re.compile(r"\d+(?:\.\d+)?")))


def _procurar(linha: str) -> str | None:
    mods = _mods()
    for padrao in (_NUMERO, re.compile(r"\d+(?:\.\d+)?")):
        achados = list(padrao.finditer(linha))
        if len(achados) > 5:
            continue
        # primeiro com todos os números trocados por #; depois deixando alguns, que fazem parte da frase
        for fixos in range(len(achados) + 1):
            for ficam in combinations(range(len(achados)), fixos):
                modelo, valores, fim = "", [], 0
                for i, m in enumerate(achados):
                    modelo += linha[fim:m.start()] + (m.group(0) if i in ficam else "#")
                    valores += [] if i in ficam else [m.group(0)]
                    fim = m.end()
                en = mods.get(_norma(modelo + linha[fim:]))
                if en and en.count("#") == len(valores):
                    return traducao._encaixar(en, valores)
    return None


def mod_em_ingles(linha: str) -> str | None:
    """Um mod em português ("+20 de mana máximo") em inglês ("+20 to maximum Mana"); None quando não há tradução."""
    achado = _procurar(linha)
    if achado:
        return achado
    # as listas só têm "aumentado" e "mais"; "reduzido" e "menos" são a mesma frase com o sentido trocado
    for de, para, en_de, en_para in ((r"reduzid", "aumentad", "increased", "reduced"), (r"\bmenos\b", "mais", "more", "less"),
                                     (r"reducid", "aumentad", "increased", "reduced"), (r"\bmenos\b", "más", "more", "less")):
        if re.search(de, linha, re.I):
            achado = _procurar(re.sub(de, para, linha, count=1, flags=re.I))
            if achado and en_de in achado:
                return achado.replace(en_de, en_para, 1)
    return None


def _achar_base(nome: str) -> str | None:
    bases, _ = _nomes()
    limpo = re.sub(r"^superior | (superior|excepciona(l|is))$|^exceptional ", "", _norma(nome))
    return bases.get(limpo)


def _base_dentro(nome: str) -> str | None:
    """Item mágico: o nome traz a base no meio dos afixos."""
    limpo = f" {_norma(nome)} "
    achadas = [(len(b), en) for b, en in _nomes()[0].items() if f" {b} " in limpo]
    return max(achadas)[1] if achadas else None


def _requisitos(valor: str) -> str:
    partes = []
    for pedaco in valor.split(","):
        n, p = re.search(r"\d+", pedaco), _norma(pedaco)
        for pt, en in _ATRIBUTOS:
            if n and (re.search(rf"\b{pt}", p) or re.search(rf"\b{en.lower()}", p)):
                partes.append(f"{en} {n.group(0)}" if en == "Level" else f"{n.group(0)} {en}")
                break
    return ", ".join(partes)


def _concede(valor: str) -> str | None:
    m = re.search(r"(?:N[ií]vel|Level) (\d+) (.+)", valor, re.I) or re.search(r"()(.+)", valor)
    nome = m.group(2).strip()
    en = next((k for lingua in _LINGUAS for k, g in traducao._dados(lingua)["gemas"].items() if _norma(nome) in (_norma(k), _norma(g["n"]))), None)
    return f"Grants Skill: Level {m.group(1)} {en}" if en and m.group(1) else None


def ler(texto: str, equipada: tuple[str, list[str]] | None = None) -> Item | None:
    """Lê o item. Texto só com mods usa a base e os implícitos de `equipada` (a peça do slot). None quando o texto já está no formato do próprio PoB2, que ele lê sem ajuda."""
    if re.search(r"^(Implicits:|Rarity: [A-Z]{3,}$|\{)", texto.replace("\r", ""), re.M) and not re.search(r"^-{4,}", texto, re.M):
        return None
    item, nomes, soltas, marca_do_grupo = Item(), [], [], ""
    tem_raridade = ingles = False
    linhas = [x.strip() for x in texto.replace("\r", "").split("\n")]
    for crua in linhas:
        if re.fullmatch(r"-{3,}", crua):
            marca_do_grupo = ""
            continue
        if not crua or _SOBRA.fullmatch(crua) or crua.startswith("("):  # explicação de palavra-chave, no Ctrl+Alt+C
            continue
        if crua.startswith("{"):  # cabeçalho do mod, no Ctrl+Alt+C
            c = _norma(crua)
            marca_do_grupo = next((v for k, v in _MARCAS.items() if re.search(rf"\b{k}", c)), "")
            continue
        linha = _FAIXA.sub("", re.split(r" — (?:Valor|Unscalable)", crua)[0]).strip()
        rotulo, dois, valor = linha.partition(":")
        chave = _norma(rotulo)
        if dois and chave in _IGNORAR:
            continue
        campo = _ROTULOS.get(chave) or _INGLES.get(chave)
        if dois and campo:
            valor = valor.strip()
            ingles = ingles or (chave in _INGLES and campo in ("Rarity", "Item Level"))
            if campo == "Rarity":
                item.raridade = _RARIDADES.get(_norma(valor), "")
                if not item.raridade:
                    raise NaoEntendi(t("Esse texto não é de um equipamento."))
                tem_raridade = True
            elif campo == "Requires":
                item.campos[campo] = _requisitos(valor)
            elif campo == "Grants Skill":
                concede = _concede(valor)
                if concede:
                    item.mods.append(Linha(linha, concede, "implicit"))
                else:
                    item.nao_lidas.append(linha)
            elif campo != "Item Class":
                item.campos[campo] = _MARCA.sub("", valor)
            continue
        if _norma(linha) in _ESTADOS:
            estado = _ESTADOS[_norma(linha)]
            item.estados += [estado] if estado else []
            continue
        tipo = _TIPOS.get(_norma(linha)) or next((t for t in _tipos_de_arma() if _norma(t) == _norma(linha)), "")
        if tipo and not tem_raridade:
            item.tipo = tipo
            continue
        if not item.base:  # até achar a base, são as linhas de nome
            base = _achar_base(linha) or (_base_dentro(linha) if item.raridade == "Magic" else None)
            if base:
                item.base = base
                continue
            if len(nomes) < 2:
                nomes.append(linha)
                continue
        m = _MARCA.search(linha)
        marca = _MARCAS.get(_norma(m.group(1)), "") if m else ""
        soltas.append((linha[: m.start()] if marca else linha, marca or marca_do_grupo))
    if not item.base and item.tipo:
        item.base = _deduzir_base(item)
        if item.base:
            item.base_deduzida = True
            soltas = [(n, "") for n in nomes] + soltas
            nomes = []
        elif equipada and _tipo_da(equipada[0]) != item.tipo:
            raise NaoEntendi(t("O texto não diz a base da peça. Copie também o nome dela ou marque o slot certo."))
    if not item.base and not tem_raridade and equipada:
        _so_mods(item, [(n, "") for n in nomes] + soltas, equipada)
        if item.mods:
            return item
    if not item.base:
        raise NaoEntendi(t("Não reconheci a base do item. Copie com Ctrl+C dentro do jogo, com o mouse em cima da peça."))
    if item.raridade == "Unique" and nomes:
        item.nome = _nomes()[1].get(_norma(nomes[0]), nomes[0])
    elif item.raridade == "Rare":
        item.nome = nomes[0] if nomes else "Item"
    item.mods += _traduzir(soltas, item, ingles and tem_raridade)
    return item


@lru_cache(maxsize=1)
def _tipos_de_arma() -> set[str]:
    return {b["type"] for b in _bases().values() if b.get("weapon")}


def _tipo_da(nome: str) -> str:
    base = _achar_base(nome) or _base_dentro(nome)
    return _bases()[base]["type"] if base else ""


def _deduzir_base(item: Item) -> str:
    """Sem o nome, a base sai do tipo e dos requisitos; se várias servem, a de defesa mais perto da que veio."""
    pede = item.requisitos()
    if "Level" not in pede:
        return ""
    servem = []
    for nome, b in _bases().items():
        req = {k.capitalize(): v for k, v in b.get("req", {}).items() if v}
        if b["type"] != item.tipo or req != pede or nome.startswith(("Runeforged", "Runemastered")):
            continue
        defesa = b.get("armour", {})
        falta = 0.0
        for campo, chave in (("Armour", "Armour"), ("Evasion Rating", "Evasion"), ("Energy Shield", "EnergyShield")):
            veio = re.search(r"\d+", item.campos.get(campo, "").replace(",", ""))
            falta += abs((float(veio.group(0)) if veio else 0) - defesa.get(chave, 0))
        servem.append((falta, nome))
    return min(servem)[1] if servem else ""


def _so_mods(item: Item, linhas: list[tuple[str, str]], equipada: tuple[str, list[str]]) -> None:
    nome, implicitos = equipada
    base = _achar_base(nome) or _base_dentro(nome)
    if not base:
        return
    item.base, item.nome, item.so_mods = base, "Item colado", True
    item.mods = _traduzir(linhas, item, False)
    if not item.mods:
        item.base = ""
        return
    item.mods = [Linha(traducao.mod(i), i, "implicit") for i in implicitos] + item.mods


def _traduzir(soltas: list[tuple[str, str]], item: Item, ingles: bool) -> list[Linha]:
    if ingles:
        return [Linha(t, t, m) for t, m in soltas]
    saida, i, sobras = [], 0, []
    while i < len(soltas):
        texto, marca = soltas[i]
        # um mod pode ocupar duas linhas
        junto = f"{texto}\n{soltas[i + 1][0]}" if i + 1 < len(soltas) else ""
        en = _procurar(junto) if junto else None
        if en:
            saida.append(Linha(junto.replace("\n", " · "), en, marca))
            i += 2
            continue
        en = mod_em_ingles(texto) or (texto if _ja_ingles(texto) else None)
        if en:
            saida.append(Linha(texto, en, marca))
        else:
            sobras.append((texto, marca))
        i += 1
    # O implícito fixo da base nem sempre está nas listas: se a linha que sobrou é a do implícito, é ele
    fixo = _bases()[item.base].get("implicit") or ""
    implicitas = [s for s in sobras if s[1] == "implicit"]
    if len(implicitas) == 1 and fixo and not re.search(r"\d", fixo) and "\n" not in fixo \
            and not any(m.marca == "implicit" or _norma(m.ingles) == _norma(fixo) for m in saida):
        sobras.remove(implicitas[0])
        saida.insert(0, Linha(implicitas[0][0], fixo, "implicit"))
    item.nao_lidas += [t for t, _ in sobras]
    return saida
