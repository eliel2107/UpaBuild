"""Motor de cálculo do Path of Building 2, rodando sem interface dentro do backend.

Usa o código original do PoB2 (MIT, em motor/pob2, baixado do GitHub na tag v0.26.0) com
LuaJIT via `lupa`. Nada do PoB2 é alterado; os ajustes
são só os do código abaixo e os de motor/shim. O motor vive numa thread só dele, porque o estado
do Lua não pode ser usado por duas threads ao mesmo tempo.
"""
from __future__ import annotations

import gc
import json
import os
import queue
import threading
import zlib
from concurrent.futures import Future
from pathlib import Path

from . import config

PASTA_POB = config.RAIZ / "motor" / "pob2"
PASTA_SHIM = config.RAIZ / "motor" / "shim"

OCIOSO = 180  # segundos sem uso até soltar o motor da memória

# Números que o painel compara antes e depois de uma troca.
CHAVES = [
    "Life", "EnergyShield", "Mana", "Spirit", "SpiritUnreserved",
    "FireResist", "ColdResist", "LightningResist", "ChaosResist",
    "Str", "Dex", "Int", "Armour", "Evasion",
    "CombinedDPS", "TotalDPS", "TotalEHP", "EffectiveMovementSpeedMod",
    "PhysicalMaximumHitTaken", "FireMaximumHitTaken", "ColdMaximumHitTaken",
    "LightningMaximumHitTaken", "ChaosMaximumHitTaken",
]

_LUA_INICIAL = r"""
arg = {}
function loadfile(name, ...)
  local f = io.open(name, "rb")
  if not f then return nil, "cannot open "..tostring(name) end
  local src = f:read("*a"); f:close()
  if src:sub(1,2) == "#@" then src = "--" .. src:sub(3) end
  return loadstring(src, "@"..name)
end
function dofile(name)
  local fn, err = loadfile(name)
  if not fn then error(err, 2) end
  return fn()
end
dofile("HeadlessWrapper.lua")
Inflate = function(d) return py_inflate(d) end
Deflate = function(d) return py_deflate(d) end

local function escolher(out)
  local t = {}
  for _, k in ipairs(CC_CHAVES) do
    local v = out[k]
    if type(v) == "number" then t[k] = v end
  end
  return t
end

function cc_carregar(xml, nome)
  loadBuildFromXML(xml, nome)
  return escolher(build.calcsTab.mainOutput)
end

function cc_sem_item(slot)
  local calcFunc = build.calcsTab:GetMiscCalculator()
  return escolher(calcFunc({ repSlotName = slot, repItem = nil }))
end

-- ---- Árvore de passivas ----------------------------------------------
local cc_json = require("dkjson")

local function cc_serve(n, asc)
  return n.type ~= "OnlyImage" and n.x and n.y and (not n.ascendancyName or n.ascendancyName == asc)
end

local function cc_pontos()
  local usados, ascUsados, _, _, s1, s2, s3 = build.spec:CountAllocNodes()
  -- Um ponto de set de armas vale para um nó em cada set: só o set mais cheio gasta ponto (regra do PoB2)
  usados = usados - ((s1 + s2 + s3) - math.max(s1, s2, s3))
  local nivel = build.characterLevel or 1
  local missoes = 0
  for _, ato in ipairs(build.acts or {}) do
    if nivel >= ato.level then missoes = ato.questPoints end
  end
  local extra = build.calcsTab.mainOutput and build.calcsTab.mainOutput.ExtraPoints or 0
  return { usados = usados, asc_usados = ascUsados, nivel = nivel, por_nivel = nivel - 1, missoes = missoes + extra }
end

function cc_arvore()
  local spec = build.spec
  local tree = spec.tree
  local asc = spec.curAscendClassName
  local nos, elos, visto = {}, {}, {}
  for id, n in pairs(spec.nodes) do
    if cc_serve(n, asc) then
      nos[#nos + 1] = {
        id = id, x = math.floor(n.x), y = math.floor(n.y), n = n.dn or "", t = n.type,
        a = n.alloc and 1 or 0, i = n.icon, asc = n.ascendancyName and 1 or 0,
        d = (not n.alloc and n.pathDist and n.pathDist < 99) and n.pathDist or 0,
        w = (n.alloc and (n.allocMode or 0) > 0) and n.allocMode or nil,
      }
      if n.nodeOverlay then  -- nós de ascendência têm moldura e tamanho próprios
        local ov = n.nodeOverlay
        nos[#nos].mo = { alloc = ov.alloc, unalloc = ov.unalloc, path = ov.path }
        local ts = n.targetSize or {}
        nos[#nos].ts = { ts.width or 0, ts.overlay and ts.overlay.width or ts.width or 0 }
      end
      for _, c in pairs(n.connections or {}) do
        local o = spec.nodes[c.id]
        local chave = id < c.id and (id .. "-" .. c.id) or (c.id .. "-" .. id)
        if o and o ~= n and not visto[chave] and cc_serve(o, asc) and n.ascendancyName == o.ascendancyName
           and n.classesStart == nil and o.classesStart == nil then
          visto[chave] = true
          local elo = { id, c.id }
          local orbita = c.orbit or 0
          local r = tree.orbitRadii[math.abs(orbita) + 1]
          if orbita ~= 0 and r then
            r = r * (tree.scaleImage or 1)
            local dx, dy = o.x - n.x, o.y - n.y
            local dist = math.sqrt(dx * dx + dy * dy)
            if dist > 0 and dist < r * 2 then
              local perp = math.sqrt(r * r - dist * dist / 4) * (orbita > 0 and 1 or -1)
              elo[3] = math.floor(n.x + dx / 2 + perp * (dy / dist))
              elo[4] = math.floor(n.y + dy / 2 - perp * (dx / dist))
            end
          elseif n.g == o.g and n.o == o.o and n.group then
            elo[3] = math.floor(n.group.x * (tree.scaleImage or 1))
            elo[4] = math.floor(n.group.y * (tree.scaleImage or 1))
          end
          elos[#elos + 1] = elo
        end
      end
    end
  end
  return cc_json.encode({ nos = nos, elos = elos, classe = spec.curClassName, ascensao = asc, pontos = cc_pontos() })
end

-- Arte da árvore: onde cada ícone e moldura fica dentro das folhas de imagem do PoB2.
function cc_arte()
  local spec = build.spec
  local tree = spec.tree
  local onde = {}
  for arquivo, info in pairs(tree.spriteCoords or {}) do
    for nome, c in pairs(info) do onde[nome] = { arquivo, c.x, c.y, c.w, c.h } end
  end
  local sprites, molduras, tam, enfeites = {}, {}, {}, {}
  local function usar(nome) if nome and onde[nome] then sprites[nome] = onde[nome] end end
  for tipo, ov in pairs(tree.nodeOverlay) do
    molduras[tipo] = { alloc = ov.alloc, unalloc = ov.unalloc, path = ov.path }
    usar(ov.alloc); usar(ov.unalloc); usar(ov.path)
  end
  local asc = spec.curAscendClassName
  for _, n in pairs(spec.nodes) do
    if n.type == "OnlyImage" then
      if n.activeEffectImage and onde[n.activeEffectImage] and n.x and not n.ascendancyName then
        usar(n.activeEffectImage)
        enfeites[#enfeites + 1] = { math.floor(n.x), math.floor(n.y), n.activeEffectImage, n.targetSize and n.targetSize.width or 380 }
      end
    elseif cc_serve(n, asc) then
      usar(n.icon)
      if n.nodeOverlay then usar(n.nodeOverlay.alloc); usar(n.nodeOverlay.unalloc); usar(n.nodeOverlay.path) end
      if not tam[n.type] and n.targetSize then
        tam[n.type] = { n.targetSize.width or 0, n.targetSize.overlay and n.targetSize.overlay.width or 0 }
      end
    end
  end
  local classe
  local c = tree.classes[spec.curClassId]
  if c and c.background then
    local img = c.background.image
    if spec.curAscendClassId ~= 0 and c.classes[spec.curAscendClassId] and c.classes[spec.curAscendClassId].background then
      img = c.classes[spec.curAscendClassId].background.image
    end
    usar(img); usar("BGTree"); usar("BGTreeActive")
    local inicio = spec.nodes[c.startNodeId]
    local x, y = c.background.x * tree.scaleImage, c.background.y * tree.scaleImage
    classe = {
      img = img, x = x, y = y, w = c.background.width, h = c.background.height,
      centro = c.background.bg and c.background.bg.width or 2000,
      angulo = inicio and (math.pi / 2 + math.atan2(inicio.y - y, inicio.x - x)) or 0,
    }
  end
  usar("Background2")
  local ascensao
  local ma = asc and tree.ascendNameMap and tree.ascendNameMap[asc]
  local fa = ma and ma.ascendClass and ma.ascendClass.background
  if fa and fa.image and onde[fa.image] then
    usar(fa.image)
    ascensao = { img = fa.image, x = fa.x, y = fa.y, w = fa.width, h = fa.height }
  end
  -- Galeria do fundo do app: a arte de todas as classes e ascendências
  local galeria = {}
  local ids = {}
  for id in pairs(tree.classes) do ids[#ids + 1] = id end
  table.sort(ids)
  for _, id in ipairs(ids) do
    local cl = tree.classes[id]
    if cl.background and onde[cl.background.image] then
      usar(cl.background.image)
      galeria[#galeria + 1] = { classe = cl.name, nome = cl.name, img = cl.background.image, atual = (id == spec.curClassId and spec.curAscendClassId == 0) or nil }
    end
    for aid = 1, 8 do
      local a = cl.classes and cl.classes[aid]
      if a and a.background and onde[a.background.image] then
        usar(a.background.image)
        galeria[#galeria + 1] = { classe = cl.name, nome = a.name, img = a.background.image, atual = (id == spec.curClassId and aid == spec.curAscendClassId) or nil }
      end
    end
  end
  return cc_json.encode({ versao = tree.treeVersion, sprites = sprites, molduras = molduras, tam = tam, enfeites = enfeites, classe = classe, ascensao = ascensao, galeria = galeria })
end

local function cc_ganho(saida, ref, chave)
  local a, b = ref[chave] or 0, saida[chave] or 0
  if a == 0 then return 0 end
  return 100 * (b - a) / a
end

local function cc_medir(no, calcFunc, ref)
  local soma, ids = {}, {}
  for i = #no.path, 1, -1 do
    local pn = no.path[i]
    if not pn.alloc then soma[pn] = true; ids[#ids + 1] = pn.id end
  end
  local saida = calcFunc({ addNodes = soma })
  return {
    id = no.id, nome = no.dn or "", tipo = no.type, efeitos = no.sd or {},
    pontos = #ids, caminho = ids,
    dano = cc_ganho(saida, ref, "CombinedDPS"), defesa = cc_ganho(saida, ref, "TotalEHP"),
  }
end

-- Os notáveis a até `alcance` pontos, cada um medido com o caminho até ele.
function cc_proximos(alcance)
  local spec = build.spec
  local calcFunc, ref = build.calcsTab:GetMiscCalculator()
  local lista = {}
  for _, n in pairs(spec.nodes) do
    if not n.alloc and n.type == "Notable" and not n.ascendancyName and n.path
       and n.pathDist and n.pathDist >= 1 and n.pathDist <= alcance then
      local ok, r = pcall(cc_medir, n, calcFunc, ref)
      if ok and r.pontos > 0 then lista[#lista + 1] = r end
    end
  end
  return cc_json.encode(lista)
end

-- Pontos de ascendência ainda não alocados, a até `alcance` pontos, com o ganho medido
function cc_proximos_asc(alcance)
  local spec = build.spec
  local asc = spec.curAscendClassName
  local calcFunc, ref = build.calcsTab:GetMiscCalculator()
  local lista = {}
  for _, n in pairs(spec.nodes) do
    if asc and n.ascendancyName == asc and not n.alloc and n.type ~= "AscendClassStart" and n.path
       and n.pathDist and n.pathDist >= 1 and n.pathDist <= alcance then
      local ok, r = pcall(cc_medir, n, calcFunc, ref)
      if ok and r.pontos > 0 then lista[#lista + 1] = r end
    end
  end
  return cc_json.encode(lista)
end

function cc_no(id)
  local n = build.spec.nodes[id]
  if not n then return nil end
  local calcFunc, ref = build.calcsTab:GetMiscCalculator()
  if n.alloc or not n.path or not n.pathDist or n.pathDist > 40 then
    return cc_json.encode({ id = id, nome = n.dn or "", tipo = n.type, efeitos = n.sd or {},
                            pontos = 0, caminho = {}, dano = 0, defesa = 0, alocado = n.alloc and true or false })
  end
  return cc_json.encode(cc_medir(n, calcFunc, ref))
end

-- ---- Gemas de skill: quanto rende subir um nível de cada uma ----------
local function cc_recalcular()
  build.buildFlag = true
  runCallback("OnFrame")
  return build.calcsTab.mainOutput
end

function cc_skills()
  local tab = build.skillsTab
  local principal = build.mainSocketGroup
  local nivelChar = build.characterLevel or 1
  local ref = cc_recalcular()
  local refDano, refVida = ref.CombinedDPS or 0, ref.TotalEHP or 0
  local lista = {}
  for gi, grupo in ipairs(tab.socketGroupList) do
    if grupo.enabled ~= false then
      local proprio = 0
      if gi ~= principal then
        build.mainSocketGroup = gi
        proprio = cc_recalcular().CombinedDPS or 0
        build.mainSocketGroup = principal
      else
        proprio = refDano
      end
      for _, gema in ipairs(grupo.gemList) do
        local ef = gema.gemData and gema.gemData.grantedEffect or gema.grantedEffect
        if ef and not ef.support and gema.enabled ~= false and gema.level then
          local nivel = gema.level
          local prox = ef.levels and ef.levels[nivel + 1]
          local r = {
            grupo = gi, nome = gema.nameSpec or ef.name or "", nivel = nivel, principal = gi == principal, dano = proprio,
            tem_dano = proprio > 0, maximo = prox == nil,
            pede_nivel = prox and prox.levelRequirement or nil,
          }
          if prox then
            gema.level = nivel + 1
            tab:ProcessSocketGroup(grupo)
            local s = cc_recalcular()
            r.dano_principal = refDano > 0 and 100 * ((s.CombinedDPS or 0) - refDano) / refDano or 0
            r.vida = refVida > 0 and 100 * ((s.TotalEHP or 0) - refVida) / refVida or 0
            r.spirit = (s.SpiritUnreserved or 0) - (ref.SpiritUnreserved or 0)
            r.mana = (s.ManaUnreserved or 0) - (ref.ManaUnreserved or 0)
            if gi ~= principal and proprio > 0 then
              build.mainSocketGroup = gi
              local sp = cc_recalcular()
              r.dano_proprio = 100 * ((sp.CombinedDPS or 0) - proprio) / proprio
              build.mainSocketGroup = principal
            end
            gema.level = nivel
            tab:ProcessSocketGroup(grupo)
          end
          r.pode = prox ~= nil and (r.pede_nivel or 0) <= nivelChar
          lista[#lista + 1] = r
        end
      end
    end
  end
  build.mainSocketGroup = principal
  cc_recalcular()
  return cc_json.encode({ nivel = nivelChar, skills = lista })
end

-- ---- Um item de teste no slot: dano de cada skill antes e depois ----
function cc_item_por_skill(slot, texto)
  local item = new("Item"):Item(texto)
  if not item.base then return cc_json.encode({}) end
  local tab = build.skillsTab
  local principal = build.mainSocketGroup
  local lista = {}
  for gi, grupo in ipairs(tab.socketGroupList) do
    if grupo.enabled ~= false then
      local nome
      for _, gema in ipairs(grupo.gemList) do
        local ef = gema.gemData and gema.gemData.grantedEffect or gema.grantedEffect
        if ef and not ef.support and gema.enabled ~= false then nome = gema.nameSpec or ef.name break end
      end
      if nome and nome ~= "" then
        build.mainSocketGroup = gi
        local antes = cc_recalcular().CombinedDPS or 0
        if antes > 0 then
          local calcFunc = build.calcsTab:GetMiscCalculator()
          local ok, s = pcall(calcFunc, { repSlotName = slot, repItem = item })
          if ok and s then
            lista[#lista + 1] = { grupo = gi, nome = nome, principal = gi == principal, antes = antes, depois = s.CombinedDPS or 0 }
          end
        end
      end
    end
  end
  build.mainSocketGroup = principal
  cc_recalcular()
  return cc_json.encode(lista)
end

-- ---- Suportes recomendados: cada gema de suporte que serve na skill, testada no lugar de mais um encaixe ----
function cc_suportes(gi)
  local tab = build.skillsTab
  local grupo = tab.socketGroupList[gi]
  if not grupo then return cc_json.encode({ dano = 0, suportes = {}, testados = 0 }) end
  local principal = build.mainSocketGroup
  build.mainSocketGroup = gi
  local base = cc_recalcular().CombinedDPS or 0
  local ativos = grupo.displaySkillList or {}
  local tem = {}
  for _, g in ipairs(grupo.gemList) do if g.gemId then tem[g.gemId] = true end end
  local nivel = build.characterLevel or 1
  local lista, testados = {}, 0
  if base > 0 and #ativos > 0 then
    for gemId, gd in pairs(build.data.gems) do
      local ef = gd.grantedEffect
      if ef and ef.support and not ef.fromItem and not ef.fromTree and not ef.legacy and not tem[gemId] then
        local serve = false
        for _, as in ipairs(ativos) do
          if calcLib.canGrantedEffectSupportActiveSkill(ef, as) then serve = true break end
        end
        if serve then
          testados = testados + 1
          local inst = { nameSpec = gd.name, gemId = gemId, skillId = gd.grantedEffectId, level = 1, quality = 0, enabled = true,
                         enableGlobal1 = true, enableGlobal2 = false, count = 1, statSet = { index = 1 }, statSetCalcs = { index = 1 } }
          table.insert(grupo.gemList, inst)
          local ok, s = pcall(function() tab:ProcessSocketGroup(grupo) return cc_recalcular() end)
          table.remove(grupo.gemList)
          if ok then
            local d = s.CombinedDPS or 0
            if d > base * 1.002 then
              local req = ef.levels and ef.levels[1] and ef.levels[1].levelRequirement or 1
              lista[#lista + 1] = { nome = gd.name, ganho = 100 * (d - base) / base, pede_nivel = req, pode = req <= nivel,
                                    linhagem = ef.isLineage and true or nil }
            end
          end
        end
      end
    end
  end
  tab:ProcessSocketGroup(grupo)
  build.mainSocketGroup = principal
  cc_recalcular()
  table.sort(lista, function(a, b) return a.ganho > b.ganho end)
  local topo = {}
  for i = 1, math.min(24, #lista) do topo[i] = lista[i] end
  return cc_json.encode({ dano = base, suportes = topo, testados = testados, melhoram = #lista })
end

-- ---- Importar personagem da conta (mesmas funções da aba Import/Export do PoB2) ----
function cc_importar(json, xmlExistente, nome)
  if xmlExistente then
    loadBuildFromXML(xmlExistente, nome)
  else
    newBuild()
  end
  local dados = cc_json.decode(json)
  build.importTab:ImportItemsAndSkills(dados)
  build.importTab:ImportPassiveTreeAndJewels(dados)
  cc_recalcular()
  if not xmlExistente then
    -- build nova: a skill principal passa a ser a de maior dano
    local melhor, maior = build.mainSocketGroup or 1, -1
    for gi, grupo in ipairs(build.skillsTab.socketGroupList) do
      if grupo.enabled ~= false then
        build.mainSocketGroup = gi
        local d = cc_recalcular().CombinedDPS or 0
        if d > maior then melhor, maior = gi, d end
      end
    end
    build.mainSocketGroup = melhor
    cc_recalcular()
  end
  return build:SaveDB(nome)
end

-- Bônus permanentes marcados pelo jogador: viram um bloco de mods próprio. As missões da lista do PoB2
-- ficam desligadas, para nenhum bônus contar duas vezes.
function cc_bonus(xml, nome, texto)
  loadBuildFromXML(xml, nome)
  local aba = build.configTab
  local conjunto = aba.configSets[aba.activeConfigSetId]
  for _, q in ipairs(data.questRewards) do
    if q.useConfig ~= false then
      conjunto.input["quest" .. q.Description .. q.Area .. q.Info] = q.Options and "None" or false
    end
  end
  local blocos = {}
  for _, b in ipairs(conjunto.customModsList or {}) do
    if b.title ~= "UpaBuild" then blocos[#blocos + 1] = b end
  end
  if texto ~= "" then blocos[#blocos + 1] = { title = "UpaBuild", enabled = true, text = texto } end
  conjunto.customModsList = blocos
  aba:BuildModList()
  cc_recalcular()
  return build:SaveDB(nome)
end

-- Esta linha de mod entra inteira nas contas do PoB2?
function cc_mod_lido(linha)
  local mods, sobra = modLib.parseMod(linha)
  return mods ~= nil and #mods > 0 and not (sobra and sobra:match("%S"))
end

-- Aloca na build carregada os nós que o jogador marcou no painel (com o caminho até eles).
function cc_alocar(ids)
  local spec = build.spec
  for _, id in ipairs(ids) do
    local n = spec.nodes[id]
    if n and not n.alloc and n.path then spec:AllocNode(n) end
  end
  spec:AddUndoState()
  build.buildFlag = true
  runCallback("OnFrame")
  return escolher(build.calcsTab.mainOutput)
end

-- ---- Sets de armas II e III: a build calculada com aquele set na mão (e os pontos de passiva dele) ----
-- Uma skill que vem da arma ou do ataque padrão de outro set não existe neste.
local function cc_grupo_do_set(grupo, set)
  if grupo.enabled == false then return false end
  local s = grupo.slot and grupo.slot:match("^Weapon") and build.itemsTab.slots[grupo.slot]
  return not (s and s.weaponSet and s.weaponSet ~= set)
end

-- Skill medida no set: a principal da build ou, se ela não dá dano com essa arma, a de maior dano
function cc_skill_do_set(set, slot, texto)
  local item = new("Item"):Item(texto)
  if not item.base then return nil end
  local tab = build.skillsTab
  local calcFunc = build.calcsTab:GetMiscCalculator()
  local function dano(gi)
    local ok, s = pcall(calcFunc, { repSlotName = slot, repItem = item, weaponSet = set, mainSocketGroup = gi })
    return ok and s.CombinedDPS or 0
  end
  local melhor, maior = build.mainSocketGroup, 0
  if cc_grupo_do_set(tab.socketGroupList[melhor] or {}, set) then maior = dano(melhor) end
  if maior <= 0 then
    for gi, grupo in ipairs(tab.socketGroupList) do
      if cc_grupo_do_set(grupo, set) then
        local d = dano(gi)
        if d > maior then melhor, maior = gi, d end
      end
    end
  end
  local nome = ""
  for _, gema in ipairs(tab.socketGroupList[melhor] and tab.socketGroupList[melhor].gemList or {}) do
    local ef = gema.gemData and gema.gemData.grantedEffect or gema.grantedEffect
    if ef and not ef.support then nome = gema.nameSpec or ef.name or "" break end
  end
  return melhor, nome
end

-- texto nil = a build como está, com o set na mão
function cc_no_set(set, grupo, slot, texto)
  local ov = { weaponSet = set, mainSocketGroup = grupo }
  if texto then
    ov.repSlotName, ov.repItem = slot, new("Item"):Item(texto)
    if not ov.repItem.base then return nil end
  end
  return escolher((build.calcsTab:GetMiscCalculator())(ov))
end

function cc_item_por_skill_no_set(set, slot, texto)
  local item = new("Item"):Item(texto)
  if not item.base then return cc_json.encode({}) end
  local calcFunc = build.calcsTab:GetMiscCalculator()
  local lista = {}
  for gi, grupo in ipairs(build.skillsTab.socketGroupList) do
    local nome
    if cc_grupo_do_set(grupo, set) then
      for _, gema in ipairs(grupo.gemList) do
        local ef = gema.gemData and gema.gemData.grantedEffect or gema.grantedEffect
        if ef and not ef.support and gema.enabled ~= false then nome = gema.nameSpec or ef.name break end
      end
    end
    if nome and nome ~= "" then
      local ok1, a = pcall(calcFunc, { weaponSet = set, mainSocketGroup = gi })
      local ok2, d = pcall(calcFunc, { weaponSet = set, mainSocketGroup = gi, repSlotName = slot, repItem = item })
      if ok1 and ok2 and ((a.CombinedDPS or 0) > 0 or (d.CombinedDPS or 0) > 0) then
        lista[#lista + 1] = { grupo = gi, nome = nome, principal = gi == build.mainSocketGroup, antes = a.CombinedDPS or 0, depois = d.CombinedDPS or 0 }
      end
    end
  end
  return cc_json.encode(lista)
end

function cc_trocar(slot, texto)
  local item = new("Item"):Item(texto)
  if not item.base then return nil, "base" end
  local calcFunc = build.calcsTab:GetMiscCalculator()
  local saida = escolher(calcFunc({ repSlotName = slot, repItem = item }))
  return saida, item.name or "", item.base.type or item.type or ""
end
"""


class MotorIndisponivel(RuntimeError):
    pass


class ItemInvalido(ValueError):
    pass


class Motor:
    def __init__(self) -> None:
        self._fila: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lua = None
        self._carregada: tuple[str, float] | None = None
        self._base: dict[str, float] = {}
        self._extras: dict[str, tuple[int, ...]] = {}  # nós marcados no painel, por build
        self._trava = threading.Lock()
        self.erro: str | None = None

    @staticmethod
    def instalado() -> bool:
        return (PASTA_POB / "src" / "HeadlessWrapper.lua").is_file()

    # --- thread do Lua ---------------------------------------------------
    def _iniciar_lua(self) -> None:
        from lupa.luajit21 import LuaRuntime

        os.chdir(PASTA_POB / "src")  # o PoB2 abre os próprios arquivos por caminho relativo
        lua = LuaRuntime(unpack_returned_tuples=True)
        shim = str(PASTA_SHIM).replace("\\", "/")
        lua.execute(
            f"package.path = '{shim}/?.lua;../runtime/lua/?.lua;../runtime/lua/?/init.lua;"
            "../runtime/lua/sha1/?.lua;./?.lua;' .. package.path"
        )
        g = lua.globals()
        g.py_deflate = lambda d, *_: zlib.compress(d.encode("latin1") if isinstance(d, str) else bytes(d))
        g.py_inflate = lambda d: zlib.decompress(d.encode("latin1") if isinstance(d, str) else bytes(d)).decode("latin1")
        g.CC_CHAVES = lua.table_from(CHAVES)
        g.print = lambda *a: None  # o PoB2 escreve muito no console ao subir
        lua.execute(_LUA_INICIAL)
        lua.execute("collectgarbage('collect') collectgarbage('setpause', 130)")  # limpa mais cedo: menos memória
        self._lua = lua

    def _laco(self) -> None:
        while True:
            try:
                funcao, futuro = self._fila.get(timeout=OCIOSO if self._lua else None)
            except queue.Empty:
                # Parado há um tempo: solta o PoB2, que ocupa centenas de MB. O próximo pedido o carrega de novo.
                self._lua = self._carregada = None
                gc.collect()
                continue
            if self._lua is None and self.erro is None:
                try:
                    self._iniciar_lua()
                except Exception as e:  # sem motor o painel continua com os números do XML
                    self.erro = f"{type(e).__name__}: {e}"
            if self._lua is None:
                futuro.set_exception(MotorIndisponivel(self.erro or "motor não iniciou"))
                continue
            try:
                futuro.set_result(funcao())
            except Exception as e:
                futuro.set_exception(e)

    def _executar(self, funcao, espera: float = 120):
        if not self.instalado():
            raise MotorIndisponivel("o código do PoB2 não está em motor/pob2")
        with self._trava:
            if self._thread is None:
                self._thread = threading.Thread(target=self._laco, daemon=True, name="motor-pob2")
                self._thread.start()
        futuro: Future = Future()
        self._fila.put((funcao, futuro))
        return futuro.result(timeout=espera)

    # --- operações (rodam dentro da thread do Lua) -----------------------
    def _garantir_build(self, caminho: Path) -> None:
        extras = self._extras.get(str(caminho), ())
        chave = (str(caminho), caminho.stat().st_mtime, extras)
        if self._carregada != chave:
            g = self._lua.globals()
            xml = caminho.read_text(encoding="utf-8")
            self._base = dict(g.cc_carregar(xml, caminho.stem).items())
            if extras:
                self._base = dict(g.cc_alocar(self._lua.table_from(list(extras))).items())
            self._carregada = chave

    def valor_dos_itens(self, caminho: Path, slots: list[str]) -> dict:
        """Para cada slot: os números da build sem o item daquele slot."""
        def tarefa():
            self._garantir_build(caminho)
            sem = {s: dict(self._lua.globals().cc_sem_item(s).items()) for s in slots}
            return {"base": dict(self._base), "sem_item": sem}
        return self._executar(tarefa)

    def trocar(self, caminho: Path, slot: str, texto_item: str) -> dict:
        def tarefa():
            self._garantir_build(caminho)
            resultado = self._lua.globals().cc_trocar(slot, texto_item)
            if not isinstance(resultado, tuple) or resultado[0] is None:
                raise ItemInvalido("Não reconheci a base do item. Copie com Ctrl+C dentro do jogo, com o mouse em cima da peça.")
            saida, nome, tipo = resultado
            return {"base": dict(self._base), "novo": dict(saida.items()), "nome": nome, "tipo": tipo}
        return self._executar(tarefa)


    def testar_itens(self, caminho: Path, slot: str, textos: list[str]) -> dict:
        """Calcula a build com cada item de teste no slot. Item que o PoB2 não lê volta como None."""
        def tarefa():
            self._garantir_build(caminho)
            trocar = self._lua.globals().cc_trocar
            saidas = []
            for texto in textos:
                try:
                    r = trocar(slot, texto)
                    saidas.append(dict(r[0].items()) if isinstance(r, tuple) and r[0] is not None else None)
                except Exception:
                    saidas.append(None)
            return {"base": dict(self._base), "testes": saidas}
        return self._executar(tarefa)


    # --- árvore de passivas ----------------------------------------------
    def marcas(self, caminho: Path) -> tuple[int, ...]:
        """Nós que o jogador marcou no painel para esta build (entram na chave das medições guardadas)."""
        return self._extras.get(str(caminho), ())

    def marcar_alocados(self, caminho: Path, ids: tuple[int, ...]) -> None:
        """Nós que o jogador já pôs no jogo mas ainda não estão no XML do PoB2."""
        self._extras[str(caminho)] = tuple(ids)

    def arvore(self, caminho: Path) -> dict:
        def tarefa():
            self._garantir_build(caminho)
            return json.loads(self._lua.globals().cc_arvore())
        return self._executar(tarefa)

    def arte(self, caminho: Path) -> dict:
        def tarefa():
            self._garantir_build(caminho)
            return json.loads(self._lua.globals().cc_arte())
        return self._executar(tarefa)

    def skills(self, caminho: Path) -> dict:
        """Para cada gema de skill ativa: o que muda se ela subir um nível."""
        def tarefa():
            self._garantir_build(caminho)
            return json.loads(self._lua.globals().cc_skills())
        return self._executar(tarefa, espera=300)

    def importar_personagem(self, dados: dict, xml_existente: str | None, nome: str) -> str:
        """Monta (ou atualiza) a build a partir do personagem da conta e devolve o XML do PoB2."""
        def tarefa():
            self._carregada = None
            xml = self._lua.globals().cc_importar(json.dumps(dados), xml_existente, nome)
            self._carregada = None
            if not xml:
                raise MotorIndisponivel("o PoB2 não conseguiu montar a build")
            return str(xml)
        return self._executar(tarefa, espera=300)

    def por_bonus(self, xml: str, linhas: str, nome: str) -> str:
        """A mesma build com estes mods permanentes no lugar dos anteriores, recalculada."""
        def tarefa():
            self._carregada = None
            novo = self._lua.globals().cc_bonus(xml, nome, linhas)
            self._carregada = None
            if not novo:
                raise MotorIndisponivel("o PoB2 não conseguiu refazer a build")
            return str(novo)
        return self._executar(tarefa, espera=300)

    def mods_lidos(self, linhas: list[str]) -> dict[str, bool]:
        """Quais destas linhas de mod o PoB2 entende por inteiro."""
        return self._executar(lambda: {x: bool(self._lua.globals().cc_mod_lido(x)) for x in linhas})

    def proximos_pontos(self, caminho: Path, alcance: int = 5) -> list[dict]:
        def tarefa():
            self._garantir_build(caminho)
            return json.loads(self._lua.globals().cc_proximos(alcance))
        return self._executar(tarefa, espera=300)

    def skill_do_set(self, caminho: Path, conjunto: int, slot: str, texto: str) -> tuple[int, str] | None:
        """Grupo e nome da skill usada para medir um set de armas, com o item de teste no slot."""
        def tarefa():
            self._garantir_build(caminho)
            r = self._lua.globals().cc_skill_do_set(conjunto, slot, texto)
            return (int(r[0]), str(r[1])) if isinstance(r, tuple) and r[0] is not None else None
        return self._executar(tarefa, espera=300)

    def testar_itens_no_set(self, caminho: Path, conjunto: int, grupo: int, slot: str, textos: list[str]) -> dict:
        """Como `testar_itens`, com o set de armas 2 ou 3 na mão."""
        def tarefa():
            self._garantir_build(caminho)
            no_set = self._lua.globals().cc_no_set
            saidas = []
            for texto in textos:
                try:
                    r = no_set(conjunto, grupo, slot, texto)
                    saidas.append(dict(r.items()) if r is not None else None)
                except Exception:
                    saidas.append(None)
            return {"base": dict(no_set(conjunto, grupo, slot, None).items()), "testes": saidas}
        return self._executar(tarefa, espera=300)

    def item_por_skill(self, caminho: Path, slot: str, texto: str, conjunto: int = 1) -> list[dict]:
        """Dano de cada skill da build antes e depois de pôr o item de teste no slot."""
        def tarefa():
            self._garantir_build(caminho)
            g = self._lua.globals()
            r = json.loads(g.cc_item_por_skill(slot, texto) if conjunto == 1 else g.cc_item_por_skill_no_set(conjunto, slot, texto))
            return r if isinstance(r, list) else []
        return self._executar(tarefa, espera=300)

    def suportes(self, caminho: Path, grupo: int) -> dict:
        """Gemas de suporte que mais aumentam o dano da skill do grupo (uma por vez, num encaixe a mais)."""
        def tarefa():
            self._garantir_build(caminho)
            return json.loads(self._lua.globals().cc_suportes(grupo))
        return self._executar(tarefa, espera=600)

    def proximos_de_ascendencia(self, caminho: Path, alcance: int) -> list[dict]:
        def tarefa():
            self._garantir_build(caminho)
            return json.loads(self._lua.globals().cc_proximos_asc(alcance))
        return self._executar(tarefa, espera=300)

    def medir_no(self, caminho: Path, no: int) -> dict | None:
        def tarefa():
            self._garantir_build(caminho)
            r = self._lua.globals().cc_no(no)
            return json.loads(r) if r else None
        return self._executar(tarefa)


motor = Motor()
