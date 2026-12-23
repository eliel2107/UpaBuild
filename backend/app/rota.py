"""Modo campanha: em que parte da rota o jogador está, o que fazer ali e o que a build pede agora.

Tudo sai do Client.txt (área, nível e morte), que o jogo escreve sozinho. O log não conta missão feita, então os passos
de dentro da área é o jogador que marca. A rota dos seis atos está em partes.py e o progresso, em estado/rota.json, uma
passagem por personagem.
"""
from __future__ import annotations

import json
import re
import threading
import xml.etree.ElementTree as ET
from datetime import datetime
from functools import lru_cache

from . import arvore, campanha, config, guia, pob, registro, traducao
from .idioma import t
from .partes import _FIGURAS, OBRIGATORIO, PARTES, PULA

ESTADO = config.ESTADO / "rota.json"
PARADO = 30 * 60  # segundos sem nada no log: o jogador saiu de perto, e isso não conta como tempo na área
MUITO_ABAIXO = 2  # níveis abaixo da área a partir dos quais a janelinha avisa; sobe 1 a cada 16 níveis, como a perda de experiência
GUARDADAS = 20  # passagens antigas que ficam no arquivo
# cidade -> como a rota a chama e o que fazer ao chegar nela pela primeira vez
CIDADES = {
    "G1_town": ("Acampamento Clearfell", "Fale com Una e Renly."),
    "G2_town": ("A Caravana Ardura", "Fale com O Encapuzado e Asala: eles abrem o mapa do deserto."),
    "G3_town": ("Acampamento Zigurate", "Fale com Alva, Oswald e O Encapuzado."),
    "G4_town": ("Kingsmarch", "Fale com todos, pegue a carta de navegação e vá até Makoru."),
    "G5_town": ("O Refúgio", "Fale com Cedrus, O Encapuzado e Elwynian."),
    "G6_town": ("Tudo o que Resta", "Fale com O Encapuzado."),
}
# atos com áreas em qualquer ordem -> como ir de uma para outra
_VOLTA = {2: "Volte à caravana e fale com Zarka.", 4: "Volte ao navio e navegue para outra ilha.", 6: "Volte à Extensão Corrompida."}
_MESMA = {"G2_3s": "G2_3", "G2_8a": "G2_8", "G4_8a": "G4_8b", "G4_11_1a": "G4_11_1b"}  # versões da mesma área no jogo
_AREAS = {p["area"] for p in PARTES}
_trava = threading.RLock()
_lido: tuple | None = None  # assinatura do Client.txt já aplicada


# --- progresso ---------------------------------------------------------------------------
def _novo() -> dict:
    return {"lido": "", "ultimo": "", "area": None, "atual": None, "passagens": []}


def _ler() -> dict:
    try:
        d = json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _novo()
    return {**_novo(), **d} if isinstance(d, dict) else _novo()


def _salvar(e: dict) -> None:
    sobra = len(e["passagens"]) - GUARDADAS
    if sobra > 0 and e["atual"] is not None and e["atual"] >= sobra:
        e["passagens"], e["atual"] = e["passagens"][sobra:], e["atual"] - sobra
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    temporario = ESTADO.with_suffix(".tmp")
    temporario.write_text(json.dumps(e, ensure_ascii=False), encoding="utf-8")
    temporario.replace(ESTADO)


def _abrir_passagem(e: dict) -> dict:
    e["passagens"].append({"nome": None, "nivel": 1, "parte": 0, "maior": 0, "areas": [], "segundos": {}, "mortes": {}, "feitos": {},
                           "vistas": [], "certa": 0, "niveis": {}})
    e["atual"] = len(e["passagens"]) - 1
    return e["passagens"][-1]


def _atual(e: dict) -> dict | None:
    return e["passagens"][e["atual"]] if e["atual"] is not None else None


def parte_da_area(area: str, passou: list[str]) -> int | None:
    """A última parte desta área que já está liberada pelas áreas por onde o jogador passou."""
    cabem = [i for i, p in enumerate(PARTES) if p["area"] == area and set(p["depois_de"]) <= set(passou)]
    return cabem[-1] if cabem else None


def _completar(p: dict) -> dict:
    """Os campos que as passagens gravadas antes dos atos 2 a 6 não têm."""
    p.setdefault("vistas", list(range(p["maior"] + 1)))
    p.setdefault("certa", p["maior"])  # tudo o que é obrigatório antes desta parte já foi feito
    p.setdefault("niveis", {})
    return p


def _entrar(p: dict, area: str) -> None:
    _completar(p)
    parte = parte_da_area(area, p["areas"])
    if parte is None:
        # chegar à cidade que a parte aponta também prova que a parte acabou
        if area in CIDADES and PARTES[p["parte"]]["sai"] == CIDADES[area][0]:
            p["certa"] = max(p["certa"], p["parte"] + 1)
        return
    p["parte"], p["maior"] = parte, max(p["maior"], parte)
    if parte not in p["vistas"]:
        p["vistas"].append(parte)
    if not PARTES[parte]["livre"]:
        p["certa"] = max(p["certa"], parte)
    if area not in p["areas"]:
        p["areas"].append(area)


def avancar(e: dict, eventos: list[tuple]) -> dict:
    """Aplica no progresso os eventos do log que ainda não tinham sido vistos."""
    for quando, tipo, valor in eventos:
        marca = quando.isoformat()
        if marca <= e["lido"]:
            continue
        p, na_rota = _atual(e), e["area"] in _AREAS
        if p and na_rota and e["ultimo"]:
            passou = (quando - datetime.fromisoformat(e["ultimo"])).total_seconds()
            if passou <= PARADO:
                p["segundos"][e["area"]] = p["segundos"].get(e["area"], 0) + int(passou)
        e["ultimo"] = marca
        if tipo == "abriu":
            e["area"] = None
        elif tipo == "area":
            valor, nivel_da_area = valor
            valor = _MESMA.get(valor, valor)
            e["area"] = valor
            if valor in _AREAS:
                # personagem novo começa na primeira área; morrer nela não é começar de novo
                if p is None or (valor == PARTES[0]["area"] and set(p["areas"]) - {valor}):
                    p = _abrir_passagem(e)
                _entrar(p, valor)
                p["niveis"][valor] = nivel_da_area
            elif p and valor in CIDADES:
                _entrar(p, valor)
        elif tipo == "nivel" and (na_rota or e["area"] in CIDADES):
            nome, nivel = valor
            if p is None or (p["nome"] and p["nome"] != nome):  # trocou de personagem no meio da campanha
                achada = next((i for i in reversed(range(len(e["passagens"]))) if e["passagens"][i]["nome"] == nome), None)
                if achada is None:
                    p = _abrir_passagem(e)
                else:
                    e["atual"], p = achada, e["passagens"][achada]
                _entrar(p, e["area"])
            p["nome"], p["nivel"] = nome, nivel
        elif tipo == "morte" and na_rota and p and p["nome"] in (None, valor):
            p["mortes"][e["area"]] = p["mortes"].get(e["area"], 0) + 1
    if eventos:
        e["lido"] = max(e["lido"], eventos[-1][0].isoformat())
    return e


def _em_dia() -> dict:
    """O progresso com o que o jogo escreveu até agora."""
    global _lido
    with _trava:
        e, marca = _ler(), registro.assinatura()
        if marca and marca != _lido:
            antes = json.dumps(e)
            avancar(e, registro.eventos())
            if json.dumps(e) != antes:
                _salvar(e)
            _lido = marca
        return e


def na_campanha() -> bool:
    """Se o jogador está numa área da rota, ou numa cidade no meio dela, com uma passagem em andamento."""
    e = _em_dia()
    p = _atual(e)
    if p is None or e["area"] in _AREAS:
        return p is not None
    # personagem que já acabou, ou que está atos à frente desta passagem, só está de visita na cidade
    return e["area"] in CIDADES and p["maior"] < len(PARTES) - 1 and int(e["area"][1]) - PARTES[p["parte"]]["ato"] <= 1


def marcar(parte: int, passo: int, feito: bool) -> None:
    if not (0 <= parte < len(PARTES) and 0 <= passo < len(PARTES[parte]["passos"])):
        raise ValueError(t("Passo desconhecido."))
    with _trava:
        e = _em_dia()
        p = _atual(e)
        if p is None:
            raise ValueError(t("Nenhum personagem na campanha."))
        p["feitos"][f"{parte}.{passo}"] = feito
        _salvar(e)


# --- o que a build pede ------------------------------------------------------------------
_NUMERO = r"(?:[1-6]|i{1,3}|iv|vi?)"
_ATOS = re.compile(rf"\b(?:acts?|atos?|actos?)\s*({_NUMERO}\b(?:\s*(?:-|–|&|,|/|\+|to|a|e|y|and)\s*{_NUMERO}\b)*)", re.I)
_ROMANOS = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6}
_NIVEL_DA_GEMA = (0, 3, 6, 10, 14, 18, 22, 26, 31, 36, 41, 46, 52, 58)  # nível do personagem para usar a gema de nível 1, 2, 3...


@lru_cache(maxsize=1)
def _gemas() -> dict:
    return json.loads((config.DADOS / "gems.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _nos() -> dict[int, tuple[str, bool]]:
    """Nome em inglês e se é notável, de cada passiva da árvore do PoB2. Sem o PoB2, vazio: a dica só fica mais curta."""
    try:
        texto = (config.RAIZ / "motor/pob2/src/TreeData/1_0/tree.lua").read_text(encoding="utf-8")
    except OSError:
        return {}
    saida = {}
    for i, corpo in re.findall(r"\n\t\t\[(\d+)\]=\{(.*?)\n\t\t\}", texto, re.S):
        if nome := re.search(r'\n\t\t\tname="([^"]+)"', corpo):
            saida[int(i)] = (nome.group(1), "\n\t\t\tisNotable=true" in corpo)
    return saida


def abre_no_nivel(id_da_gema: str) -> int:
    degrau = int((_gemas().get(id_da_gema) or {}).get("Tier") or 1)
    return max(1, _NIVEL_DA_GEMA[min(max(degrau, 1), len(_NIVEL_DA_GEMA)) - 1])


def _passivas(caminho) -> set[int]:
    tree = ET.parse(caminho).getroot().find("Tree")
    specs = tree.findall("Spec") if tree is not None else []
    if not specs:
        return set()
    ativa = int(tree.get("activeSpec") or 1) - 1
    return {int(n) for n in (specs[ativa if 0 <= ativa < len(specs) else 0].get("nodes") or "").split(",") if n.strip().isdigit()}


def conselho(etapa: dict, tem: dict[str, set[str]], postas: set[int], nivel: int) -> dict:
    """Gemas da etapa, a próxima gema ou suporte que falta e o próximo ponto. `tem`: skill da build -> suportes nela."""
    gemas = [{"nome": traducao.gema(s["nome"]), "icone": traducao.icone_da_gema(s["nome"]), "nivel": abre_no_nivel(s["id"]),
              "alvo": False} for s in etapa["skills"]]
    dica = None
    for s, g in sorted(zip(etapa["skills"], gemas, strict=True), key=lambda x: x[1]["nivel"]):
        falta = next((x for x in s["suportes"] if x["nome"] not in tem.get(s["nome"], set())), None)
        if s["nome"] not in tem:
            texto = t("Faça a gema {0}", g["nome"]) if g["nivel"] <= nivel else t("No nível {0}, faça {1}", g["nivel"], g["nome"])
            dica = {"icone": g["icone"], "texto": texto}
        elif falta:
            dica = {"icone": traducao.icone_da_gema(falta["nome"]),
                    "texto": t("Falta o suporte {0} em {1}", traducao.gema(falta["nome"]), g["nome"])}
        if dica:
            g["alvo"] = True
            break
    ponto, faltam = None, [n for n in dict.fromkeys(etapa["nos"]) if n not in postas]
    if faltam:
        nomes = arvore._pt()

        def nome(n: int) -> str:
            return (nomes.get(str(n)) or {}).get("n") or _nos().get(n, ("", False))[0]
        rumo = next((n for n in faltam if _nos().get(n, ("", False))[1]), None)
        if nome(faltam[0]):
            ponto = {"nome": nome(faltam[0]), "rumo": nome(rumo) if rumo and rumo != faltam[0] else None}
    return {"gemas": gemas, "dica": dica, "ponto": ponto}


def atos_da_etapa(nome: str) -> set[int]:
    """"ACT 5&6" -> {5, 6}; "Atos 1-3" -> {1, 2, 3}; "Endgame" -> vazio."""
    achado = _ATOS.search(nome or "")
    if not achado:
        return set()
    numeros = [int(x) if x.isdigit() else _ROMANOS[x.lower()] for x in re.findall(rf"\b{_NUMERO}\b", achado.group(1), re.I)]
    if re.search(r"-|–|\bto\b|\ba\b", achado.group(1), re.I):
        return set(range(min(numeros), max(numeros) + 1))
    return set(numeros)


def _build(nome: str | None, nivel: int, ato: int) -> dict | None:
    """Só com uma build do personagem no painel e um guia seguido que tenha etapa deste ato."""
    caminho = next((a for a in pob.listar_builds() if nome and pob.personagem_do_arquivo(a) == nome.lower()), None)
    seguido = guia._seguido(caminho) if caminho else None
    etapa = next((x for x in seguido["etapas"] if ato in atos_da_etapa(x["nome"])), None) if seguido else None
    if not etapa:
        return None
    tem: dict[str, set[str]] = {}
    for g in pob.ler_build(caminho).skills:
        tem.setdefault(g.gemas[0].nome, set()).update(x.nome for x in g.gemas[1:])
    return conselho(etapa, tem, _passivas(caminho), nivel)


# --- resposta ----------------------------------------------------------------------------
def _minutos(segundos: int | None) -> float | None:
    return round(segundos / 60, 1) if segundos else None


def _saida(p: dict, i: int, area: str | None) -> tuple[str, str]:
    """Para onde ir depois da parte `i` e como. Onde a ordem é livre, a primeira área que falta."""
    parte = PARTES[i]
    sai, como, ato = parte["sai"], parte["como"], parte["ato"]
    if area in CIDADES and sai == CIDADES[area][0] and i + 1 < len(PARTES):
        return PARTES[i + 1]["nome"], CIDADES[area][1]
    # a parte com esse nome que vem depois desta; se não há, a que ficou para trás
    alvo = min((j for j, x in enumerate(PARTES) if x["ato"] == ato and x["nome"] == sai), key=lambda j: (j < i, j), default=None)
    if not (alvo is not None and PARTES[alvo]["livre"]) and not (parte["livre"] and ato in _VOLTA):
        return sai, como
    if alvo is not None and PARTES[alvo]["livre"] and alvo not in p["vistas"]:
        return sai, como
    # o trecho livre em volta desta parte, e o que vem logo depois dele
    ini = fim = i if parte["livre"] else alvo
    while PARTES[ini - 1]["livre"]:
        ini -= 1
    while PARTES[fim]["livre"]:
        fim += 1
    falta = next((j for j in range(ini, fim) if j not in p["vistas"] and any(s["tipo"] != PULA for s in PARTES[j]["passos"])), fim)
    if PARTES[falta]["nome"] == sai:
        return sai, como
    if ato not in _VOLTA:
        como = "A entrada fica nesta área."
    elif falta == fim:
        como = PARTES[fim - 1]["como"]
    elif parte["livre"]:
        como = _VOLTA[ato]
    return PARTES[falta]["nome"], como


def montar() -> dict:
    e = _em_dia()
    p = _atual(e)
    if p is None:
        return {"passagem": False}
    _completar(p)
    i = p["parte"]
    parte, area = PARTES[i], PARTES[i]["area"]
    do_ato = [j for j, x in enumerate(PARTES) if x["ato"] == parte["ato"]]
    nivel_area = p["niveis"].get(area, parte["nivel"])  # no Ato 4 o nível da ilha depende da ordem
    sai, como = _saida(p, i, e["area"])
    pegos = campanha.marcadas(p["nome"]) if p["nome"] else {}
    passos = [{**{k: s[k] for k in ("texto", "tipo", "ganho", "dica")}, "icone": _FIGURAS[s["figura"]],
               # obrigatório de uma parte que ficou para trás só pode estar feito
               "feito": p["feitos"].get(f"{i}.{n}", s["bonus"] in pegos or (s["tipo"] == OBRIGATORIO and i < p["certa"]))}
              for n, s in enumerate(parte["passos"])]
    volta = bool(parte["depois_de"])
    # compara com a passagem que foi mais longe
    outras = sorted((x for x in e["passagens"] if x is not p and x["nome"] and area in x["segundos"]), key=lambda x: x["maior"])
    return {
        "passagem": True, "personagem": p["nome"], "nivel": p["nivel"], "parte": i, "nome": parte["nome"], "ato": parte["ato"],
        "trilha": ["aqui" if j == i else "foi" if j in p["vistas"] or (j < p["certa"] and not PARTES[j]["livre"]) else "" for j in do_ato],
        "nivel_area": nivel_area, "na_cidade": e["area"] in CIDADES, "sai": sai, "como": como, "passos": passos,
        "abaixo": max(0, nivel_area - p["nivel"]), "nivel_baixo": nivel_area - p["nivel"] >= MUITO_ABAIXO + nivel_area // 16,
        "volta": volta, "minutos": _minutos(p["segundos"].get(area)), "mortes": p["mortes"].get(area, 0),
        "outro": {"nome": outras[-1]["nome"], "minutos": _minutos(outras[-1]["segundos"][area])} if outras and not volta else None,
        "build": _build(p["nome"], p["nivel"], parte["ato"]),
    }
