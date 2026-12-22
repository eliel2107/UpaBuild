"""Lê a build de outra pessoa: o arquivo baixado do guia (.build ou .zip), o código do Path of Building ou o link dele.

Tudo aqui vem da internet: o tamanho é limitado, nada é extraído para o disco e o que não for reconhecido é ignorado.
Devolve a build por etapas, ainda com os códigos do jogo; `guia.py` troca os códigos pelos dados do motor.
"""
from __future__ import annotations

import base64
import binascii
import io
import json
import re
import time
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

import httpx

from . import colar
from .idioma import t

MAX_ARQUIVO = 5_000_000
MAX_ABERTO = 20_000_000  # um .zip ou código pequeno pode abrir em muito mais do que isso, de propósito
MAX_ETAPAS = 20
MAX_NOTAS = 8000
RECENTE = 2 * 86400  # só oferece arquivo baixado nos últimos dois dias

# Nome do lugar no arquivo -> nome do slot no PoB2.
_SLOTS = {
    "Weapon1": "Weapon 1", "Offhand1": "Weapon 2", "Helm1": "Helmet", "BodyArmour1": "Body Armour", "Gloves1": "Gloves",
    "Boots1": "Boots", "Amulet1": "Amulet", "Belt1": "Belt", "Ring1": "Ring 1", "Ring2": "Ring 2",
}
SLOTS = tuple(_SLOTS.values())
# As armas do set II: vão à parte, com o nome do lugar que ocupam quando esse set está na mão.
_SLOTS_2 = {"Weapon2": "Weapon 1", "Offhand2": "Weapon 2"}
_SWAP = {"Weapon 1 Swap": "Weapon 1", "Weapon 2 Swap": "Weapon 2"}
# Frascos e patuás: vão à parte, porque não entram na comparação com o que o jogador usa.
_CINTO = {"Flask1": "Flask", "Charm1": "Charm"}
_COR = re.compile(r"\^(?:x[0-9A-Fa-f]{6}|\d)")


class GuiaInvalido(ValueError):
    pass


def _texto(v, limite: int = 200) -> str:
    return v.strip()[:limite] if isinstance(v, str) else ""


def _lista(v) -> list:
    return v if isinstance(v, list) else []


def _endereco(v) -> str | None:
    v = _texto(v, 400)
    return v if re.fullmatch(r"https://[\w.-]+/[^\s\"'<>\\]*", v) else None


# --- arquivo do guia (JSON que o próprio jogo importa) -----------------------
def _etapa_do_arquivo(d: dict) -> dict:
    passivas = [p for p in _lista(d.get("passives")) if isinstance(p, dict) and isinstance(p.get("id"), str)]
    skills = []
    for s in _lista(d.get("skills")):
        if isinstance(s, dict) and isinstance(s.get("id"), str):
            suportes = [x.get("id") if isinstance(x, dict) else x for x in _lista(s.get("support_skills"))]
            skills.append({"id": s["id"], "suportes": [x for x in suportes if isinstance(x, str)], "nivel": None})
    itens: dict[str, dict] = {}
    itens2: dict[str, dict] = {}
    cinto: dict[str, dict] = {}
    for s in _lista(d.get("inventory_slots")):
        lugar = s.get("inventory_id") if isinstance(s, dict) else None
        slot, onde = (_SLOTS[lugar], itens) if lugar in _SLOTS else (_SLOTS_2[lugar], itens2) if lugar in _SLOTS_2 else (None, itens)
        if lugar in _CINTO and s.get("slot_x") in (0, 1, 2):  # todos têm o mesmo nome no arquivo: o que muda é a posição
            slot, onde = f"{_CINTO[lugar]} {s['slot_x'] + 1}", cinto
        if not slot or slot in onde:
            continue
        if _texto(s.get("unique_name")):
            onde[slot] = {"unico": _texto(s["unique_name"])}
            continue
        linhas = [re.sub(r"^\d+\.\s*", "", x).strip() for x in _texto(s.get("additional_text"), 3000).splitlines()]
        if linhas and linhas[0]:
            onde[slot] = {"base": linhas[0], "implicitos": [], "mods": [x for x in linhas[1:] if x]}
    sets = {p["id"]: p["weapon_set"] for p in passivas if p.get("weapon_set") in (1, 2, 3)}
    # O arquivo só marca os sets I e II. Numa build com o terceiro set de armas, os pontos dele vêm no fim, depois da
    # ascendência, sem marca nenhuma: são os que aparecem ali pela primeira vez (os outros são passivas de atributo
    # repetidas da lista principal). Sem o terceiro set, o que aparece só ali é sobra da página do guia, e não conta.
    if any("ThreeWeaponSets" in p["id"] for p in passivas):
        vistos: set[str] = set()
        depois_da_ascendencia = False
        for p in passivas:
            if p["id"].startswith("Ascendancy"):
                depois_da_ascendencia = True
            elif depois_da_ascendencia and p["id"] not in vistos and p["id"] not in sets:
                sets[p["id"]] = 3
            vistos.add(p["id"])
    return {"nos": [p["id"] for p in passivas], "sets": sets, "skills": skills, "itens": itens, "itens2": itens2, "cinto": cinto}


def _partir_nome(nome: str) -> tuple[str, str]:
    """"Act 1 - [1.0] The Roaming Sandstorm" -> ("Act 1", "[1.0] The Roaming Sandstorm")."""
    etapa, _, titulo = nome.partition(" - ")
    return (etapa.strip(), titulo.strip()) if titulo.strip() else (nome.strip(), nome.strip())


def _ordem(nome: str) -> tuple[int, int]:
    """Atos em ordem, depois o fim de jogo; nome desconhecido fica onde estava no arquivo."""
    n = nome.lower()
    ato = re.search(r"\b(?:act|ato)\s*(\d+)", n)
    if ato:
        return 0, int(ato.group(1))
    nivel = re.search(r"\b(?:lvl|level|nível|nivel)\s*(\d+)", n)
    if nivel:
        return 1, int(nivel.group(1))
    if "endgame" in n or "maps" in n or "mapa" in n:
        return 2, 1 if any(x in n for x in ("uber", "late", "final")) else 0
    return 1, 0


def ler_arquivo(nome: str, dados: bytes) -> dict:
    if len(dados) > MAX_ARQUIVO:
        raise GuiaInvalido(t("Esse arquivo é grande demais para ser uma build."))
    partes: list[tuple[str, bytes]] = []
    if zipfile.is_zipfile(io.BytesIO(dados)):
        try:
            with zipfile.ZipFile(io.BytesIO(dados)) as z:
                de_build = [i for i in z.infolist() if i.filename.lower().endswith(".build")][:MAX_ETAPAS]
                if sum(i.file_size for i in de_build) > MAX_ABERTO:
                    raise GuiaInvalido(t("Esse arquivo é grande demais para ser uma build."))
                partes = [(Path(i.filename).stem, z.read(i)) for i in de_build]
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, zlib.error, OSError) as e:
            raise GuiaInvalido(t("Não consegui abrir esse arquivo. Baixe de novo na página da build.")) from e
        # os guias guardam da última etapa para a primeira
        partes.reverse()
    else:
        partes = [(Path(nome).stem, dados)]

    etapas, titulos, autor, link, classe = [], [], "", None, ""
    for arquivo, conteudo in partes:
        try:
            d = json.loads(conteudo.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            continue
        if not isinstance(d, dict) or not isinstance(d.get("passives"), list):
            continue
        # o nome dentro do arquivo vem cortado em 40 letras; o do arquivo do .zip também. O do .zip costuma vir inteiro
        etapa, titulo = _partir_nome(_texto(d.get("name")) or arquivo)
        etapas.append({"nome": etapa or f"Etapa {len(etapas) + 1}", "nivel": None, **_etapa_do_arquivo(d)})
        titulos.append(titulo)
        autor, link, classe = autor or _texto(d.get("author"), 60), link or _endereco(d.get("link")), classe or _texto(d.get("ascendancy"), 40)
    if not etapas:
        raise GuiaInvalido(t("Esse arquivo não traz uma build do Path of Exile 2."))
    etapas.sort(key=lambda e: _ordem(e["nome"]))
    nome_do_zip = re.sub(r"\s*\(\d+\)$", "", Path(nome).stem)
    titulo = nome_do_zip if len(partes) > 1 else titulos[0]
    return {"origem": "arquivo", "titulo": re.sub(r"^\[[^\]]*\]\s*", "", titulo)[:120] or t("Build do arquivo"), "autor": autor, "link": link,
            "ascensao": classe, "notas": "", "principal": None, "etapas": etapas}


# --- link de um código guardado na internet -----------------------------------
# Os mesmos endereços que o Path of Building usa para importar por link. O poe.ninja fica de fora: ele pede que
# programas instalados não leiam o site.
_SITES = (
    (re.compile(r"https?://(?:www\.)?pobb\.in/((?:u/[\w-]{1,40}/)?[\w-]{4,40})/?"), "https://pobb.in/pob/{}", "https://pobb.in/{}"),
    (re.compile(r"https?://(?:www\.)?maxroll\.gg/poe2/pob/([\w-]{4,40})/?"), "https://maxroll.gg/poe2/api/pob/{}", "https://maxroll.gg/poe2/pob/{}"),
    (re.compile(r"https?://(?:www\.)?pob\.codes/b/([\w-]{4,40})/?"), "https://api.pob.codes/{}/raw", "https://pob.codes/b/{}"),
    (re.compile(r"https?://(?:www\.)?poe2db\.tw/(?:\w{2}/)?pob/([\w-]{4,40})/?"), "https://poe2db.tw/pob/{}/raw", "https://poe2db.tw/pob/{}"),
)


def pagina_de_codigo(url: str) -> bool:
    """Se é a página de um dos sites de código, e só ela."""
    return any(p.fullmatch(url) for p, *_ in _SITES)


def _baixar(url: str) -> str:
    dados = bytearray()
    try:
        # sem seguir desvio: o pedido não sai do site que o jogador colou
        with httpx.stream("GET", url, headers={"User-Agent": "UpaBuild"}, timeout=20) as r:
            if r.status_code == 404:
                raise GuiaInvalido(t("Esse link não existe mais. Confira na página da build."))
            r.raise_for_status()
            for parte in r.iter_bytes():
                dados += parte
                if len(dados) > MAX_ARQUIVO:
                    raise GuiaInvalido(t("Esse código é grande demais para ser uma build."))
    except httpx.HTTPError as e:
        raise GuiaInvalido(t("O site não entregou a build. Abra a página e copie o código dela.")) from e
    return dados.decode("utf-8", "replace")


def ler_link_ou_codigo(colado: str) -> dict:
    """O que o jogador colou: o código, ou o link de um site que guarda códigos do Path of Building."""
    colado = colado.strip()
    endereco = re.split(r"[?#]", colado, maxsplit=1)[0]
    for padrao, de_onde, pagina in _SITES:
        if achado := padrao.fullmatch(endereco):
            return {**ler_codigo(_baixar(de_onde.format(achado[1]))), "link": pagina.format(achado[1])}
    if re.match(r"https?://(?:www\.)?(?:poe\.ninja|poe2\.ninja)/", colado):
        raise GuiaInvalido(t("O poe.ninja não deixa programas lerem o site. Abra a página da build, copie o código do Path of Building e cole aqui."))
    if re.match(r"https?://(?:www\.)?mobalytics\.gg/", colado):
        raise GuiaInvalido(t("O Mobalytics não entrega a build por link. Na página, clique em Download Build File: o painel acha o arquivo sozinho."))
    return ler_codigo(colado)


# --- código do Path of Building ------------------------------------------------
def _abrir_codigo(codigo: str) -> str:
    codigo = re.sub(r"\s+", "", codigo)
    if codigo.lower().startswith(("http://", "https://")):
        raise GuiaInvalido(t("Não leio builds desse endereço. Na página, copie o código do Path of Building ou o link do pobb.in."))
    if len(codigo) < 100 or len(codigo) > MAX_ARQUIVO or not re.fullmatch(r"[A-Za-z0-9_\-+/=]+", codigo):
        raise GuiaInvalido(t("Isso não parece um código do Path of Building. Ele é um texto bem comprido, sem espaços."))
    codigo = codigo.rstrip("=").replace("+", "-").replace("/", "_")
    try:
        bruto = base64.urlsafe_b64decode(codigo + "=" * (-len(codigo) % 4))
        abre = zlib.decompressobj()
        xml = abre.decompress(bruto, MAX_ABERTO)
        if abre.unconsumed_tail:
            raise GuiaInvalido(t("Esse código é grande demais para ser uma build."))
        return xml.decode("utf-8")
    except (binascii.Error, zlib.error, UnicodeDecodeError) as e:
        raise GuiaInvalido(t("O código veio incompleto ou estragado. Copie de novo na página da build.")) from e


def _item_do_codigo(texto: str) -> dict | None:
    linhas = [x.strip() for x in texto.strip().splitlines() if x.strip()]
    if len(linhas) < 2 or not linhas[0].startswith("Rarity:"):
        return None
    if linhas[0].endswith(("UNIQUE", "RELIC")):
        return {"unico": linhas[1], "texto": "\n".join(linhas)}
    base = next((x for x in linhas[1:4] if colar.base(x)), None)
    if base is None and linhas[0].endswith("MAGIC"):  # frasco e patuá mágicos trazem a base no meio do nome
        base = max((b for b in colar.do_cinto() if re.search(rf"\b{b}\b", linhas[1])), key=len, default=None)
    conta = next((i for i, x in enumerate(linhas) if re.fullmatch(r"Implicits: \d+", x)), None)
    if base is None or conta is None:
        return None
    quantos = int(linhas[conta].split(":")[1])
    return {"base": base, "cabeca": linhas[:conta], "implicitos": linhas[conta + 1:conta + 1 + quantos], "mods": linhas[conta + 1 + quantos:]}


def _do_conjunto(pai: ET.Element | None, tag: str, ativo: str, quantos: int, n: int, titulo: str) -> ET.Element | None:
    """O conjunto de itens ou skills que combina com a árvore `n`: pelo título, pela ordem, ou o que está em uso."""
    conjuntos = pai.findall(tag) if pai is not None else []
    if not conjuntos:
        return None
    for c in conjuntos:
        if titulo and _COR.sub("", c.get("title") or "").strip().lower() == titulo.lower():
            return c
    if quantos > 1 and len(conjuntos) == quantos:
        return conjuntos[n]
    return next((c for c in conjuntos if c.get("id") == pai.get(ativo)), conjuntos[0])


def _da_primeira_a_ultima(etapas: list[dict], em_uso: dict | None, um_so_conjunto: bool) -> list[dict]:
    """Há quem guarde a versão final antes das de upar: aí vale a quantidade de passivas. E, com um conjunto só de
    itens para várias árvores, os itens são da árvore em uso, e não de quem ainda está no começo."""
    quantas = [len(e["nos"]) for e in etapas]
    if um_so_conjunto and em_uso:
        for e in etapas:
            if len(e["nos"]) < 0.75 * len(em_uso["nos"]):
                e["itens"], e["cinto"] = {}, {}
    if any(depois < 0.75 * antes for i, antes in enumerate(quantas) for depois in quantas[i + 1:]):
        etapas.sort(key=lambda e: len(e["nos"]))
    return etapas


def ler_codigo(codigo: str) -> dict:
    xml = _abrir_codigo(codigo)
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        raise GuiaInvalido(t("Esse código não é uma build do Path of Building."))
    try:
        raiz = ET.fromstring(xml)
    except ET.ParseError as e:
        raise GuiaInvalido(t("O código veio incompleto ou estragado. Copie de novo na página da build.")) from e
    geral, arvores = raiz.find("Build"), raiz.findall("Tree/Spec")
    if raiz.tag != "PathOfBuilding2" or geral is None or not arvores:
        raise GuiaInvalido(t("Esse código é de outro jogo. O UpaBuild lê só builds do Path of Exile 2."))
    textos = {i.get("id"): "".join(i.itertext()) for i in raiz.findall("Items/Item")}  # o texto pode vir depois de <ModRange>
    em_uso = int(re.sub(r"\D", "", raiz.find("Tree").get("activeSpec") or "") or 1) - 1
    nivel = int(re.sub(r"\D", "", geral.get("level") or "") or 0) or None
    grupo_principal = int(re.sub(r"\D", "", geral.get("mainSocketGroup") or "") or 1) - 1
    etapas, principal, usada = [], None, None
    for n, arvore in enumerate(arvores[:MAX_ETAPAS]):
        titulo = _COR.sub("", arvore.get("title") or "").strip()
        nos = re.findall(r"\d+", arvore.get("nodes") or "")
        if not nos:
            continue
        sets = {i: w for w in (1, 2, 3) for s in arvore.findall(f"WeaponSet{w}") for i in re.findall(r"\d+", s.get("nodes") or "")}
        grupos = _do_conjunto(raiz.find("Skills"), "SkillSet", "activeSkillSet", len(arvores), n, titulo)
        skills = []
        for k, g in enumerate(grupos if grupos is not None else ()):
            gemas = [x for x in g if x.get("enabled") != "false" and x.get("gemId")]
            if g.get("enabled") == "false" or not gemas:
                continue
            skills.append({"id": gemas[0].get("gemId"), "suportes": [x.get("gemId") for x in gemas[1:]],
                           "nivel": int(re.sub(r"\D", "", gemas[0].get("level") or "") or 0) or None})
            if n == em_uso and k == grupo_principal:
                principal = gemas[0].get("gemId")
        conjunto = _do_conjunto(raiz.find("Items"), "ItemSet", "activeItemSet", len(arvores), n, titulo)
        itens, itens2, cinto = {}, {}, {}
        for s in conjunto.findall("Slot") if conjunto is not None else ():
            if s.get("name") in SLOTS and (item := _item_do_codigo(textos.get(s.get("itemId"), ""))):
                itens[s.get("name")] = item
            elif s.get("name") in _SWAP and (item := _item_do_codigo(textos.get(s.get("itemId"), ""))):
                itens2[_SWAP[s.get("name")]] = item
            elif re.fullmatch(r"(?:Flask|Charm) [123]", s.get("name") or "") and (item := _item_do_codigo(textos.get(s.get("itemId"), ""))):
                cinto[s.get("name")] = item
        etapas.append({"nome": titulo[:40] or (f"Etapa {n + 1}" if len(arvores) > 1 else t("Versão final")),
                       "nivel": nivel if n == em_uso else None, "nos": nos, "sets": sets, "skills": skills, "itens": itens, "itens2": itens2,
                       "cinto": cinto})
        usada = etapas[-1] if n == em_uso else usada
    etapas = _da_primeira_a_ultima(etapas, usada, len(raiz.findall("Items/ItemSet")) == 1)
    if not etapas:
        raise GuiaInvalido(t("Esse código não tem nenhuma passiva alocada."))
    notas = re.sub(r"\n{3,}", "\n\n", _COR.sub("", raiz.findtext("Notes") or "").strip())
    ascensao = _texto(geral.get("ascendClassName"), 40)
    return {"origem": "codigo", "titulo": t("Build do código"), "autor": "", "link": None, "classe": _texto(geral.get("className"), 40),
            "ascensao": "" if ascensao == "None" else ascensao, "notas": notas[:MAX_NOTAS], "principal": principal, "etapas": etapas}


# --- arquivo recém-baixado -----------------------------------------------------
def _pasta_de_downloads() -> Path:
    from .config import _registro  # a pasta pode ter sido mudada de lugar no Windows
    achada = _registro(r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders", "{374DE290-123F-4565-9164-39C4925E467B}")
    return Path(achada) if achada else Path.home() / "Downloads"


_vistos: dict[tuple[str, float], dict | None] = {}


def baixados(pasta: Path | None = None) -> list[dict]:
    """Arquivos de build baixados há pouco, do mais novo para o mais antigo. Só abre .build e .zip pequeno."""
    pasta, achados = pasta or _pasta_de_downloads(), []
    try:
        candidatos = [(p, p.stat()) for p in pasta.iterdir() if p.suffix.lower() in (".zip", ".build")]
    except OSError:
        return []
    candidatos = [(p, s) for p, s in candidatos if s.st_size <= MAX_ARQUIVO and time.time() - s.st_mtime < RECENTE]
    for p, s in sorted(candidatos, key=lambda x: x[1].st_mtime, reverse=True)[:12]:
        chave = (str(p), s.st_mtime)
        if chave not in _vistos:
            try:
                g = ler_arquivo(p.name, p.read_bytes())
                _vistos[chave] = {"arquivo": p.name, "titulo": g["titulo"], "autor": g["autor"], "etapas": len(g["etapas"])}
            except (GuiaInvalido, OSError):
                _vistos[chave] = None
        if _vistos[chave]:
            achados.append({**_vistos[chave], "quando": s.st_mtime})
    return achados[:3]


def abrir_baixado(nome: str, pasta: Path | None = None) -> dict:
    """Só um dos arquivos que `baixados` mostrou: o nome vindo da tela nunca vira caminho."""
    pasta = pasta or _pasta_de_downloads()
    if nome not in {a["arquivo"] for a in baixados(pasta)}:
        raise GuiaInvalido(t("Esse arquivo não está mais nos seus downloads."))
    return ler_arquivo(nome, (pasta / nome).read_bytes())
