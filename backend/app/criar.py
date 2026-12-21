"""Criar build: o jogador monta a própria build, ato por ato, um passo medido por vez.

A build tem duas skills, uma para limpar mapa e outra para matar chefe (ou a mesma nos dois papéis), e cada passo é
medido nas duas. Cada build é um registro em estado/criar/<id>.json (a ideia, as escolhas, as anotações) e um XML do
PoB2 refeito a partir dele. As contas são do motor do painel, com arma comum, para a skill aparecer e não a peça.
"""
from __future__ import annotations

import contextlib
import json
import re
import threading
import time
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr as q

from . import arvore, campanha, config, idioma, traducao
from .idioma import t
from .motor import motor

PASTA = config.ESTADO / "criar"
ALCANCE = 9  # até quantos pontos de distância um notável entra nas opções
PAPEIS = {"mapa": "limpar mapa", "chefe": "matar chefe"}
FIM = 7  # depois da campanha
NIVEL_FINAL = 65
NIVEL_DA_LISTA = 60  # nível em que as skills são comparadas na escolha: quase todas já liberaram
# Nível do inimigo em que cada grau de gema de suporte começa a cair (poe2db.tw)
LIBERA_SUPORTE = {1: 4, 2: 16, 3: 33, 4: 45, 5: 55}
_trava = threading.RLock()

ARMAS = {
    "Dagger": "Adaga", "Trap": "Armadilha", "Claw": "Garra", "One Hand Sword": "Espada de uma mão", "Two Hand Sword": "Espada de duas mãos",
    "One Hand Mace": "Maça de uma mão", "Two Hand Mace": "Maça de duas mãos", "Spear": "Lança", "Bow": "Arco", "Crossbow": "Besta",
    "Staff": "Bordão", "Talisman": "Talismã", "Magia": "Magia, sem arma",
}
DA_CLASSE = {
    "Shadow": ["Dagger", "Trap"], "Duelist": ["One Hand Sword", "Two Hand Sword"], "Warrior": ["Two Hand Mace", "One Hand Mace"],
    "Ranger": ["Bow"], "Huntress": ["Spear"], "Mercenary": ["Crossbow"], "Monk": ["Staff"], "Druid": ["Talisman", "Magia"],
    "Witch": ["Magia"], "Sorceress": ["Magia"],
}

# Linhas testadas uma a uma num anel: (chave, texto em inglês, em que skills aparece)
LINHAS = [
    ("ataque", "20% increased Attack Damage", "attack"), ("magia", "20% increased Spell Damage", "spell"),
    ("fisico", "20% increased Physical Damage", None), ("fogo", "20% increased Fire Damage", None),
    ("gelo", "20% increased Cold Damage", None), ("raio", "20% increased Lightning Damage", None),
    ("caos", "20% increased Chaos Damage", None), ("projetil", "20% increased Projectile Damage", "projectile"),
    ("corpo", "20% increased Melee Damage", "melee"), ("armadilha", "20% increased Trap Damage", "trap"),
    ("ameaca", "20% increased Hazard Damage", "hazard"), ("area", "20% increased Area Damage", "area"),
    ("chance", "20% increased Critical Hit Chance", None), ("critico", "20% increased Critical Damage Bonus", None),
    ("velocidade", "20% increased Attack Speed", "attack"), ("conjurar", "20% increased Cast Speed", "spell"),
    ("veneno", "20% increased Magnitude of Poison you inflict", "attack"), ("duracao", "20% increased Poison Duration", "attack"),
    ("envenena", "20% chance to Poison on Hit", "attack"), ("precisao", "+100 to Accuracy Rating", "attack"),
    ("soma_fisico", "Adds 4 to 8 Physical Damage to Attacks", "attack"), ("soma_fogo", "Adds 4 to 8 Fire Damage to Attacks", "attack"),
    ("soma_gelo", "Adds 4 to 8 Cold Damage to Attacks", "attack"), ("soma_raio", "Adds 4 to 8 Lightning Damage to Attacks", "attack"),
    ("soma_caos", "Adds 4 to 8 Chaos Damage to Attacks", "attack"),
]
TIPOS = ("fisico", "fogo", "gelo", "raio", "caos")
PT = {
    "ataque": "Dano de ataque aumentado em 20%", "magia": "Dano mágico aumentado em 20%", "fisico": "Dano físico aumentado em 20%",
    "fogo": "Dano de fogo aumentado em 20%", "gelo": "Dano de gelo aumentado em 20%", "raio": "Dano elétrico aumentado em 20%",
    "caos": "Dano de caos aumentado em 20%", "projetil": "Dano de projétil aumentado em 20%", "corpo": "Dano corpo a corpo aumentado em 20%",
    "armadilha": "Dano de armadilha aumentado em 20%", "ameaca": "Dano de ameaça aumentado em 20%", "area": "Dano em área aumentado em 20%",
    "chance": "Chance de crítico aumentada em 20%", "critico": "Dano crítico aumentado em 20%", "velocidade": "Velocidade de ataque aumentada em 20%",
    "conjurar": "Velocidade de conjuração aumentada em 20%", "veneno": "Intensidade do veneno aumentada em 20%",
    "duracao": "Duração do veneno aumentada em 20%", "envenena": "20% de chance de envenenar", "precisao": "+100 de precisão",
    "soma_fisico": "De 4 a 8 de dano físico nos ataques", "soma_fogo": "De 4 a 8 de dano de fogo nos ataques",
    "soma_gelo": "De 4 a 8 de dano de gelo nos ataques", "soma_raio": "De 4 a 8 de dano elétrico nos ataques",
    "soma_caos": "De 4 a 8 de dano de caos nos ataques",
}
NOME_DO_TIPO = {"fisico": "físico", "fogo": "de fogo", "gelo": "de gelo", "raio": "elétrico", "caos": "de caos"}
# O que dá para achar numa peça; "corpo a corpo" e afins ficam de fora quando a conta do PoB2 os ignora
DE_PECA = {k for k, *_ in LINHAS} - {"ataque", "caos", "area", "duracao", "envenena", "ameaca"}

LUA = r"""
local J = require("dkjson")
cr_pronto = true
local function rec() build.buildFlag = true runCallback("OnFrame") return build.calcsTab.mainOutput end
local function pct(a, b) return (a or 0) > 0 and 100 * ((b or 0) / a - 1) or 0 end
local function anel(linhas) return new("Item"):Item("Rarity: RARE\nTeste\nIron Ring\nItem Level: 30\nImplicits: 0\n" .. linhas) end

-- A build com uma mudança, vista por cada uma das skills (um grupo de gemas por skill).
local function ver(f, ov)
  local d, vida = {}, 0
  for gi = 1, #build.skillsTab.socketGroupList do
    ov.mainSocketGroup = gi
    local ok, o = pcall(f, ov)
    if not ok then return nil end
    d[gi], vida = o.CombinedDPS or 0, o.TotalEHP or 0
  end
  return { d = d, vida = vida }
end
local function ganho(r, n)
  local por, soma, quantos = {}, 0, 0
  for gi, a in ipairs(r.d) do
    por[gi] = pct(a, n.d[gi])
    if a > 0 then soma, quantos = soma + por[gi], quantos + 1 end
  end
  return { por = por, dano = quantos > 0 and soma / quantos or 0, vida = pct(r.vida, n.vida) }
end
local function rota(n)
  local soma, ids = {}, {}
  for i = #n.path, 1, -1 do local x = n.path[i] if not x.alloc then soma[x] = true ids[#ids + 1] = x.id end end
  return soma, ids
end
local function com(t, g) for k, v in pairs(g) do t[k] = v end return t end

function cr_classes()
  local t = {}
  for id, c in pairs(build.spec.tree.classes) do
    local a = {}
    for k, x in pairs(c.classes or {}) do if k ~= 0 then a[#a + 1] = { id = k, nome = x.name } end end
    table.sort(a, function(x, y) return x.id < y.id end)
    t[#t + 1] = { id = id, nome = c.name, asc = a }
  end
  local atos = {}
  for i, a in ipairs(build.acts) do atos[i] = a.questPoints end
  return J.encode({ classes = t, missoes = atos })
end

-- As skills que se usa com esta arma neste nível, cada uma com o dano da build em branco.
function cr_skills(arma, nivel)
  local lista, grupo = {}, build.skillsTab.socketGroupList[1]
  local gema = grupo.gemList[1]
  for id, g in pairs(build.data.gems) do
    local ef = g.grantedEffect
    if ef and not ef.support and not ef.fromItem and not ef.fromTree and not ef.hidden and g.tags and g.tags.grants_active_skill then
      local serve
      if arma == "Magia" then serve = g.gemType == "Spell" and not next(ef.weaponTypes or {})
      elseif arma == "Trap" then serve = g.tags.trap
      else serve = ef.weaponTypes and ef.weaponTypes[arma] and not g.tags.trap end
      local grau = g.Tier or 0  -- 0: vem de item ou de ascendência, não de gema
      local primeiro = ef.levels[grau] and ef.levels[grau].levelRequirement or 99
      if serve and primeiro <= nivel and not g.tags.herald and g.gemType ~= "Blocking" then
        local n = cc_nivel_da_gema(id, nivel)
        local tags = {}
        for k in pairs(g.tags) do tags[#tags + 1] = k end
        table.sort(tags)
        com(gema, { gemId = id, skillId = g.grantedEffectId, variantId = g.variantId, nameSpec = g.name, level = n })
        gema.gemData, gema.grantedEffect = nil, nil
        local ok, o = pcall(function() build.skillsTab:ProcessSocketGroup(grupo) return rec() end)
        lista[#lista + 1] = { id = id, nome = g.name, desde = primeiro, tags = tags, dano = ok and o.CombinedDPS or 0 }
      end
    end
  end
  return J.encode(lista)
end

function cr_niveis(ids, nivel)
  local t = {}
  for i, id in ipairs(ids) do t[i] = cc_nivel_da_gema(id, nivel) end
  return J.encode(t)
end

function cr_base()
  local f = build.calcsTab:GetMiscCalculator()
  local r = ver(f, {})
  local o = build.calcsTab.mainOutput
  return J.encode({ danos = r.d, vida = r.vida, fogo = o.FireResist, gelo = o.ColdResist, raio = o.LightningResist, caos = o.ChaosResist, pura = o.Life })
end

local function partes(o)
  local h = {}
  for _, t in ipairs({ "Physical", "Fire", "Cold", "Lightning", "Chaos" }) do
    local v = o[t .. "HitAverage"] or 0
    for _, m in ipairs({ "MainHand", "OffHand" }) do if type(o[m]) == "table" then v = v + (o[m][t .. "HitAverage"] or 0) end end
    h[t] = v
  end
  return { golpe = o.TotalDPS or 0, veneno = o.TotalPoisonDPS or o.PoisonDPS or 0, queima = o.TotalIgniteDPS or o.IgniteDPS or 0,
           sangra = o.TotalBleedDPS or o.BleedDPS or 0, dot = o.TotalDotDPS or 0, total = o.CombinedDPS or 0, tipos = h,
           chance_veneno = o.PoisonChance or 0, venenos = o.PoisonStacksMax or 0, pilha = o.PoisonStackPotential or 0, critico = o.CritChance or 0 }
end

-- O que faz a skill crescer: cada linha sozinha num anel.
function cr_aula(linhas, tipos)
  local f, r = build.calcsTab:GetMiscCalculator()
  local L, depois = {}, {}
  local function dano(l) local ok, o = pcall(f, { repSlotName = "Ring 1", repItem = anel(l) }) return ok and o.CombinedDPS end
  for k, l in pairs(linhas) do local d = dano(l) if d then L[k] = pct(r.CombinedDPS, d) end end
  for k, t in pairs(tipos) do  -- "dano de caos aumentado" só conta se já houver dano de caos: quanto renderia então
    local a, b = dano(t[1]), dano(t[1] .. "\n" .. t[2])
    if a and b then depois[k] = pct(a, b) end
  end
  return J.encode({ linhas = L, com = depois, partes = partes(r) })
end

-- Notáveis ao alcance, cada um com o caminho inteiro. Da ascendência escolhida, os que estão a até 2 pontos.
function cr_passos(alcance)
  local f = build.calcsTab:GetMiscCalculator()
  local r, nos = ver(f, {}), {}
  local asc = build.spec.curAscendClassName
  for _, n in pairs(build.spec.nodes) do
    local da_asc = n.ascendancyName and n.ascendancyName == asc and n.type ~= "AscendClassStart"
    if not n.alloc and n.path and n.pathDist and ((n.type == "Notable" and not n.ascendancyName and n.pathDist <= alcance) or (da_asc and n.pathDist <= 2)) then
      local soma, ids = rota(n)
      local o = #ids > 0 and ver(f, { addNodes = soma })
      if o then nos[#nos + 1] = com({ id = n.id, nome = n.dn, efeitos = n.sd or {}, pontos = #ids, caminho = ids, asc = da_asc or nil }, ganho(r, o)) end
    end
  end
  return J.encode(nos)
end

-- Quanto cada nó dá sozinho, sem o caminho.
function cr_sozinhos(ids)
  local f = build.calcsTab:GetMiscCalculator()
  local r, t = ver(f, {}), {}
  for i, id in ipairs(ids) do local o = ver(f, { addNodes = { [build.spec.nodes[id]] = true } }) t[i] = o and ganho(r, o).dano or 0 end
  return J.encode(t)
end

-- O caminho até um nó qualquer da árvore, medido, sem alocar.
function cr_medir(id)
  local n = build.spec.nodes[id]
  if not n or n.alloc or not n.path then return nil end
  local f = build.calcsTab:GetMiscCalculator()
  local soma, ids = rota(n)
  local o = ver(f, { addNodes = soma })
  return o and J.encode(com({ id = id, nome = n.dn, efeitos = n.sd or {}, pontos = #ids, caminho = ids, asc = n.ascendancyName and true or nil }, ganho(ver(f, {}), o)))
end

function cr_arma(texto)
  local f = build.calcsTab:GetMiscCalculator()
  local o = ver(f, { repSlotName = "Weapon 1", repItem = new("Item"):Item(texto) })
  return o and J.encode(ganho(ver(f, {}), o))
end

-- Cada peça no lugar, contra a de agora ou contra `contra`.
function cr_pecas(slot, textos, contra)
  local f = build.calcsTab:GetMiscCalculator()
  local function com_item(texto)
    local item = new("Item"):Item(texto)
    if not item.base then return nil end
    item:BuildModList()
    return ver(f, { repSlotName = slot, repItem = item }), item
  end
  local antes = contra and com_item(contra) or ver(f, {})
  local t = {}
  for i, texto in ipairs(textos) do
    local ok, o, item = pcall(com_item, texto)
    t[i] = ok and o and com({ texto = item:BuildRaw() }, ganho(antes, o)) or false
  end
  return J.encode(t)
end

-- Suportes que o personagem deste nível já usa, um por vez num encaixe a mais da skill.
function cr_suportes(gi, nivel, libera, so)
  local tab = build.skillsTab
  local grupo, principal, lista, tem = tab.socketGroupList[gi], build.mainSocketGroup, {}, {}
  build.mainSocketGroup = gi
  local base = rec().CombinedDPS or 0
  for _, g in ipairs(grupo.gemList) do if g.gemId then tem[g.gemId] = true end end
  local ativos = grupo.displaySkillList or {}
  -- Cada família só entra uma vez (o grau II vai no lugar do I) e cabem 5: com tudo cheio, sai o que menos rende
  local familia, usados, fraco = {}, 0, nil
  for i, g in ipairs(grupo.gemList) do
    local dados = g.gemId and build.data.gems[g.gemId]
    if dados and dados.grantedEffect.support then usados = usados + 1 familia[dados.gemFamily or dados.name] = i end
  end
  if usados >= 5 then
    local melhor = -1
    for _, i in pairs(familia) do
      local tirado = table.remove(grupo.gemList, i)
      local ok, o = pcall(function() tab:ProcessSocketGroup(grupo) return rec() end)
      table.insert(grupo.gemList, i, tirado)
      if ok and (o.CombinedDPS or 0) > melhor then melhor, fraco = o.CombinedDPS or 0, i end
    end
  end
  for id, g in pairs(build.data.gems) do
    local ef = g.grantedEffect
    local pede = libera[g.Tier or 0] or 99
    if base > 0 and ef and ef.support and not ef.fromItem and not ef.fromTree and not ef.legacy and not ef.isLineage and not tem[id] and pede <= nivel and (not so or g.name == so) then
      local serve = false
      for _, a in ipairs(ativos) do if calcLib.canGrantedEffectSupportActiveSkill(ef, a) then serve = true break end end
      if serve then
        local onde = familia[g.gemFamily or g.name] or fraco or #grupo.gemList + 1
        local sai = grupo.gemList[onde]
        grupo.gemList[onde] = { nameSpec = g.name, gemId = id, skillId = g.grantedEffectId, level = 1, quality = 0, enabled = true,
          enableGlobal1 = true, enableGlobal2 = false, count = 1, statSet = { index = 1 }, statSetCalcs = { index = 1 } }
        local ok, o = pcall(function() tab:ProcessSocketGroup(grupo) return rec() end)
        grupo.gemList[onde] = sai
        if ok and (o.CombinedDPS or 0) > base * 1.005 then lista[#lista + 1] = { nome = g.name, dano = pct(base, o.CombinedDPS), desde = pede, sai = sai and sai.gemId } end
      end
    end
  end
  tab:ProcessSocketGroup(grupo)
  build.mainSocketGroup = principal
  rec()
  table.sort(lista, function(a, b) return a.dano > b.dano end)
  return J.encode(lista)
end

-- Cada notável de cada ascendência, sozinho.
function cr_ascendencias()
  local S, t = build.spec, {}
  local antes = S.curAscendClassId
  for k, x in pairs(S.tree.classes[S.curClassId].classes or {}) do
    if k ~= 0 then
      S:SelectAscendClass(k) rec()
      local f = build.calcsTab:GetMiscCalculator()
      local r, nos = ver(f, {}), {}
      for _, n in pairs(S.nodes) do
        if n.ascendancyName == S.curAscendClassName and n.type == "Notable" then
          local o = ver(f, { addNodes = { [n] = true } })
          if o then nos[#nos + 1] = com({ id = n.id, nome = n.dn, efeitos = n.sd or {} }, ganho(r, o)) end
        end
      end
      t[#t + 1] = { id = k, nome = x.name, nos = nos }
    end
  end
  S:SelectAscendClass(antes) rec()
  return J.encode(t)
end
"""


class Recusado(ValueError):
    pass


def _lua(caminho: Path, funcao, suja: bool = False):
    """Roda no motor com a build carregada. `funcao` recebe o espaço global do Lua e a função de tabela.
    `suja`: a função mexe na build carregada, então ela é descartada depois."""
    def tarefa():
        motor._garantir_build(caminho)
        g = motor._lua.globals()
        if not g.cr_pronto:
            motor._lua.execute(LUA)
        try:
            r = funcao(g, motor._lua.table_from)
        finally:
            if suja:
                motor._carregada = None
        return json.loads(r) if r else None
    return motor._executar(tarefa, espera=300)


def _lista(x) -> list:
    return x if isinstance(x, list) else []  # tabela vazia do Lua chega como {}


# ---- os atos -------------------------------------------------------------
@lru_cache(maxsize=1)
def _nivel_dos_atos() -> dict[int, int]:
    """Até que nível vão os inimigos de cada ato: perto disso o personagem termina o ato."""
    areas = json.loads((config.DADOS / "areas.json").read_text(encoding="utf-8")).values()
    niveis: dict[int, int] = {}
    for a in areas:
        if not a.get("isMap") and not a.get("isHideout") and 1 <= a.get("act", 0) < FIM and a.get("level", 0) < NIVEL_FINAL:
            niveis[a["act"]] = max(niveis.get(a["act"], 0), a["level"])
    return niveis


def atos() -> list[dict]:
    """Um por ato, mais o fim de jogo: nível ao terminar, pontos de missão até lá (estimativa do PoB2) e a resistência
    que o jogo tira."""
    _, missoes = _do_jogo()
    saida, antes = [], 1
    for n in range(1, FIM + 1):
        nivel = NIVEL_FINAL if n == FIM else max(antes + 1, _nivel_dos_atos().get(n, antes + 5))
        saida.append({"ato": n, "nome": t("Fim de jogo") if n == FIM else t("Ato {0}", n), "de": antes, "nivel": nivel,
                      "missoes": missoes[min(n, len(missoes) - 1)], "penalidade": -10 * (n - 1)})
        antes = nivel
    return saida


def _ato(n: int) -> dict:
    return atos()[max(1, min(FIM, n)) - 1]


# ---- a build em XML ----------------------------------------------------
@lru_cache(maxsize=1)
def _bases() -> list[dict]:
    return [b for b in json.loads((config.DADOS / "bases.json").read_text(encoding="utf-8")).values() if b.get("weapon") and not b.get("hidden")]


def _arma(tipo: str, nivel: int) -> dict | None:
    """A base comum de maior dano que o personagem deste nível empunha (ou a primeira do tipo, se nenhuma serve ainda)."""
    def dano(b: dict) -> float:
        w = b["weapon"]
        return sum(v for k, v in w.items() if k.endswith(("Min", "Max"))) * w.get("AttackRateBase", 1)

    def pede(b: dict) -> int:
        return b.get("req", {}).get("level", 0)
    do_tipo = [b for b in _bases() if b["type"] == tipo and "runeforged" not in b.get("tags", {})]
    boas = [b for b in do_tipo if pede(b) <= nivel]
    melhor = max(boas, key=dano) if boas else min(do_tipo, key=pede, default=None)
    return {"base": melhor["name"], "desde": pede(melhor)} if melhor else None


@lru_cache(maxsize=1)
def _gemas() -> dict:
    return json.loads((config.DADOS / "gems.json").read_text(encoding="utf-8"))


def _equipadas(b: dict) -> dict[str, dict]:
    """A peça de cada lugar agora, sugerida ou colada pelo jogador. A arma comum fica em b["base"]."""
    tem: dict[str, dict] = {}
    for e in b["escolhas"]:
        if e["tipo"] == "peca":
            tem[e["slot"]] = e
        elif e["tipo"] in ("arma", "sem_peca"):
            tem.pop(e.get("slot", "Weapon 1"), None)
    return tem


def _texto_da_arma(base: str) -> str:
    return f"Rarity: NORMAL\n{base}\nItem Level: 30\nImplicits: 0"


def _xml(classe_id: int, classe: str, nivel: int, base: str | None, grupos: list[list[tuple[str, int]]], nos: list[int],
         asc: tuple[int, str] | None, penalidade: int = 0, vestidas: dict[str, str] | None = None) -> str:
    g = _gemas()
    skills = "".join(
        '<Skill enabled="true" mainActiveSkill="1" mainActiveSkillCalcs="1" set1="true" set2="true" set3="true">' + "".join(
            f'<Gem count="1" enableGlobal1="true" enableGlobal2="true" enabled="true" gemId={q(i)} level="{n}" nameSpec={q(g[i]["name"])} '
            f'quality="0" skillId={q(g[i]["grantedEffectId"])} variantId={q(g[i]["variantId"])}/>' for i, n in gemas) + "</Skill>" for gemas in grupos)
    # As gemas e a arma pedem atributos que, no jogo, vêm das peças e da árvore
    itens = ({"Weapon 1": _texto_da_arma(base)} if base else {}) | (vestidas or {})
    pecas = "".join(f'<Item id="{n}">{escape(t)}</Item>' for n, t in enumerate(itens.values(), 1))
    slots = "".join(f'<Slot name="{s}" itemId="{n}" itemPbURL=""/>' for n, s in enumerate(itens, 1))
    asc_id, asc_nome = asc or (0, "None")
    return (
        f'<?xml version="1.0" encoding="UTF-8"?><PathOfBuilding2><Build level="{nivel}" className={q(classe)} ascendClassName={q(asc_nome)} '
        'targetVersion="0_1" mainSocketGroup="1" characterLevelAutoMode="false" viewMode="TREE"/>'
        f'<Skills activeSkillSet="1"><SkillSet id="1">{skills}</SkillSet></Skills><Tree activeSpec="1"><Spec treeVersion="1_0" '
        f'classId="{classe_id}" ascendClassId="{asc_id}" nodes="{",".join(map(str, nos))}"/></Tree><Items activeItemSet="1">{pecas}'
        f'<ItemSet id="1">{slots}</ItemSet></Items><Config activeConfigSet="1"><ConfigSet id="1" title="Default">'
        f'<Input name="resistancePenalty" number="{penalidade}"/><Input name="customMods" string="+{20 + 2 * nivel} to all Attributes"/></ConfigSet></Config></PathOfBuilding2>')


def _gravar_xml(nome: str, texto: str) -> Path:
    PASTA.mkdir(parents=True, exist_ok=True)
    p = PASTA / f"{nome}.xml"
    if not p.is_file() or p.read_text(encoding="utf-8") != texto:
        p.write_text(texto, encoding="utf-8")
    return p


def _nome_pt(nome: str) -> str:
    sala = [{"classe": nome, "nome": nome}]
    with contextlib.suppress(Exception):  # sem internet e sem cópia guardada: fica em inglês
        traducao.nomes_da_galeria(sala)
    return sala[0].get("nome_pt") or nome


_jogo: dict[str, tuple[list[dict], list[int]]] = {}  # por idioma, por causa dos nomes


def _vazia() -> Path:
    """Build sem nada, para as contas que não dependem de escolha. Refeita se a pasta sumiu com o painel aberto."""
    p = PASTA / "_vazia.xml"
    return p if p.is_file() else _gravar_xml("_vazia", _xml(4, "Shadow", 1, None, [], [], None))


def _do_jogo() -> tuple[list[dict], list[int]]:
    """Classes com as ascendências e os pontos de missão acumulados por ato, do PoB2."""
    lingua = idioma.atual()
    if lingua not in _jogo:
        r = _lua(_vazia(), lambda g, t: g.cr_classes())
        for c in r["classes"]:
            c["pt"], c["armas"] = _nome_pt(c["nome"]), DA_CLASSE.get(c["nome"], ["Magia"])
            for a in c["asc"] or []:
                a["pt"] = _nome_pt(a["nome"])
        _jogo[lingua] = sorted(r["classes"], key=lambda c: c["pt"]), r["missoes"]
    return _jogo[lingua]


def classes() -> list[dict]:
    return _do_jogo()[0]


def _classe(nome: str) -> dict:
    c = next((c for c in classes() if c["nome"] == nome), None)
    if not c:
        raise Recusado(t("Não conheço esta classe"))
    return c


_skills: dict[tuple, list[dict]] = {}


def skills(classe: str, arma: str) -> list[dict]:
    """Todas as skills da arma, com o dano em um alvo no mesmo nível, para comparar."""
    chave = (idioma.atual(), classe, arma)
    if chave not in _skills:
        c = _classe(classe)
        if arma not in ARMAS:
            raise Recusado(t("Não conheço esta arma"))
        base = _arma(arma, NIVEL_DA_LISTA)
        p = _gravar_xml("_skills", _xml(c["id"], classe, NIVEL_DA_LISTA, base and base["base"], [[("Metadata/Items/Gems/SkillGemViperStrike", 1)]], [], None))
        lista = _lista(_lua(p, lambda g, t: g.cr_skills(arma, NIVEL_DA_LISTA), suja=True))
        for s in lista:
            s["pt"], s["icone"] = traducao.gema(s["nome"]), traducao.icone_da_gema(s["nome"])
            s["varios"] = bool({"area", "chaining", "projectile", "nova"} & set(s["tags"]))
        _skills[chave] = sorted((s for s in lista if s["dano"] > 0), key=lambda s: (s["desde"], s["pt"]))
    return _skills[chave]


# ---- os registros --------------------------------------------------------
def _arquivo(id_: str) -> Path:
    if not re.fullmatch(r"[0-9]{6,20}", id_):
        raise Recusado(t("Build não encontrada"))
    return PASTA / f"{id_}.json"


def ler(id_: str) -> dict:
    try:
        b = json.loads(_arquivo(id_).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Recusado(t("Build não encontrada")) from e
    for s in filter(None, b["skills"].values()):  # o idioma pode ter mudado desde que a build foi criada
        s["pt"] = traducao.gema(s["nome"])
    return b


def _salvar(b: dict) -> None:
    b["mudou"] = time.time()
    PASTA.mkdir(parents=True, exist_ok=True)
    destino = _arquivo(b["id"])
    novo = destino.with_suffix(".novo")
    novo.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    novo.replace(destino)


def _ativas(b: dict) -> list[str]:
    """Os papéis medidos agora: a skill já liberou neste nível. Com a mesma skill nos dois, um só."""
    papeis = [p for p in PAPEIS if b["skills"].get(p) and b["skills"][p]["desde"] <= b["nivel"]]
    if len(papeis) == 2 and b["skills"]["mapa"]["id"] == b["skills"]["chefe"]["id"]:
        return ["mapa"]
    return papeis


def xml_da(b: dict, so: str | None = None) -> Path:
    """O XML da build como está. `so`: um papel, sem escolha nenhuma (a lição da skill em si)."""
    c = _classe(b["classe"])
    asc = next(((a["id"], a["nome"]) for a in c["asc"] if a["nome"] == b["asc"]), None)
    nivel = max(b["nivel"], b["skills"][so]["desde"]) if so else b["nivel"]
    ids = [b["skills"][p]["id"] for p in ([so] if so else _ativas(b))]
    vazia = _vazia()
    niveis = _lista(_lua(vazia, lambda g, t: g.cr_niveis(t(ids), nivel))) if ids else []
    grupos = []
    for papel, gema, n in zip([so] if so else _ativas(b), ids, niveis, strict=True):
        sup = [] if so else [(gema, 1) for gema in _ligados(b, papel)]
        grupos.append([(gema, n), *sup])
    nos = [] if so else [i for e in b["escolhas"] if e["tipo"] == "no" for i in e["caminho"]]
    base = _arma(b["arma"], nivel)["base"] if so and b["arma"] != "Magia" else b["base"]
    texto = _xml(c["id"], b["classe"], nivel, base, grupos, nos, None if so else asc, _ato(b["ato"])["penalidade"],
                 None if so else {s: e["texto"] for s, e in _equipadas(b).items()})
    return _gravar_xml(f"{b['id']}-{so}" if so else b["id"], texto)


def foto(id_: str, ato: int) -> Path:
    """A build do plano como estava ao fechar o ato. A 0 é a do começo."""
    return PASTA / f"{id_}-ato{ato}.xml"


def _fotografar(b: dict, ato: int) -> None:
    foto(b["id"], ato).write_text(xml_da(b).read_text(encoding="utf-8"), encoding="utf-8")
    b.setdefault("papeis_do_ato", {})[str(ato)] = _ativas(b)  # a skill pode ser trocada depois: a foto segue com a antiga


def listar() -> list[dict]:
    saida = []
    for p in PASTA.glob("*.json") if PASTA.is_dir() else []:
        try:
            b = json.loads(p.read_text(encoding="utf-8"))
            saida.append({"id": b["id"], "nome": b["nome"], "classe": _nome_pt(b["classe"]), "ato": _ato(b["ato"])["nome"], "nivel": b["nivel"],
                          "skills": [s["pt"] for s in b["skills"].values() if s], "escolhas": len(b["escolhas"]), "mudou": b["mudou"]})
        except (OSError, ValueError, KeyError):
            continue
    return sorted(saida, key=lambda b: b["mudou"], reverse=True)


def nova(classe: str, arma: str, mapa: str, chefe: str, ato: int, ideia: str) -> dict:
    achadas = {s["id"]: s for s in skills(classe, arma)}
    if mapa not in achadas or chefe not in achadas:
        raise Recusado(t("Essa skill não se usa com essa arma"))
    a = _ato(ato)
    b = {"id": str(time.time_ns() // 1_000_000), "nome": "", "classe": classe, "arma": arma, "asc": None, "ideia": ideia.strip()[:600],
         "ato": a["ato"], "comecou_no": a["ato"], "nivel": a["nivel"], "escolhas": [], "criada": time.time(), "personagem": None,
         "skills": {p: {k: achadas[i][k] for k in ("id", "nome", "pt", "icone", "tags", "desde", "varios")} for p, i in (("mapa", mapa), ("chefe", chefe))}}
    if not _ativas(b):
        raise Recusado(t("Para começar no {0}, uma das duas skills precisa liberar até o nível {1}.", a["nome"].lower(), a["nivel"]))
    base = _arma(arma, a["de"]) if arma != "Magia" else None
    b["base"] = base and base["base"]
    nomes = list(dict.fromkeys(s["pt"] for s in b["skills"].values()))
    b["nome"] = f"{_nome_pt(classe)}: {' e '.join(nomes)}"
    b["comeco"] = _medida(b)
    _fotografar(b, 0)
    _salvar(b)
    return ver(b["id"])


def _medida(b: dict) -> dict:
    r = _lua(xml_da(b), lambda g, t: g.cr_base())
    return {"danos": dict(zip(_ativas(b), _lista(r["danos"]), strict=False)), **_defesa(r)}


def _defesa(r: dict) -> dict:
    return {"vida": r["vida"], "pura": r["pura"], "res": r["fogo"], "gelo": r["gelo"], "raio": r["raio"], "caos": r["caos"]}


def _pontos(b: dict) -> dict:
    a = _ato(b["ato"])
    usados = sum(e["pontos"] for e in b["escolhas"] if e["tipo"] == "no" and not e["asc"])
    total = b["nivel"] - 1 + a["missoes"]
    return {"usados": usados, "total": total, "livres": total - usados, "asc": sum(e["pontos"] for e in b["escolhas"] if e["tipo"] == "no" and e["asc"])}


def descricao(nome: str) -> str | None:
    """O que a skill faz, nas palavras do jogo."""
    if not any(g["name"] == nome for g in _gemas().values()):
        raise Recusado(t("Não conheço esta skill"))
    return traducao.descricao_da_gema(nome)


def ver(id_: str) -> dict:
    b = ler(id_)
    c = _classe(b["classe"])
    skills_ = {p: {**s, "descricao": traducao.descricao_da_gema(s["nome"])} for p, s in b["skills"].items()}
    ligados = {p: [{"gema": g, "pt": traducao.gema(_gemas()[g]["name"]), "icone": traducao.icone_da_gema(_gemas()[g]["name"])} for g in _ligados(b, p)] for p in _ativas(b)}
    vestidas = [{"slot": s, **{k: e.get(k) for k in ("lugar", "nome", "efeitos", "sua", "ato", "nao_lidas")}} for s, e in _equipadas(b).items()]
    return {**b, "vestidas": vestidas, "ligados": ligados, "skills": skills_, "classe_pt": c["pt"], "arma_pt": t(ARMAS[b["arma"]]), "base_pt": traducao.nome_da_base(b["base"]) if b["base"] else None, "ascs": c["asc"],
            "asc_pt": next((a["pt"] for a in c["asc"] if a["nome"] == b["asc"]), None), "papeis": _ativas(b), "arquivo": f"{id_}.xml",
            "agora": _medida(b), "pontos": _pontos(b), "atos": [{**a, "escolhas": sum(e["ato"] == a["ato"] for e in b["escolhas"])} for a in atos()]}


def mudar(id_: str, nome=None, ideia=None, asc=None, nota=None, nivel=None, personagem=None) -> dict:
    """Nome, ideia, ascendência, nível (só no fim de jogo) ou a anotação de uma escolha."""
    with _trava:
        b = ler(id_)
        if nome and nome.strip():
            b["nome"] = nome.strip()[:80]
        if ideia is not None:
            b["ideia"] = ideia.strip()[:600]
        if nivel is not None:
            if b["ato"] != FIM:
                raise Recusado(t("Durante a campanha o nível vem do ato"))
            b["nivel"] = max(NIVEL_FINAL, min(100, nivel))
        if asc is not None and asc != (b["asc"] or ""):
            if any(e.get("asc") for e in b["escolhas"]):
                raise Recusado(t("Desfaça antes as escolhas da ascendência atual"))
            if asc and asc not in [a["nome"] for a in _classe(b["classe"])["asc"]]:
                raise Recusado(t("Esta ascendência não é da sua classe"))
            b["asc"] = asc or None
        if personagem is not None:
            b["personagem"] = personagem or None
        if nota is not None and 0 <= nota[0] < len(b["escolhas"]):
            b["escolhas"][nota[0]]["nota"] = nota[1].strip()[:600]
        _salvar(b)
    return ver(id_)


def ir_para_o_ato(id_: str, passo: int) -> dict:
    """Fecha o ato (+1) ou volta ao anterior (−1). O nível acompanha."""
    with _trava:
        b = ler(id_)
        destino = b["ato"] + passo
        if not b["comecou_no"] <= destino <= FIM:
            raise Recusado(t("Não há outro ato nessa direção"))
        if passo < 0 and any(e["ato"] == b["ato"] for e in b["escolhas"]):
            raise Recusado(t("Desfaça antes as escolhas deste ato"))
        if passo > 0:
            _fotografar(b, b["ato"])
        b["ato"], b["nivel"] = destino, _ato(destino)["nivel"]
        _salvar(b)
    return ver(id_)


def _papeis_da_foto(b: dict, ato: int) -> list[str]:
    return b.get("papeis_do_ato", {}).get(str(ato)) or _ativas({**b, "nivel": _ato(max(ato, 1))["nivel"]})


def _reverter(b: dict) -> None:
    """Tira a última escolha da lista, com o que ela mudou na build."""
    e = b["escolhas"].pop()
    if e["tipo"] in ("arma", "peca"):
        b["base"] = e["antes"]
    elif e["tipo"] == "skill":
        b["skills"][e["papel"]] = e["antes"]


def voltar_para(id_: str, ato: int) -> dict:
    """Volta a um ato já fechado, com as escolhas dele. As dos atos seguintes saem da build."""
    with _trava:
        b = ler(id_)
        if not b["comecou_no"] <= ato < b["ato"]:
            raise Recusado(t("Só dá para voltar a um ato que já passou"))
        while b["escolhas"] and b["escolhas"][-1]["ato"] > ato:
            _reverter(b)
        for n in range(ato, FIM + 1):
            foto(id_, n).unlink(missing_ok=True)
        b["ato"], b["nivel"] = ato, _ato(ato)["nivel"]
        _salvar(b)
    return ver(id_)


def ver_ato(id_: str, ato: int) -> dict:
    """Um ato que não é o atual: como a build terminou nele ou o que ele vai trazer."""
    b = ler(id_)
    if not b["comecou_no"] <= ato <= FIM:
        raise Recusado(t("Este ato não está no plano"))
    a, antes = _ato(ato), _ato(ato - 1) if ato > 1 else None

    def numeros(n: int) -> dict | None:
        p = foto(id_, n)
        if n >= b["ato"] or not p.is_file():
            return None
        papeis = _papeis_da_foto(b, n)
        r = _uma_vez("números do ato", p, lambda: _lua(p, lambda g, t: g.cr_base()))
        return {"danos": dict(zip(papeis, _lista(r["danos"]), strict=False)), **_defesa(r)}
    return {"ato": ato, "numeros": numeros(ato), "depois": sum(e["ato"] > ato for e in b["escolhas"]),
            "pontos": a["nivel"] + a["missoes"] - (antes["nivel"] + antes["missoes"] if antes else 1),
            "liberam": [{"papel": papel, **s} for papel, s in b["skills"].items() if (a["de"] if ato > 1 else 0) < s["desde"] <= a["nivel"]], "pegar": _pegar(ato)}


def _pegar(ato: int) -> list[dict]:
    """Os bônus permanentes da campanha que ficam neste ato."""
    return [{"area": t(x["area"]), "nivel": x["nivel"], "como": t(x["como"]), "da": [t(o["texto"]) for o in x["opcoes"]]} for x in campanha.RECOMPENSAS if x["ato"] == ato]


def apagar(id_: str) -> None:
    ler(id_)
    for p in PASTA.glob(f"{id_}*"):
        p.unlink(missing_ok=True)


def _anotar(b: dict, escolha: dict) -> dict:
    b["escolhas"].append({**escolha, "ato": b["ato"], "nota": "", "quando": time.time()})
    _salvar(b)
    return ver(b["id"])


def _por_papel(b: dict, por: list) -> dict[str, float]:
    return dict(zip(_ativas(b), por, strict=False))


def escolher_no(id_: str, no: int, motivo: str | None) -> dict:
    with _trava:
        b = ler(id_)
        m = _lua(xml_da(b), lambda g, t: g.cr_medir(no))
        if not m:
            raise Recusado(t("Não dá para chegar nesta passiva a partir das suas"))
        arvore.em_portugues(m)
        livres = _pontos(b)["livres"]
        if not m.get("asc") and m["pontos"] > livres:
            raise Recusado(t("Este caminho pede {0} pontos e neste ato sobram {1}", m["pontos"], max(0, livres)))
        return _anotar(b, {"tipo": "no", "no": no, "nome": m["nome"], "efeitos": m["efeitos"], "pontos": m["pontos"], "caminho": m["caminho"],
                           "asc": bool(m.get("asc")), "dano": m["dano"], "vida": m["vida"], "por": _por_papel(b, m["por"]), "motivo": motivo})


def escolher_suporte(id_: str, papel: str, nome: str) -> dict:
    with _trava:
        b = ler(id_)
        if papel not in _ativas(b):
            raise Recusado(t("Esta skill ainda não liberou"))
        gi = _ativas(b).index(papel) + 1  # medido agora: outra escolha pode ter mudado o ganho
        medido = _lista(_lua(xml_da(b), lambda g, t: g.cr_suportes(gi, b["nivel"], t(LIBERA_SUPORTE), nome), suja=True))
        if not medido:
            raise Recusado(t("Este suporte não aumenta mais o dano da skill"))
        oferta = _suporte(medido[0], b)
        gema = next(i for i, g in _gemas().items() if g["name"] == nome and g.get("tags", {}).get("support"))
        return _anotar(b, {"tipo": "suporte", "papel": papel, "gema": gema, "em": b["skills"][papel]["pt"], "sai": oferta["sai"], "no_lugar": oferta["no_lugar"], "nome": oferta["pt"], "icone": oferta["icone"], "vida": 0,
                           "efeitos": [oferta["descricao"]] if oferta["descricao"] else [], "dano": oferta["dano"], "por": {papel: oferta["dano"]}})


def trocar_arma(id_: str) -> dict:
    with _trava:
        b = ler(id_)
        a = arma_melhor(b)
        if not a:
            raise Recusado(t("Você já está com a melhor base comum deste ato"))
        antes, b["base"] = b["base"], a["base"]
        return _anotar(b, {"tipo": "arma", "nome": a["pt"], "base": a["base"], "antes": antes, "desde": a["desde"], "efeitos": [], "dano": a["dano"], "vida": a["vida"], "por": a["por"]})


def desfazer(id_: str) -> dict:
    """Tira a última escolha do ato: as outras foram medidas antes dela e continuam valendo."""
    with _trava:
        b = ler(id_)
        if not b["escolhas"] or b["escolhas"][-1]["ato"] != b["ato"]:
            raise Recusado(t("Não há escolha neste ato para desfazer"))
        _reverter(b)
        _salvar(b)
    return ver(id_)


def tirar_suporte(id_: str, papel: str, gema: str) -> dict:
    """Desencaixa um suporte. O que foi encaixado neste ato some da lista; o de um ato anterior fica no histórico."""
    with _trava:
        b = ler(id_)
        if gema not in _ligados(b, papel):
            raise Recusado(t("Este suporte não está nesta skill"))
        i = max(n for n, e in enumerate(b["escolhas"]) if e["tipo"] in ("suporte", "skill") and gema in (e.get("gema"), *e.get("levou", [])))
        e = b["escolhas"][i]
        if e["tipo"] == "suporte" and e["papel"] == papel and e["ato"] == b["ato"] and not e.get("sai"):
            b["escolhas"].pop(i)
            _salvar(b)
            return ver(id_)
        nome = _gemas()[gema]["name"]
        return _anotar(b, {"tipo": "tirou", "papel": papel, "gema": gema, "nome": traducao.gema(nome), "em": b["skills"][papel]["pt"],
                           "icone": traducao.icone_da_gema(nome), "efeitos": [], "dano": 0, "vida": 0, "por": {}})


def trocar_skill(id_: str, papel: str, skill: str) -> dict:
    """Outra skill no lugar desta. Arma e passivas ficam; os suportes dela saem, porque são medidos para cada skill."""
    with _trava:
        b = ler(id_)
        nova_ = next((s for s in skills(b["classe"], b["arma"]) if s["id"] == skill), None)
        if not nova_:
            raise Recusado(t("Essa skill não se usa com essa arma"))
        antes, outro = b["skills"][papel], "chefe" if papel == "mapa" else "mapa"
        if antes["id"] == skill:
            raise Recusado(t("Esta já é a skill"))
        for n in range(b["ato"]):
            if foto(id_, n).is_file():
                b.setdefault("papeis_do_ato", {}).setdefault(str(n), _papeis_da_foto(b, n))
        for e in b["escolhas"]:
            if e.get("papel") == papel:
                e.setdefault("em", antes["pt"])
        # Era a mesma nos dois papéis, guardada em "mapa": a que fica leva os suportes
        herda = outro if papel == "mapa" and b["skills"][outro]["id"] == antes["id"] else None
        levou = _ligados(b, papel) if herda else []
        b["skills"][papel] = {k: nova_[k] for k in antes if k in nova_}
        if not _ativas(b):
            raise Recusado(t("{0} só libera no nível {1}, e a outra skill também ainda não liberou", nova_["pt"], nova_["desde"]))
        return _anotar(b, {"tipo": "skill", "papel": papel, "antes": antes, "herda": herda, "levou": levou, "nome": nova_["pt"], "no_lugar": antes["pt"],
                           "em": nova_["pt"], "icone": nova_["icone"], "efeitos": [], "dano": 0, "vida": 0, "por": {}})


# ---- a aula ---------------------------------------------------------------
_guardado: dict[tuple, object] = {}


def _uma_vez(nome: str, p: Path, fazer):
    """Mesma build, mesma resposta: só mede de novo quando o arquivo muda."""
    chave = (nome, idioma.atual(), p.name, p.read_text(encoding="utf-8"))  # os textos da resposta seguem o idioma
    if chave not in _guardado:
        if len(_guardado) > 80:
            _guardado.clear()
        _guardado[chave] = fazer()
    return _guardado[chave]


def aula(id_: str, papel: str) -> dict:
    """Sobre a skill em si: medida sem as escolhas."""
    b = ler(id_)
    if papel not in b["skills"]:
        raise Recusado(t("Não conheço este papel"))
    p = xml_da(b, papel)
    return _uma_vez("aula", p, lambda: _aula(b["skills"][papel], p))


def _aula(skill: dict, p: Path) -> dict:
    tags = set(skill["tags"])
    textos = {k: t for k, t, _ in LINHAS}
    usadas = {k: t for k, t, so in LINHAS if so is None or so in tags}
    tipos = {t: (textos["soma_" + t], textos[t]) for t in TIPOS} if "attack" in tags else {}
    r = _lua(p, lambda g, t: g.cr_aula(t(usadas), t({k: t(list(v)) for k, v in tipos.items()})))
    return montar_aula(tags, r["linhas"] or {}, r["com"] or {}, r["partes"])


def montar_aula(tags: set[str], linhas: dict, com: dict, partes: dict) -> dict:
    total = partes["total"]
    hits = {"fisico": "Physical", "fogo": "Fire", "gelo": "Cold", "raio": "Lightning", "caos": "Chaos"}
    batida = {k: partes["tipos"].get(v, 0) for k, v in hits.items()}
    soma = sum(batida.values())
    maior = max(batida, key=batida.get) if soma else None
    nomes = {"veneno": "Veneno", "queima": "Queimadura", "sangra": "Sangramento"}
    fatias = [("Golpe", partes["golpe"])] + [(nomes[k], partes[k]) for k in nomes]
    fatias.append(("Dano contínuo", partes["dot"] - sum(partes[k] for k in nomes)))
    fatias = sorted(((n, 100 * v / total) for n, v in fatias if total and v / total >= 0.01), key=lambda x: -x[1])
    principal = fatias[0][0] if fatias else None

    if not total:
        placa, porque = t("Sem dano medido"), t("O PoB2 não calcula o dano desta skill sozinha. Dá para usar na build, mas sem número para comparar os passos.")
    elif principal == "Veneno":
        placa = t("O veneno mata")
        porque = t("A maior parte do dano vem do veneno que o golpe deixa no alvo. Golpe mais forte põe veneno mais forte.")
        if partes["venenos"] <= 1 < partes["pilha"]:
            porque += t(" O alvo só segura um veneno por vez, então bater mais rápido quase não aumenta o veneno.")
    elif principal == "Queimadura":
        placa, porque = t("A queimadura mata"), t("O golpe põe fogo no alvo, e a queimadura faz a maior parte do dano. Golpe de fogo mais forte queima mais.")
    elif principal == "Sangramento":
        placa, porque = t("O sangramento mata"), t("O golpe abre a ferida, e o sangramento faz a maior parte do dano. Ele nasce do dano físico do golpe.")
    elif principal == "Dano contínuo":
        placa, porque = t("O tempo mata"), t("O dano vem aos poucos, enquanto o alvo fica dentro do efeito. Crítico não ajuda.")
    else:
        placa = t({"fisico": "O golpe físico mata", "fogo": "O fogo mata", "gelo": "O gelo mata", "raio": "O raio mata", "caos": "O caos mata"}.get(maior, "O golpe mata"))
        porque = t("O dano vem do próprio golpe, e {0} dele é {1}.", _n(100 * batida[maior] / soma), t(NOME_DO_TIPO[maior])) if maior else t("O dano vem do próprio golpe.")

    cresce = sorted(([k, t(PT[k]), v] for k, v in linhas.items() if v >= 1), key=lambda x: -x[2])
    # Zero que é do jogo (não há o que aumentar) separado de zero que é falha do PoB2 (a skill é do tipo, e a conta ignora)
    cego = [t(PT[k]) for k, tag in (("corpo", "melee"), ("projetil", "projectile"), ("armadilha", "trap"), ("ameaca", "hazard"), ("area", "area"))
            if tag in tags and total and abs(linhas.get(k, 0)) < 0.05]
    engana = []  # [linha, explicação, tem conserto]
    if total:
        for tipo in TIPOS:
            if abs(linhas.get(tipo, 0)) < 0.05 and not batida[tipo]:
                depois = com.get(tipo, 0)
                engana.append([f"{t(PT[tipo])}: 0%", t("O golpe desta skill não tem dano {0}, então não há o que aumentar.", t(NOME_DO_TIPO[tipo]))
                               + (t(" Com um pouco dele na arma, passa a render {0}.", _n(depois)) if depois >= 1 else ""), depois >= 1])
        if "attack" in tags and partes["chance_veneno"] < 1:
            engana.append([f"{t(PT['veneno'])}: 0%", t("Esta skill não envenena sozinha. Só ajuda depois de ter chance de envenenar."), False])
        if partes["veneno"] > 0 and abs(linhas.get("duracao", 0)) < 0.5:
            engana.append([f"{t(PT['duracao'])}: {_n(linhas.get('duracao', 0))}", t("Batendo sem parar, o próximo golpe já põe outro veneno no lugar. Só ajuda se você bate e sai."), False])
        if partes["chance_veneno"] >= 100 and abs(linhas.get("envenena", 0)) < 0.5:
            engana.append([f"{t(PT['envenena'])}: 0%", t("Esta skill já envenena em todo golpe que acerta."), False])
        for k, nota in (("critico", t("O crítico sai em {0} dos golpes, então o aumento aparece pouco.", _n(partes["critico"]))), ("chance", t("Falta dano crítico para a chance valer a pena."))):
            if 0.05 <= linhas.get(k, 0) < 4:
                engana.append([t("{0}: só {1}", t(PT[k]), _n(linhas[k])), nota, False])
    engana.sort(key=lambda x: not x[2])  # primeiro o que tem conserto
    fatias = [(t(n), v) for n, v in fatias]
    return {"placa": placa, "porque": porque, "partes": fatias, "cresce": [x[1:] for x in cresce[:8]], "engana": [x[:2] for x in engana[:5]], "cego": cego,
            "dano": total, "pecas": [x[1] for x in cresce if x[0] in DE_PECA][:4]}


def _n(v: float) -> str:
    texto = f"{v:.{0 if abs(v) >= 10 else 1}f}%"
    return texto if idioma.atual() == "en" else texto.replace(".", ",")


# ---- o roteiro do ato --------------------------------------------------------
def arma_melhor(b: dict) -> dict | None:
    """A troca de arma do ato: a melhor base comum do nível em que ele termina, contra a que está na mão."""
    nova_ = _arma(b["arma"], b["nivel"]) if b["arma"] != "Magia" else None
    if not nova_ or nova_["base"] == b["base"]:
        return None
    g = _lua(xml_da(b), lambda g, t: g.cr_arma(_texto_da_arma(nova_["base"])))
    if not g or g["dano"] < 0.5:
        return None
    return {**nova_, "pt": traducao.nome_da_base(nova_["base"]), "dano": g["dano"], "vida": g["vida"], "por": _por_papel(b, g["por"])}


def passos(id_: str) -> dict:
    """O que fazer neste ato: a skill que libera, a arma, o que pegar na campanha e as passivas, medidas agora."""
    b = ler(id_)
    p = xml_da(b)
    r = _uma_vez("passos", p, lambda: _passos(b, p))
    a, pontos = _ato(b["ato"]), _pontos(b)
    return {**r, "pontos": pontos, "opcoes": opcoes([n for n in r["nos"] if not n.get("asc") and n["pontos"] <= pontos["livres"]], p), "nos": None,
            "asc": _com_caminho(sorted((n for n in r["nos"] if n.get("asc")), key=lambda n: -_nota(n)))[:6],
            "liberam": [{"papel": papel, **s} for papel, s in b["skills"].items() if (a["de"] if a["ato"] > b["comecou_no"] else 0) < s["desde"] <= a["nivel"]],
            "esperam": [{"papel": papel, **s} for papel, s in b["skills"].items() if s["desde"] > b["nivel"]],
            "pegar": _pegar(b["ato"])}


def _passos(b: dict, p: Path) -> dict:
    nos = [arvore.em_portugues(n) for n in _lista(_lua(p, lambda g, t: g.cr_passos(ALCANCE)))]
    for n in nos:
        n["por"] = _por_papel(b, n["por"])
    return {"nos": nos, "arma": arma_melhor(b)}


def _nota(n: dict) -> float:
    return (n["dano"] + n["vida"]) / n["pontos"]


def opcoes(nos: list[dict], p: Path | None = None) -> list[dict]:
    """Direções diferentes, e não três vezes a mesma: a que rende mais por ponto, a melhor para cada skill e a que faz
    aguentar mais. `nos` só com o que cabe nos pontos do ato."""
    bons = [n for n in nos if n["dano"] + n["vida"] > 0.05]
    if not bons:
        return []
    saida = [{**max(bons, key=_nota), "rotulo": t("Rende mais por ponto")}]
    papeis = list(saida[0]["por"])
    direcoes = [(t("Mais dano no chefe" if papel == "chefe" else "Mais dano no mapa") if len(papeis) > 1 else t("Outro caminho para o dano"),
                 lambda n, papel=papel: n["por"].get(papel, 0)) for papel in reversed(papeis)]
    usados = set(saida[0]["caminho"])
    for rotulo, medida in [*direcoes, (t("Para aguentar mais"), lambda n: n["vida"])]:
        resto = [n for n in nos if medida(n) > 0.5 and n["id"] not in {x["id"] for x in saida}]
        novos = [n for n in resto if len(usados & set(n["caminho"])) <= len(n["caminho"]) / 2]  # outro corredor
        if novos:
            melhor = max(novos, key=lambda n: medida(n) / n["pontos"])
            saida.append({**melhor, "rotulo": rotulo})
            usados |= set(melhor["caminho"])
    if p:
        sos = _lista(_lua(p, lambda g, t: g.cr_sozinhos(t([n["id"] for n in saida]))))
        for n, so in zip(saida, sos, strict=True):
            n["so"] = so
    return _com_caminho(saida)


def _com_caminho(nos: list[dict]) -> list[dict]:
    pt = arvore._pt()
    return [{**n, "passa": [{"nome": (pt.get(str(i)) or {}).get("n") or t("Ponto de atributo"), "efeitos": (pt.get(str(i)) or {}).get("s") or []}
                            for i in n["caminho"]]} for n in nos]


def _ligados(b: dict, papel: str) -> list[str]:
    """As gemas de suporte da skill agora, depois das trocas."""
    ligados: list[str] = []
    for e in b["escolhas"]:
        if e["tipo"] == "suporte" and e["papel"] == papel:
            if e.get("sai") in ligados:
                ligados[ligados.index(e["sai"])] = e["gema"]
            else:
                ligados.append(e["gema"])
        elif e["tipo"] == "tirou" and e["papel"] == papel and e["gema"] in ligados:
            ligados.remove(e["gema"])
        elif e["tipo"] == "skill" and papel in (e["papel"], e["herda"]):
            ligados = list(e["levou"]) if papel == e["herda"] else []
    return ligados


def _suporte(s: dict, b: dict) -> dict:
    sai = s.get("sai")
    return {**s, "sai": sai, "no_lugar": traducao.gema(_gemas()[sai]["name"]) if sai else None, "pt": traducao.gema(s["nome"]), "icone": traducao.icone_da_gema(s["nome"]), "novo": s["desde"] > _ato(b["ato"])["de"],
            "descricao": traducao.descricao_da_gema(s["nome"])}


def suportes(id_: str) -> dict[str, list[dict]]:
    """Por papel, os suportes que mais rendem agora. `novo`: só liberou neste ato."""
    b = ler(id_)
    p, a = xml_da(b), _ato(b["ato"])

    def familia(nome: str) -> str:
        return re.sub(r" (I|II|III|IV|V)$", "", nome)

    def fazer() -> dict:
        saida = {}
        for gi, papel in enumerate(_ativas(b), 1):
            tem = set()
            boas = []
            for s in _lista(_lua(p, lambda g, t, gi=gi: g.cr_suportes(gi, b["nivel"], t(LIBERA_SUPORTE)), suja=True)):
                if familia(s["nome"]) not in tem and len(boas) < 5:
                    tem.add(familia(s["nome"]))
                    boas.append(_suporte(s, b))
            saida[papel] = boas
        return saida
    return _uma_vez(f"suportes {a['de']}", p, fazer)


def ascendencias(id_: str) -> list[dict]:
    b = ler(id_)
    c = _classe(b["classe"])
    p = xml_da({**b, "asc": None, "escolhas": [e for e in b["escolhas"] if not e.get("asc")]} | {"id": f"{id_}-asc"})

    def fazer() -> list[dict]:
        lista = _lista(_lua(p, lambda g, t: g.cr_ascendencias(), suja=True))
        for a in lista:
            a["pt"] = next((x["pt"] for x in c["asc"] if x["nome"] == a["nome"]), a["nome"])
            nos = [arvore.em_portugues(n) for n in _lista(a["nos"])]
            for n in nos:
                n["por"] = _por_papel(b, n["por"])
            a["medidos"] = len(nos)
            a["nos"] = sorted((n for n in nos if n["dano"] > 0.5 or n["vida"] > 0.5), key=lambda n: -(n["dano"] + n["vida"]))[:4]
        return sorted(lista, key=lambda a: -sum(n["dano"] + n["vida"] for n in a["nos"]))
    return _uma_vez("asc", p, fazer)


def para_o_pob(id_: str) -> str:
    """Um arquivo novo na pasta do PoB2. Nunca por cima de um que já existe."""
    b = ler(id_)
    if not config.PASTA_BUILDS.is_dir():
        raise Recusado(t("Não achei a pasta de builds do PoB2"))
    nome = re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", b["nome"])).strip(" .") or "Minha build"
    texto = xml_da(b).read_text(encoding="utf-8")
    for n in range(1, 100):
        destino = config.PASTA_BUILDS / (f"{nome}.xml" if n == 1 else f"{nome} {n}.xml")
        try:
            with destino.open("x", encoding="utf-8") as f:
                f.write(texto)
            return destino.name
        except FileExistsError:
            continue
    raise Recusado(t("Já há muitas builds com este nome"))
