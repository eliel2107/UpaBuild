"""Leitor do XML de build do Path of Building 2."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .idioma import t

# Linhas de cabeçalho do texto do item que não são mods.
_CABECALHOS = (
    "Rarity:", "Unique ID:", "Item Level:", "Quality:", "LevelReq:", "Implicits:",
    "Sockets:", "Rune:", "Evasion:", "Energy Shield:", "Armour:", "Charm Slots:",
    "Spirit:", "Block chance:", "Variant:", "Selected Variant:", "League:", "Source:",
    "Requires ", "Limited to:", "Radius:", "Has Alt Variant", "Selected Alt Variant",
    "Catalyst", "Corrupted", "Mirrored", "Crafted:", "Prefix:", "Suffix:",
    "ArmourBasePercentile:", "EvasionBasePercentile:", "EnergyShieldBasePercentile:",
)


@dataclass
class Item:
    id: int
    raridade: str
    nome: str
    base: str
    nivel_item: int | None
    implicitos: list[str]
    mods: list[str]
    defesas: dict[str, float] = field(default_factory=dict)


@dataclass
class Gema:
    nome: str
    nivel: int
    suporte: bool


@dataclass
class GrupoSkill:
    principal: bool
    gemas: list[Gema]


@dataclass
class Build:
    arquivo: str
    classe: str
    ascensao: str | None
    nivel: int
    stats: dict[str, float]
    slots: dict[str, Item | None]  # nome do slot -> item (None = vazio)
    skills: list[GrupoSkill]

    def stat(self, nome: str, padrao: float = 0.0) -> float:
        return self.stats.get(nome, padrao)

    def marcada_nao_mede(self) -> bool:
        """A skill marcada na build é um arauto ou não dá dano: quem mede é outra, que o motor escolhe."""
        gema = next((g.nome for s in self.skills if s.principal for g in s.gemas if not g.suporte), "")
        return self.stat("CombinedDPS") < 1 or gema.startswith("Herald of ")


# Builds trazidas pela atualização automática: ficam fora da pasta do PoB2, para não mexer nas do jogador
IMPORTADAS = config.ESTADO / "importadas"
SUFIXO = " (automática)"


def personagem_do_arquivo(caminho: Path) -> str:
    """Nome do personagem a que o arquivo se refere, em minúsculas para comparar."""
    return caminho.stem.removesuffix(SUFIXO).lower()


def listar_builds(pasta: Path | None = None) -> list[Path]:
    """Builds salvas no PoB2 e as importadas pelo painel, da mais recente para a mais antiga."""
    pastas = [pasta] if pasta else [config.PASTA_BUILDS, IMPORTADAS]
    return sorted(
        (p for d in pastas if d.is_dir() for p in d.glob("*.xml") if p.name.lower() not in config.ARQUIVOS_PROIBIDOS),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )


def _ler_item(elem: ET.Element) -> Item:
    linhas = [l.strip() for l in "".join(elem.itertext()).splitlines() if l.strip()]  # o texto pode vir depois de <ModRange>
    raridade = "NORMAL"
    resto: list[str] = []
    for linha in linhas:
        if linha.startswith("Rarity:"):
            raridade = linha.split(":", 1)[1].strip().upper()
        else:
            resto.append(linha)

    # Raro e único têm duas linhas de nome (nome + base); mágico e normal, uma.
    if raridade in ("RARE", "UNIQUE") and len(resto) >= 2:
        nome, base, corpo = resto[0], resto[1], resto[2:]
    elif resto:
        nome, base, corpo = resto[0], resto[0], resto[1:]
    else:
        nome, base, corpo = "?", "?", []

    nivel_item = None
    n_implicitos = 0
    defesas: dict[str, float] = {}
    mods_brutos: list[str] = []
    depois_de_implicits = False
    for linha in corpo:
        if linha.startswith("Item Level:"):
            nivel_item = _inteiro(linha.split(":", 1)[1])
        elif linha.startswith("Implicits:"):
            n_implicitos = _inteiro(linha.split(":", 1)[1]) or 0
            depois_de_implicits = True
        elif linha.startswith(("Evasion:", "Energy Shield:", "Armour:")):
            chave, valor = linha.split(":", 1)
            defesas[chave] = float(_inteiro(valor) or 0)
        elif linha.startswith(_CABECALHOS):
            continue
        elif depois_de_implicits:
            mods_brutos.append(_limpar_mod(linha))
    return Item(
        id=int(elem.get("id", "0")),
        raridade=raridade,
        nome=nome,
        base=base,
        nivel_item=nivel_item,
        implicitos=mods_brutos[:n_implicitos],
        mods=mods_brutos[n_implicitos:],
        defesas=defesas,
    )


def _limpar_mod(linha: str) -> str:
    # O PoB prefixa linhas com marcas como {crafted}, {range:0.5}, {tags:...}.
    while linha.startswith("{"):
        fim = linha.find("}")
        if fim < 0:
            break
        linha = linha[fim + 1:]
    return linha.strip()


def _inteiro(texto: str) -> int | None:
    try:
        return int(float(texto.strip()))
    except ValueError:
        return None


def ler_build(caminho: Path) -> Build:
    if caminho.name.lower() in config.ARQUIVOS_PROIBIDOS:
        raise PermissionError(t("Este arquivo do PoB2 guarda tokens e não é lido pelo painel."))
    raiz = ET.parse(caminho).getroot()
    build = raiz.find("Build")
    if build is None:
        raise ValueError(t("{0} não é uma build do Path of Building 2", caminho.name))

    stats: dict[str, float] = {}
    for ps in build.findall("PlayerStat"):
        try:
            stats[ps.get("stat", "")] = float(ps.get("value", "0"))
        except ValueError:
            continue

    itens_elem = raiz.find("Items")
    itens: dict[int, Item] = {}
    slots: dict[str, Item | None] = {}
    if itens_elem is not None:
        for it in itens_elem.findall("Item"):
            item = _ler_item(it)
            itens[item.id] = item
        ativo = itens_elem.get("activeItemSet", "1")
        conjunto = next(
            (s for s in itens_elem.findall("ItemSet") if s.get("id") == ativo),
            itens_elem.find("ItemSet"),
        )
        if conjunto is not None:
            for slot in conjunto.findall("Slot"):
                slots[slot.get("name", "")] = itens.get(int(slot.get("itemId", "0") or 0))

    skills: list[GrupoSkill] = []
    skills_elem = raiz.find("Skills")
    if skills_elem is not None:
        ativo = skills_elem.get("activeSkillSet", "1")
        conjunto = next(
            (s for s in skills_elem.findall("SkillSet") if s.get("id") == ativo),
            skills_elem.find("SkillSet"),
        )
        principal = _inteiro(build.get("mainSocketGroup", "1")) or 1
        for i, sk in enumerate(conjunto.findall("Skill") if conjunto is not None else [], start=1):
            if sk.get("enabled") == "false":
                continue
            gemas = [
                Gema(
                    nome=g.get("nameSpec", "?"),
                    nivel=_inteiro(g.get("level", "1")) or 1,
                    suporte="SupportGem" in (g.get("gemId") or ""),
                )
                for g in sk.findall("Gem")
                if g.get("enabled") != "false"
            ]
            if gemas:
                skills.append(GrupoSkill(principal=(i == principal), gemas=gemas))

    ascensao = build.get("ascendClassName") or None
    if ascensao == "None":
        ascensao = None
    return Build(
        arquivo=caminho.name,
        classe=build.get("className", "?"),
        ascensao=ascensao,
        nivel=_inteiro(build.get("level", "1")) or 1,
        stats=stats,
        slots=slots,
        skills=skills,
    )
