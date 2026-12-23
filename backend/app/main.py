"""API do UpaBuild. Só lê arquivos locais e o poe.ninja; nunca toca no jogo."""
from __future__ import annotations

import asyncio
import re
import json
import logging
from contextlib import asynccontextmanager, contextmanager
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel, Field

from . import (
    arvore, atributos, avaliar, busca, campanha, colar, config, conta, crafting, criar, criar_rotas, diagnostico, economia, evolucao, guia, guia_leitura, icones,
    melhorar, pob, principal, registro, rota, trade, traducao, venda, versao,
)
from .atalho import atalho
from .sobreposta import sobreposta
from .motor import ItemInvalido, MotorIndisponivel, motor
from . import idioma
from .idioma import t


@asynccontextmanager
async def _vida(_app: FastAPI):
    conta.iniciar()
    atalho.iniciar()
    evolucao.vigiar()
    versao.iniciar()
    yield


class _Resposta(JSONResponse):
    """Resposta em JSON no idioma do pedido (as listas fixas dos módulos são trocadas aqui)."""
    def render(self, content) -> bytes:
        return super().render(idioma.traduzir_textos(content))


app = FastAPI(title="UpaBuild", lifespan=_vida, default_response_class=_Resposta)

_LOCAIS = ("127.0.0.1", "localhost", "[::1]")


@app.middleware("http")
async def so_este_computador(pedido: Request, seguir):
    """O painel só atende a própria máquina. Recusa pedido que chegue com outro nome de host (uma página
    da internet apontada para 127.0.0.1) e escrita vinda de outro site."""
    idioma.definir(pedido.cookies.get("idioma"))
    anfitriao = (pedido.headers.get("host") or "").rsplit(":", 1)[0]
    origem = pedido.headers.get("origin")
    if anfitriao not in _LOCAIS or (
            pedido.method not in ("GET", "HEAD") and origem and origem.split("://")[-1].rsplit(":", 1)[0] not in _LOCAIS):
        return JSONResponse({"detail": t("O UpaBuild só responde a este computador.")}, status_code=403)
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
    return {"app": "upabuild", "versao": config.VERSAO, "copia": config.copia()}


@app.get("/api/versao")
def api_versao() -> dict:
    return versao.estado()


class PedidoDeVersao(BaseModel):
    acao: Literal["baixar", "cancelar", "instalar", "ao-fechar", "entendi", "avisar", "nao-avisar", "procurar"]


@app.post("/api/versao")
def api_versao_acao(pedido: PedidoDeVersao) -> dict:
    """Versão nova do programa: cada ação é um clique do jogador."""
    try:
        match pedido.acao:
            case "baixar": versao.baixar()
            case "cancelar": versao.cancelar()
            case "instalar" | "ao-fechar": versao.instalar(pedido.acao == "instalar")
            case "entendi": versao.entendi()
            case "procurar": versao.procurar()
            case _: versao.ligar(pedido.acao == "avisar")
    except versao.SemVersao as e:
        raise HTTPException(409, t(str(e))) from e
    return versao.estado()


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
            raise HTTPException(404, t("Build não encontrada na pasta do PoB2"))
        criterio = "manual"
    else:
        escolhido, criterio = _escolher_build(arquivos, log["personagem"])

    b = pob.ler_build(escolhido)
    skill = principal.escolhida(escolhido)
    if skill or b.marcada_nao_mede():  # os números salvos na build são da skill dela, não da que mede no painel
        try:
            arvore.aplicar_marcas(escolhido)
            b.stats.update(motor.base(escolhido))
            skill = skill or motor.skill_trocada(escolhido)
        except MotorIndisponivel:
            skill = None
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
        pecas = [{"slot": f"Weapon {i}{sufixo}", "rotulo": t("{0} · set {1}", t("Arma principal") if i == 1 else t("Mão secundária"), numero),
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
                t("Não há build de {0} na pasta do PoB2. Mostrando {1} ({2}), a mais recente. Importe o personagem no PoB2 e salve.", p['nome'], b.arquivo, b.classe)
            )
        elif criterio == "classe":
            avisos.append(t("Não há build com o nome {0}; usando {1}, da mesma classe.", p['nome'], b.arquivo))
    if p and criterio in ("nome", "classe") and p["nivel"] > b.nivel:
        avisos.append(
            t("A build do PoB2 está no nível {0}, mas o log mostra {1} no nível {2}. Reimporte o personagem no PoB2 para atualizar os números.", b.nivel, p['nome'], p['nivel'])
        )

    return {
        "build": {
            "arquivo": b.arquivo, "classe": b.classe, "ascensao": b.ascensao, "nivel": b.nivel,
            "modificado": datetime.fromtimestamp(escolhido.stat().st_mtime).isoformat(timespec="seconds"),
            "criterio": criterio,
            "stats": b.stats,
            "skills": skills_json,
            "skill_principal": traducao.gema(skill[1]) if skill else next(
                (g["pt"] for s in skills_json if s["principal"] for g in s["gemas"] if not g["suporte"]), None),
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
    # as builds em criação não estão na pasta do PoB2; a árvore e a evolução também as abrem
    em_criacao = criar.PASTA / nome
    if em_criacao.parent == criar.PASTA and em_criacao.stem.isdigit() and em_criacao.is_file():
        return em_criacao
    escolhido = next((a for a in pob.listar_builds() if a.name == nome), None)
    if escolhido is None:
        raise HTTPException(404, t("Build não encontrada na pasta do PoB2"))
    return escolhido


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
        "valor": {s: avaliar.diferenca(sem, r["base"]) for s, sem in r["sem_item"].items()},
    }


_buscas_medidas: dict[tuple, dict] = {}  # medir um slot leva alguns segundos; guarda até a build mudar


def _medir_slot(caminho: Path, slot: str) -> dict:
    """A busca do slot, medida uma vez e guardada até a build mudar. Devolve uma cópia."""
    arvore.aplicar_marcas(caminho)
    chave = (*motor.chave(caminho), slot, idioma.atual())  # os textos guardados já vêm traduzidos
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


class PedidoDeMelhoria(BaseModel):
    build: str
    modo: Literal["dano", "dois", "vida"] = "dois"
    teto: float | None = Field(None, gt=0)
    trocas: dict[str, str] = {}


@app.post("/api/melhorar")
def api_melhorar(p: PedidoDeMelhoria) -> dict:
    """O que pôr nas peças de hoje (runas, passiva do amuleto e joias) para o objetivo e o teto por peça."""
    try:
        return melhorar.montar(_arquivo_da_build(p.build), p.modo, p.teto, p.trocas)
    except MotorIndisponivel as e:
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e


class PedidoDeAtributos(BaseModel):
    build: str
    luta: bool = False
    parte: Literal["mana", "esp"] | None = None


@app.post("/api/atributos")
def api_atributos(p: PedidoDeAtributos) -> dict:
    """Os pontos fracos da build e o que resolve cada um, medido no motor. Sem `parte` vem o que é rápido;
    as soluções de mana e de espírito, demoradas, a tela pede depois, uma por vez."""
    try:
        return atributos.montar(_arquivo_da_build(p.build), p.luta, p.parte)
    except MotorIndisponivel as e:
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e


@app.get("/api/atributos/resumo")
def api_resumo_dos_atributos(build: str) -> dict:
    """Quantos pontos fracos pedem atenção, para o menu. Sem o motor, nenhum."""
    try:
        return atributos.resumo(_arquivo_da_build(build))
    except MotorIndisponivel:
        return {"urgentes": 0, "atencao": 0}


@app.get("/api/atributos/gema")
def api_gema_dos_atributos(nome: str) -> dict:
    """O que a gema faz, para as sugestões que o motor não mede."""
    return {"descricao": traducao.descricao_da_gema(nome)}


class MelhoriaFeita(BaseModel):
    build: str
    slot: str
    feita: bool = True


@app.post("/api/melhorar/feita")
def api_melhoria_feita(p: MelhoriaFeita) -> dict:
    try:
        return {"feitos": melhorar.marcar(_arquivo_da_build(p.build), p.slot, p.feita)}
    except melhorar.NaoServe as e:
        raise HTTPException(422, str(e)) from e


@app.post("/api/motor/busca/exata")
def api_busca_exata(pedido: BuscaExata) -> dict:
    """Link do trade só com os mods que o jogador marcou, todos obrigatórios."""
    if pedido.slot not in {s for s, *_ in diagnostico.SLOTS} and pedido.slot not in busca.SLOTS_DOS_SETS:
        raise HTTPException(422, "Slot desconhecido")
    try:
        medida = _medir_slot(_arquivo_da_build(pedido.build), pedido.slot)
    except MotorIndisponivel as e:
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e
    conhecidos = {m["id_trade"] for m in medida["mods"] + medida["outros"]}
    exigidos = {m.id: m.minimo for m in pedido.mods if m.id in conhecidos}
    if not exigidos or not medida.get("consulta"):
        raise HTTPException(422, t("Marque pelo menos um mod deste slot"))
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
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e


class Simulacao(BaseModel):
    build: str
    slot: str
    texto: str


@contextmanager
def _erros_do_item():
    """Os erros de leitura e de conta de um item, como resposta da API."""
    try:
        yield
    except (colar.NaoEntendi, ItemInvalido) as e:
        raise HTTPException(422, str(e)) from e
    except MotorIndisponivel as e:
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e
    except Exception as e:
        logging.getLogger("upabuild").exception("item não avaliado")
        raise HTTPException(422, t("O PoB2 não conseguiu ler este item.")) from e


def _texto_do_item(texto: str) -> str:
    texto = texto.strip()
    if not texto or len(texto) > 4000:
        raise HTTPException(422, t("Cole o texto de um item"))
    return texto


@app.post("/api/motor/simular")
def api_simular(pedido: Simulacao) -> dict:
    """A build com o item colado no lugar da peça do slot."""
    if pedido.slot not in {s for s, *_ in diagnostico.SLOTS}:
        raise HTTPException(422, "Slot desconhecido")
    texto, caminho = _texto_do_item(pedido.texto), _arquivo_da_build(pedido.build)
    with _erros_do_item():
        arvore.aplicar_marcas(caminho)
        return avaliar.simular(caminho, pedido.slot, texto, _no_jogo(caminho))


class Avaliacao(BaseModel):
    build: str
    texto: str
    vende_de: float = Field(avaliar.VENDE_DE, ge=0)


@app.post("/api/avaliar")
def api_avaliar(pedido: Avaliacao) -> dict:
    """Usar, vender ou deixar: o item na build e o preço de referência dele."""
    texto, caminho = _texto_do_item(pedido.texto), _arquivo_da_build(pedido.build)
    with _erros_do_item():
        arvore.aplicar_marcas(caminho)
        motor.segurar()
        return avaliar.avaliar(caminho, texto, _no_jogo(caminho), pedido.vende_de)


class CriarEmCima(BaseModel):
    texto: str


@app.post("/api/avaliar/criar")
def api_criar_em_cima(pedido: CriarEmCima) -> dict:
    """Se o item é boa base para criar, o caminho, os crafts que cabem e o link do simulador (só montado)."""
    texto = _texto_do_item(pedido.texto)
    with _erros_do_item():
        return crafting.analisar(texto)


class AVender(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    base: str = Field(max_length=120)
    raridade: Literal["NORMAL", "MAGIC", "RARE", "UNIQUE"]
    titulo: str = Field(min_length=1, max_length=120)
    preco: float = Field(gt=0, le=1e9)
    moeda: Literal["exalted", "divine"] = "exalted"
    origem: Literal["poe.ninja", "voce"] = "voce"


def _venda(itens: list[dict]) -> dict:
    return {"itens": itens, "total": round(sum(i["preco"] for i in itens), 2), "exalted_por_divine": economia.exalted_por_divine()}


@app.get("/api/venda")
def api_venda() -> dict:
    return _venda(venda.listar())


@app.post("/api/venda")
def api_por_a_venda(pedido: AVender) -> dict:
    """Põe um item na lista "Pra vender". É só uma anotação: nada é anunciado em lugar nenhum."""
    item = pedido.model_dump(exclude={"moeda"})
    if pedido.moeda == "divine":
        taxa = economia.exalted_por_divine()
        if not taxa:
            raise HTTPException(503, t("Sem a cotação do Divine agora. Anote o preço em Exalted."))
        item["preco"] = round(pedido.preco * taxa, 2)
    try:
        return _venda(venda.por(item))
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


@app.delete("/api/venda/{id_}")
def api_tirar_da_venda(id_: str) -> dict:
    return _venda(venda.tirar(id_))


class ConfigDoAtalho(BaseModel):
    ligado: bool
    tecla: str
    direto: bool = True


@app.get("/api/atalho")
def api_atalho() -> dict:
    return atalho.estado()


@app.post("/api/atalho")
def api_configurar_atalho(pedido: ConfigDoAtalho) -> dict:
    try:
        atalho.configurar(pedido.ligado, pedido.tecla, pedido.direto)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return atalho.estado()


def _preparar_avaliacao(caminho: Path) -> None:
    """Carrega antes o que a primeira avaliação esperaria: o motor com a build e os preços dos únicos."""
    try:
        arvore.aplicar_marcas(caminho)
        motor.segurar()
        motor.base(caminho)
    except MotorIndisponivel:
        pass
    economia.preparar_unicos()


@app.get("/api/atalho/tela")
async def api_tela_avaliar(build: str | None = None) -> StreamingResponse:
    """Aberta enquanto a tela Avaliar está à vista: é quando o Ctrl+C no jogo já basta. Fechou a tela, a conexão cai."""
    caminho = _arquivo_da_build(build) if build else None

    async def gerar():
        atalho.telas += 1
        try:
            yield ": aberta\n\n"
            if caminho:
                await asyncio.to_thread(_preparar_avaliacao, caminho)
            while True:
                await asyncio.sleep(15)
                yield ": viva\n\n"
        finally:
            atalho.telas -= 1
    return StreamingResponse(gerar(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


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
    return {"ligada": e["ligada"], "personagem": e["personagem"], "ultimo": ultimo, "minutos": conta.INTERVALO // 60,
            "arquivo": conta.arquivo_do_acompanhado()}


@app.get("/api/conta")
def api_conta() -> dict:
    """Situação da atualização automática. Não fala com o site."""
    return _estado_da_conta()


@app.post("/api/conta/ligar")
def api_conta_ligar(pedido: LigarConta) -> dict:
    if not pedido.aceito:
        raise HTTPException(422, t("É preciso concordar com o aviso para ligar."))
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


class BuildAberta(BaseModel):
    build: str | None = None


@app.post("/api/conta/build")
def api_conta_build(pedido: BuildAberta) -> dict:
    """A build aberta no menu mudou: a atualização automática passa a seguir o personagem dela."""
    if pedido.build:
        _arquivo_da_build(pedido.build)
    conta.acompanhar_build(pedido.build)
    return _estado_da_conta()


@app.post("/api/conta/voltou")
def api_conta_voltou() -> dict:
    """O jogador voltou à janela do painel."""
    conta.voltou()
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
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e
    return {"ok": True}


class PassoDaRota(BaseModel):
    parte: int
    passo: int
    feito: bool


class ConfigDaJanelinha(BaseModel):
    ligada: bool | None = None
    lado: Literal["esquerda", "direita"] | None = None
    completa: bool | None = None
    transparencia: Literal[0, 15, 30, 45, 60] | None = None


@app.get("/api/rota")
def api_rota() -> dict:
    """Modo campanha: a parte da campanha em que o jogador está, os passos dela e o que a build pede."""
    return rota.montar()


@app.post("/api/rota")
def api_marcar_passo(pedido: PassoDaRota) -> dict:
    try:
        rota.marcar(pedido.parte, pedido.passo, pedido.feito)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return rota.montar()


@app.get("/api/janelinha")
def api_janelinha() -> dict:
    return sobreposta.estado()


@app.post("/api/janelinha")
def api_configurar_janelinha(pedido: ConfigDaJanelinha) -> dict:
    sobreposta.configurar(**pedido.model_dump(exclude_none=True))
    return sobreposta.estado()


PAGINA_DO_POB = "https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest"

PAGINA_DO_PROJETO = "https://github.com/eliel2107/UpaBuild"

# Onde o jogador acha builds para seguir. O painel só abre a página no navegador: nunca lê dados dela.
PAGINAS_DE_BUILDS = ("https://mobalytics.gg/poe-2/builds", "https://poe.ninja/poe2/builds")
_GUIA_NO_SITE = re.compile(r"https://mobalytics\.gg/poe-2/[\w./-]{1,300}")


class PedidoDeAbrir(BaseModel):
    url: str


@app.post("/api/abrir")
def api_abrir(pedido: PedidoDeAbrir) -> dict:
    """Abre no navegador padrão do computador um link do trade oficial, do simulador de craft, a página do PoB2 ou uma de builds. Nada além disso."""
    trade = pedido.url.startswith("https://www.pathofexile.com/trade2/") and len(pedido.url) <= 12000
    conhecida = pedido.url in (PAGINA_DO_POB, PAGINA_DO_PROJETO, versao.PAGINA, versao.estado().get("link"), *PAGINAS_DE_BUILDS) or _GUIA_NO_SITE.fullmatch(pedido.url) or guia_leitura.pagina_de_codigo(pedido.url)
    if not trade and not conhecida and not crafting.link_do_simulador(pedido.url):
        raise HTTPException(422, t("Só abro links de busca do trade oficial, do simulador de craft, a página do PoB2 e as de builds"))
    import webbrowser
    return {"aberto": bool(webbrowser.open(pedido.url, new=2))}


@app.get("/api/icone")
def api_icone(build: str, slot: str) -> FileResponse:
    """Imagem do item que está no slot (buscada uma vez pelo nome da base e guardada no PC)."""
    b = pob.ler_build(_arquivo_da_build(build))
    item = b.slots.get(slot)
    arquivo = icones.icone(item.nome, item.base, item.raridade) if item else None
    if not arquivo:
        raise HTTPException(404, t("sem imagem para este item"))
    return FileResponse(arquivo, media_type="image/webp", headers={"Cache-Control": "max-age=86400"})


@app.get("/api/icone/item")
def api_icone_do_item(base: str, nome: str = "", raridade: Literal["NORMAL", "MAGIC", "RARE", "UNIQUE"] = "RARE") -> FileResponse:
    """Imagem de um item avaliado ou de uma runa sugerida, que não estão na build."""
    arquivo = icones.icone(nome, base, raridade) if colar.base(base) or melhorar.com_imagem(base) else None
    if not arquivo:
        raise HTTPException(404, t("sem imagem para este item"))
    return FileResponse(arquivo, media_type="image/webp", headers={"Cache-Control": "max-age=86400"})


_skills_medidas: dict[tuple, dict] = {}  # guarda até a build ou os pontos marcados mudarem


@app.get("/api/skills")
def api_skills(build: str) -> dict:
    """Cada gema de skill ativa com um nível a mais, medida pelo motor do PoB2."""
    caminho = _arquivo_da_build(build)
    try:
        arvore.aplicar_marcas(caminho)
        chave = motor.chave(caminho)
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


class SkillPrincipal(BaseModel):
    build: str
    grupo: int


@app.post("/api/skills/principal")
def api_skill_principal(pedido: SkillPrincipal) -> dict:
    """Escolhe a skill que mede o dano em todas as telas. O arquivo do PoB2 não muda."""
    caminho = _arquivo_da_build(pedido.build)
    try:
        nome = motor.nome_da_skill(caminho, pedido.grupo)
    except MotorIndisponivel as e:
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e
    if not nome:
        raise HTTPException(422, t("Essa skill não está na build"))
    principal.escolher(caminho, pedido.grupo, nome)
    return {"nome": traducao.gema(nome)}


_suportes_medidos: dict[tuple, dict] = {}


@app.get("/api/skills/suportes")
def api_suportes(build: str, grupo: int) -> dict:
    """Suportes que mais aumentam o dano de uma skill, medidos pelo motor (leva alguns segundos na 1ª vez)."""
    caminho = _arquivo_da_build(build)
    arvore.aplicar_marcas(caminho)
    chave = (*motor.chave(caminho), grupo, idioma.atual())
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
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e
    a["base"] = f"/arte/{a['versao']}/"
    return a


_GALERIA = json.loads((config.DADOS / "galeria.json").read_text(encoding="utf-8"))


@app.get("/api/fundo")
def api_fundo(build: str) -> dict:
    """Figuras do fundo das telas, com a do personagem marcada. Não passa pelo motor: aparece logo ao abrir."""
    b = pob.ler_build(_arquivo_da_build(build))
    lingua, nome = idioma.atual(), b.ascensao or b.classe
    salas = [{"classe": s["classe"], "nome": s["nome"], "img": s["img"], "nome_pt": s.get(lingua, s["nome"]),
              "classe_pt": s.get("classe_" + lingua, s["classe"]), "atual": (s["classe"], s["nome"]) == (b.classe, nome)}
             for s in _GALERIA["salas"]]
    return {"base": f"/arte/{_GALERIA['versao']}/", "sprites": _GALERIA["figuras"], "galeria": salas}


@app.get("/api/arvore/no")
def api_no(build: str, id: int) -> dict:
    try:
        r = arvore.medir(_arquivo_da_build(build), id)
    except MotorIndisponivel as e:
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e
    if r is None:
        raise HTTPException(404, t("Nó não encontrado na árvore"))
    return r


class MarcaDeNo(BaseModel):
    build: str
    id: int | None = None
    delta: int | None = None


@app.post("/api/arvore/marcar")
def api_marcar(pedido: MarcaDeNo) -> dict:
    """Marca um nó (e o caminho até ele) como já alocado no jogo. Só muda a conta do painel."""
    if pedido.id is None:
        raise HTTPException(422, t("Informe o nó"))
    try:
        arvore.marcar(_arquivo_da_build(pedido.build), pedido.id)
    except MotorIndisponivel as e:
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e
    return _arvore(pedido.build)


@app.post("/api/arvore/desfazer")
def api_desfazer(pedido: MarcaDeNo) -> dict:
    arvore.desfazer(_arquivo_da_build(pedido.build))
    return _arvore(pedido.build)


@app.post("/api/arvore/ajuste")
def api_ajuste(pedido: MarcaDeNo) -> dict:
    if pedido.delta not in (-1, 1):
        raise HTTPException(422, t("O ajuste é de um ponto por vez"))
    arvore.ajustar(_arquivo_da_build(pedido.build), pedido.delta)
    return _arvore(pedido.build)


@contextmanager
def _erros_do_guia():
    try:
        yield
    except guia_leitura.GuiaInvalido as e:
        raise HTTPException(422, str(e)) from e
    except MotorIndisponivel as e:
        raise HTTPException(503, t("Motor do PoB2 indisponível: {0}", e)) from e


def _do_guia(caminho: Path) -> dict:
    return {"guia": guia.montar(caminho, _no_jogo(caminho))}


def _guardada(caminho: Path, lido: dict) -> dict:
    id_ = guia.trazer(caminho, lido)
    return {"nova": {"id": id_, "ligada": guia.ligar_pela_classe(caminho, id_)}, **_do_guia(caminho)}


@app.get("/api/guia")
def api_guia(build: str) -> dict:
    """A build que o jogador segue neste personagem, com quanto ele já tem de cada etapa."""
    with _erros_do_guia():
        return _do_guia(_arquivo_da_build(build))


class SeguirGuia(BaseModel):
    build: str
    id: str | None = Field(None, max_length=40)


@app.post("/api/guia/seguir")
def api_seguir_guia(pedido: SeguirGuia) -> dict:
    """Liga uma build guardada a um personagem. Sem id, ele deixa de seguir a que seguia."""
    caminho = _arquivo_da_build(pedido.build)
    with _erros_do_guia():
        guia.seguir(caminho, pedido.id)
    return _do_guia(caminho)


@app.get("/api/guia/lista")
def api_guias() -> dict:
    """As builds guardadas, os personagens do jogador e quem segue o quê."""
    return guia.listar()


class NomeDoGuia(BaseModel):
    nome: str = Field(max_length=80)


@app.post("/api/guia/lista/{id}/nome")
def api_renomear_guia(id: str, pedido: NomeDoGuia) -> dict:
    """Dá outro nome a uma build guardada. Vazio volta ao original."""
    with _erros_do_guia():
        guia.renomear(id, pedido.nome)
    return guia.listar()


@app.delete("/api/guia/lista/{id}")
def api_apagar_guia(id: str) -> dict:
    with _erros_do_guia():
        guia.apagar(id)
    return guia.listar()


@app.get("/api/guia/baixados")
def api_baixados() -> list[dict]:
    """Arquivos de build baixados há pouco. Só é pedido com a tela Seguir build aberta."""
    return guia_leitura.baixados()


class TrazerGuia(BaseModel):
    build: str
    codigo: str | None = Field(None, max_length=guia_leitura.MAX_ARQUIVO)
    baixado: str | None = None


@app.post("/api/guia")
def api_trazer_guia(pedido: TrazerGuia) -> dict:
    """Guarda a build de um código ou link colado ou de um arquivo que está nos downloads e liga pela classe."""
    caminho = _arquivo_da_build(pedido.build)
    with _erros_do_guia():
        lido = guia_leitura.abrir_baixado(pedido.baixado) if pedido.baixado else guia_leitura.ler_link_ou_codigo(pedido.codigo or "")
        return _guardada(caminho, lido)


@app.post("/api/guia/arquivo")
async def api_arquivo_do_guia(pedido: Request, build: str, nome: str) -> dict:
    """Guarda a build do arquivo escolhido ou arrastado para a tela e liga pela classe."""
    caminho, dados = _arquivo_da_build(build), bytearray()
    async for parte in pedido.stream():
        dados += parte
        if len(dados) > guia_leitura.MAX_ARQUIVO:
            raise HTTPException(413, t("Esse arquivo é grande demais para ser uma build."))

    def trazer() -> dict:
        return _guardada(caminho, guia_leitura.ler_arquivo(nome, bytes(dados)))
    with _erros_do_guia():
        return await asyncio.to_thread(trazer)


@app.get("/api/guia/etapa")
def api_etapa(build: str, i: int) -> dict:
    """Os passos de uma etapa, medidos no motor (leva alguns segundos na 1ª vez)."""
    caminho = _arquivo_da_build(build)
    with _erros_do_guia():
        return guia.etapa(caminho, i, _no_jogo(caminho))


class BuscaDoGuia(BaseModel):
    slot: str = Field(max_length=40)
    base: str = Field(max_length=100)
    mods: list[ModExigido] = Field(max_length=20)  # frasco e patuá podem ir só com a base
    nivel: int | None = None
    preco: float | None = None
    moeda: str = "qualquer"


@app.post("/api/guia/busca")
def api_busca_do_guia(p: BuscaDoGuia) -> dict:
    """Link do trade para uma peça rara do guia, só com os mods que o jogador marcou, todos obrigatórios."""
    sem_mod = not p.mods and p.base not in colar.do_cinto()
    if sem_mod or any(not re.fullmatch(r"explicit\.stat_\d+", m.id) for m in p.mods):
        raise HTTPException(422, t("Marque pelo menos um mod deste slot"))
    url = guia.link_da_peca(p.slot, p.base, {m.id: m.minimo for m in p.mods}, p.nivel, p.preco, p.moeda)
    if not url:
        raise HTTPException(422, "Peça desconhecida")
    return {"url": url}


class PassoFeito(BaseModel):
    build: str
    passo: str = Field(max_length=200)
    feito: bool = True


@app.post("/api/guia/feito")
def api_passo_feito(pedido: PassoFeito) -> dict:
    caminho = _arquivo_da_build(pedido.build)
    with _erros_do_guia():
        guia.feito(caminho, pedido.passo, pedido.feito)
        return _do_guia(caminho)


class SkillDoGuia(BaseModel):
    build: str
    skill: str


@app.post("/api/guia/principal")
def api_skill_do_guia(pedido: SkillDoGuia) -> dict:
    """Troca a skill do guia que mede o dano dos passos."""
    caminho = _arquivo_da_build(pedido.build)
    with _erros_do_guia():
        guia.escolher_principal(caminho, pedido.skill)
        return _do_guia(caminho)


class PassivasDoGuia(BaseModel):
    build: str
    etapa: int
    nos: list[int] = Field(max_length=60)


@app.post("/api/guia/passivas")
def api_passivas_do_guia(pedido: PassivasDoGuia) -> dict:
    """Marca passivas do guia como já postas no jogo, no set de armas que o guia usa. Só muda a conta do painel."""
    with _erros_do_guia():
        guia.marcar(_arquivo_da_build(pedido.build), pedido.etapa, pedido.nos)
    return _arvore(pedido.build)


@app.get("/api/log")
def log() -> dict:
    return _resumo_log()


@app.get("/api/log/fluxo")
async def log_fluxo() -> StreamingResponse:
    """SSE: o resumo de novo sempre que o Client.txt cresce, e o item copiado a cada toque no atalho."""
    async def gerar():
        ultima, visto, volta = None, atalho.numero, 0
        while True:
            if visto != atalho.numero:
                visto = atalho.numero
                yield f"event: item\ndata: {json.dumps(atalho.toque, ensure_ascii=False)}\n\n"
            if volta % 10 == 0:  # o log muda devagar; o atalho precisa responder na hora
                atual = registro.assinatura()
                if atual != ultima:
                    ultima = atual
                    dados = await asyncio.to_thread(_resumo_log)
                    yield f"data: {json.dumps(dados, ensure_ascii=False)}\n\n"
                else:
                    yield ": vivo\n\n"
            volta += 1
            await asyncio.sleep(0.2)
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

app.include_router(criar_rotas.rotas)
app.include_router(criar_rotas.evol)

if config.FRONT_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=config.FRONT_DIST / "assets"), name="assets")

    @app.get("/{resto:path}", include_in_schema=False)
    def front(resto: str) -> FileResponse:
        arquivo = config.FRONT_DIST / resto
        if resto and arquivo.is_file() and config.FRONT_DIST in arquivo.resolve().parents:
            return FileResponse(arquivo)
        # sem cache: depois de um build novo a janela do app já pega a versão nova
        return FileResponse(config.FRONT_DIST / "index.html", headers={"Cache-Control": "no-cache"})
