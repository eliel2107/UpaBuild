"""Melhorar o que uso: o que rende mais sem trocar nenhuma peça.

Três coisas são medidas no motor, uma por vez: a runa de cada encaixe, a passiva que as emoções líquidas põem no amuleto
(receitas em dados/emocoes.json) e a joia dos engastes vazios da árvore. O total é a build recalculada com tudo junto.
Os preços vêm do arquivo de preços; nada é consultado no trade. O que o jogador marca como feito fica em
estado/melhorias.json e some quando a build é salva de novo, porque aí ela já traz a melhoria.
"""
from __future__ import annotations

import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from . import arvore, avulsos, config, economia, pob, traducao
from .motor import motor
from .idioma import t

ESTADO = config.ESTADO / "melhorias.json"
COM_RUNA = ("Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots")
ORBE = "Artificer's Orb"
MODOS = {"dano": lambda x: x["dano"], "dois": lambda x: x["dano"] + x["vida"], "vida": lambda x: x["vida"]}
QUASE = 0.85  # entre as que chegam a esta parte do melhor ganho, vale a mais barata
MINIMO = 1.0  # ganho que já compensa, em %
PERDA = -1.0  # não sugere o que tira mais que isto do outro lado
A_VISTA = 6  # opções mostradas por peça
TETOS = (20, 100)  # os da tela, em Exalted
PERTO = 6  # passiva a até tantos pontos: melhor pegar na árvore
MODS_DE_JOIA = 2  # prefixos, e o mesmo tanto de sufixos

_trava = threading.RLock()
_medidas: dict[tuple, dict] = {}
_runas_vistas: set[str] = set()  # nomes que vieram do motor, para o servidor de imagens aceitar


class NaoServe(ValueError):
    pass


@lru_cache(maxsize=1)
def _receitas() -> dict[str, dict]:
    try:
        return json.loads((config.DADOS / "emocoes.json").read_text(encoding="utf-8"))["passivas"]
    except (OSError, ValueError, KeyError):
        return {}


def com_imagem(nome: str) -> bool:
    """Runa, orbe ou emoção que esta tela mostra."""
    return nome in _runas_vistas or avulsos.conhecido(nome)


# --- medir -----------------------------------------------------------------------
def medir(caminho: Path) -> dict:
    """Tudo o que dá para pôr nas peças de hoje, com o ganho de cada coisa sozinha. Guardado até a build mudar."""
    arvore.aplicar_marcas(caminho)
    chave = motor.chave(caminho)
    with _trava:
        if chave not in _medidas:
            alvos = {s: m for s in COM_RUNA if (m := motor.runas(caminho, s))}
            if amuleto := motor.passivas_do_amuleto(caminho, list(_receitas())):
                alvos["Amulet"] = amuleto
            for a in alvos.values():
                for x in [*a["opcoes"], *a["hoje"]]:  # o que só vale para um tipo de personagem não entra na conta
                    x["linhas"] = [y for y in _lista(x["linhas"]) if not y.startswith("Bonded:")]
                for x in a["opcoes"]:
                    x["saem"] = _lista(x["saem"])
            _runas_vistas.update(x["nome"] for s, a in alvos.items() if s != "Amulet" for x in [*a["opcoes"], *a["hoje"]])
            joias = motor.joias(caminho)
            if len(_medidas) > 12:
                _medidas.clear()
            _medidas[chave] = {"alvos": alvos, "engastes": joias["engastes"], "mods": _lista(joias["mods"]), "mana": motor.mana(caminho), "juntos": {}}
        return _medidas[chave]


def _lista(x) -> list:
    """Tabela vazia do Lua chega como {}."""
    return x if isinstance(x, list) else []


# --- escolher ----------------------------------------------------------------------
def _preco(nome: str) -> dict | None:
    return economia.preco_avulso(nome, "NORMAL")[0]


def _custo(slot: str, x: dict, abre: bool) -> tuple[float | None, list[dict]]:
    """(total em Exalted, o que comprar). Sem o preço de uma parte, não há total."""
    compras = [(e, 1) for e in _receitas()[x["nome"]]["emocoes"]] if slot == "Amulet" else [(x["nome"], x["n"])]
    if abre:
        compras.insert(0, (ORBE, 1))
    lista = []
    for nome, n in compras:
        p = _preco(nome)
        lista.append({"nome": nome, "n": n, "exalted": p and round(p["cada"] * n, 2), "fraco": bool(p and p["fraco"])})
    total = None if any(c["exalted"] is None for c in lista) else round(sum(c["exalted"] for c in lista), 2)
    return total, lista


def escolher(opcoes: list[dict], modo: str, teto: float | None, fora: frozenset[str] | set[str] = frozenset()) -> dict | None:
    """A opção mais barata entre as que chegam perto do melhor ganho, dentro do teto. Sem preço conhecido, não sugere."""
    valor = MODOS[modo]
    servem = [x for x in opcoes if x["exalted"] is not None and (teto is None or x["exalted"] <= teto) and valor(x) >= MINIMO
              and min(x["dano"], x["vida"]) >= PERDA and x["nome"] not in fora]
    if not servem:
        return None
    corte = QUASE * max(map(valor, servem))
    return min((x for x in servem if valor(x) >= corte), key=lambda x: (x["exalted"], -valor(x)))


def joia_ideal(mods: list[dict], modo: str) -> dict | None:
    """A joia que mais rende: os melhores prefixos e sufixos de uma base, um por grupo."""
    valor, melhor = MODOS[modo], None
    for base in dict.fromkeys(m["base"] for m in mods):
        usados, grupos, escolhidos = {"Prefix": 0, "Suffix": 0}, set(), []
        for m in sorted((m for m in mods if m["base"] == base and valor(m) > 0.3), key=valor, reverse=True):
            if usados[m["tipo"]] < MODS_DE_JOIA and m["grupo"] not in grupos:
                usados[m["tipo"]] += 1
                grupos.add(m["grupo"])
                escolhidos.append(m)
        soma = sum(map(valor, escolhidos))
        if escolhidos and soma > (melhor["soma"] if melhor else 0):
            melhor = {"base": base, "mods": escolhidos, "soma": soma}
    return melhor


# --- o que pesa contra -------------------------------------------------------------
def _segundos_de_mana(mana: dict) -> float | None:
    falta = mana["gasta"] - mana["volta"]
    return mana["mana"] / falta if falta > 0 else None


def _decimal(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


def contra(x: dict, mana: dict, perdem: list[str], fraco: bool) -> list[str]:
    """O que o jogador precisa saber antes de comprar, tirado do texto do mod em inglês e dos números."""
    texto, saida = " ".join(x["linhas"]), []
    if "taken from Mana before Life" in texto:
        s = _segundos_de_mana(mana)
        saida.append(t("Só protege enquanto você tem mana.") + (
            t(" Usando a skill sem parar, o seu acaba em cerca de {0} s, sem contar frasco.", _decimal(s)) if s and s < 20 else ""))
    if "not on Low Mana" in texto:
        saida.append(t("Parte do ganho some quando o mana fica baixo."))
    if re.search(r"Rare (or|and) Unique", texto):
        saida.append(t("Só vale contra inimigos raros e únicos, como os chefes. Nos monstros comuns, não muda."))
    if re.search(r"\bRecently\b", texto):
        saida.append(t("Depende do que aconteceu nos últimos segundos da luta."))
    if perdem:
        saida.append((t("As runas de hoje se perdem: ") if len(perdem) > 1 else t("A runa de hoje se perde: ")) + "; ".join(perdem) + ".")
    if x.get("presa"):
        saida.append(t("Depois de posta, não dá para trocar."))
    if x.get("longe") and x["longe"] <= PERTO:
        n = x["longe"]
        saida.append(t("Esta passiva está a {0} {1} da sua árvore: dá para pegar sem usar o amuleto.", n, 'ponto' if n == 1 else 'pontos'))
    if fraco:
        saida.append(t("Pouca negociação hoje: confira o preço no trade antes de comprar."))
    for chave, o_que in (("dano", t("do seu dano")), ("vida", t("da sua vida efetiva"))):
        if x[chave] < -0.05:
            saida.append(t("Tira {0}% {1}.", _decimal(-x[chave]), o_que))
    return saida


# --- resposta ------------------------------------------------------------------------
def _link_da_joia(joia: dict, nivel: int) -> str:
    """Raras desta base com pelo menos dois dos mods que rendem."""
    ids = list(dict.fromkeys(f"explicit.stat_{m['hash']}" for m in joia["mods"] if m.get("hash")))
    c = {"query": {"status": {"option": "securable"}, "type": joia["base"],
                   "stats": [{"type": "count", "value": {"min": min(2, len(ids))}, "filters": [{"id": i, "disabled": False} for i in ids], "disabled": False}],
                   "filters": {"req_filters": {"disabled": False, "filters": {"lvl": {"max": nivel}}}}},
         "sort": {"price": "asc"}}
    return f"https://www.pathofexile.com/trade2/search/poe2/{quote(config.LIGA)}?q={quote(json.dumps(c, separators=(',', ':')))}"


def _id(x: dict) -> str:
    return f"{x['nome']}|{x['n']}"


def _pedido(escolhas: dict[str, dict], joia: dict | None) -> tuple[dict, dict | None]:
    return ({s: {"nome": x["nome"], "n": x["n"]} for s, x in escolhas.items()},
            joia and {"base": joia["base"], "linhas": [y for m in joia["mods"] for y in m["linhas"]]})


def _total(caminho: Path, m: dict, pecas: dict, joia: dict | None) -> dict:
    """A build com tudo isto, medida uma vez por combinação."""
    chave = json.dumps([pecas, joia], sort_keys=True)
    if chave not in m["juntos"]:
        m["juntos"][chave] = motor.juntos(caminho, pecas, joia) if pecas or joia else {"dano": 0.0, "vida": 0.0}
    return m["juntos"][chave]


def _plano(opcoes: dict[str, list[dict]], modo: str, teto: float | None, fixas: dict[str, dict]) -> dict[str, dict]:
    """A opção de cada peça, respeitando as que o jogador fixou. Runa de uma por personagem só vai em uma peça."""
    plano = dict(fixas)
    for slot, lista in opcoes.items():
        if slot not in plano:
            usadas = {x["nome"] for x in plano.values() if x.get("limite")}
            if x := escolher(lista, modo, teto, usadas):
                plano[slot] = x
    return plano


def montar(caminho: Path, modo: str, teto: float | None, trocas: dict[str, str]) -> dict:
    """As melhorias de cada peça para o objetivo e o teto, com a escolhida e o total. `trocas`: slot -> opção do jogador."""
    m, valor, saida = medir(caminho), MODOS[modo], {}
    usadas = {h["nome"]: s for s, a in m["alvos"].items() for h in a["hoje"]}
    opcoes: dict[str, list[dict]] = {}
    for slot, a in m["alvos"].items():
        opcoes[slot] = []
        for x in a["opcoes"]:
            # runa de uma por personagem já posta em outra peça não serve nesta
            if x.get("limite") and usadas.get(x["nome"], slot) != slot:
                continue
            total, compras = _custo(slot, x, a["abre"])
            opcoes[slot].append({**x, "id": _id(x), "exalted": total, "compras": compras})
    joia = joia_ideal(m["mods"], modo) if m["engastes"] else None
    # Uma melhoria muda o valor da outra: o plano de um teto menor pode render mais com tudo junto, e ele também cabe neste.
    tetos = [t for t in TETOS if teto is None or t < teto] + [teto]
    planos = [_plano(opcoes, modo, t, {}) for t in tetos]
    sugerido = max(planos, key=lambda p: valor(_total(caminho, m, *_pedido(p, joia))))
    fixas = {s: x for s, t in trocas.items() for x in opcoes.get(s, []) if x["id"] == t}
    presas = {x["nome"] for x in fixas.values() if x.get("limite")}
    mantidas = {s: x for s, x in sugerido.items() if s not in fixas and x["nome"] not in presas}
    escolhas = _plano(opcoes, modo, teto, {**mantidas, **fixas}) if fixas else sugerido
    for slot, a in m["alvos"].items():
        feita, sugerida = escolhas.get(slot), sugerido.get(slot)
        a_vista = sorted((x for x in opcoes[slot] if valor(x) >= 0.5), key=valor, reverse=True)[:A_VISTA]
        for x in (sugerida, feita):  # a sugerida fica à vista para dar para voltar a ela
            if x and x not in a_vista:
                a_vista = [*a_vista[:A_VISTA - 1], x] if x is sugerida else [*a_vista, x]
        saida[slot] = {"abre": a["abre"], "vagas": a["vagas"], "hoje": [dict(h) for h in a["hoje"]], "escolhida": feita and feita["id"],
                       "sugerida": sugerida and sugerida["id"], "opcoes": a_vista, "_perdas": {h["nome"]: h["linhas"] for h in a["hoje"]}}
    b = pob.ler_build(caminho)
    resposta = {"alvos": saida, "engastes": m["engastes"], "joia": None,
                "total": _total(caminho, m, *_pedido(escolhas, joia)), "feitos": feitos(caminho), "precos": economia.exalted_por_divine() is not None,
                "exalted_por_divine": economia.exalted_por_divine()}
    _em_portugues(saida, m["mana"])
    if joia:
        resposta["joia"] = {
            "base": joia["base"], "base_pt": traducao.nome_da_base(joia["base"]), **_total(caminho, m, *_pedido({}, joia)),
            "mods": [{"texto": ". ".join(map(traducao.mod, x["linhas"])),
                      "dano": x["dano"], "vida": x["vida"]} for x in joia["mods"]],
            "contra": [c for x in joia["mods"] for c in contra({**x, "dano": 0, "vida": 0}, m["mana"], [], False)],
            "url": _link_da_joia(joia, b.nivel)}
        resposta["joia"]["contra"] = list(dict.fromkeys(
            t("Parte do ganho só vale contra inimigos raros e únicos.") if c.startswith("Só vale contra") else c for c in resposta["joia"]["contra"]))
    return resposta


def _em_portugues(alvos: dict, mana: dict) -> None:
    """Nome, efeito, imagem e avisos de cada opção mostrada. Nome fora das listas é buscado no poe2db.tw uma vez."""
    avulsas = avulsos.nomes_pt()
    faltam = {n for s, a in alvos.items() if s != "Amulet" for n in [*(x["nome"] for x in a["opcoes"]), *(h["nome"] for h in a["hoje"])]
              if n != "None" and n not in avulsas}
    with ThreadPoolExecutor(6) as grupo:
        nomes = {**avulsas, **dict(zip(faltam, grupo.map(traducao.nome_da_base, faltam), strict=True))}
    for slot, a in alvos.items():
        perdas = a.pop("_perdas")
        dizer = {n: nomes.get(n, n) + (f" ({', '.join(map(traducao.mod, linhas))})" if linhas else "") for n, linhas in perdas.items()}
        for x in a["opcoes"]:
            fraco = any(c["fraco"] for c in x["compras"])
            repetidas = {n: x["saem"].count(n) for n in x["saem"]}
            x["contra"] = contra(x, mana, [(f"{n}x " if n > 1 else "") + dizer.get(r, r) for r, n in repetidas.items()], fraco)
            if slot == "Amulet":
                t = arvore.em_portugues({"id": x["no"], "nome": x["nome"], "efeitos": x["linhas"]})
                x["pt"], x["linhas"], x["imagem"] = t["nome"], t["efeitos"], _receitas()[x["nome"]]["imagem"]
            else:
                x["pt"], x["linhas"], x["imagem"] = nomes.get(x["nome"], x["nome"]), [traducao.mod(y) for y in x["linhas"]], None
            for c in x["compras"]:
                c["pt"], c["url"] = nomes.get(c["nome"], c["nome"]), avulsos.link(avulsos.por_nome(c["nome"]))
        for h in a["hoje"]:
            h["pt"], h["linhas"] = nomes.get(h["nome"], h["nome"]), [traducao.mod(y) for y in h["linhas"]]
            if slot == "Amulet" and h["nome"] in _receitas():
                h["imagem"] = _receitas()[h["nome"]]["imagem"]


# --- o que já foi posto no jogo -------------------------------------------------------
def _tudo() -> dict:
    try:
        d = json.loads(ESTADO.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def feitos(caminho: Path) -> list[str]:
    e = _tudo().get(caminho.name) or {}
    return e.get("feitos", []) if e.get("salvo_em") == caminho.stat().st_mtime else []


def marcar(caminho: Path, slot: str, sim: bool) -> list[str]:
    if slot != "joias" and slot != "Amulet" and slot not in COM_RUNA:
        raise NaoServe(t("Essa peça não leva melhoria."))
    with _trava:
        tudo, agora = _tudo(), set(feitos(caminho))
        agora = agora | {slot} if sim else agora - {slot}
        tudo[caminho.name] = {"salvo_em": caminho.stat().st_mtime, "feitos": sorted(agora)}
        ESTADO.parent.mkdir(parents=True, exist_ok=True)
        temporario = ESTADO.with_suffix(".tmp")
        temporario.write_text(json.dumps(tudo, ensure_ascii=False), encoding="utf-8")
        os.replace(temporario, ESTADO)
        return sorted(agora)
