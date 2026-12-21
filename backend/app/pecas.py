"""As peças do roteiro: o que pôr em cada lugar neste ato, medido na build, ou a peça de verdade que o jogador colar.

A sugestão é um item comum de achar: uma base que o personagem já veste, com poucos mods e nenhum no topo do nível.
"""
from __future__ import annotations

from . import busca, colar, criar, traducao
from .diagnostico import SLOTS
from .idioma import t
from .mods import Mod, base as base_de_mods

ROTULO = {s: r for s, r, *_ in SLOTS} | {"Weapon 1": "Arma"}
LUGARES = [s for s in ROTULO if s != "Weapon 2"]
CATEGORIA = {s: c for s, _, _, c in SLOTS}
# Atributos que cada classe tem de sobra: a base que pede outro não dá para vestir na campanha
DA_CLASSE = {
    "Warrior": {"str"}, "Ranger": {"dex"}, "Huntress": {"dex"}, "Witch": {"int"}, "Sorceress": {"int"}, "Monk": {"dex", "int"},
    "Shadow": {"dex", "int"}, "Duelist": {"str", "dex"}, "Mercenary": {"str", "dex"}, "Druid": {"str", "int"},
}
MODS_POR_ATO = {1: 2, 2: 3, 3: 4, 4: 4, 5: 4, 6: 5, 7: 5}
FOLGA = 0.85  # o mod pede até esta parte do nível: não é o mais forte possível, é o que costuma cair
VALE = 2.0  # menos que isso (% de dano + % de vida efetiva) não paga a troca
PISO_DA_BUSCA = 0.6
CORRER = "MovementVelocity"  # o PoB2 não dá valor, mas bota sem isso atrasa a campanha inteira


def _serve(b: dict, classe: str, nivel: int) -> bool:
    req, tags = b.get("req") or {}, b.get("tags", {})
    pede = {k for k in ("str", "dex", "int") if req.get(k)}
    return (req.get("level", 1) <= nivel and pede <= DA_CLASSE.get(classe, {"str", "dex", "int"}) and not b.get("hidden")
            and not {"not_for_sale", "runeforged"} & set(tags) and "Modifier allowed" not in (b.get("implicit") or ""))


def bases_para(slot: str, b: dict) -> list[dict]:
    """As bases que vale a pena testar: a mais nova de cada tipo de defesa, ou cada anel, amuleto e cinto."""
    if slot == "Weapon 1":
        if b["arma"] != "Magia":
            melhor = criar._arma(b["arma"], b["nivel"])
            return [colar.base(melhor["base"])] if melhor else []
        tipo = "Wand"
    else:
        tipo = slot.rstrip(" 12")
    boas = [x for x in colar.todas_as_bases() if x["type"] == tipo and _serve(x, b["classe"], b["nivel"])]
    grupos: dict[str, dict] = {}
    for x in boas:
        chave = x.get("subType") or "" if x.get("armour") else "" if tipo == "Wand" else x.get("implicit") or ""
        if chave not in grupos or (x.get("req") or {}).get("level", 1) > (grupos[chave].get("req") or {}).get("level", 1):
            grupos[chave] = x
    return list(grupos.values())


def texto(base: dict, linhas: list[str], nivel: int) -> str:
    """O item no formato do PoB2, com o implícito da base no piso da faixa."""
    fixos = [busca._FAIXA.sub(r"\1", x) for x in (base.get("implicit") or "").splitlines() if x.strip()]
    return "\n".join(["Rarity: RARE", "Roteiro", base["name"], f"Item Level: {nivel}", f"Implicits: {len(fixos)}", *fixos, *linhas])


def mods_para(base: dict, nivel: int) -> list[Mod]:
    """O mais forte de cada família que sai nesta base e que o nível já costuma dar."""
    tags, teto = set(base["tags"]), max(4, nivel * FOLGA)
    saida = []
    for membros in base_de_mods().familias.values():
        cabem = [m for m in membros if m.hash_trade and m.nivel <= teto and m.tipo in ("Prefix", "Suffix") and m.sai_em(tags)]
        if cabem:
            saida.append(max(cabem, key=lambda m: (m.nivel, m.n)))
    return saida


def escolher_mods(medidos: list[tuple[Mod, float]], quantos: int, obrigatorio: str | None = None) -> list[Mod]:
    """Os que mais rendem, um por texto e no máximo 3 prefixos e 3 sufixos, como o jogo deixa."""
    escolhidos = [m for m, _ in medidos if m.familia == obrigatorio][:1]
    for m, nota in sorted(medidos, key=lambda x: -x[1]):
        if len(escolhidos) >= quantos or nota < 0.3:
            break
        if m not in escolhidos and m.hash_trade not in {x.hash_trade for x in escolhidos} and sum(x.tipo == m.tipo for x in escolhidos) < min(3, (quantos + 1) // 2):
            escolhidos.append(m)
    return escolhidos


def _medir(p, slot: str, textos: list[str], contra: str | None) -> list[dict | None]:
    """Cada texto no lugar, contra a peça de agora ou contra `contra`. None: o PoB2 não leu o item."""
    r = criar._lua(p, lambda g, t: g.cr_pecas(slot, t(textos), contra))
    return [x or None for x in criar._lista(r)]


def _nota(g: dict | None) -> float:
    return g["dano"] + g["vida"] if g else -1e9


def _link(slot: str, base: dict, linhas: list[tuple[Mod, float]], nivel: int) -> str | None:
    categoria = CATEGORIA.get(slot) or busca.categoria_do_item(slot, base)
    if not categoria:
        return None
    return busca.link_com_preco({
        "query": {"status": {"option": "securable"}, "stats": [{
            "type": "count", "value": {"min": max(1, round(len(linhas) * 2 / 3))}, "disabled": False,
            "filters": [{"id": f"explicit.stat_{m.hash_trade}", "value": {"min": max(1, int(v * PISO_DA_BUSCA))}, "disabled": False} for m, v in linhas]}],
            "filters": {"type_filters": {"disabled": False, "filters": {"category": {"option": categoria}, "rarity": {"option": "nonunique"}}},
                        "req_filters": {"disabled": False, "filters": {"lvl": {"max": nivel}}}}},
        "sort": {"price": "asc"}}, None)


def sugerir(b: dict, p, slot: str) -> dict | None:
    bases = bases_para(slot, b)
    if not bases:
        return None
    nivel = b["nivel"]
    nuas = [texto(x, [], nivel) for x in bases]
    base = max(zip(bases, _medir(p, slot, nuas, None), strict=True), key=lambda x: _nota(x[1]))[0]
    mods = mods_para(base, nivel)
    testes = [busca._linha_de_teste(m) for m in mods]
    medidos = _medir(p, slot, [texto(base, [t], nivel) for t, _ in testes], texto(base, [], nivel))
    notas = [(m, _nota(g)) for m, g in zip(mods, medidos, strict=True)]
    escolhidos = escolher_mods(notas, MODS_POR_ATO[b["ato"]], CORRER if slot == "Boots" else None)
    if not escolhidos:
        return None
    linhas = [busca._linha_de_teste(m) for m in escolhidos]
    inteiro = texto(base, [t for t, _ in linhas], nivel)
    g = _medir(p, slot, [inteiro], None)[0]
    if not g or _nota(g) < VALE:
        return None
    return {"slot": slot, "lugar": ROTULO[slot], "base": base["name"], "base_pt": traducao.nome_da_base(base["name"]), "desde": (base.get("req") or {}).get("level", 1),
            "linhas": [traducao.mod(t) for t, _ in linhas], "dano": g["dano"], "vida": g["vida"], "por": criar._por_papel(b, g["por"]),
            "texto": inteiro, "trade": _link(slot, base, list(zip(escolhidos, (v for _, v in linhas), strict=True)), nivel)}


def pecas(id_: str) -> dict:
    """As trocas que valem a pena agora, da que mais rende para a que menos rende, e o que o plano já veste."""
    b = criar.ler(id_)
    p = criar.xml_da(b)
    lista = criar._uma_vez(f"peças {b['ato']}", p, lambda: [s for s in (sugerir(b, p, slot) for slot in LUGARES) if s])
    return {"sugestoes": sorted(({k: v for k, v in s.items() if k != "texto"} for s in lista), key=lambda s: -(s["dano"] + s["vida"]))}


def _ler_colado(b: dict, colado: str, pedido: str | None) -> tuple[str, colar.Item | None, str]:
    """(slot, item, texto em inglês) da peça copiada do jogo."""
    try:
        item = colar.ler(colado)
        if item is None:
            raise criar.Recusado(t("Copie a peça com Ctrl+C dentro do jogo, com o mouse em cima dela."))
        if item.raridade == "Rare":
            item.nome = "Roteiro"  # o nome é sorteado, e o acento dele não sobrevive à ida ao PoB2
        tem = criar._equipadas(b)
        slot = item.slot(pedido or ("Ring 2" if "Ring 1" in tem and "Ring 2" not in tem else ""))
    except colar.NaoEntendi as e:
        raise criar.Recusado(str(e)) from e
    tipo = colar.base(item.base)["type"]
    if slot not in LUGARES:
        raise criar.Recusado(t("O roteiro ainda não mede escudo, foco nem aljava."))
    if slot == "Weapon 1" and tipo != b["arma"] and not (b["arma"] == "Magia" and tipo in ("Wand", "Staff", "Sceptre")):
        raise criar.Recusado(t("Esta build usa {0}. Para mudar de arma, comece outra build.", t(criar.ARMAS[b["arma"]]).lower()))
    if pedido and slot != pedido:
        raise criar.Recusado(t("Esta peça é de outro lugar: {0}.", t(ROTULO[slot]).lower()))
    return slot, item, item.montar()


def vestir(id_: str, slot: str | None, colado: str | None) -> dict:
    """Marca a peça: a sugerida do lugar ou a que o jogador copiou do jogo."""
    with criar._trava:
        b = criar.ler(id_)
        p = criar.xml_da(b)
        if colado:
            slot, item, ingles = _ler_colado(b, colado, slot)
            g = _medir(p, slot, [ingles], None)[0]
            if not g:
                raise criar.Recusado(t("O PoB2 não conseguiu ler esta peça."))
            base = item.base
            dados = {"nome": traducao.nome_da_base(base), "sua": True, "texto": g["texto"], "nao_lidas": item.nao_lidas,
                     "efeitos": [x.original for x in item.mods if x.original not in item.nao_lidas], "dano": g["dano"], "vida": g["vida"], "por": criar._por_papel(b, g["por"])}
        else:
            if slot not in LUGARES:
                raise criar.Recusado(t("Diga em que lugar vai a peça"))
            s = next((x for x in criar._uma_vez(f"peças {b['ato']}", p, lambda: [s for s in (sugerir(b, p, x) for x in LUGARES) if s]) if x["slot"] == slot), None)
            if not s:
                raise criar.Recusado(t("Nenhuma peça comum deste nível melhora este lugar"))
            base = s["base"]
            dados = {"nome": s["base_pt"], "sua": False, "texto": s["texto"], "efeitos": s["linhas"], "dano": s["dano"], "vida": s["vida"], "por": s["por"]}
        antes = b["base"]
        if slot == "Weapon 1" and b["arma"] != "Magia":
            b["base"] = base
        return criar._anotar(b, {"tipo": "peca", "slot": slot, "lugar": ROTULO[slot], "base": base, "antes": antes, **dados})


def tirar(id_: str, slot: str) -> dict:
    """Tira a peça do plano. O que foi posto antes continua no histórico."""
    with criar._trava:
        b = criar.ler(id_)
        e = criar._equipadas(b).get(slot)
        if not e:
            raise criar.Recusado(t("Não há peça neste lugar"))
        return criar._anotar(b, {"tipo": "sem_peca", "slot": slot, "lugar": ROTULO[slot], "nome": e["nome"], "efeitos": [], "dano": 0, "vida": 0, "por": {}})
