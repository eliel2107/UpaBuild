"""Evolução: compara duas fotos da build e diz de onde veio a força.

Foto é uma cópia do XML da build. De cada personagem fica uma por ato: enquanto ele está no ato a foto acompanha o
arquivo, e ao passar do nível em que o ato termina ela fica parada, como o personagem era. Na tela Criar build sem
personagem ligado, as fotos são as do plano. Na tela Seguir build, a build do guia também entra na comparação.

A conta parte da foto antiga e põe uma mudança por vez (nível, peças, suportes, passivas), medindo no motor depois de
cada uma. Cada ganho vale em cima do anterior: multiplicados, eles dão a diferença entre as duas fotos.
"""
from __future__ import annotations

import copy
import hashlib
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path

from . import arvore, colar, config, criar, guia, icones, idioma, pob, principal, traducao
from .idioma import t
from .motor import MotorIndisponivel, motor

PASTA = config.ESTADO / "evolucao"
SLOTS = ("Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Belt", "Amulet", "Ring 1", "Ring 2")
DE_QUANTO_EM_QUANTO = 60  # segundos entre uma olhada e outra nos arquivos de build
_trava = threading.RLock()
_guardado: dict[str, object] = {}

LUA = r"""
local J = require("dkjson")
ev_pronto = true
local function grupo_de(nome)
  for gi, g in ipairs(build.skillsTab.socketGroupList) do
    local gema = g.gemList[1]
    if gema and g.enabled ~= false and gema.nameSpec == nome then return gi end
  end
end
function ev_medir(nomes)
  local f, d, o = build.calcsTab:GetMiscCalculator(), {}, nil
  for i, nome in ipairs(nomes) do
    local gi = grupo_de(nome)
    local ok, r = pcall(f, gi and { mainSocketGroup = gi } or {})
    d[i] = gi and ok and r.CombinedDPS or 0
    if ok then o = r end
  end
  o = o or build.calcsTab.mainOutput
  return J.encode({ danos = d, vida = o.TotalEHP or 0, fogo = o.FireResistTotal or o.FireResist or 0, gelo = o.ColdResistTotal or o.ColdResist or 0,
    raio = o.LightningResistTotal or o.LightningResist or 0, caos = o.ChaosResistTotal or o.ChaosResist or 0 })
end
function ev_nos()
  local t = {}
  for id, n in pairs(build.spec.allocNodes) do
    local perto = {}
    for _, x in ipairs(n.linked or {}) do if x.alloc then perto[#perto + 1] = x.id end end
    t[#t + 1] = { id = id, nome = n.dn or "", efeitos = n.sd or {}, tipo = n.type, asc = n.ascendancyName and true or false, perto = perto }
  end
  return J.encode(t)
end
"""


def _no_motor(caminho: Path, funcao, suja: bool = False):
    def tarefa(g, tabela):
        if not g.ev_pronto:
            criar.motor._lua.execute(LUA)
        return funcao(g, tabela)
    return criar._lua(caminho, tarefa, suja)


def _uma_vez(chave: str, fazer):
    if chave not in _guardado:
        if len(_guardado) > 200:
            _guardado.clear()
        _guardado[chave] = fazer()
    return _guardado[chave]


def _marca(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:20]


# ---- fotos dos personagens ---------------------------------------------------
def _pasta_de(arquivo: Path) -> Path:
    """Uma pasta por personagem; o nome dela não precisa dizer quem é."""
    return PASTA / hashlib.sha256(pob.personagem_do_arquivo(arquivo).encode()).hexdigest()[:16]


def ato_do_nivel(nivel: int) -> int:
    return next((a["ato"] for a in criar.atos() if nivel <= a["nivel"]), criar.FIM)


def _fotos_em(pasta: Path) -> dict[int, Path]:
    return {int(p.stem): p for p in pasta.glob("?.xml") if p.stem.isdigit()} if pasta.is_dir() else {}


def fotografar(arquivo: Path) -> None:
    """Guarda a build como foto do ato em que o personagem está. Os atos já passados não mudam mais."""
    try:
        texto = arquivo.read_text(encoding="utf-8")
        ato = ato_do_nivel(pob.ler_build(arquivo).nivel)
    except Exception:  # arquivo pela metade: a próxima olhada pega
        return
    with _trava:
        pasta = _pasta_de(arquivo)
        fotos = _fotos_em(pasta)
        if fotos and ato < max(fotos):
            return
        if ato not in fotos or fotos[ato].read_text(encoding="utf-8") != texto:
            pasta.mkdir(parents=True, exist_ok=True)
            novo = pasta / "_novo.tmp"
            novo.write_text(texto, encoding="utf-8")
            novo.replace(pasta / f"{ato}.xml")


def vigiar() -> None:
    """De tempos em tempos, uma foto de cada build que mudou desde a última olhada."""
    vistos: dict[str, float] = {}

    def laco() -> None:
        while True:
            try:
                atuais: dict[str, Path] = {}
                for p in pob.listar_builds():  # da mais recente para a mais antiga: vale a primeira de cada personagem
                    atuais.setdefault(pob.personagem_do_arquivo(p), p)
                for nome, p in atuais.items():
                    quando = p.stat().st_mtime
                    if vistos.get(nome) != quando:
                        fotografar(p)
                        vistos[nome] = quando
            except Exception:  # pasta fora do ar: tenta na próxima
                pass
            time.sleep(DE_QUANTO_EM_QUANTO)
    threading.Thread(target=laco, daemon=True, name="fotos-por-ato").start()


# ---- de quem é a evolução ---------------------------------------------------------
def _fonte(build: Path | None, id_: str | None) -> dict:
    """As fotos, por ato, e as skills em que o dano é medido."""
    b = criar.ler(id_) if id_ else None
    if b:
        papeis = {"mapa": t("Dano no mapa"), "chefe": t("Dano no chefe")}
        unica = b["skills"]["mapa"]["id"] == b["skills"]["chefe"]["id"]
        skills = [{"id": p, "titulo": t("Dano") if unica else titulo, "nome": b["skills"][p]["nome"], "pt": b["skills"][p]["pt"], "icone": b["skills"][p]["icone"]}
                  for p, titulo in papeis.items() if not (unica and p == "chefe")]
        if not b.get("personagem"):
            fotos = {n: p for n in range(0, b["ato"]) if (p := criar.foto(b["id"], n)).is_file()}
            fotos[b["ato"]] = criar.xml_da(b)
            return {"fotos": fotos, "skills": skills, "atual": b["ato"], "guia": None, "plano": True}
        build = next((p for p in pob.listar_builds() if p.name == b["personagem"]), None)
        if not build:
            raise criar.Recusado(t("A build do personagem ligado não está mais na pasta do PoB2"))
    g = guia._seguido(build) if not b else None
    if not b:
        nome = (g and g["principal"]) or _principal(build)
        skills = [{"id": "dano", "titulo": t("Dano"), "nome": nome, "pt": traducao.gema(nome), "icone": traducao.icone_da_gema(nome)}] if nome else []
    fotografar(build)
    fotos = _fotos_em(_pasta_de(build))
    atual = max(fotos, default=1)
    if g:
        for i, e in enumerate(g["etapas"]):
            if e["nos"] or e["skills"]:
                fotos[f"guia-{i}"] = (build, g, i)
    return {"fotos": fotos, "skills": skills, "atual": atual, "guia": g, "plano": False}


def _principal(caminho: Path) -> str | None:
    b = pob.ler_build(caminho)
    try:
        if skill := principal.escolhida(caminho) or (b.marcada_nao_mede() and motor.skill_trocada(caminho)):
            return skill[1]
    except MotorIndisponivel:
        pass  # sem o motor vale a marcada
    grupos = [s for s in b.skills if s.principal] or b.skills
    return next((x.nome for s in grupos for x in s.gemas if not x.suporte), None)


def _arquivo(fonte: dict, qual: int | str) -> Path:
    foto = fonte["fotos"].get(qual)
    if foto is None:
        raise criar.Recusado(t("Não há foto deste momento"))
    return foto if isinstance(foto, Path) else _do_guia(*foto)


def _do_guia(build: Path, g: dict, i: int) -> Path:
    """O personagem como ficaria com tudo o que o guia pede na etapa: peças, skills, suportes e passivas."""
    e, raiz = g["etapas"][i], ET.fromstring(build.read_text(encoding="utf-8"))
    b, unicos = raiz.find("Build"), guia._dados(build)["unicos"]
    nivel = max(int(b.get("level") or 1), e["nivel"] or 1)
    b.set("level", str(nivel))
    for s in e["skills"]:
        guia._por_skill(build, raiz, {**s, "nivel": s["nivel"]}, nivel, trocar=True)
    for slot in SLOTS:
        if slot in e["itens"]:
            raiz = guia._por_item(raiz, slot, guia._texto_do_item(e["itens"][slot], unicos))
    if e["nos"]:
        spec = _spec(raiz)
        spec.set("nodes", ",".join(map(str, e["nos"])))
        for x in [x for x in spec if x.tag.startswith("WeaponSet")]:
            spec.remove(x)
        for n in sorted(set(e["sets"].values())):
            ET.SubElement(spec, f"WeaponSet{n}", nodes=",".join(k for k, v in e["sets"].items() if v == n))
    return _gravar(raiz, f"guia-{hashlib.sha256(f'{build.name}{g["id"]}{i}'.encode()).hexdigest()[:12]}")


def _gravar(raiz: ET.Element, nome: str) -> Path:
    pasta = PASTA / "_contas"
    pasta.mkdir(parents=True, exist_ok=True)
    p, texto = pasta / f"{nome}.xml", ET.tostring(raiz, encoding="unicode")
    if not p.is_file() or p.read_text(encoding="utf-8") != texto:
        p.write_text(texto, encoding="utf-8")
    return p


# ---- medir e comparar ------------------------------------------------------------------
def _medir(p: Path, skills: list[dict], suja: bool = False) -> dict:
    nomes = [s["nome"] for s in skills]
    r = _no_motor(p, lambda g, t: g.ev_medir(t(nomes)), suja)
    return {**{s["id"]: d for s, d in zip(skills, criar._lista(r.pop("danos")), strict=False)}, **r}


def resumo(build: Path | None, id_: str | None) -> dict:
    """As fotos que existem, com os números de cada uma."""
    f = _fonte(build, id_)
    nomes = "|".join(s["nome"] for s in f["skills"])
    fotos = []
    for qual, foto in f["fotos"].items():
        if not isinstance(foto, Path):
            continue
        b = pob.ler_build(foto)
        numeros = _uma_vez(f"medir {_marca(foto)} {nomes}", lambda foto=foto: _medir(foto, f["skills"]))
        fotos.append({"id": str(qual), "ato": qual, "nivel": b.nivel, "numeros": numeros})
    g = f["guia"]
    return {"skills": f["skills"], "fotos": sorted(fotos, key=lambda x: x["ato"]), "atual": f["atual"], "plano": f["plano"], "atos": criar.atos(),
            "guia": g and {"titulo": g.get("apelido") or g["titulo"], "etapas": [
                {"id": f"guia-{i}", "nome": e["nome"], "nivel": e["nivel"]} for i, e in enumerate(g["etapas"]) if f"guia-{i}" in f["fotos"]]}}


def comparar(build: Path | None, id_: str | None, de: str, ate: str) -> dict:
    f = _fonte(build, id_)
    a, b = (_arquivo(f, int(x) if x.isdigit() else x) for x in (de, ate))
    r = _uma_vez(f"comparar {idioma.atual()} {_marca(a)} {_marca(b)} {'|'.join(s['nome'] for s in f['skills'])}", lambda: _comparar(a, b, f["skills"]))
    return {**r, "desde": desde_quando(f, int(ate)) if ate.isdigit() else {}}


def _spec(raiz: ET.Element) -> ET.Element:
    arv = raiz.find("Tree")
    todos = arv.findall("Spec")
    ativo = int(arv.get("activeSpec") or 1)
    return todos[ativo - 1] if 0 < ativo <= len(todos) else todos[0]


def _ids(spec: ET.Element) -> set[int]:
    return {int(x) for x in re.findall(r"\d+", spec.get("nodes") or "")}


def _por_passivas(raiz: ET.Element, alvo: ET.Element, nos: set[int]) -> None:
    """A árvore do alvo só com estes nós. As joias seguem as da build: os itens delas ainda são os antigos."""
    velha, nova = _spec(raiz), copy.deepcopy(_spec(alvo))
    nova.set("nodes", ",".join(map(str, sorted(nos))))
    for x in list(nova):
        if x.tag == "Sockets":
            nova.remove(x)
        elif x.tag.startswith("WeaponSet"):
            x.set("nodes", ",".join(n for n in re.findall(r"\d+", x.get("nodes") or "") if int(n) in nos))
    nova.extend(copy.deepcopy(velha.findall("Sockets")))
    arv = raiz.find("Tree")
    onde = list(arv).index(velha)
    arv.remove(velha)
    arv.insert(onde, nova)
    raiz.find("Build").set("ascendClassName", alvo.find("Build").get("ascendClassName") or "None")


def _itens(raiz: ET.Element) -> dict[str, str]:
    """O texto de cada peça equipada, por slot."""
    itens = raiz.find("Items")
    conjunto = guia._ativo(itens, "ItemSet", "activeItemSet") if itens is not None else None
    if conjunto is None:
        return {}
    textos = {i.get("id"): "".join(i.itertext()).strip() for i in itens.findall("Item")}
    return {s.get("name"): textos[s.get("itemId")] for s in conjunto.findall("Slot") if s.get("name") in SLOTS and textos.get(s.get("itemId"))}


def _tirar_item(raiz: ET.Element, slot: str) -> None:
    for s in guia._ativo(raiz.find("Items"), "ItemSet", "activeItemSet").findall("Slot"):
        if s.get("name") == slot:
            s.set("itemId", "0")


def _igual(a: str | None, b: str | None) -> bool:
    def limpa(t: str | None) -> str:
        return "\n".join(x.strip() for x in (t or "").splitlines() if not x.strip().startswith("Unique ID:"))
    return limpa(a) == limpa(b)


def _peca(texto: str, unicos: dict) -> dict:
    e = ET.Element("Item", id="1")
    e.text = texto
    i = pob._ler_item(e)
    peca = {"nome": i.nome, "base": i.base, "raridade": i.raridade, "mods": [traducao.mod(m) for m in i.mods], "implicitos": [traducao.mod(m) for m in i.implicitos]}
    u = unicos.get(i.nome) if i.raridade == "UNIQUE" else None
    if u and texto.strip() == f"Rarity: UNIQUE\n{u['texto']}".strip():  # veio do guia, com as faixas do PoB2 no lugar dos valores
        peca["mods"], peca["implicitos"] = guia._mods_do_unico(u), []
    traducao.nomes_do_item(peca)
    # o item mágico traz o nome inteiro no lugar da base: a imagem é achada pela base de verdade
    peca["imagem"] = next((c for c in icones._candidatos(i.nome, i.base, i.raridade) if colar.base(c)), i.base)
    return peca


def _skills(raiz: ET.Element) -> dict[str, ET.Element]:
    """Cada skill ligada, pelo nome da gema ativa."""
    return {guia._nome_do_grupo(g): g for g in guia._grupos(raiz) if guia._nome_do_grupo(g) and g.get("enabled") != "false"}


def _suportes(grupo: ET.Element | None) -> list[str]:
    return [] if grupo is None else [g.get("nameSpec") or "" for g in grupo if "Support" in (g.get("gemId") or "") and g.get("enabled") != "false"]


def _gema(nome: str) -> dict:
    return {"nome": nome, "pt": traducao.gema(nome), "icone": traducao.icone_da_gema(nome)}


def pedacos(nos: list[dict], ja: set[int]) -> list[dict]:
    """As passivas novas em grupos: cada notável com o caminho até ele, do mais perto ao mais longe do que já havia."""
    por_id = {n["id"]: n for n in nos}
    tem = {i for i in por_id if i in ja or por_id[i]["tipo"] in ("ClassStart", "AscendClassStart")}
    saida = []
    while True:
        pai: dict[int, int | None] = dict.fromkeys(tem)
        fila, achou = deque(tem), None
        while fila and achou is None:
            atual = fila.popleft()
            for v in sorted(por_id[atual]["perto"]):
                if v in por_id and v not in pai:
                    pai[v] = atual
                    fila.append(v)
                    if por_id[v]["tipo"] in ("Notable", "Keystone"):
                        achou = v
                        break
        if achou is None:
            break
        caminho, p = [], achou
        while p is not None and p not in tem:
            caminho.append(p)
            p = pai[p]
        tem |= set(caminho)
        n = por_id[achou]
        saida.append({"nos": caminho, "nome": n["nome"], "efeitos": n["efeitos"], "asc": n["asc"], "id": achou})
    resto = [i for i in por_id if i not in tem]
    if resto:
        saida.append({"nos": resto, "nome": "Outras passivas", "efeitos": [], "asc": all(por_id[i]["asc"] for i in resto), "id": None})
    return saida


def _comparar(de: Path, ate: Path, skills: list[dict]) -> dict:
    raiz, alvo = (ET.fromstring(p.read_text(encoding="utf-8")) for p in (de, ate))
    inicio = atual = _medir(de, skills)
    fim, passos = _medir(ate, skills), []

    def anotar(**passo) -> None:
        nonlocal atual
        antes, atual = atual, _medir(_gravar(raiz, "_passo"), skills, suja=True)
        passos.append({**passo, "de": antes, "para": atual})

    # 1. nível, com as gemas que sobem junto e o que o jogo muda a cada ato
    b0, b1 = raiz.find("Build"), alvo.find("Build")
    nivel0, nivel1 = int(b0.get("level") or 1), int(b1.get("level") or 1)
    minhas, dele = _skills(raiz), _skills(alvo)
    for nome, grupo in minhas.items():
        if nome in dele:
            for x, y in zip([g for g in grupo if "Support" not in (g.get("gemId") or "")], [g for g in dele[nome] if "Support" not in (g.get("gemId") or "")], strict=False):
                x.set("level", y.get("level") or "1")
    b0.set("level", str(nivel1))
    for velho in raiz.findall("Config"):
        raiz.remove(velho)
    raiz.extend(copy.deepcopy(alvo.findall("Config")))
    anotar(tipo="nivel", nome=t("Nível {0}", nivel1) if nivel1 != nivel0 else t("Gemas e campanha"))

    # 2. peças
    antes, depois = _itens(raiz), _itens(alvo)
    for slot in SLOTS:
        if _igual(antes.get(slot), depois.get(slot)):
            continue
        if slot in depois:
            raiz = guia._por_item(raiz, slot, depois[slot])
        else:
            _tirar_item(raiz, slot)
        anotar(tipo="peca", slot=slot, nome=slot)

    # 3. skills novas e suportes
    for nome, grupo in dele.items():
        meu = _skills(raiz).get(nome)
        a, b = _suportes(meu), _suportes(grupo)
        if meu is not None and sorted(a) == sorted(b):
            continue
        grupos = guia._grupos(raiz)
        onde = list(grupos).index(meu) if meu is not None else len(grupos)
        if meu is not None:
            grupos.remove(meu)
        grupos.insert(onde, copy.deepcopy(grupo))
        anotar(tipo="suporte" if meu is not None else "skill", skill=_gema(nome), nome=traducao.gema(nome),
               entrou=[_gema(x) for x in b if x not in a], saiu=[_gema(x) for x in a if x not in b])

    # 4. passivas: as novas, uma por notável, e depois as devolvidas
    nos0, nos1 = _ids(_spec(raiz)), _ids(_spec(alvo))
    tem = set(nos0)
    for p in pedacos(criar._lista(_no_motor(ate, lambda g, t: g.ev_nos())), nos0):
        novos = set(p["nos"]) - nos0
        if not novos:
            continue
        tem |= novos
        _por_passivas(raiz, alvo, tem)
        no = arvore.em_portugues({"id": p["id"], "nome": p["nome"], "efeitos": p["efeitos"]}) if p["id"] else p
        anotar(tipo="ascendencia" if p["asc"] else "passiva", nome=no["nome"], efeitos=no["efeitos"], pontos=len(novos))
    if nos0 - nos1:
        _por_passivas(raiz, alvo, nos1)
        anotar(tipo="devolvida", nome=t("{0} passivas devolvidas", len(nos0 - nos1)) if len(nos0 - nos1) != 1 else t("1 passiva devolvida"), efeitos=[], pontos=-len(nos0 - nos1))

    # 5. o que sobrou: joias, frascos, patuás e skills que saíram
    if any(abs((fim[k] or 0) - (atual[k] or 0)) > 0.004 * max(abs(atual[k] or 0), 1) for k in [*(s["id"] for s in skills), "vida"]):
        passos.append({"tipo": "resto", "nome": t("Joias, frascos e o resto"), "de": atual, "para": fim})
    unicos = guia._dados(ate)["unicos"]
    return {
        "de": {"nivel": nivel0, "numeros": inicio, "itens": {s: _peca(t, unicos) for s, t in antes.items()}},
        "ate": {"nivel": nivel1, "numeros": fim, "itens": {s: _peca(t, unicos) for s, t in depois.items()}},
        "passos": passos,
    }


def desde_quando(f: dict, ate: int) -> dict[str, int]:
    """Em que ato entrou cada peça que o personagem usava nesta foto."""
    atos = sorted(k for k in f["fotos"] if isinstance(k, int) and k <= ate)
    textos = {a: _itens(ET.fromstring(f["fotos"][a].read_text(encoding="utf-8"))) for a in atos}
    saida = {}
    for slot, texto in textos[atos[-1]].items() if atos else ():
        desde = atos[-1]
        for a in reversed(atos):
            if not _igual(textos[a].get(slot), texto):
                break
            desde = a
        saida[slot] = desde
    return saida
