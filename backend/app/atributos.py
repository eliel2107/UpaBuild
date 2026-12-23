"""Atributos: os pontos fracos da build e o que resolve cada um.

Cada problema (resistências, mana, golpe máximo, força/destreza/inteligência, espírito, recurso da classe, dano) é
julgado pelos números da build no motor. As soluções são medidas uma por vez, com o caminho de passivas junto, e cada
uma traz o que mais ela muda, para a tela avisar o efeito colateral. Quando o personagem segue um guia, a passiva diz
se está nele. O que o motor não calcula (glória, cargas gastas pela skill) vem marcado como explicado, sem número.
"""
from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from . import arvore, avulsos, config, economia, guia, traducao
from .motor import motor

COM_RUNA = ("Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots")
ALCANCE = 12  # pontos de distância até onde uma passiva vira sugestão
A_VISTA = 3  # opções mostradas por aba; o resto fica recolhido
RECOLHIDAS = 5
PERDA = -5.0  # % de dano: abaixo disso a solução não é sugerida
ELEMENTOS = ("fogo", "gelo", "raio")
ATRIBUTOS = ("forca", "destreza", "inteligencia")
MANA_CURTA, MANA_FOLGADA = 5, 30  # segundos de luta
GOLPE_BAIXO = 1.5  # golpe máximo abaixo de tantas vezes a vida pede atenção
ESPIRITO_PARADO = 30  # o custo das skills que ficam ligadas
ORDEM = {"erro": 0, "atencao": 1, "neutra": 2, "ok": 3}
ORBE = "Artificer's Orb"  # abre o encaixe da peça que não tem
GIGANTE = "Giant's Blood"

_trava = threading.RLock()
_trava_do_resumo = threading.Lock()  # à parte: o número do menu não espera a página medir
_montadas: dict[tuple, _Medicao] = {}
_resumos: dict[tuple, dict] = {}


@lru_cache(maxsize=1)
def _recursos() -> list[dict]:
    try:
        return json.loads((config.DADOS / "recursos.json").read_text(encoding="utf-8"))["recursos"]
    except (OSError, ValueError, KeyError):
        return []


# --- contas ------------------------------------------------------------------------
def faltas(m: dict, teto: dict | None = None) -> dict:
    """Quanto falta de cada coisa que tem limite: resistência até o teto, atributo até o que as peças e gemas pedem."""
    teto = teto or {}
    r = {e: max(0, teto.get(e, 75) - m[e]) for e in ELEMENTOS}
    r.update({a: max(0, m["pede_" + a] - m[a]) for a in ATRIBUTOS})
    return r


def segundos_de_mana(m: dict) -> float | None:
    """Quanto dura a mana usando a skill sem parar; None quando ela não acaba."""
    return m["mana_livre"] / -m["mana"] if m["mana"] < -0.05 and m["mana_livre"] > 0 else None


def recuperado(antes: dict, depois: dict, chaves: tuple[str, ...], teto: dict | None = None) -> float:
    """Pontos que deixaram de faltar. Passar do limite não conta."""
    a, d = faltas(antes, teto), faltas(depois, teto)
    return sum(a[k] - d[k] for k in chaves)


def dano_pct(antes: dict, depois: dict) -> float:
    return 100 * (depois["dano"] - antes["dano"]) / antes["dano"] if antes["dano"] > 0 else 0.0


def alertas(antes: dict, depois: dict, de: str) -> list[dict]:
    """O que a solução piora em outro lugar. `de`: o problema que ela resolve, que não vira alerta dela mesma."""
    r = []
    if depois["vida_s"] < -0.5 and depois["vida_s"] < antes["vida_s"] - 0.5:
        r.append({"tipo": "vida_cai", "v": -depois["vida_s"]})
    elif antes["vida_s"] - depois["vida_s"] > max(10, 0.25 * abs(antes["vida_s"])):
        r.append({"tipo": "menos_regen", "v": antes["vida_s"] - depois["vida_s"]})
    if de != "mana" and depois["mana"] < antes["mana"] - 3:
        r.append({"tipo": "mais_mana", "v": antes["mana"] - depois["mana"]})
    if depois["vida"] < antes["vida"] * 0.97:
        r.append({"tipo": "menos_vida", "v": antes["vida"] - depois["vida"]})
    if de != "golpe" and depois["golpe"] < antes["golpe"] * 0.97:
        r.append({"tipo": "menos_golpe", "v": antes["golpe"] - depois["golpe"]})
    fa, fd = faltas(antes), faltas(depois)
    mesmos = ELEMENTOS if de == "res" else ATRIBUTOS if de == "atr" else ()
    return r + [{"tipo": "falta", "de": k, "v": fd[k]} for k in (*ATRIBUTOS, *ELEMENTOS) if k not in mesmos and fd[k] > fa[k] + 0.5]


def situacao_da_mana(m: dict) -> str:
    if m.get("gasta") == 0:  # a skill medida não gasta mana: não dá para dizer que está tudo certo
        return "neutra"
    s = segundos_de_mana(m)
    return "ok" if s is None else "erro" if s < MANA_CURTA else "atencao" if s < MANA_FOLGADA else "neutra"


def situacoes(b: dict) -> dict[str, str]:
    """Como está cada ponto, só pelos números da build: é o que ordena a lista e o que o menu conta."""
    f = faltas(b, b.get("teto"))
    falta_res = sum(f[e] for e in ELEMENTOS)
    return {
        "res": "ok" if falta_res < 1 else "erro" if falta_res >= 60 or min(b[e] for e in ELEMENTOS) < 20 else "atencao",
        "mana": situacao_da_mana(b),
        "golpe": "atencao" if b["vida"] > 0 and b["golpe"] < GOLPE_BAIXO * b["vida"] else "neutra",
        "atr": "erro" if sum(f[a] for a in ATRIBUTOS) >= 1 else "ok",
        "esp": "atencao" if b["livre"] >= ESPIRITO_PARADO else "neutra",
    }


def resumo(caminho: Path) -> dict:
    """Quantos pontos pedem atenção, para o menu. Só lê os números da build: não mede solução nenhuma."""
    arvore.aplicar_marcas(caminho)
    chave = motor.chave(caminho)
    with _trava_do_resumo:
        if chave not in _resumos:
            if len(_resumos) > 12:
                _resumos.clear()
            s = situacoes(motor.atributos(caminho))
            _resumos[chave] = {"urgentes": sum(1 for v in s.values() if v == "erro"), "atencao": sum(1 for v in s.values() if v == "atencao")}
        return _resumos[chave]


def selo_do_guia(nos_do_guia: set[int] | None, alvo: int, caminho: list[int]) -> dict | None:
    if nos_do_guia is None:
        return None
    dentro = sum(1 for n in caminho if n in nos_do_guia)
    return {"tipo": "no" if alvo in nos_do_guia else "parte" if dentro else "fora", "dentro": dentro, "total": len(caminho)}


# --- montar ------------------------------------------------------------------------
VALOR = {
    "res": lambda b, m, teto: recuperado(b, m, ELEMENTOS, teto),
    "mana": lambda b, m, teto: m["mana"] - b["mana"],
    "golpe": lambda b, m, teto: m["golpe"] - b["golpe"],
    "atr": lambda b, m, teto: recuperado(b, m, ATRIBUTOS),
    "esp": lambda b, m, teto: m["espirito"] - b["espirito"],
    "dano": lambda b, m, teto: dano_pct(b, m),
}
MINIMO = {"res": 1, "mana": 0.5, "golpe": 5, "atr": 1, "esp": 1, "dano": 1.0}


def _opcoes(problema: str, base: dict, teto: dict, medidas: list[dict]) -> tuple[list[dict], list[dict]]:
    """As melhores primeiro; quem rende o mesmo, a que custa menos pontos e a que dá mais dano."""
    serve = [{**{k: v for k, v in x.items() if k != "m"}, "valor": valor, "dano": dano, "tipo": "medido", "alertas": alertas(base, x["m"], problema)}
             for x in medidas
             if (valor := VALOR[problema](base, x["m"], teto)) >= MINIMO[problema] and (dano := dano_pct(base, x["m"])) >= PERDA]
    serve.sort(key=lambda x: (-round(x["valor"], 1), x.get("pontos", 0), -x["dano"]))
    vistos, unicas = set(), []
    for x in serve:  # a mesma runa em duas peças, ou dois nós pequenos iguais: fica o primeiro
        chave = (x["nome"], round(x["valor"], 1))
        if chave not in vistos:
            vistos.add(chave)
            unicas.append(x)
    return unicas[:A_VISTA], unicas[A_VISTA:A_VISTA + RECOLHIDAS]


def _aba(id_: str, vistas: list[dict], mais: list[dict], **extra) -> dict:
    return {"id": id_, "opcoes": vistas, "mais": mais, **extra}


def _passivas(caminho: Path, nos_do_guia: set[int] | None, luta: bool) -> tuple[dict, list[dict]]:
    r = motor.atributos_das_passivas(caminho, ALCANCE, luta)
    for x in r["lista"]:
        arvore.em_portugues(x)
        x["guia"] = selo_do_guia(nos_do_guia, x["id"], x["caminho"])
    return r["base"], r["lista"]


def _runas(caminho: Path, luta: bool) -> list[dict]:
    lista = motor.atributos_das_runas(caminho, list(COM_RUNA), luta)["lista"]
    for x in lista:
        x["linhas"] = [traducao.mod(y) for y in _lista(x["linhas"]) if not y.startswith("Bonded:")]
        x["saem"] = _lista(x["saem"])
    return lista


def _lista(x) -> list:
    return x if isinstance(x, list) else []  # tabela Lua vazia chega como objeto


def _gema(nome: str) -> dict:
    return {"nome": nome, "pt": traducao.gema(nome), "icone": traducao.icone_da_gema(nome)}


def _suportes(caminho: Path, teto: dict, luta: bool) -> tuple[dict, list[dict]]:
    """Com os encaixes cheios, pôr um suporte é trocar: vale a medição da melhor troca, e a tela diz qual sai."""
    r = motor.atributos_dos_suportes(caminho, luta)
    tirar = [{**_gema(x["nome"]), "acao": "tirar", "m": x["m"]} for x in r["tirar"]]
    por = []
    for x in r["por"]:
        troca = x.get("troca") if r.get("cheio") else None
        if r.get("cheio") and not troca:
            continue
        por.append({**_gema(x["nome"]), "acao": "trocar" if troca else "por", "linhagem": bool(x.get("linhagem")),
                    "sai": traducao.gema(troca["sai"]) if troca else None, "m": troca["m"] if troca else x["m"]})
    vistas, mais = _opcoes("mana", r["base"], teto, [*por, *tirar])
    return _aba("suportes", vistas, mais), tirar


def _linha_do_pacote(m: dict, base: dict, teto: dict) -> dict:
    return {"mana": m["mana"], "dano": m["dano"], "vida_s": m["vida_s"], "segundos": segundos_de_mana({**m, "mana_livre": base["mana_livre"]}),
            "falta": sum(faltas(m, teto)[e] for e in ELEMENTOS), "golpe": m["golpe"]}


def _pacote_de_mana(caminho: Path, base: dict, teto: dict, passivas: list[dict], tirar: list[dict], luta: bool) -> dict | None:
    """A passiva que mais ajuda a mana e os suportes que só gastam, medidos juntos, um passo depois do outro."""
    boas = [x for x in passivas if x["m"]["mana"] - base["mana"] >= MINIMO["mana"] and dano_pct(base, x["m"]) >= -1]
    passos = []
    if boas:
        melhor = max(boas, key=lambda x: x["m"]["mana"] - base["mana"])
        passos.append({"no": melhor["id"], "nome": melhor["nome"], "pontos": melhor["pontos"], "guia": melhor["guia"], "acao": "passiva"})
    passos += [{"tirar": x["nome"], "nome": x["pt"], "acao": "tirar"} for x in sorted(tirar, key=lambda x: base["mana"] - x["m"]["mana"])
               if x["m"]["mana"] - base["mana"] >= MINIMO["mana"] and dano_pct(base, x["m"]) >= -1]
    return _somar("mana", caminho, base, teto, passos, luta)


def _pacote_de_res(caminho: Path, base: dict, teto: dict, runas: list[dict], luta: bool) -> dict | None:
    """Uma runa por peça, a que mais cobre o que falta em cada uma, até fechar as resistências."""
    por_peca: dict[str, dict] = {}
    for x in runas:
        v = recuperado(base, x["m"], ELEMENTOS, teto)
        if v >= MINIMO["res"] and dano_pct(base, x["m"]) >= -1 and v > por_peca.get(x["slot"], {"v": 0})["v"]:
            por_peca[x["slot"]] = {"v": v, "x": x}
    falta = sum(faltas(base, teto)[e] for e in ELEMENTOS)
    passos = []
    for y in sorted(por_peca.values(), key=lambda y: -y["v"]):
        if falta <= 0:
            break
        x = y["x"]
        falta -= y["v"]
        passos.append({"runa": {"slot": x["slot"], "nome": x["nome"], "n": x["n"]}, "nome": x["nome"], "slot": x["slot"], "n": x["n"], "acao": "runa"})
    return _somar("res", caminho, base, teto, passos, luta)


def _somar(tipo: str, caminho: Path, base: dict, teto: dict, passos: list[dict], luta: bool) -> dict | None:
    if len(passos) < 2:
        return None
    medidos = motor.atributos_somados(caminho, [{k: p[k] for k in ("no", "tirar", "runa") if k in p} for p in passos], luta)
    if not all(medidos):
        return None
    linhas, pontos = [], 0
    for p, m in zip(passos, medidos[1:], strict=True):
        pontos += p.get("pontos", 0)
        linhas.append({**{k: p.get(k) for k in ("nome", "acao", "guia", "slot", "n")}, "pontos": pontos, **_linha_do_pacote(m, base, teto)})
    return {"tipo": tipo, "hoje": _linha_do_pacote(medidos[0], base, teto), "linhas": linhas}


def _espirito(caminho: Path, luta: bool) -> dict:
    r = motor.atributos_do_espirito(caminho, luta)
    medidas, explicadas = [], []
    for x in r["lista"]:
        dano = dano_pct(r["base"], x["m"])
        o = {**_gema(x["nome"]), "custo": x["custo"], "valor": x["custo"], "dano": dano, "alertas": alertas(r["base"], x["m"], "esp")}
        if abs(dano) >= 0.3:
            medidas.append({**o, "tipo": "medido"})
        else:
            explicadas.append({**o, "dano": None, "tipo": "explicado"})
    medidas.sort(key=lambda x: -x["dano"])
    explicadas.sort(key=lambda x: (bool(x["alertas"]), x["pt"]))  # por último as que pedem atributo que falta
    vistas = medidas[:A_VISTA] or explicadas[:A_VISTA]  # sem nenhuma medida, as primeiras explicadas ficam à vista
    return _aba("skills", vistas, [x for x in [*medidas, *explicadas] if x not in vistas], cabem=len(r["lista"]))


def _classe(caminho: Path, nos_do_guia: set[int] | None, luta: bool) -> list[dict]:
    abas = []
    # primeiro o recurso que mais skills da build usam
    for rec in sorted(motor.recursos_de_classe(caminho, [{**x, "alcance": ALCANCE} for x in _recursos()], luta), key=lambda r: -len(r["usam"])):
        nos = []
        for n in rec["nos"]:
            arvore.em_portugues(n)
            nos.append({**n, "valor": None, "tipo": "medido" if n["dano"] >= 0.3 else "explicado", "dano": n["dano"] if n["dano"] >= 0.3 else None,
                        "guia": selo_do_guia(nos_do_guia, n["id"], n["caminho"]), "alertas": []})
        # primeiro o que está no guia, depois o mais perto; de dois nós iguais fica o mais perto
        nos.sort(key=lambda n: ({"no": 0, "parte": 1}.get((n["guia"] or {}).get("tipo"), 2), n["pontos"], -(n["dano"] or 0)))
        vistos: set[tuple] = set()
        nos = [n for n in nos if (c := (n["nome"], tuple(n["efeitos"]))) not in vistos and not vistos.add(c)]
        gemas = [{**_gema(g["nome"]), "suporte": bool(g.get("suporte")), "valor": None, "dano": None, "tipo": "explicado", "alertas": []} for g in rec["gemas"]]
        gemas.sort(key=lambda g: g["pt"])
        abas.append(_aba(rec["chave"], nos[:A_VISTA], [*nos[A_VISTA:A_VISTA + RECOLHIDAS], *gemas],
                         usam=[traducao.gema(n) for n in rec["usam"]]))
    return abas


def _pecas_do_guia(caminho: Path, seguido: dict | None) -> list[dict]:
    """As peças que o guia usa, de todas as etapas, cada uma uma vez só, com a etapa em que ela aparece primeiro."""
    if not seguido:
        return []
    try:
        unicos = guia._dados(caminho)["unicos"]
    except Exception:  # noqa: BLE001  sem o dicionário do motor não há como montar a peça
        return []
    vistas, pecas = set(), []
    for e in seguido["etapas"]:
        for slot, item in (e.get("itens") or {}).items():
            try:
                texto = guia._texto_do_item(item, unicos)
            except (KeyError, TypeError):
                continue
            if (slot, texto) in vistas:
                continue
            vistas.add((slot, texto))
            base = item.get("base") or unicos.get(item.get("unico"), {}).get("base") or ""
            pecas.append({"slot": slot, "texto": texto, "etapa": e["nome"], "nome": item.get("unico") or base, "base": base, "unico": "unico" in item,
                          "linhas": [traducao.mod(m) for m in item.get("mods", [])]})
    return pecas


def _itens(caminho: Path, pecas: list[dict], luta: bool) -> list[dict]:
    """As peças do guia no lugar das de hoje. A mão secundária fica com a aba Armas."""
    pecas = [p for p in pecas if p["slot"] != "Weapon 2"]
    if not pecas:
        return []
    medidas = {x["i"]: x["m"] for x in motor.atributos_dos_itens(caminho, [{"slot": p["slot"], "texto": p["texto"]} for p in pecas], luta)["lista"]}
    return [{**{k: v for k, v in p.items() if k != "texto"}, "pt": traducao.nome_da_base(p["base"]) if not p["unico"] else p["nome"], "peca": True,
             "guia": {"tipo": "no", "dentro": 0, "total": 0}, "m": medidas[i]} for i, p in enumerate(pecas, 1) if i in medidas]


def _armas(caminho: Path, pecas: list[dict], nos_do_guia: set[int] | None, luta: bool) -> tuple[dict | None, list[dict]]:
    """A outra mão de quem usa arma de duas mãos: (base da medição, opções). Tudo conta com a passiva que libera a mão."""
    da_mao = [p for p in pecas if p["slot"] == "Weapon 2"]
    r = motor.atributos_das_armas(caminho, [{"texto": p["texto"]} for p in da_mao], luta)
    if not r.get("lista"):
        return None, []
    selo = selo_do_guia(nos_do_guia, r["no"], _lista(r["caminho"])) if not r["tem"] else None
    comum = {"pontos": len(_lista(r["caminho"])), "caminho": _lista(r["caminho"]), "id": r["no"], "gigante": not r["tem"], "guia": selo, "arma": True}
    opcoes = []
    for x in r["lista"]:
        if x["chave"] == "igual":
            opcoes.append({**comum, "nome": "igual", "pt": None, "m": x["m"]})
        else:
            p = da_mao[int(x["chave"]) - 1]
            opcoes.append({**comum, "nome": p["nome"], "pt": traducao.nome_da_base(p["base"]) if not p["unico"] else p["nome"],
                           "etapa": p["etapa"], "linhas": p["linhas"], "m": x["m"]})
    return r["base"], opcoes


def _runas_em_portugues(problemas: list[dict]) -> None:
    """Nome no idioma do painel, preço e link de trade das runas mostradas. Nome fora das listas vem do poe2db.tw uma vez."""
    runas = [o for p in problemas for a in p["abas"] for o in [*a["opcoes"], *a["mais"]] if a["id"] == "runas"]
    pacotes = [linha for p in problemas if p.get("pacote") for linha in p["pacote"]["linhas"] if linha["acao"] == "runa"]
    avulsas = avulsos.nomes_pt()
    faltam = {o["nome"] for o in [*runas, *pacotes]} - set(avulsas)
    with ThreadPoolExecutor(6) as grupo:
        nomes = {**avulsas, **dict(zip(faltam, grupo.map(traducao.nome_da_base, faltam), strict=True))}
    for o in [*runas, *pacotes]:
        nome = o["nome"]
        o["pt"] = nomes.get(nome, nome)
    for o in runas:
        preco = economia.preco_avulso(o["nome"], "NORMAL")[0]
        orbe = economia.preco_avulso(ORBE, "NORMAL")[0] if o.get("abre") else None
        o["exalted"] = None if not preco or (o.get("abre") and not orbe) else round(preco["cada"] * o["n"] + (orbe["cada"] if orbe else 0), 2)
        o["url"] = avulsos.link(avulsos.por_nome(o["nome"]))


class _Medicao:
    """O que serve a mais de um problema, medido uma vez só: a build, as passivas, as runas, as peças do guia e a outra mão."""

    def __init__(self, caminho: Path, seguido: dict | None, luta: bool) -> None:
        self.caminho, self.seguido, self.luta = caminho, seguido, luta
        self.nos_do_guia = {int(n) for e in seguido["etapas"] for n in e["nos"]} if seguido else None
        self.b = motor.atributos(caminho, luta)
        self.teto = self.b["teto"]
        self.sit = situacoes(self.b)
        self.base, self.passivas = _passivas(caminho, self.nos_do_guia, luta)
        self.base["mana_livre"] = self.b["mana_livre"]
        self.runas = _runas(caminho, luta)
        pecas = _pecas_do_guia(caminho, seguido)
        self.itens = _itens(caminho, pecas, luta)
        self.base_das_armas, self.armas = _armas(caminho, pecas, self.nos_do_guia, luta)
        self.partes: dict[str, dict] = {}

    def abas_de(self, problema: str) -> list[dict]:
        r = [_aba("runas", *_opcoes(problema, self.base, self.teto, self.runas)), _aba("passivas", *_opcoes(problema, self.base, self.teto, self.passivas))]
        if self.itens:
            r.append(_aba("itens", *_opcoes(problema, self.base, self.teto, self.itens)))
        if self.armas and problema in ("golpe", "dano", "esp"):
            r.append(_aba("armas", *_opcoes(problema, self.base_das_armas, self.teto, self.armas)))
        r = [a for a in r if a["opcoes"] or a["id"] in ("runas", "passivas")]
        r.sort(key=lambda a: -(a["opcoes"][0]["valor"] if a["opcoes"] else 0))
        return r

    # --- as partes demoradas, cada uma pedida à parte para a tela abrir logo ---
    def mana(self) -> dict:
        b = self.b
        p = {"id": "mana", "situacao": self.sit["mana"], "abas": [],
             "numeros": {"livre": b["mana_livre"], "por_uso": b["por_uso"], "gasta": b["gasta"], "volta": b["volta"], "segundos": segundos_de_mana(b)}}
        if b["gasta"] > 0:
            aba_sup, tirar = _suportes(self.caminho, self.teto, self.luta)
            p["abas"] = [aba_sup, *self.abas_de("mana")]
            p["abas"].sort(key=lambda a: -(a["opcoes"][0]["valor"] if a["opcoes"] else 0))
            if self.sit["mana"] != "ok":
                p["pacote"] = _pacote_de_mana(self.caminho, self.base, self.teto, self.passivas, tirar, self.luta)
        return p

    def esp(self) -> dict:
        b = self.b
        p = {"id": "esp", "situacao": self.sit["esp"], "numeros": {"espirito": b["espirito"], "livre": b["livre"]}, "abas": []}
        if b["livre"] >= 1:
            skills = _espirito(self.caminho, self.luta)
            if skills["opcoes"] or skills["mais"]:  # com pouco espírito livre pode não caber nenhuma
                p["abas"].append(skills)
        p["abas"] += [a for a in self.abas_de("esp") if a["opcoes"]]
        return p

    def parte(self, id_: str) -> dict:
        if id_ not in self.partes:
            p = {"mana": self.mana, "esp": self.esp}[id_]()
            _runas_em_portugues([p])
            self.partes[id_] = p
        return self.partes[id_]

    def rapido(self) -> dict:
        """Tudo o que sai das medições comuns. Mana e espírito vão com os números e a situação, e as soluções ficam pendentes."""
        if "rapido" in self.partes:
            return self.partes["rapido"]
        b, teto, f = self.b, self.teto, faltas(self.b, self.teto)
        res = {"id": "res", "numeros": {**{e: b[e] for e in ELEMENTOS}, "caos": b["caos"], "falta": sum(f[e] for e in ELEMENTOS), "teto": teto}, "abas": self.abas_de("res")}
        if self.sit["res"] != "ok":
            res["pacote"] = _pacote_de_res(self.caminho, self.base, teto, self.runas, self.luta)
        mana = {"id": "mana", "abas": [], "pendente": b["gasta"] > 0,
                "numeros": {"livre": b["mana_livre"], "por_uso": b["por_uso"], "gasta": b["gasta"], "volta": b["volta"], "segundos": segundos_de_mana(b)}}
        fraco = min(b["golpes"], key=lambda k: b["golpes"][k])
        esp = {"id": "esp", "abas": [] if b["livre"] >= 1 else [a for a in self.abas_de("esp") if a["opcoes"]], "pendente": b["livre"] >= 1,
               "numeros": {"espirito": b["espirito"], "livre": b["livre"]}}
        problemas = [
            res, mana,
            {"id": "golpe", "numeros": {"vida": b["vida"], "golpe": b["golpe"], "fraco": fraco, "golpes": b["golpes"]}, "abas": self.abas_de("golpe")},
            {"id": "atr", "numeros": {a: {"tem": b[a], "pede": b["pede_" + a]} for a in ATRIBUTOS}, "abas": self.abas_de("atr")},
            esp,
        ]
        recursos = _classe(self.caminho, self.nos_do_guia, self.luta)
        if recursos:
            problemas.append({"id": "classe", "numeros": {"ascendencia": b["ascendencia"]}, "abas": recursos})
        problemas.append({"id": "dano", "numeros": {"dano": b["dano"], "usos": b["usos"]}, "abas": self.abas_de("dano")})
        for p in problemas:
            p["situacao"] = self.sit.get(p["id"], "neutra")
        _runas_em_portugues(problemas)
        ordem = sorted(range(len(problemas)), key=lambda i: (ORDEM[problemas[i]["situacao"]], i))
        self.partes["rapido"] = {"skill": _gema(b["skill"]) if b["skill"] else None, "luta": self.luta,
                                 "guia": self.seguido and (self.seguido.get("apelido") or self.seguido["titulo"]),
                                 "problemas": [problemas[i] for i in ordem]}
        return self.partes["rapido"]


def montar(caminho: Path, luta: bool = False, parte: str | None = None) -> dict:
    """Os problemas da build, do mais urgente ao menos, com as soluções de cada aba. Guardado até a build mudar.
    `luta`: mede como no meio da luta, com fúria cheia e os bônus de quem acabou de matar e de acertar.
    Sem `parte`, vem o que é rápido de medir, com mana e espírito marcados como pendentes; a tela pede depois
    `parte` "mana" e "esp", que são as demoradas, e recebe só aquele problema."""
    arvore.aplicar_marcas(caminho)
    seguido = guia._seguido(caminho)
    chave = (motor.chave(caminho), seguido and seguido["id"], traducao._lingua(), luta)
    with _trava:
        if chave not in _montadas:
            if len(_montadas) > 8:
                _montadas.clear()
            _montadas[chave] = _Medicao(caminho, seguido, luta)
        m = _montadas[chave]
        return {"problema": m.parte(parte)} if parte else m.rapido()


def completa(caminho: Path, luta: bool = False) -> dict:
    """A página inteira de uma vez, com as partes demoradas já no lugar."""
    r = montar(caminho, luta)
    return {**r, "problemas": [montar(caminho, luta, p["id"])["problema"] if p.get("pendente") else p for p in r["problemas"]]}
