"""API do UpaBuild. Só lê arquivos locais e o poe.ninja; nunca toca no jogo."""
from __future__ import annotations

import asyncio
import re
import json
from contextlib import asynccontextmanager
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel

from . import arvore, busca, campanha, colar, config, conta, diagnostico, economia, icones, pob, registro, trade, traducao
from .motor import ItemInvalido, MotorIndisponivel, motor


@asynccontextmanager
async def _vida(_app: FastAPI):
    conta.iniciar()
    yield


app = FastAPI(title="UpaBuild", lifespan=_vida)

_LOCAIS = ("127.0.0.1", "localhost", "[::1]")


@app.middleware("http")
async def so_este_computador(pedido: Request, seguir):
    """O painel só atende a própria máquina. Recusa pedido que chegue com outro nome de host (uma página
    da internet apontada para 127.0.0.1) e escrita vinda de outro site."""
    anfitriao = (pedido.headers.get("host") or "").rsplit(":", 1)[0]
    origem = pedido.headers.get("origin")
    if anfitriao not in _LOCAIS or (
            pedido.method not in ("GET", "HEAD") and origem and origem.split("://")[-1].rsplit(":", 1)[0] not in _LOCAIS):
        return JSONResponse({"detail": "O UpaBuild só responde a este computador."}, status_code=403)
    return await seguir(pedido)


# Nome da classe no log (PT ou EN) -> className do PoB2. Ascensões apontam para a classe base.
CLASSES_DO_LOG = {
    "duelista": "Duelist", "duelist": "Duelist",
    "cavaleiro": "Duelist", "knight": "Duelist",
    "mestre de armas": "Duelist", "master-at-arms": "Duelist", "master at arms": "Duelist",
    "feiticeira": "Sorceress", "sorceress": "Sorceress",
    "druida": "Druid", "druid": "Druid",
    "guerreiro": "Warrior", "warrior": "Warrior",
    "patrulheira": "Ranger", "ranger": "Ranger",
    "caçadora": "Huntress", "huntress": "Huntress",
    "mercenário": "Mercenary", "mercenary": "Mercenary",
    "monge": "Monk", "monk": "Monk",
    "bruxa": "Witch", "witch": "Witch",
    "sombra": "Shadow", "shadow": "Shadow",
}


def _json(obj):
    if is_dataclass(obj):
        return {k: _json(v) for k, v in asdict(obj).items()}
    if isinstance(obj, dict):
        return {k: _json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json(v) for v in obj]
    if isinstance(obj, set):
        return sorted(obj)
    if isinstance(obj, datetime):
        return obj.isoformat(timespec="seconds")
    return obj


def _resumo_log() -> dict:
    r = registro.resumir()
    s = r.sessao
    fim = s.ultima_linha
    visitas = []
    for v in s.visitas:
        ate = v.fim or fim or v.inicio
        visitas.append({**_json(v), "segundos": max(0, int((ate - v.inicio).total_seconds()))})
    return {
        "encontrado": r.encontrado,
        "caminho": str(config.CLIENT_TXT),
        "personagem": _json(r.personagem) if r.personagem else None,
        "escrito_em": _json(r.escrito_em),
        "sessao": {
            "inicio": _json(s.inicio),
            "ultima_linha": _json(fim),
            "segundos": int((fim - s.inicio).total_seconds()) if s.inicio and fim else 0,
            "encerrada": s.encerrada,
            "mortes": s.mortes,
            "niveis_ganhos": s.niveis_ganhos,
            "area_atual": visitas[-1] if visitas else None,
            "visitas": visitas[-14:],
            "total_visitas": len(visitas),
        },
    }


def _escolher_build(arquivos: list[Path], personagem: dict | None) -> tuple[Path, str]:
    """Build do personagem do log; sem ela, uma da mesma classe; sem ela, a mais recente."""
    if personagem:
        nome = personagem["nome"].lower()
        for a in arquivos:
            if pob.personagem_do_arquivo(a) == nome:
                return a, "nome"
        classe = CLASSES_DO_LOG.get(personagem["classe"].lower())
        if classe:
            for a in arquivos:
                try:
                    if pob.ler_build(a).classe == classe:
                        return a, "classe"
                except Exception:
                    continue
    return arquivos[0], "recente"


@app.get("/api/saude")
def saude() -> dict:
    return {"app": "upabuild", "versao": config.VERSAO}


@app.get("/api/builds")
def builds() -> list[dict]:
    saida = []
    for a in pob.listar_builds():
        try:
            b = pob.ler_build(a)
        except Exception:
            continue
        saida.append({
            "arquivo": a.name, "classe": b.classe, "ascensao": b.ascensao, "nivel": b.nivel,
            "modificado": datetime.fromtimestamp(a.stat().st_mtime).isoformat(timespec="seconds"),
        })
    return saida


@app.get("/api/painel")
def painel(build: str | None = None) -> dict:
    arquivos = pob.listar_builds()
    log = _resumo_log()
    if not arquivos:
        return {"build": None, "pasta_builds": str(config.PASTA_BUILDS), "log": log, "liga": config.LIGA}

    if build:
        escolhido = next((a for a in arquivos if a.name == build), None)
        if escolhido is None:
            raise HTTPException(404, "Build não encontrada na pasta do PoB2")
        criterio = "manual"
    else:
        escolhido, criterio = _escolher_build(arquivos, log["personagem"])

    b = pob.ler_build(escolhido)
    slots = diagnostico.avaliar_slots(b)
    fraco = diagnostico.mais_fraco(slots)
    slots_json = []
    for s in sorted(slots, key=lambda s: (s.nota is None, s.nota if s.nota is not None else 0, s.categoria_trade is None)):
        d = _json(s)
        d["busca"] = _json(trade.montar_busca(b, s))
        d["mais_fraco"] = fraco is not None and s.slot == fraco.slot
        slots_json.append(d)

    traducao.traduzir_resposta(slots_json)
    skills_json = _json(b.skills)
    for grupo in skills_json:
        for g in grupo["gemas"]:
            g["pt"] = traducao.gema(g["nome"])
            g["icone"] = traducao.icone_da_gema(g["nome"])
    # Sets de armas 2 e 3: só mostrados (as contas do PoB2 usam o set 1)
    sets_de_armas = []
    for numero, sufixo in ((2, " Swap"), (3, " Set 3")):
        pecas = [{"slot": f"Weapon {i}{sufixo}", "rotulo": f"{'Arma principal' if i == 1 else 'Mão secundária'} · set {numero}",
                  "item": _json(b.slots.get(f"Weapon {i}{sufixo}"))} for i in (1, 2)]
        # o set 2 existe para todo personagem, mesmo vazio; o 3 só quando há arma nele
        if numero == 2 or any(pc["item"] for pc in pecas):
            sets_de_armas.append({"set": numero, "pecas": traducao.traduzir_resposta(pecas)})

    traducao.nomes_dos_itens([d["item"] for d in slots_json if d["item"]]
                             + [pc["item"] for st in sets_de_armas for pc in st["pecas"] if pc["item"]])

    p = log["personagem"]
    avisos = []
    if p and criterio != "manual":
        if criterio == "recente":
            avisos.append(
                f"Não há build de {p['nome']} na pasta do PoB2. Mostrando {b.arquivo} "
                f"({b.classe}), a mais recente. Importe o personagem no PoB2 e salve."
            )
        elif criterio == "classe":
            avisos.append(f"Não há build com o nome {p['nome']}; usando {b.arquivo}, da mesma classe.")
    if p and criterio in ("nome", "classe") and p["nivel"] > b.nivel:
        avisos.append(
            f"A build do PoB2 está no nível {b.nivel}, mas o log mostra {p['nome']} no nível "
            f"{p['nivel']}. Reimporte o personagem no PoB2 para atualizar os números."
        )

    return {
        "build": {
            "arquivo": b.arquivo, "classe": b.classe, "ascensao": b.ascensao, "nivel": b.nivel,
            "modificado": datetime.fromtimestamp(escolhido.stat().st_mtime).isoformat(timespec="seconds"),
            "criterio": criterio,
            "stats": b.stats,
            "skills": skills_json,
        },
        "sets_de_armas": sets_de_armas,
        "avisos": avisos,
        "problemas": _json(diagnostico.problemas(b)),
        "campanha": campanha.montar(escolhido, max(b.nivel, _no_jogo(escolhido) or 0)),
        "slots": slots_json,
        "cap_resistencia": config.CAP_RESISTENCIA,
        "liga": config.LIGA,
        "log": log,
    }


def _arquivo_da_build(nome: str) -> Path:
    escolhido = next((a for a in pob.listar_builds() if a.name == nome), None)
    if escolhido is None:
        raise HTTPException(404, "Build não encontrada na pasta do PoB2")
    return escolhido


def _diferenca(antes: dict, depois: dict) -> dict:
    """Só o que mudou: chave -> depois - antes."""
    return {
        k: round(depois.get(k, 0) - v, 4)
        for k, v in antes.items()
        if abs(depois.get(k, 0) - v) > 0.005
    }


@app.get("/api/motor")
def api_motor(build: str) -> dict:
    """Quanto cada item equipado vale, medido pelo motor do PoB2 (build com e sem o item)."""
    caminho = _arquivo_da_build(build)
    b = pob.ler_build(caminho)
    equipados = [s for s, *_ in diagnostico.SLOTS if b.slots.get(s) is not None]
    try:
        r = motor.valor_dos_itens(caminho, equipados)
    except MotorIndisponivel as e:
        return {"disponivel": False, "motivo": str(e)}
    return {
        "disponivel": True,
        "build": build,
        "base": r["base"],
        # valor do item = o que a build perde ao tirá-lo, com o sinal invertido
        "valor": {s: _diferenca(sem, r["base"]) for s, sem in r["sem_item"].items()},
    }


_buscas_medidas: dict[tuple, dict] = {}  # medir um slot leva alguns segundos; guarda até a build mudar


def _medir_slot(caminho: Path, slot: str) -> dict:
    """A busca do slot, medida uma vez e guardada até a build mudar. Devolve uma cópia."""
    arvore.aplicar_marcas(caminho)
    # os pontos marcados na árvore mudam a build, então entram na chave
    chave = (str(caminho), caminho.stat().st_mtime, motor.marcas(caminho), slot)
    if chave not in _buscas_medidas:
        r = traducao.traduzir_resposta(_json(busca.montar(pob.ler_build(caminho), caminho, slot)))
        for s in ((r.get("recomendado") or {}).get("skills") or []):
            s["pt"] = traducao.gema(s["nome"])
        if r.get("skill"):
            r["skill"] = traducao.gema(r["skill"])
        _buscas_medidas[chave] = r
    return json.loads(json.dumps(_buscas_medidas[chave]))


class ModExigido(BaseModel):
    id: str
    minimo: float


class BuscaExata(BaseModel):
    build: str
    slot: str
    mods: list[ModExigido]
    so_equipavel: bool = True
    preco: float | None = None
    moeda: str = "qualquer"


@app.post("/api/motor/busca/exata")
def api_busca_exata(pedido: BuscaExata) -> dict:
    """Link do trade só com os mods que o jogador marcou, todos obrigatórios."""
    if pedido.slot not in {s for s, *_ in diagnostico.SLOTS} and pedido.slot not in busca.SLOTS_DOS_SETS:
        raise HTTPException(422, "Slot desconhecido")
    try:
        medida = _medir_slot(_arquivo_da_build(pedido.build), pedido.slot)
    except MotorIndisponivel as e:
        raise HTTPException(503, f"Motor do PoB2 indisponível: {e}") from e
    conhecidos = {m["id_trade"] for m in medida["mods"] + medida["outros"]}
    exigidos = {m.id: m.minimo for m in pedido.mods if m.id in conhecidos}
    if not exigidos or not medida.get("consulta"):
        raise HTTPException(422, "Marque pelo menos um mod deste slot")
    c = busca.consulta_exata(medida["consulta"], exigidos, medida["atributos"] if pedido.so_equipavel else None)
    return {"url": busca.link_com_preco(c, pedido.preco, pedido.moeda)}


@app.get("/api/motor/busca")
def api_busca(build: str, slot: str, preco: float | None = None, moeda: str = "qualquer") -> dict:
    """Busca de upgrade com pesos medidos pelo motor do PoB2 (vale para armas também)."""
    if slot not in {s for s, *_ in diagnostico.SLOTS} and slot not in busca.SLOTS_DOS_SETS:
        raise HTTPException(422, "Slot desconhecido")
    caminho = _arquivo_da_build(build)
    try:
        # o link é refeito a cada pedido: o teto de preço muda sem precisar medir tudo de novo
        saida = _medir_slot(caminho, slot)
        consulta = saida.pop("consulta", None)
        if consulta:
            saida["url"] = busca.link_com_preco(consulta, preco, moeda)
        rec = saida.get("recomendado")
        if rec:
            consulta = rec.pop("consulta", None)
            if consulta:
                rec["url"] = busca.link_com_preco(consulta, preco, moeda)
        return saida
    except MotorIndisponivel as e:
        raise HTTPException(503, f"Motor do PoB2 indisponível: {e}") from e


class Simulacao(BaseModel):
    build: str
    slot: str
    texto: str


@app.post("/api/motor/simular")
def api_simular(pedido: Simulacao) -> dict:
    if pedido.slot not in {s for s, *_ in diagnostico.SLOTS}:
        raise HTTPException(422, "Slot desconhecido")
    texto = pedido.texto.strip()
    if not texto or len(texto) > 4000:
        raise HTTPException(422, "Cole o texto de um item")
    caminho, slot, item, mods = _arquivo_da_build(pedido.build), pedido.slot, None, []
    try:
        build = pob.ler_build(caminho)
        atual, nivel = build.slots.get(slot), _no_jogo(caminho) or build.nivel
        item = colar.ler(texto, (atual.base, atual.implicitos) if atual else None)
        if item:
            slot = item.slot(slot)
            texto = item.montar()
        r = motor.trocar(caminho, slot, texto)
        if item:
            mods = _ganho_por_mod(motor.testar_itens(caminho, slot, [item.montar(sem=i) for i in range(len(item.mods))]), r, item)
    except colar.NaoEntendi as e:
        raise HTTPException(422, str(e)) from e
    except MotorIndisponivel as e:
        raise HTTPException(503, f"Motor do PoB2 indisponível: {e}") from e
    except ItemInvalido as e:
        raise HTTPException(422, str(e)) from e
    except Exception:
        raise HTTPException(422, "O PoB2 não conseguiu ler este item.") from None
    return {"nome": r["nome"], "tipo": r["tipo"], "antes": r["base"],
            "depois": r["novo"], "mudou": _diferenca(r["base"], r["novo"]),
            "slot": slot, "por_mod": mods, "nao_lidas": item.nao_lidas if item else [],
            "falta": [{"atributo": k, "pede": v, "tem": int(r["novo"].get(k, 0)) if k != "Level" else nivel}
                      for k, v in (item.requisitos() if item else {}).items()
                      if v > (nivel if k == "Level" else r["novo"].get(k, 0))],
            "base_deduzida": traducao.nome_da_base(item.base) if item and item.base_deduzida else None,
            "base_emprestada": traducao.nome_da_base(item.base) if item and item.so_mods else None}


def _ganho_por_mod(medido: dict, com_tudo: dict, item: colar.Item) -> list[dict]:
    """Quanto cada mod rende: o item inteiro contra o mesmo item sem aquele mod, em % do que a build tem hoje."""
    saida = []
    for linha, sem in zip(item.mods, medido["testes"], strict=True):
        ganho = {}
        for nome, chave in (("dano", "CombinedDPS"), ("vida", "TotalEHP")):
            hoje = com_tudo["base"].get(chave) or 0
            ganho[nome] = round((com_tudo["novo"].get(chave, 0) - sem.get(chave, 0)) / hoje * 100, 1) if sem and hoje else None
        saida.append({"mod": linha.original, "marca": linha.marca, **ganho})
    return saida


def _no_jogo(caminho: Path) -> int | None:
    """Nível do personagem no log, se a build aberta for a dele (mesmo nome do arquivo)."""
    p = registro.resumir().personagem
    return p.nivel if p and p.nome.lower() == pob.personagem_do_arquivo(caminho) else None


def _arvore(build: str) -> dict:
    caminho = _arquivo_da_build(build)
    try:
        return arvore.montar(caminho, _no_jogo(caminho))
    except MotorIndisponivel as e:
        return {"disponivel": False, "motivo": str(e)}


class LigarConta(BaseModel):
    aceito: bool  # o jogador leu o aviso e concordou


class Acompanhar(BaseModel):
    nome: str | None = None


def _estado_da_conta() -> dict:
    e = conta.estado()
    ultimo = {k: v for k, v in (e["ultimo"] or {}).items() if k != "login_de"} or None
    return {"ligada": e["ligada"], "personagem": e["personagem"], "ultimo": ultimo, "minutos": conta.INTERVALO // 60}


@app.get("/api/conta")
def api_conta() -> dict:
    """Situação da atualização automática. Não fala com o site."""
    return _estado_da_conta()


@app.post("/api/conta/ligar")
def api_conta_ligar(pedido: LigarConta) -> dict:
    if not pedido.aceito:
        raise HTTPException(422, "É preciso concordar com o aviso para ligar.")
    conta.ligar()
    return _estado_da_conta()


@app.post("/api/conta/desligar")
def api_conta_desligar() -> dict:
    conta.desligar()
    return _estado_da_conta()


@app.get("/api/conta/personagens")
def api_conta_personagens() -> list[dict]:
    try:
        return conta.personagens()
    except conta.ContaIndisponivel as e:
        raise HTTPException(409, str(e)) from e


@app.post("/api/conta/acompanhar")
def api_conta_acompanhar(pedido: Acompanhar) -> dict:
    conta.acompanhar(pedido.nome)
    return _estado_da_conta()


@app.post("/api/conta/atualizar")
def api_conta_atualizar() -> dict:
    try:
        conta.atualizar()
    except conta.ContaIndisponivel as e:
        raise HTTPException(409, str(e)) from e
    return _estado_da_conta()


class BonusPegos(BaseModel):
    build: str
    marcas: dict[str, int]


@app.post("/api/campanha")
def api_campanha(pedido: BonusPegos) -> dict:
    """Guarda os bônus permanentes que o jogador já pegou e refaz os números da build."""
    caminho = _arquivo_da_build(pedido.build)
    try:
        with conta.TRAVA:  # a atualização automática grava o mesmo arquivo
            campanha.salvar(caminho, pedido.marcas)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    except MotorIndisponivel as e:
        raise HTTPException(503, f"Motor do PoB2 indisponível: {e}") from e
    return {"ok": True}


PAGINA_DO_POB = "https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest"

PAGINA_DO_PROJETO = "https://github.com/eliel2107/UpaBuild"


class PedidoDeAbrir(BaseModel):
    url: str


@app.post("/api/abrir")
def api_abrir(pedido: PedidoDeAbrir) -> dict:
    """Abre um link de busca do trade oficial no navegador padrão do computador (só esse site e a página de download do PoB2)."""
    trade = pedido.url.startswith("https://www.pathofexile.com/trade2/") and len(pedido.url) <= 12000
    if not trade and pedido.url not in (PAGINA_DO_POB, PAGINA_DO_PROJETO):
        raise HTTPException(422, "Só abro links de busca do trade oficial e a página do PoB2")
    import webbrowser
    return {"aberto": bool(webbrowser.open(pedido.url, new=2))}


@app.get("/api/icone")
def api_icone(build: str, slot: str) -> FileResponse:
    """Imagem do item que está no slot (buscada uma vez pelo nome da base e guardada no PC)."""
    b = pob.ler_build(_arquivo_da_build(build))
    item = b.slots.get(slot)
    arquivo = icones.icone(item.nome, item.base, item.raridade) if item else None
    if not arquivo:
        raise HTTPException(404, "sem imagem para este item")
    return FileResponse(arquivo, media_type="image/webp", headers={"Cache-Control": "max-age=86400"})


_skills_medidas: dict[tuple, dict] = {}  # guarda até a build ou os pontos marcados mudarem


@app.get("/api/skills")
def api_skills(build: str) -> dict:
    """Cada gema de skill ativa com um nível a mais, medida pelo motor do PoB2."""
    caminho = _arquivo_da_build(build)
    try:
        arvore.aplicar_marcas(caminho)
        chave = (str(caminho), caminho.stat().st_mtime, motor.marcas(caminho))
        if chave not in _skills_medidas:
            _skills_medidas[chave] = motor.skills(caminho)
        r = json.loads(json.dumps(_skills_medidas[chave]))
    except MotorIndisponivel as e:
        return {"disponivel": False, "motivo": str(e)}
    skills = [s for s in r["skills"] if s["nome"].strip()]
    for s in skills:
        s["pt"] = traducao.gema(s["nome"])
        s["descricao"] = traducao.descricao_da_gema(s["nome"])
        s["icone"] = traducao.icone_da_gema(s["nome"])
        s["ganho"] = max(s.get("dano_principal", 0) + s.get("vida", 0), 0)
    # primeiro o que dá para subir agora; dentro disso, o que mais mexe na skill principal
    skills.sort(key=lambda s: (not s["pode"], -s["ganho"], -s.get("dano_proprio", 0)))
    return {"disponivel": True, "nivel": r["nivel"], "skills": skills}


_suportes_medidos: dict[tuple, dict] = {}


@app.get("/api/skills/suportes")
def api_suportes(build: str, grupo: int) -> dict:
    """Suportes que mais aumentam o dano de uma skill, medidos pelo motor (leva alguns segundos na 1ª vez)."""
    caminho = _arquivo_da_build(build)
    arvore.aplicar_marcas(caminho)
    chave = (str(caminho), caminho.stat().st_mtime, motor.marcas(caminho), grupo)
    if chave not in _suportes_medidos:
        try:
            r = motor.suportes(caminho, grupo)
        except MotorIndisponivel as e:
            return {"disponivel": False, "motivo": str(e)}
        # "Bleed I/II/III" são a mesma gema em graus diferentes: fica só o melhor de cada família
        vistos, unicos = set(), []
        for s in r["suportes"]:
            familia = re.sub(r" (I|II|III|IV|V)$", "", s["nome"])
            if familia not in vistos:
                vistos.add(familia)
                unicos.append(s)
        r["suportes"] = unicos[:6]
        for s in r["suportes"]:
            s["pt"] = traducao.gema(s["nome"])
            s["icone"] = traducao.icone_da_gema(s["nome"])
            s["descricao"] = traducao.descricao_da_gema(s["nome"])
        _suportes_medidos[chave] = r
    return {"disponivel": True, **_suportes_medidos[chave]}


@app.get("/api/arvore")
def api_arvore(build: str) -> dict:
    """Árvore de passivas da build, pontos livres e os próximos pontos que mais rendem."""
    return _arvore(build)


@app.get("/api/arvore/arte")
def api_arte(build: str) -> dict:
    """Mapa dos ícones e molduras da árvore (arte do jogo, distribuída com o PoB2)."""
    try:
        a = motor.arte(_arquivo_da_build(build))
    except MotorIndisponivel as e:
        raise HTTPException(503, f"Motor do PoB2 indisponível: {e}") from e
    a["base"] = f"/arte/{a['versao']}/"
    traducao.nomes_da_galeria(a.get("galeria") or [])
    return a


@app.get("/api/arvore/no")
def api_no(build: str, id: int) -> dict:
    try:
        r = arvore.medir(_arquivo_da_build(build), id)
    except MotorIndisponivel as e:
        raise HTTPException(503, f"Motor do PoB2 indisponível: {e}") from e
    if r is None:
        raise HTTPException(404, "Nó não encontrado na árvore")
    return r


class MarcaDeNo(BaseModel):
    build: str
    id: int | None = None
    delta: int | None = None


@app.post("/api/arvore/marcar")
def api_marcar(pedido: MarcaDeNo) -> dict:
    """Marca um nó (e o caminho até ele) como já alocado no jogo. Só muda a conta do painel."""
    if pedido.id is None:
        raise HTTPException(422, "Informe o nó")
    try:
        arvore.marcar(_arquivo_da_build(pedido.build), pedido.id)
    except MotorIndisponivel as e:
        raise HTTPException(503, f"Motor do PoB2 indisponível: {e}") from e
    return _arvore(pedido.build)


@app.post("/api/arvore/desfazer")
def api_desfazer(pedido: MarcaDeNo) -> dict:
    arvore.desfazer(_arquivo_da_build(pedido.build))
    return _arvore(pedido.build)


@app.post("/api/arvore/ajuste")
def api_ajuste(pedido: MarcaDeNo) -> dict:
    if pedido.delta not in (-1, 1):
        raise HTTPException(422, "O ajuste é de um ponto por vez")
    arvore.ajustar(_arquivo_da_build(pedido.build), pedido.delta)
    return _arvore(pedido.build)


@app.get("/api/log")
def log() -> dict:
    return _resumo_log()


@app.get("/api/log/fluxo")
async def log_fluxo() -> StreamingResponse:
    """SSE: manda o resumo de novo sempre que o Client.txt cresce."""
    async def gerar():
        ultima = None
        while True:
            atual = registro.assinatura()
            if atual != ultima:
                ultima = atual
                dados = await asyncio.to_thread(_resumo_log)
                yield f"data: {json.dumps(dados, ensure_ascii=False)}\n\n"
            else:
                yield ": vivo\n\n"
            await asyncio.sleep(2)
    return StreamingResponse(gerar(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.get("/api/economia")
def api_economia() -> dict:
    e = economia.moedas()
    d = _json(e)
    d["atualizado_em"] = (
        datetime.fromtimestamp(e.atualizado_em).isoformat(timespec="seconds") if e.atualizado_em else None
    )
    return d


_ARTE = config.RAIZ / "motor" / "pob2" / "src" / "TreeData"
if _ARTE.is_dir():
    app.mount("/arte", StaticFiles(directory=_ARTE), name="arte")

if config.FRONT_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=config.FRONT_DIST / "assets"), name="assets")

    @app.get("/{resto:path}", include_in_schema=False)
    def front(resto: str) -> FileResponse:
        arquivo = config.FRONT_DIST / resto
        if resto and arquivo.is_file() and config.FRONT_DIST in arquivo.resolve().parents:
            return FileResponse(arquivo)
        # sem cache: depois de um build novo a janela do app já pega a versão nova
        return FileResponse(config.FRONT_DIST / "index.html", headers={"Cache-Control": "no-cache"})
