"""Seguir build: compara a build de outra pessoa com a do jogador e monta o passo a passo.

O arquivo do guia e o código do PoB2 não trazem explicação nenhuma. Tudo o que a tela diz (por que é bom, o que pesa
contra, o que usar no lugar) sai do motor: cada mudança é aplicada numa cópia da build do jogador, com a skill do guia
como principal, e comparada com ela. Cada ganho é medido sozinho, então eles não se somam.

As builds guardadas e quem segue cada uma ficam em estado/guias.json. A build do jogador no PoB2 não é alterada.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import os
import re
import threading
import xml.etree.ElementTree as ET
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import arvore, avaliar, busca, colar, config, economia, fora_do_jogo, idioma, mods, pob, traducao
from .guia_leitura import GuiaInvalido
from .motor import motor
from .idioma import t

ESTADO = config.ESTADO / "guias.json"
PASTA = config.ESTADO / "guia"
RES = ("FireResist", "ColdResist", "LightningResist", "ChaosResist")
ATRIBUTOS = (("str", "Str"), ("dex", "Dex"), ("int", "Int"))

PRONTA = 80  # % das passivas a partir da qual uma etapa conta como feita
JA_PASSOU = 88  # % das passivas a partir da qual os itens dela não interessam mais
VALE = 2.0  # ganho mínimo (% de dano + % de vida efetiva) para virar passo
TETO_DO_SUBSTITUTO = 1.0  # Divine: acima disso não é substituto para quem ainda não tem a peça
BLOQUEADAS = 4  # quantas passivas ainda sem ponto livre aparecem
GIGANTE = "Giant's Blood"  # arma de duas mãos numa mão só, com os atributos dela triplicados

_trava = threading.RLock()
_medidas: dict[tuple, dict] = {}
_dicionario: dict | None = None


# --- o que está guardado ---------------------------------------------------------
def _tudo() -> dict:
    """{"builds": {id: guia}, "personagens": {nome: {"atual": id, "feitos": {id: [...]}, "principal": {id: skill}}}}"""
    try:
        d = json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict) or not d:
        return {"builds": {}, "personagens": {}}
    return d if "personagens" in d else _do_formato_antigo(d)


def _do_formato_antigo(d: dict) -> dict:
    """Antes era um guia por arquivo de build, com os passos feitos dentro dele."""
    novo: dict = {"builds": {}, "personagens": {}}
    for arquivo, g in d.items():
        g = dict(g)
        feitos, id_ = g.pop("feitos", []), _id(g)
        novo["builds"][id_] = g
        novo["personagens"][_dono(Path(arquivo))] = {"atual": id_, "feitos": {id_: feitos}, "principal": {}}
    return novo


def _id(g: dict) -> str:
    """A mesma build trazida de novo tem o mesmo id, e o que foi feito nela continua."""
    # sem os frascos e patuás, que versões antigas não liam: quem traz a build de novo para vê-los não perde o progresso
    etapas = [{k: v for k, v in e.items() if k != "cinto"} for e in g["etapas"]]
    return hashlib.sha256(json.dumps([g["autor"], g["classe"], etapas], sort_keys=True).encode()).hexdigest()[:16]


def _dono(caminho: Path) -> str:
    """O personagem, e não o arquivo: a build salva no PoB2 e a automática seguem o mesmo guia."""
    return pob.personagem_do_arquivo(caminho)


def _salvar(tudo: dict) -> None:
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    temporario = ESTADO.with_suffix(".tmp")
    temporario.write_text(json.dumps(tudo, ensure_ascii=False), encoding="utf-8")
    os.replace(temporario, ESTADO)


def _de(tudo: dict, caminho: Path) -> dict:
    return tudo["personagens"].setdefault(_dono(caminho), {"atual": None, "feitos": {}, "principal": {}})


def _seguido(caminho: Path) -> dict | None:
    """O guia que o personagem segue, com o que é só dele: passos feitos e skill que mede o dano."""
    tudo = _tudo()
    eu = _de(tudo, caminho)
    g = tudo["builds"].get(eu["atual"])
    return g and {**g, "id": eu["atual"], "feitos": eu["feitos"].get(eu["atual"], []),
                  "principal": eu["principal"].get(eu["atual"], g["principal"])}


def _guia(caminho: Path) -> dict:
    g = _seguido(caminho)
    if not g:
        raise GuiaInvalido(t("Nenhuma build para seguir neste personagem."))
    return g


def seguir(caminho: Path, id_: str | None) -> None:
    """Liga o personagem a uma build guardada, ou a nenhuma. O que já foi feito em cada uma fica guardado."""
    with _trava:
        tudo = _tudo()
        if id_ and id_ not in tudo["builds"]:
            raise GuiaInvalido(t("Essa build não está mais na lista."))
        _de(tudo, caminho)["atual"] = id_
        _salvar(tudo)


def apagar(id_: str) -> None:
    with _trava:
        tudo = _tudo()
        if not tudo["builds"].pop(id_, None):
            raise GuiaInvalido(t("Essa build não está mais na lista."))
        for p in tudo["personagens"].values():
            p["atual"] = None if p["atual"] == id_ else p["atual"]
            p["feitos"].pop(id_, None)
            p["principal"].pop(id_, None)
        _salvar(tudo)


def renomear(id_: str, nome: str) -> None:
    """O nome que o jogador deu à build. Vazio volta ao que veio com ela."""
    with _trava:
        tudo = _tudo()
        g = tudo["builds"].get(id_)
        if not g:
            raise GuiaInvalido(t("Essa build não está mais na lista."))
        nome = " ".join(nome.split())
        g["apelido"] = nome if nome != g["titulo"] else ""
        _salvar(tudo)


def _nomes(g: dict) -> dict:
    return {"titulo": g.get("apelido") or g["titulo"], "original": g["titulo"]}


def personagens() -> list[dict]:
    """Um por personagem, com a build mais recente dele."""
    vistos: dict[str, dict] = {}
    for arquivo in pob.listar_builds():
        if _dono(arquivo) in vistos:
            continue
        try:
            b = pob.ler_build(arquivo)
        except Exception:  # arquivo pela metade ou que não é build
            continue
        vistos[_dono(arquivo)] = {"arquivo": arquivo.name, "nome": arquivo.stem.removesuffix(pob.SUFIXO), "classe": b.classe, "nivel": b.nivel}
    return list(vistos.values())


def listar() -> dict:
    tudo, meus = _tudo(), personagens()
    segue = {p["arquivo"]: tudo["personagens"].get(_dono(Path(p["arquivo"])), {}).get("atual") for p in meus}
    return {
        "builds": [{"id": i, **_nomes(g), **{k: g[k] for k in ("autor", "classe", "link")}, "etapas": len(g["etapas"]),
                    "seguem": [a for a, atual in segue.items() if atual == i]} for i, g in reversed(tudo["builds"].items())],
        "personagens": meus,
    }


def ligar_pela_classe(caminho: Path, id_: str) -> str | None:
    """Build recém-guardada: se só um personagem é da classe dela, ele passa a segui-la. Devolve o arquivo dele.
    Com mais de um, ou nenhum, quem escolhe é o jogador."""
    classe = _tudo()["builds"][id_]["classe"]
    da_classe = [p["arquivo"] for p in personagens() if p["classe"] == classe]
    if not classe:
        da_classe = [caminho.name]
    if len(da_classe) != 1:
        return None
    seguir(Path(da_classe[0]), id_)
    return da_classe[0]


def feito(caminho: Path, passo: str, sim: bool) -> None:
    with _trava:
        g, tudo = _guia(caminho), _tudo()
        _de(tudo, caminho)["feitos"][g["id"]] = sorted((set(g["feitos"]) | {passo}) if sim else (set(g["feitos"]) - {passo}))
        _salvar(tudo)


def escolher_principal(caminho: Path, skill: str) -> None:
    with _trava:
        g, tudo = _guia(caminho), _tudo()
        if not any(s["nome"] == skill for e in g["etapas"] for s in e["skills"]):
            raise GuiaInvalido(t("Essa skill não é do guia."))
        _de(tudo, caminho)["principal"][g["id"]] = skill
        _salvar(tudo)


def marcar(caminho: Path, etapa: int, nos: list[int]) -> None:
    """O jogador pôs no jogo estas passivas do guia."""
    e = _etapa(_guia(caminho), etapa)
    if not nos or not set(nos) <= set(e["nos"]):
        raise GuiaInvalido(t("Essas passivas não são desta etapa do guia."))
    sets = {i: e["sets"][str(i)] for i in nos if str(i) in e["sets"]}
    arvore.marcar_caminho(caminho, nos, sets)


def _etapa(g: dict, i: int) -> dict:
    if not 0 <= i < len(g["etapas"]):
        raise GuiaInvalido(t("Essa etapa não existe no guia."))
    return g["etapas"][i]


# --- trazer uma build ---------------------------------------------------------------
def _norma(codigo: str) -> str:
    """O mesmo código de gema aparece escrito de jeitos diferentes nos arquivos e no PoB2."""
    return codigo.replace("Items/Gem/", "Items/Gems/").replace("UniqueSkillGem", "SkillGem")


def _dados(caminho: Path) -> dict:
    """Gemas, passivas e únicos do motor. Lido uma vez por execução: só muda com a versão do PoB2."""
    global _dicionario
    if _dicionario is None:
        d = motor.dicionario(caminho)
        unicos = {}
        for texto in d["unicos"]:
            linhas = [x.strip() for x in texto.strip().splitlines()]
            base = next((x for x in linhas[1:4] if colar.base(x)), None)
            if base:
                nivel = re.search(r"^(?:Requires Level|LevelReq:) (\d+)", "\n".join(linhas), re.M)
                unicos[linhas[0]] = {
                    "nome": linhas[0], "base": base, "texto": texto.strip(), "tipo": colar.base(base)["type"],
                    "nivel": max(int(nivel.group(1)) if nivel else 0, (colar.base(base).get("req") or {}).get("level", 0)),
                }
        _dicionario = {"nos": d["nos"], "gemas": {_norma(k): v for k, v in d["gemas"].items()}, "unicos": unicos,
                        "asc": {int(k): v for k, v in d["asc"].items()}}
    return _dicionario


def trazer(caminho: Path, lido: dict) -> str:
    """Troca os códigos do arquivo pelos dados do motor e guarda a build. Devolve o id dela."""
    d = _dados(caminho)
    fora, etapas = 0, []

    def gema(codigo: str | None) -> dict | None:
        g = d["gemas"].get(_norma(codigo or ""))
        return {k: g.get(k) for k in ("id", "nome", "skill", "variante")} if g else None

    for e in lido["etapas"]:
        ids = [int(x) if lido["origem"] == "codigo" else d["nos"].get(x) for x in e["nos"]]
        fora += ids.count(None)
        sets = {str(n): e["sets"][x] for x, n in zip(e["nos"], ids, strict=True) if n is not None and x in e["sets"]}
        skills, vistas = [], set()
        for s in e["skills"]:
            g = gema(s["id"])
            if g and g["nome"] not in vistas:
                vistas.add(g["nome"])
                skills.append({**g, "nivel": s["nivel"], "suportes": [x for x in map(gema, s["suportes"]) if x]})
        itens, itens2 = {}, {}
        for de, para in ((e["itens"], itens), (e.get("itens2") or {}, itens2)):
            for slot, item in de.items():
                if item.get("unico") in d["unicos"] or (item.get("base") and colar.base(item["base"])):
                    para[slot] = item
                else:
                    fora += 1
        cinto = {}
        for slot, item in (e.get("cinto") or {}).items():
            unico = d["unicos"].get(item.get("unico"))
            if (unico["base"] if unico else item.get("base")) in colar.do_cinto():
                cinto[slot] = item
            else:
                fora += 1
        etapas.append({"nome": e["nome"], "nivel": e["nivel"], "nos": [n for n in ids if n is not None],
                       "sets": sets, "skills": skills, "itens": itens, "itens2": itens2, "cinto": cinto})
    principal = gema(lido["principal"])
    classe = lido.get("classe") or re.sub(r"\d+$", "", lido["ascensao"])
    g = {**{k: lido[k] for k in ("origem", "titulo", "autor", "link", "notas")}, "classe": classe, "fora": fora,
         "principal": principal["nome"] if principal else None, "etapas": etapas}
    if not g["principal"]:
        g["principal"] = _adivinhar_principal(caminho, g)
    if g["origem"] == "codigo" and g["principal"]:  # o código não traz nome
        g["titulo"] = t("Build de {0}", traducao.gema(g['principal']) or g['principal'])
    with _trava:
        tudo, id_ = _tudo(), _id(g)
        antes = tudo["builds"].pop(id_, {})  # trazida de novo: volta para o topo da lista, com o nome que o jogador deu
        g["apelido"] = antes.get("apelido", "")
        tudo["builds"][id_] = g
        _salvar(tudo)
    return id_


def _adivinhar_principal(caminho: Path, g: dict) -> str | None:
    """O arquivo não diz qual é a skill principal: vale a do título do guia ou, sem isso, a de maior dano."""
    nomes = list(dict.fromkeys(s["nome"] for e in reversed(g["etapas"]) for s in e["skills"]))
    for n in nomes:
        if re.search(rf"\b{re.escape(n)}\b", g["titulo"], re.I):
            return n
    raiz = ET.fromstring(caminho.read_text(encoding="utf-8"))
    nivel, vistas = int(raiz.find("Build").get("level") or 1), set()
    for e in reversed(g["etapas"]):
        for s in e["skills"]:
            if s["nome"] not in vistas:
                vistas.add(s["nome"])
                _por_skill(caminho, raiz, s, nivel)
    danos = {x["nome"]: x["dano"] for x in motor.dano_por_skill(_copia(raiz, "_escolha"))}
    return max(nomes, key=lambda n: danos.get(n, 0), default=None)


# --- cópia da build do jogador, para medir ---------------------------------------------
def _copia(raiz: ET.Element, nome: str) -> Path:
    PASTA.mkdir(parents=True, exist_ok=True)
    arquivo, texto = PASTA / f"{nome}.xml", ET.tostring(raiz, encoding="unicode")
    if not arquivo.is_file() or arquivo.read_text(encoding="utf-8") != texto:
        arquivo.write_text(texto, encoding="utf-8")
    return arquivo


def _ativo(pai: ET.Element | None, tag: str, qual: str) -> ET.Element | None:
    conjuntos = pai.findall(tag) if pai is not None else []
    return next((c for c in conjuntos if c.get("id") == pai.get(qual)), conjuntos[0] if conjuntos else None)


def _grupos(raiz: ET.Element) -> ET.Element:
    skills = raiz.find("Skills")
    if skills is None:
        skills = ET.SubElement(raiz, "Skills", activeSkillSet="1")
    achado = _ativo(skills, "SkillSet", "activeSkillSet")
    return achado if achado is not None else ET.SubElement(skills, "SkillSet", id="1")


def _nome_do_grupo(grupo: ET.Element) -> str | None:
    return grupo[0].get("nameSpec") if len(grupo) else None


def _por_skill(caminho: Path, raiz: ET.Element, s: dict, nivel: int, trocar: bool = False) -> int:
    """Garante a skill do guia na cópia (com os suportes dele, se `trocar` ou se ela não estava lá). Devolve a posição dela."""
    grupos = _grupos(raiz)
    onde = next((i for i, g in enumerate(grupos) if _nome_do_grupo(g) == s["nome"]), None)
    if onde is not None and not trocar:
        return onde
    atual = grupos[onde][0].get("level") if onde is not None else None
    # o jogador ainda não tem a gema: conta com o maior nível que ele consegue usar
    da_skill = int(atual) if atual else min(s["nivel"] or 99, motor.nivel_da_gema(caminho, s["id"], nivel))
    novo = ET.Element("Skill", enabled="true", includeInFullDPS="false", label="", mainActiveSkill="1", mainActiveSkillCalcs="1",
                      set1="true", set2="true", set3="true")
    for k, g in enumerate([s, *s["suportes"]]):
        ET.SubElement(novo, "Gem", enabled="true", count="1", enableGlobal1="true", enableGlobal2="true", gemId=g["id"], quality="0",
                      level=str(da_skill if k == 0 else 1), nameSpec=g["nome"], skillId=g["skill"] or "", variantId=g["variante"] or "")
    if onde is None:
        grupos.append(novo)
        return len(grupos) - 1
    grupos.remove(grupos[onde])
    grupos.insert(onde, novo)
    return onde


def _por_item(raiz: ET.Element, slot: str, texto: str) -> ET.Element:
    """A mesma build com este item no slot, para testar duas peças que só funcionam juntas."""
    nova = copy.deepcopy(raiz)
    itens = nova.find("Items")
    numero = str(max((int(i.get("id") or 0) for i in itens.findall("Item")), default=0) + 1)
    novo = ET.Element("Item", id=numero)
    novo.text = texto
    itens.insert(0, novo)
    conjunto = _ativo(itens, "ItemSet", "activeItemSet")
    onde = next((s for s in conjunto.findall("Slot") if s.get("name") == slot), None)
    if onde is None:
        onde = ET.SubElement(conjunto, "Slot", name=slot)
    onde.set("itemId", numero)
    return nova


# --- itens do guia ------------------------------------------------------------------------
_MOLDE = re.compile(r"\(?-?[\d.]+(?:-[\d.]+\))?")
_ETIQUETA = re.compile(r"\{(?:[^{}]|\{[^{}]*\})*\}")  # {stats:{...}} tem chave dentro de chave
_CABECA = re.compile(r"(League|Source|Variant|Selected|Requires|Upgrade|Implicits|Has Alt|Limited|Radius|LevelReq|Sockets|Rune)\b")


def _texto_do_item(item: dict, unicos: dict, sem: int | None = None) -> str:
    """O item no formato do PoB2; `sem` deixa um dos mods de fora."""
    if "unico" in item:
        return item.get("texto") or "Rarity: UNIQUE\n" + unicos[item["unico"]]["texto"]
    implicitos = list(item["implicitos"])
    if not implicitos:  # o arquivo do guia não traz o implícito da base, a não ser misturado nos mods
        ja = {_MOLDE.sub("#", m) for m in item["mods"]}
        implicitos = [x for x in (colar.base(item["base"]).get("implicit") or "").splitlines() if x and _MOLDE.sub("#", x) not in ja]
    mods = [m for i, m in enumerate(item["mods"]) if i != sem]
    cabeca = item.get("cabeca") or ["Rarity: RARE", "Guia", item["base"]]
    return "\n".join([*cabeca, f"Implicits: {len(implicitos)}", *implicitos, *mods])


def _mod_pt(linha: str) -> str:
    return re.sub(r"(\d)\.(\d)", r"\1,\2", traducao.mod(_ETIQUETA.sub("", linha)).replace("ㅤ", "").strip())


def _mods_do_unico(u: dict) -> list[str]:
    """Os mods da versão atual do único, com a média de cada faixa (a mesma que o motor usa na conta)."""
    linhas = [x.strip() for x in u["texto"].splitlines()]
    versao, saida = str(sum(x.startswith("Variant:") for x in linhas)), []
    for x in linhas[1:]:
        so_de = re.search(r"\{variant:([\d,]+)\}", x)
        if not x or " " not in x or x == u["base"] or _CABECA.match(x) or (so_de and versao not in so_de.group(1).split(",")):
            continue
        saida.append(_mod_pt(re.sub(r"\((-?[\d.]+)-(-?[\d.]+)\)", lambda m: f"{(float(m[1]) + float(m[2])) / 2:.0f}", _ETIQUETA.sub("", x))))
    return saida


def _mod_do_cinto(linha: str) -> str:
    """O mod de frasco ou de patuá no idioma do painel. O do tempo só está no dicionário do trade com "(Charm)" no fim."""
    if mods.modelo(_ETIQUETA.sub("", linha)) == "#% increased Duration":
        return re.sub(r"\s*\([^)]*\)$", "", _mod_pt(linha + " (Charm)"))
    return _mod_pt(linha)


def _efeito_do_patua(base: str) -> list[str]:
    """Quando o patuá dispara e o que ele dá. O dicionário do jogo não traz as imunidades, então elas vêm daqui."""
    dados = colar.base(base)
    if dados["type"] != "Charm":
        return []
    nossos = {"Cannot be Stunned": t("Não pode ser atordoado"), "Immune to Freeze": t("Imune a congelamento"), "Immune to Ignite": t("Imune a incêndio"),
              "Immune to Shock": t("Imune a eletrificação"), "Immune to Poison": t("Imune a envenenamento"),
              "Used when you become Cursed": t("Usado quando você é amaldiçoado")}
    def texto(x: str) -> str:
        return x if idioma.atual() == "en" else nossos.get(x) or _mod_pt(x)
    buffs = [texto(x) for x in dados["charm"]["buff"]]
    return [texto(dados["implicit"]), t("{0} por {1} s", ", ".join(buffs), dados["charm"]["duration"])]


def _rotulos(nome: str, base: str) -> dict:
    """Nome e base, com os nomes em inglês para buscar a imagem. O português entra no fim, em `_em_portugues`."""
    return {"unico": bool(nome), "nome": nome or None, "base_pt": base, "nome_en": nome or base, "base": base}


def _em_portugues(passos: list[dict]) -> None:
    """Nomes em português de tudo o que vai para a tela, buscados juntos: um por vez levava meio minuto na primeira vez."""
    pecas = [x for p in passos if p["tipo"] == "item" for x in (p["item"], p["arma_junto"], *p["alternativas"]) if x]
    itens = [{"nome": x["nome_en"], "base": x["base"], "raridade": "UNIQUE" if x["unico"] else "RARE"} for x in pecas]
    traducao.nomes_dos_itens(itens)
    for x, d in zip(pecas, itens, strict=True):
        x["base_pt"] = d.get("base_pt") or x["base_pt"]
        if x["unico"] and "_" not in d.get("nome_pt", "_"):
            x["nome"] = d["nome_pt"]


def _link(item: dict, unicos: dict) -> str | None:
    """Link do único. A peça rara não tem link pronto: o jogador escolhe os mods em `_procurar`."""
    if "unico" not in item:
        return None
    return avaliar.link_parecidos(colar.Item(raridade="Unique", nome=item["unico"], base=unicos[item["unico"]]["base"]))


# Mods de "reduced" que o site guarda como "increased": pedir o valor da peça traria só o contrário dela.
_AO_CONTRARIO_NO_TRADE = {"2590797182", "1692879867", "3301100256", "3639275092", "548070846", "924253255"}


# Os mods de frasco e de patuá não estão na lista de mods de equipamento. O id é o do trade.
_USO_REDUZIDO = "388617051"  # o site guarda "20% reduced Charges per use" como -20: o mínimo do jogador vira o máximo da busca
_MODS_DO_CINTO = {
    "#% increased Charges gained": "3196823591", "#% increased maximum Charges": "1366840608",
    "#% Chance to gain a charge when you kill an enemy": "828533480", "Gains # Charges per Second": "1873752457",
    "#% increased Duration": "2541588185", "Recover # Life when Used": "2365392475", "Recover # Mana when Used": "1120862500",
    "Also grants # Guard": "2676834156", "#% increased Recovery rate": "173226756", "#% increased Amount Recovered": "700317374",
    "#% more Recovery if used while on Low Life": "886931978", "#% more Recovery if used while on Low Mana": "3276224428",
    "#% increased Life Recovered": "1261982764", "#% increased Mana Recovered": "1811130680",
    "#% of Recovery applied Instantly": "2503377690", "Grants #% of Life Recovery to Minions": "2416869319",
    "Removes #% of Life Recovered from Mana when used": "648019518", "Removes #% of Mana Recovered from Life when used": "959641748",
    "#% reduced Charges per use": _USO_REDUZIDO,
}


def _hash_do_trade(linha: str, item: dict, tags: set[str]) -> str | None:
    if item["base"] in colar.do_cinto():
        return _MODS_DO_CINTO.get(mods.modelo(linha))
    achado = mods.base().reconhecer(linha, tags, 100)
    return achado.mod.hash_trade if achado else None


def _procurar(item: dict, ganhos: dict[str, tuple[float, float]] | None = None) -> list[dict]:
    """Os mods da peça rara que o trade sabe filtrar, do que mais rende ao que menos rende, com o mínimo sugerido."""
    if "unico" in item:
        return []
    tags, saida = set(colar.base(item["base"]).get("tags", {})), {}
    for original in item["mods"]:
        linha = _ETIQUETA.sub("", original)
        hash_, valores = _hash_do_trade(linha, item, tags), mods.numeros(linha)
        if not hash_ or hash_ in _AO_CONTRARIO_NO_TRADE or not valores:
            continue
        dano, vida = (ganhos or {}).get(original, (0.0, 0.0))
        # o site usa a média em "Adds # to #"
        media = sum(valores) / len(valores)
        minimo = max(1, int(media * avaliar.PARECIDO)) if media >= 1 else round(media * avaliar.PARECIDO, 2)  # 0,15 carga por segundo
        id_ = f"explicit.stat_{hash_}"
        if id_ in saida:  # o site soma as linhas do mesmo mod
            m = saida[id_]
            m.update(minimo=m["minimo"] + minimo, dano=round(m["dano"] + dano, 1), vida=round(m["vida"] + vida, 1))
        else:
            saida[id_] = {"id": id_, "texto": _mod_do_cinto(original), "minimo": minimo, "dano": dano, "vida": vida}
    return sorted(saida.values(), key=lambda m: -(m["dano"] + m["vida"]))


def link_da_peca(slot: str, base: str, exigidos: dict[str, float], nivel: int | None, preco: float | None, moeda: str) -> str | None:
    """Link do trade para uma peça rara do guia, com os mods marcados todos obrigatórios."""
    dados, do_cinto = colar.base(base), base in colar.do_cinto()
    categoria = busca.categoria_do_item(slot, dados) if dados and not do_cinto else None
    if not categoria and not do_cinto:
        return None
    # no frasco e no patuá é a base que diz o que ele faz: ela vai pelo nome, e pode ir sem mod nenhum
    filtros = {"type_filters": {"disabled": False, "filters": {
        **({"category": {"option": categoria}} if categoria else {}), "rarity": {"option": "nonunique"}}}}
    if nivel:
        filtros["req_filters"] = {"disabled": False, "filters": {"lvl": {"max": nivel}}}
    consulta = busca.consulta_exata({"query": {"status": {"option": "securable"}, **({"type": base} if do_cinto else {}), "filters": filtros}}, exigidos)
    for f in consulta["query"]["stats"][0]["filters"]:
        if f["id"].endswith(f"_{_USO_REDUZIDO}"):
            f["value"] = {"max": -f["value"]["min"]}
    return busca.link_com_preco(consulta, preco, moeda)


# --- comparação ----------------------------------------------------------------------------------
_GRAU = re.compile(r" (I|II|III|IV|V)$")
_VALOR_DO_GRAU = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}


def _serve(tem: set[str], quer: str) -> bool:
    """"Brutality II" já atende quem pede "Brutality I"."""
    def partes(n: str) -> tuple[str, int]:
        m = _GRAU.search(n)
        return _GRAU.sub("", n), _VALOR_DO_GRAU[m.group(1)] if m else 1
    familia, grau = partes(quer)
    return any(f == familia and v >= grau for f, v in map(partes, tem))


def _minhas_skills(raiz: ET.Element) -> dict[str, set[str]]:
    saida: dict[str, set[str]] = {}
    for g in _grupos(raiz):
        if _nome_do_grupo(g) and g.get("enabled") != "false":
            saida.setdefault(_nome_do_grupo(g), set()).update(x.get("nameSpec") or "" for x in list(g)[1:])
    return saida


def _contar(e: dict, nos: dict[int, dict], meus: set[int], skills: dict[str, set[str]]) -> dict:
    """Quanto da etapa o jogador já tem. Passiva de outra ascendência não está em `nos` e fica de fora."""
    alvo = {i for i in e["nos"] if i in nos}
    asc = {i for i in alvo if nos[i]["asc"]}
    quer = [(s["nome"], x["nome"]) for s in e["skills"] for x in s["suportes"]]
    passivas = [len((alvo - asc) & meus), len(alvo - asc)]
    return {
        "ascendencia": [len(asc & meus), len(asc)], "passivas": passivas,
        "pct": 100 * passivas[0] // passivas[1] if passivas[1] else 100,
        "skills": [sum(s["nome"] in skills for s in e["skills"]), len(e["skills"])],
        "suportes": [sum(_serve(skills.get(s, set()), x) for s, x in quer), len(quer)],
        "sobram": len([i for i in meus - alvo if not nos[i]["asc"]]),
    }


def _outra_ascendencia(g: dict, caminho: Path, nos: dict[int, dict], minha: str) -> dict | None:
    """A ascendência do guia quando não é a do personagem: a árvore dele não a traz, e ela sumiria da tela."""
    de = _dados(caminho)["asc"]
    etapas = [[i for i in e["nos"] if i in de and i not in nos] for e in g["etapas"]]
    todos = [i for e in etapas for i in e]
    if not todos:
        return None
    nome, pt = Counter(de[i]["de"] for i in todos).most_common(1)[0][0], arvore._pt()

    def rotulo(i: int) -> dict:
        n = pt.get(str(i)) or {}
        return {"nome": n.get("n") or "", "efeitos": n.get("s") or []}
    salas = [{"nome": x, "classe": x} for x in (nome, minha) if x and x != "None"]
    with contextlib.suppress(Exception):  # sem internet e sem cópia guardada: fica em inglês
        traducao.nomes_da_galeria(salas)
    nomes = [s.get("nome_pt") or s["nome"] for s in salas]
    return {"nome": nomes[0], "minha": nomes[1] if len(nomes) > 1 else None,
            "etapas": [[r for i in e if de[i].get("forte") and (r := rotulo(i))["nome"]] for e in etapas]}


def montar(caminho: Path, nivel_no_jogo: int | None = None) -> dict | None:
    """O guia que o jogador segue, com a contagem de cada etapa. Nada é medido aqui."""
    g = _seguido(caminho)
    if not g:
        return None
    a = arvore.com_marcas(caminho, nivel_no_jogo)
    nos = {n["id"]: n for n in a["nos"]}
    meus, raiz = {i for i, n in nos.items() if n["a"]}, ET.fromstring(caminho.read_text(encoding="utf-8"))
    skills = _minhas_skills(raiz)
    etapas = [{"nome": e["nome"], "nivel": e["nivel"], "nos": [i for i in e["nos"] if i in nos], "sets": e["sets"],
               "tem": _contar(e, nos, meus, skills)} for e in g["etapas"]]
    proxima = next((i for i, e in enumerate(etapas) if e["tem"]["pct"] < PRONTA), len(etapas) - 1)
    nomes = list(dict.fromkeys(s["nome"] for e in g["etapas"] for s in e["skills"]))
    minha = raiz.find("Build").get("className") or ""
    return {
        **_nomes(g), **{k: g[k] for k in ("origem", "autor", "link", "notas", "classe", "fora", "feitos", "id")},
        "outra_classe": bool(g["classe"] and minha and g["classe"] != minha),
        "outra_ascendencia": _outra_ascendencia(g, caminho, nos, raiz.find("Build").get("ascendClassName") or "") if not g["classe"] or g["classe"] == minha else None,
        "principal": g["principal"], "principal_pt": traducao.gema(g["principal"]) if g["principal"] else None,
        "skills": [{"nome": n, "pt": traducao.gema(n)} for n in nomes], "etapas": etapas, "proxima": proxima, "livres": a["pontos"]["livres"],
    }


class _Medicao:
    """Uma etapa do guia medida contra a build do jogador."""

    def __init__(self, caminho: Path, g: dict, i: int, nivel_no_jogo: int | None) -> None:
        self.caminho, self.g, self.e, self.d = caminho, g, _etapa(g, i), _dados(caminho)
        a = arvore.com_marcas(caminho, nivel_no_jogo)
        self.nos = {n["id"]: n for n in a["nos"]}
        self.meus = {i for i, n in self.nos.items() if n["a"]}
        self.livres, self.nivel = a["pontos"]["livres"], a["pontos"]["nivel"]
        self.vizinhos: dict[int, set[int]] = {}
        for elo in a["elos"]:
            self.vizinhos.setdefault(elo[0], set()).add(elo[1])
            self.vizinhos.setdefault(elo[1], set()).add(elo[0])
        self.build = pob.ler_build(caminho)
        self.raiz = ET.fromstring(caminho.read_text(encoding="utf-8"))
        self.skills = _minhas_skills(self.raiz)
        self.grupo_de: dict[str, int] = {}  # o grupo de gemas de cada skill no personagem, contando de 1
        for n, grupo in enumerate(_grupos(self.raiz)):
            if _nome_do_grupo(grupo) and grupo.get("enabled") != "false":
                self.grupo_de.setdefault(_nome_do_grupo(grupo), n + 1)
        self.alvo = {i for i in self.e["nos"] if i in self.nos}
        # a skill do guia pode não estar nesta etapa (nos primeiros atos ela ainda não existe)
        do_guia = [s for e in (self.e, *reversed(g["etapas"])) for s in e["skills"] if s["nome"] == g["principal"]]
        self.principal = do_guia[0] if do_guia else None
        if self.principal:
            onde = _por_skill(caminho, self.raiz, self.principal, self.nivel)
            self.raiz.find("Build").set("mainSocketGroup", str(onde + 1))
        self.medida = self._arquivo(self.raiz, "_medida")
        self.base = motor.base(self.medida)
        self.precos = economia.precos_dos_unicos()
        self.teto = TETO_DO_SUBSTITUTO * (economia.exalted_por_divine() or 0)
        self._alternativas: dict[tuple[str, str], list] = {}

    def _arquivo(self, raiz: ET.Element, nome: str) -> Path:
        """Cópia da build no disco, com os pontos que o jogador marcou no painel."""
        arquivo, marcas = _copia(raiz, nome), motor.marcados(self.caminho)
        motor.marcar_alocados(arquivo, tuple(i for i, _ in marcas), dict(marcas))
        return arquivo

    def ganho(self, depois: dict) -> tuple[float, float]:
        return avaliar.pct(self.base, depois, "CombinedDPS"), avaliar.pct(self.base, depois, "TotalEHP")

    # --- passivas
    def caminho_ate(self, no: int) -> list[int] | None:
        """Do que o jogador já tem até o nó, pisando só em passivas do guia."""
        pai: dict[int, int | None] = {no: None}
        fila = [no]
        for atual in fila:
            for v in self.vizinhos.get(atual, ()):
                if v in self.meus:
                    saida, passo = [], atual
                    while passo is not None:
                        saida.append(passo)
                        passo = pai[passo]
                    return saida
                if v in self.alvo and v not in pai:
                    pai[v] = atual
                    fila.append(v)
        return None

    def passivas(self) -> tuple[list[dict], int, int]:
        """(passos, quantas não mudam nada na conta, quantas ficaram para depois)"""
        candidatos = []
        for i in sorted(self.alvo - self.meus):
            rota = self.caminho_ate(i) if self.nos[i]["t"] in ("Notable", "Keystone") else None
            if rota:
                candidatos.append((i, rota))
        saidas = motor.testar(self.medida, [(rota, None, None) for _, rota in candidatos])
        passos, bloqueadas, sem_efeito = [], [], 0
        for (i, rota), depois in zip(candidatos, saidas, strict=True):
            conjunto = max((self.e["sets"].get(str(n), 0) for n in rota), default=0)
            conjunto = conjunto if conjunto > 1 else 0
            dano, vida = self.ganho(depois) if depois else (0.0, 0.0)
            asc = bool(self.nos[i]["asc"])
            if not conjunto and dano + vida < VALE and not asc:
                sem_efeito += 1
                continue
            pt = arvore.em_portugues({"id": i, "nome": self.nos[i]["n"], "efeitos": []})
            p = {"id": f"no:{i}", "tipo": "no", "nome": pt["nome"], "nos": rota, "alvo": i, "pontos": len(rota), "asc": asc, "set": conjunto,
                 # a conta usa o set I na mão: o ponto que só vale no II ou no III não aparece nela
                 "dano": None if conjunto else dano, "vida": None if conjunto else vida,
                 "efeitos": [_mod_pt(x) for linha in pt["efeitos"] for x in linha.split("\n")],
                 "espera": "pontos" if not asc and not conjunto and len(rota) > self.livres else None,
                 "ordem": (7 if conjunto else 2 if asc else 1, -(dano + vida) / len(rota))}
            if p["espera"]:
                p["ordem"] = (9, p["ordem"][1])
                bloqueadas.append(p)
            else:
                passos.append(p)
        bloqueadas.sort(key=lambda p: p["ordem"])
        return passos + bloqueadas[:BLOQUEADAS], sem_efeito, len(bloqueadas[BLOQUEADAS:])

    # --- peças
    def _falta(self, req: dict, nivel: int, depois: dict, gigante: bool = False) -> list[dict]:
        arma = (colar.base(self.build.slots["Weapon 1"].base).get("req") or {}) if gigante else {}
        falta = [{"atributo": "Level", "pede": nivel, "tem": self.nivel}] if nivel > self.nivel else []
        for chave, nome in ATRIBUTOS:
            pede = max(req.get(chave, 0), 3 * arma.get(chave, 0))
            if pede > depois.get(nome, 0):
                falta.append({"atributo": nome, "pede": pede, "tem": int(depois.get(nome, 0))})
        return falta

    def _resistencias(self, depois: dict) -> dict[str, int]:
        return {k: round(depois.get(k, 0) - self.base.get(k, 0)) for k in RES if abs(depois.get(k, 0) - self.base.get(k, 0)) >= 1}

    def alternativas(self, slot: str, tipo: str, fora: str | None) -> list[dict]:
        """Os únicos do mesmo tipo que o jogador já pode usar e que melhoram a build dele, do maior ganho para o menor."""
        unicos = self.d["unicos"]
        if (slot, tipo) not in self._alternativas:
            serve = [u for u in unicos.values() if u["tipo"] == tipo and u["nivel"] <= self.nivel
                     and self.precos.get((u["nome"], u["base"]), self.teto + 1) <= self.teto]
            saidas = motor.testar(self.medida, [([], slot, _texto_do_item({"unico": u["nome"]}, unicos)) for u in serve])
            lista = []
            for u, depois in zip(serve, saidas, strict=True):
                if depois and not self._falta(colar.base(u["base"]).get("req") or {}, u["nivel"], depois):
                    dano, vida = self.ganho(depois)
                    if dano + vida >= VALE and dano >= -5 and vida >= -8:
                        lista.append((dano + vida, u, dano, vida, self._resistencias(depois)))
            self._alternativas[(slot, tipo)] = sorted(lista, key=lambda x: -x[0])[:5]
        usado = self.build.slots.get(slot)
        ja = {fora, usado.nome if usado else None}
        return [{**_rotulos(u["nome"], u["base"]), "dano": dano, "vida": vida, "resistencias": res, "preco": self.precos[(u["nome"], u["base"])],
                 "trade": _link({"unico": u["nome"]}, unicos)}
                for _, u, dano, vida, res in self._alternativas[(slot, tipo)] if u["nome"] not in ja][:3]

    def _base_do_item(self, item: dict) -> str:
        return self.d["unicos"][item["unico"]]["base"] if "unico" in item else item["base"]

    def _segunda_mao(self, tipo: str) -> tuple[list[int], dict | None] | None:
        """O que precisa vir junto para esta peça caber na mão secundária: (passivas, arma do guia). None = não cabe."""
        minha = self.build.slots.get("Weapon 1")
        dados = colar.base(minha.base) if minha else None
        if not dados or "twohand" not in dados.get("tags", {}) or (tipo == "Quiver" and dados["type"] == "Bow"):
            return [], None
        if dados["type"] in ("Two Hand Sword", "Two Hand Axe", "Two Hand Mace"):
            gigante = next((i for i, n in self.nos.items() if n["n"] == GIGANTE), None)
            if gigante in self.meus:
                return [], None
            rota = self.caminho_ate(gigante) if gigante in self.alvo else None
            if rota:
                return rota, None
        arma = self.e["itens"].get("Weapon 1")
        if not arma:
            return None
        da_arma = colar.base(self._base_do_item(arma))
        return None if "twohand" in da_arma.get("tags", {}) and tipo != "Quiver" else ([], arma)

    def peca(self, slot: str, item: dict) -> dict | None:
        """A peça do guia no lugar da do jogador. None quando não há o que comparar."""
        unicos = self.d["unicos"]
        unico = unicos.get(item.get("unico"))
        base, usado = self._base_do_item(item), self.build.slots.get(slot)
        if unico and usado and usado.nome == unico["nome"]:
            return None
        dados = colar.base(base)
        tipo, req, medida = dados["type"], dados.get("req") or {}, self.medida
        rota, arma = [], None
        if slot == "Weapon 2":
            junto = self._segunda_mao(tipo)
            if junto is None:
                return None
            rota, arma = junto
            if arma:
                medida = self._arquivo(_por_item(self.raiz, "Weapon 1", _texto_do_item(arma, unicos)), "_dupla")
        texto = _texto_do_item(item, unicos)
        sem_um = [] if unico else [(rota, slot, _texto_do_item(item, unicos, i)) for i in range(len(item["mods"]))]
        depois, *partes = motor.testar(medida, [(rota, slot, texto), *sem_um])
        if not depois:
            return None
        dano, vida = self.ganho(depois)
        por_mod, ganhos = [], {}
        for linha, sem in zip(item.get("mods", []), partes, strict=False):
            if sem:
                rende = [round((depois.get(k, 0) - sem.get(k, 0)) / self.base[k] * 100, 1) if self.base.get(k) else 0.0
                         for k in ("CombinedDPS", "TotalEHP")]
                por_mod.append({"mod": _mod_pt(linha), "dano": rende[0], "vida": rende[1]})
                ganhos[linha] = (rende[0], rende[1])
        por_mod.sort(key=lambda m: -(m["dano"] + m["vida"]))
        nivel = unico["nivel"] if unico else req.get("level", 0)
        falta = self._falta(req, nivel, depois, gigante=bool(rota))
        espera = "nivel" if any(f["atributo"] == "Level" for f in falta) else "atributos" if falta else "pontos" if len(rota) > self.livres else None
        return {
            "id": f"item:{slot}:{zlib.crc32(texto.encode())}", "tipo": "item", "slot": slot, "item": _rotulos(unico["nome"] if unico else "", base),
            "nivel": nivel, "dano": dano, "vida": vida, "liga": not self.base.get("CombinedDPS") and depois.get("CombinedDPS", 0) > 0,
            "resistencias": self._resistencias(depois), "falta": falta, "espera": espera,
            "nos": rota or None, "alvo": rota[-1] if rota else None,
            "arma_junto": _rotulos(arma.get("unico") or "", self._base_do_item(arma)) if arma else None,
            "mods": _mods_do_unico(unico) if unico else [_mod_pt(m) for m in [*item["implicitos"], *item["mods"]]],
            "por_mod": [m for m in por_mod if m["dano"] + m["vida"] >= 1][:3],
            "preco": self.precos.get((unico["nome"], base)) if unico else None, "trade": _link(item, unicos),
            "procurar": _procurar(item, ganhos),
            "alternativas": [] if rota or arma else self.alternativas(slot, tipo, unico["nome"] if unico else None),
            "ordem": (9 if espera else 3, -(dano + vida)),
        }

    def so_mostrar(self, slot: str, item: dict, set_: int = 1) -> dict:
        """A peça do guia sem conta nenhuma: a que não dá para comparar com a do jogador, ou a do set II de armas."""
        unicos = self.d["unicos"]
        unico, base = unicos.get(item.get("unico")), self._base_do_item(item)
        usado = self.build.slots.get(slot) if set_ == 1 else None
        return {
            "id": f"item:{slot}:{set_}:{zlib.crc32(_texto_do_item(item, unicos).encode())}", "tipo": "item", "slot": slot,
            "item": _rotulos(unico["nome"] if unico else "", base), "nivel": unico["nivel"] if unico else (colar.base(base).get("req") or {}).get("level", 0),
            "dano": None, "vida": None, "liga": False, "resistencias": {}, "falta": [], "espera": None, "nos": None, "alvo": None, "arma_junto": None,
            "mods": _mods_do_unico(unico) if unico else [_mod_pt(m) for m in [*item["implicitos"], *item["mods"]]], "por_mod": [],
            "preco": self.precos.get((unico["nome"], base)) if unico else None, "trade": _link(item, unicos), "alternativas": [],
            "procurar": _procurar(item),
            "igual": bool(unico and usado and usado.nome == unico["nome"]), "ordem": (9, 0),
        }

    def do_cinto(self) -> list[dict] | None:
        """Os frascos e patuás da etapa, sem conta. None quando a build foi guardada antes de o painel ler essa parte."""
        if self.e.get("cinto") is None:
            return None
        saida = []
        for slot, item in sorted(self.e["cinto"].items()):
            p = self.so_mostrar(slot, item)
            unico = "unico" in item
            meus = [x for s, x in self.build.slots.items() if x and s.startswith(slot[:5])]
            p |= {"efeito": _efeito_do_patua(p["item"]["base"]), "igual": any(x.nome == item["unico"] if unico else item["base"] in x.base for x in meus),
                  "mods": p["mods"] if unico else [_mod_do_cinto(m) for m in item["mods"]]}
            saida.append(p)
        return saida

    # --- skills
    def gema(self, s: dict) -> dict:
        return {"nome": s["nome"], "pt": traducao.gema(s["nome"]), "icone": traducao.icone_da_gema(s["nome"]), "tem": s["nome"] in self.skills,
                "grupo": self.grupo_de.get(s["nome"]), "descricao": traducao.descricao_da_gema(s["nome"]),
                "suportes": [{"nome": x["nome"], "pt": traducao.gema(x["nome"]), "icone": traducao.icone_da_gema(x["nome"]),
                              "descricao": traducao.descricao_da_gema(x["nome"]), "fora": fora_do_jogo.fora(x["nome"]), "tem": _serve(self.skills.get(s["nome"], set()), x["nome"])} for x in s["suportes"]]}

    def passos_de_skill(self, gemas: list[dict]) -> list[dict]:
        def passo(id_: str, motivo: str, quais: list[dict], ordem: tuple, dano: float | None = None, vida: float | None = None) -> dict:
            return {"id": id_, "tipo": "skill", "motivo": motivo, "gemas": quais, "dano": dano, "vida": vida, "espera": None, "ordem": ordem}
        passos, faltam = [], [g for g in gemas if not g["tem"]]
        da_vez = next((g for g in gemas if self.principal and g["nome"] == self.principal["nome"]), None)
        if da_vez and not da_vez["tem"]:
            passos.append(passo(f"skill:{da_vez['nome']}", "principal", [da_vez], (0, 0)))
            faltam.remove(da_vez)
        elif da_vez and any(not x["tem"] for x in da_vez["suportes"]):
            raiz = copy.deepcopy(self.raiz)
            _por_skill(self.caminho, raiz, self.principal, self.nivel, trocar=True)
            dano, vida = self.ganho(motor.base(self._arquivo(raiz, "_suportes")))
            if dano + vida >= VALE:
                quais = ",".join(x["pt"] for x in da_vez["suportes"])
                passos.append(passo(f"suportes:{zlib.crc32(quais.encode())}", "suportes", [da_vez], (3, -(dano + vida)), dano, vida))
        if faltam:
            nomes = ",".join(sorted(g["nome"] for g in faltam))
            passos.append(passo(f"skills:{zlib.crc32(nomes.encode())}", "faltam", faltam, (8, 0)))
        return passos

    def montar(self, ultima: bool) -> dict:
        with ThreadPoolExecutor(max_workers=6) as grupo:  # imagem e descrição vêm da internet na primeira vez
            gemas = list(grupo.map(self.gema, self.e["skills"]))
        saida = {"nome": self.e["nome"], "passou": False, "passos": [], "nao_copiar": [], "skills": gemas, "sem_efeito": 0, "depois": 0,
                 "livres": self.livres, "sem_dano": not self.base.get("CombinedDPS"), "outras": [], "set2": []}
        saida["set2"] = [self.so_mostrar(slot, item, 2) for slot, item in (self.e.get("itens2") or {}).items()]
        saida["cinto"] = self.do_cinto()
        do_cinto = saida["cinto"] or []
        if not ultima and _contar(self.e, self.nos, self.meus, self.skills)["pct"] >= JA_PASSOU:
            # o set continua à vista, só sem a conta de cada peça
            saida["outras"] = [self.so_mostrar(slot, item) for slot, item in self.e["itens"].items()]
            _em_portugues(saida["outras"] + saida["set2"] + do_cinto)
            for p in saida["outras"] + saida["set2"] + do_cinto:
                del p["ordem"]
            return {**saida, "passou": True}
        passos, saida["sem_efeito"], saida["depois"] = self.passivas()
        passos += self.passos_de_skill(gemas)
        for slot, item in self.e["itens"].items():
            p = self.peca(slot, item)
            if p:
                bom = p["liga"] or (p["dano"] + p["vida"] >= VALE and p["dano"] >= -5 and p["vida"] >= -15)
                (passos if bom else saida["nao_copiar"]).append(p)
            else:
                saida["outras"].append(self.so_mostrar(slot, item))
        passos.sort(key=lambda p: p["ordem"])
        saida["nao_copiar"].sort(key=lambda p: p["ordem"][1])
        _em_portugues(passos + saida["nao_copiar"] + saida["outras"] + saida["set2"] + do_cinto)
        for p in passos + saida["nao_copiar"] + saida["outras"] + saida["set2"] + do_cinto:
            del p["ordem"]
        return {**saida, "passos": passos}


def etapa(caminho: Path, i: int, nivel_no_jogo: int | None = None) -> dict:
    """Os passos de uma etapa. A primeira vez leva alguns segundos; depois fica guardado até a build ou as marcas mudarem."""
    with _trava:
        g = _guia(caminho)
        arvore.aplicar_marcas(caminho)
        impressao = zlib.crc32(json.dumps({k: v for k, v in g.items() if k != "feitos"}, sort_keys=True).encode())
        chave = (motor.chave(caminho), nivel_no_jogo, arvore.ajuste(caminho), impressao, i, idioma.atual())
        if chave not in _medidas:
            if len(_medidas) > 40:
                _medidas.clear()
            _medidas[chave] = _Medicao(caminho, g, i, nivel_no_jogo).montar(ultima=i == len(g["etapas"]) - 1)
        return json.loads(json.dumps(_medidas[chave]))
