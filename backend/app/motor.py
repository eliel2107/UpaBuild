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
import time
import zlib
from concurrent.futures import Future
from pathlib import Path

from . import config, fora_do_jogo, pob, principal
from .idioma import t

PASTA_POB = config.RAIZ / "motor" / "pob2"
PASTA_SHIM = config.RAIZ / "motor" / "shim"

OCIOSO = 180  # segundos sem uso até soltar o motor da memória
OCIOSO_AVALIANDO = 900  # quem avalia itens no jogo volta logo: espera mais, para o próximo sair na hora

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

-- Em algumas skills o PoB2 mostra o dano por golpe no lugar do dano por segundo, sem veneno, queimadura e
-- sangramento. Aqui o CombinedDPS é sempre por segundo e com tudo: dá para comparar uma skill com a outra.
do
  local calcs = build.calcsTab.calcs
  local original = calcs.offence
  calcs.offence = function(env, actor, skill)
    original(env, actor, skill)
    local o = actor.output
    if skill.skillData.showAverage and (o.TotalDPS or 0) > 0 then
      o.CombinedDPS = o.TotalDPS + (o.TotalDotDPS or 0)
    end
  end
end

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
  local usados, ascUsados = build.spec:CountAllocNodes()
  -- Um ponto de set de armas vale para um nó em cada set: só o set mais cheio gasta ponto (regra do PoB2).
  -- A contagem por set do PoB2 inclui nós que não estão em `usados`, como as maestrias de arma grátis do
  -- Mestre de Armas; descontá-los inventaria pontos livres.
  local porSet = { 0, 0, 0 }
  for _, n in pairs(build.spec.allocNodes) do
    if porSet[n.allocMode] and not n.ascendancyName and n.isFreeAllocate == nil then
      porSet[n.allocMode] = porSet[n.allocMode] + 1
    end
  end
  usados = usados - (porSet[1] + porSet[2] + porSet[3] - math.max(porSet[1], porSet[2], porSet[3]))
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
    usar(img)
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
      if ef and ef.support and not ef.fromItem and not ef.fromTree and not ef.legacy and not tem[gemId] and not (cc_fora and cc_fora[gd.name]) then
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

-- Skill que mede o dano: a da posição guardada, se o nome bater, ou a primeira com esse nome.
function cc_nome_da_skill(gi)
  local grupo = build.skillsTab.socketGroupList[gi]
  if not grupo or grupo.enabled == false then return nil end
  for _, gema in ipairs(grupo.gemList) do
    local ef = gema.gemData and gema.gemData.grantedEffect or gema.grantedEffect
    if ef and not ef.support and gema.enabled ~= false then return gema.nameSpec or ef.name end
  end
end

function cc_principal(gi, nome)
  if cc_nome_da_skill(gi) ~= nome then
    gi = nil
    for i = 1, #build.skillsTab.socketGroupList do
      if cc_nome_da_skill(i) == nome then gi = i break end
    end
  end
  if gi then build.mainSocketGroup = gi end
  return escolher(cc_recalcular())
end

-- A skill marcada na build pode ser um arauto ou outro buff, que não gasta mana nem mede dano: reimportar o personagem
-- muda a ordem das skills e a marca cai em qualquer uma. Nesse caso vale a de maior dano. Lacaios contam como skill de dano.
local function cc_nao_mede()
  local env = build.calcsTab.mainEnv
  local skill = env and env.player and env.player.mainSkill
  if not skill then return true end
  if skill.minion then return false end
  return (skill.skillTypes and skill.skillTypes[SkillType.HasReservation]) or (build.calcsTab.mainOutput.CombinedDPS or 0) <= 0
end

function cc_principal_que_mede()
  if not cc_nao_mede() then return nil end
  local antes, melhor, maior = build.mainSocketGroup, nil, 0
  for gi = 1, #build.skillsTab.socketGroupList do
    if gi ~= antes and cc_nome_da_skill(gi) then
      build.mainSocketGroup = gi
      local dano = cc_recalcular().CombinedDPS or 0
      if dano > maior and not cc_nao_mede() then melhor, maior = gi, dano end
    end
  end
  build.mainSocketGroup = melhor or antes
  local base = escolher(cc_recalcular())
  if melhor then return base, melhor, cc_nome_da_skill(melhor) end
end

-- Aloca na build carregada os nós que o jogador marcou no painel (com o caminho até eles).
-- `sets`: set de armas de cada um (0 = vale sempre).
function cc_alocar(ids, sets)
  local spec = build.spec
  for i, id in ipairs(ids) do
    local n = spec.nodes[id]
    if n and not n.alloc and n.path then
      spec.allocMode = sets[i] or 0
      spec:AllocNode(n)
    end
  end
  spec.allocMode = 0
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

-- ---- Seguir build ----------------------------------------------------
-- Gemas, passivas e únicos pelos códigos que os arquivos de build usam.
function cc_dicionario()
  local nos, gemas, unicos, asc = {}, {}, {}, {}
  for id, n in pairs(build.spec.tree.nodes) do
    if n.stringId then nos[n.stringId] = id end
    if n.ascendancyName then asc[tostring(id)] = { de = n.ascendancyName, forte = n.type == "Notable" or nil } end
  end
  for id, x in pairs(data.gems) do
    local g = { id = id, nome = x.name, skill = x.grantedEffectId, variante = x.variantId }
    gemas[id] = g
    if x.gameId and not gemas[x.gameId] then gemas[x.gameId] = g end
  end
  for _, lista in pairs(data.uniques) do
    if type(lista) == "table" then
      for _, texto in ipairs(lista) do
        if type(texto) == "string" then unicos[#unicos + 1] = texto end
      end
    end
  end
  return cc_json.encode({ nos = nos, gemas = gemas, unicos = unicos, asc = asc })
end

-- Maior nível da gema que um personagem deste nível usa.
function cc_nivel_da_gema(id, nivel)
  local g = data.gems[id]
  local melhor = 1
  for n, dados in pairs(g and g.grantedEffect and g.grantedEffect.levels or {}) do
    if n <= 20 and n > melhor and (dados.levelRequirement or 0) <= nivel then melhor = n end
  end
  return melhor
end

function cc_dano_por_skill()
  local principal, lista = build.mainSocketGroup, {}
  for gi = 1, #build.skillsTab.socketGroupList do
    local nome = cc_nome_da_skill(gi)
    if nome then
      build.mainSocketGroup = gi
      lista[#lista + 1] = { grupo = gi, nome = nome, dano = cc_recalcular().CombinedDPS or 0 }
    end
  end
  build.mainSocketGroup = principal
  cc_recalcular()
  return cc_json.encode(lista)
end

-- A build com estas passivas e, se vier texto, com este item no slot.
function cc_testar(ids, slot, texto)
  local ov = { addNodes = {} }
  for _, id in ipairs(ids) do
    local n = build.spec.nodes[id]
    if n and not n.alloc then ov.addNodes[n] = true end
  end
  if texto then
    ov.repSlotName, ov.repItem = slot, new("Item"):Item(texto)
    if not ov.repItem.base then return nil end
  end
  return escolher((build.calcsTab:GetMiscCalculator())(ov))
end

-- ---- Melhorar o que uso: runas, passiva do amuleto e joias ------------
local function cc_equipado(slot)
  local s = build.itemsTab.activeItemSet[slot]
  return s and build.itemsTab.items[s.selItemId]
end

local function cc_copia(item)
  local novo = new("Item"):Item(item:BuildRaw())
  novo.id = item.id
  return novo
end

local function cc_abrir_encaixe(item)
  item.itemSocketCount, item.sockets, item.runes = 1, { { group = 0 } }, { "None" }
  item:UpdateRunes()
  item:BuildAndParseRaw()
end

-- A runa em `n` encaixes, primeiro nos vazios. Devolve também quais runas saíram.
local function cc_com_runa(item, nome, n)
  local novo, saem, postas = cc_copia(item), {}, 0
  for _, vazios in ipairs({ true, false }) do
    for i = 1, novo.itemSocketCount do
      local tem = item.runes[i] or "None"
      if postas < n and (tem == "None") == vazios then
        novo.runes[i], postas = nome, postas + 1
        if not vazios then saem[#saem + 1] = tem end
      end
    end
  end
  novo:UpdateRunes()
  novo:BuildAndParseRaw()
  return novo, saem
end

local function cc_com_passiva(amuleto, nome)
  local novo = cc_copia(amuleto)
  for i = #novo.enchantModLines, 1, -1 do
    if novo.enchantModLines[i].line:find("^Allocates ") then table.remove(novo.enchantModLines, i) end
  end
  table.insert(novo.enchantModLines, 1, { enchant = true, line = "Allocates " .. nome })
  novo:BuildAndParseRaw()
  return novo
end

local function cc_ganhos()
  local calcFunc, ref = build.calcsTab:GetMiscCalculator()
  return function(ov)
    local saida = calcFunc(ov)
    return cc_ganho(saida, ref, "CombinedDPS"), cc_ganho(saida, ref, "TotalEHP")
  end, ref
end

-- Cada runa que cabe na peça. Peça sem encaixe é medida com um, como se o jogador o abrisse.
function cc_runas(slot)
  local item = cc_equipado(slot)
  if not item or item.corrupted or not (item.base.weapon or item.base.armour) or (item.base.socketLimit or 0) < 1 then return nil end
  local abre = (item.itemSocketCount or 0) == 0
  if abre then item = cc_copia(item); cc_abrir_encaixe(item) end
  local vagas, vazias, linhas, lista = item.itemSocketCount, 0, {}, {}
  for i = 1, vagas do if (item.runes[i] or "None") == "None" then vazias = vazias + 1 end end
  local ganhos = cc_ganhos()
  for _, runa in ipairs(build.itemsTab:GetValidRunesForItem(item)) do
    if runa.name ~= "None" then
      linhas[runa.name] = runa.lines
      if (runa.req or 0) <= (build.characterLevel or 1) then
        local teto, quantas = math.min(vagas, runa.limit or vagas), {}
        if vazias > 0 and vazias < teto then quantas[1] = vazias end
        quantas[#quantas + 1] = teto
        for _, n in ipairs(quantas) do
          local ok, novo, saem = pcall(cc_com_runa, item, runa.name, n)
          if ok then
            local dano, vida = ganhos({ repSlotName = slot, repItem = novo })
            if dano > 0.3 or vida > 0.3 then
              lista[#lista + 1] = { nome = runa.name, n = n, dano = dano, vida = vida, linhas = runa.lines, saem = saem,
                                    presa = runa.isSocketBound or false, limite = runa.limit }
            end
          end
        end
      end
    end
  end
  local hoje = {}
  for i = 1, vagas do
    local nome = item.runes[i] or "None"
    hoje[i] = { nome = nome, linhas = linhas[nome] or {} }
  end
  return cc_json.encode({ abre = abre, vagas = vagas, hoje = abre and {} or hoje, opcoes = lista })
end

-- A passiva que o amuleto pode dar, entre as que têm receita e ainda não estão na árvore.
function cc_passivas_do_amuleto(nomes)
  local item = cc_equipado("Amulet")
  if not item or item.corrupted then return nil end
  local querem, hoje, lista, vistos = {}, {}, {}, {}
  for _, nome in ipairs(nomes) do querem[nome] = true end
  for _, l in ipairs(item.enchantModLines) do
    local nome = l.line:match("^Allocates (.+)$")
    if nome then hoje[#hoje + 1] = { nome = nome, linhas = {} }; querem[nome] = nil end
  end
  local ganhos = cc_ganhos()
  for id, no in pairs(build.spec.tree.nodes) do
    if no.dn and querem[no.dn] and no.type == "Notable" and not no.ascendancyName and not vistos[no.dn] and not build.spec.allocNodes[id] then
      vistos[no.dn] = true
      local ok, dano, vida = pcall(function() return ganhos({ repSlotName = "Amulet", repItem = cc_com_passiva(item, no.dn) }) end)
      if ok and (dano > 0.3 or vida > 0.3) then
        local na_arvore = build.spec.nodes[id]
        local longe = na_arvore and na_arvore.pathDist
        lista[#lista + 1] = { no = id, nome = no.dn, n = 1, dano = dano, vida = vida, linhas = no.sd or {}, saem = {}, presa = false,
                              longe = longe and longe < 100 and longe or nil }
      end
    end
  end
  return cc_json.encode({ abre = false, vagas = 1, hoje = hoje, opcoes = lista })
end

local function cc_media(linha)
  return (linha:gsub("%((%-?[%d%.]+)%-(%-?[%d%.]+)%)", function(a, b)
    return tostring(math.floor((tonumber(a) + tonumber(b)) / 2 + 0.5))
  end))
end

local function cc_joia(base, linhas)
  return new("Item"):Item("Rarity: RARE\nTeste\n" .. base .. "\nImplicits: 0\n" .. table.concat(linhas, "\n"))
end

local function cc_engastes_vazios()
  local lista = {}
  for id, no in pairs(build.spec.allocNodes) do
    if no.type == "Socket" and build.itemsTab.sockets[id] and not build.itemsTab.items[build.spec.jewels[id] or 0] then lista[#lista + 1] = id end
  end
  table.sort(lista)
  return lista
end

-- Cada mod que sai em joia comum, sozinho, no primeiro engaste vazio da árvore e com o valor médio.
function cc_joias()
  local engastes = cc_engastes_vazios()
  local lista = {}
  if engastes[1] then
    local ganhos = cc_ganhos()
    for _, base in ipairs({ "Ruby", "Emerald", "Sapphire" }) do
      local tags = cc_joia(base, {}).base.tags
      for _, m in pairs(data.itemMods.Jewel) do
        local sai = false
        for i, tag in ipairs(m.weightKey) do
          if tags[tag] or tag == "default" then sai = (m.weightVal[i] or 0) > 0 break end
        end
        if sai and (m.type == "Prefix" or m.type == "Suffix") and (m.level or 1) <= (build.characterLevel or 1) then
          local linhas, hash = {}, nil
          for i = 1, #m do linhas[i] = cc_media(m[i]) end
          for h in pairs(m.tradeHashes or {}) do hash = h end
          local ok, dano, vida = pcall(function() return ganhos({ repSlotName = "Jewel " .. engastes[1], repItem = cc_joia(base, linhas) }) end)
          if ok and (dano > 0.3 or vida > 0.3) then
            lista[#lista + 1] = { base = base, tipo = m.type, grupo = m.group, linhas = linhas, hash = hash and string.format("%.0f", hash), dano = dano, vida = vida }
          end
        end
      end
    end
  end
  return cc_json.encode({ engastes = #engastes, mods = lista })
end

-- Todas as melhorias de uma vez, com a build recalculada por inteiro e devolvida como estava.
function cc_juntos(pedido)
  local p = cc_json.decode(pedido)
  local itens, spec = build.itemsTab, build.spec
  local ref = escolher(cc_recalcular())
  local guardados, postas = {}, {}
  local ok, erro = pcall(function()
    for slot, x in pairs(p.pecas) do
      local item = cc_equipado(slot)
      local novo
      if slot == "Amulet" then
        novo = cc_com_passiva(item, x.nome)
      else
        local base = item
        if (item.itemSocketCount or 0) == 0 then base = cc_copia(item); cc_abrir_encaixe(base) end
        novo = cc_com_runa(base, x.nome, x.n)
      end
      novo.id = item.id
      guardados[item.id], itens.items[item.id] = item, novo
    end
    for k, id in ipairs(p.joia and cc_engastes_vazios() or {}) do
      local joia = cc_joia(p.joia.base, p.joia.linhas)
      joia.id = 900000 + k
      itens.items[joia.id], postas[id] = joia, { joia = joia.id, antes = spec.jewels[id], slot = itens.sockets[id].selItemId }
      spec.jewels[id], itens.sockets[id].selItemId = joia.id, joia.id
    end
  end)
  local depois = ok and escolher(cc_recalcular()) or nil
  for id, item in pairs(guardados) do itens.items[id] = item end
  for id, x in pairs(postas) do
    spec.jewels[id], itens.sockets[id].selItemId = x.antes, x.slot
    itens.items[x.joia] = nil
  end
  cc_recalcular()
  if not ok then error(erro) end
  return cc_json.encode({ dano = cc_ganho(depois, ref, "CombinedDPS"), vida = cc_ganho(depois, ref, "TotalEHP") })
end

-- Mana da skill principal: quanto tem, quanto gasta e quanto volta por segundo.
-- ---- Atributos: os pontos fracos da build e o que muda cada um ----------
local CC_GOLPES = { "Physical", "Fire", "Cold", "Lightning", "Chaos" }
local CC_ENCAIXES = 5  -- suportes que uma gema de skill leva
local CC_DUAS_MAOS = { ["Two Hand Sword"] = true, ["Two Hand Axe"] = true, ["Two Hand Mace"] = true }  -- as que a Giant's Blood deixa numa mão
local CC_GIGANTE = "Giant's Blood"

-- No meio da luta: matou e acertou agora há pouco, levou golpe, fúria cheia. Guarda o que o jogador tinha e devolve depois.
local cc_antes_da_luta
function cc_luta(liga)
  local inp = build.configTab.input
  if liga and not cc_antes_da_luta then
    local o = build.calcsTab.mainOutput
    local v = { conditionKilledRecently = true, multiplierKilledRecently = 5, conditionHitRecently = true, conditionAttackedRecently = true,
                conditionUsedSkillRecently = true, conditionHitRecentlyWithWeapon = true, conditionBeenHitRecently = true,
                multiplierRage = o.MaximumRage and o.MaximumRage > 0 and o.MaximumRage or 30 }
    cc_antes_da_luta = {}
    for k, x in pairs(v) do
      cc_antes_da_luta[k] = { inp[k] }
      if inp[k] == nil or inp[k] == false or inp[k] == 0 then inp[k] = x end
    end
  elseif not liga and cc_antes_da_luta then
    for k, x in pairs(cc_antes_da_luta) do inp[k] = x[1] end
    cc_antes_da_luta = nil
  else
    return
  end
  build.configTab:BuildModList()
  build.buildFlag = true
  runCallback("OnFrame")
end

local function cc_atr(o)
  local golpe
  for _, k in ipairs(CC_GOLPES) do
    local v = o[k .. "MaximumHitTaken"]
    if v and (not golpe or v < golpe) then golpe = v end
  end
  return {
    mana = (o.ManaRegenRecovery or 0) + (o.ManaLeechGainRate or 0) - (o.ManaPerSecondCost or 0),
    vida_s = (o.LifeRegenRecovery or 0) + (o.LifeLeechGainRate or 0) - (o.LifePerSecondCost or 0),
    fogo = o.FireResist or 0, gelo = o.ColdResist or 0, raio = o.LightningResist or 0, caos = o.ChaosResist or 0,
    golpe = golpe or 0, vida = o.Life or 0, dano = o.CombinedDPS or 0,
    forca = o.Str or 0, destreza = o.Dex or 0, inteligencia = o.Int or 0,
    pede_forca = o.ReqStr or 0, pede_destreza = o.ReqDex or 0, pede_inteligencia = o.ReqInt or 0,
    espirito = o.Spirit or 0, livre = o.SpiritUnreserved or 0,
  }
end

-- Só interessa o que mexe em alguma coisa: o resto não vira sugestão
local function cc_atr_mudou(a, b)
  if math.abs(a.mana - b.mana) > 0.3 or math.abs(a.vida_s - b.vida_s) > 0.5 then return true end
  for _, k in ipairs({ "fogo", "gelo", "raio", "caos", "forca", "destreza", "inteligencia", "espirito" }) do
    if math.abs(a[k] - b[k]) >= 1 then return true end
  end
  if b.golpe > 0 and math.abs(a.golpe - b.golpe) > 0.005 * b.golpe then return true end
  return b.dano > 0 and math.abs(a.dano - b.dano) > 0.003 * b.dano
end

function cc_atr_base()
  local o = build.calcsTab.mainOutput
  local r = cc_atr(o)
  r.mana_livre, r.por_uso = o.ManaUnreserved or o.Mana or 0, o.ManaCost or 0
  r.gasta, r.volta = o.ManaPerSecondCost or 0, (o.ManaRegenRecovery or 0) + (o.ManaLeechGainRate or 0)
  r.usos = o.Speed or 0
  r.golpes = {}
  for _, k in ipairs(CC_GOLPES) do r.golpes[k] = o[k .. "MaximumHitTaken"] or 0 end
  r.teto = { fogo = o.FireResistMax or 75, gelo = o.ColdResistMax or 75, raio = o.LightningResistMax or 75 }
  local env = build.calcsTab.mainEnv
  local skill = env and env.player and env.player.mainSkill
  r.skill = skill and skill.activeEffect and skill.activeEffect.grantedEffect and skill.activeEffect.grantedEffect.name or ""
  r.ascendencia = build.spec.curAscendClassName or ""
  return cc_json.encode(r)
end

-- Cada passiva a até `alcance` pontos, com o caminho até ela, e tudo o que ela muda
function cc_atr_passivas(alcance)
  local spec = build.spec
  local asc = spec.curAscendClassName
  local calcFunc, ref = build.calcsTab:GetMiscCalculator()
  local base, lista = cc_atr(ref), {}
  for _, n in pairs(spec.nodes) do
    if not n.alloc and n.path and n.pathDist and n.pathDist >= 1 and n.pathDist <= alcance
       and (n.type == "Notable" or n.type == "Normal") and (not n.ascendancyName or n.ascendancyName == asc) then
      local soma, ids = {}, {}
      for i = #n.path, 1, -1 do
        local pn = n.path[i]
        if not pn.alloc then soma[pn] = true; ids[#ids + 1] = pn.id end
      end
      local ok, saida = pcall(calcFunc, { addNodes = soma })
      if ok and #ids > 0 then
        local m = cc_atr(saida)
        if cc_atr_mudou(m, base) then
          lista[#lista + 1] = { id = n.id, nome = n.dn or "", efeitos = n.sd or {}, pontos = #ids, caminho = ids,
                                ascendencia = n.ascendancyName and true or nil, m = m }
        end
      end
    end
  end
  return cc_json.encode({ base = base, lista = lista })
end

-- Cada runa que cabe em cada peça, com tudo o que ela muda
function cc_atr_runas(slots)
  local calcFunc, ref = build.calcsTab:GetMiscCalculator()
  local base, lista = cc_atr(ref), {}
  for _, slot in ipairs(slots) do
    local item = cc_equipado(slot)
    if item and not item.corrupted and (item.base.weapon or item.base.armour) and (item.base.socketLimit or 0) >= 1 then
      local abre = (item.itemSocketCount or 0) == 0
      if abre then item = cc_copia(item); cc_abrir_encaixe(item) end
      local vagas, vazias = item.itemSocketCount, 0
      for i = 1, vagas do if (item.runes[i] or "None") == "None" then vazias = vazias + 1 end end
      for _, runa in ipairs(build.itemsTab:GetValidRunesForItem(item)) do
        if runa.name ~= "None" and (runa.req or 0) <= (build.characterLevel or 1) then
          local n = math.min(vagas, runa.limit or vagas)
          if vazias > 0 and vazias < n then n = vazias end
          local ok, novo, saem = pcall(cc_com_runa, item, runa.name, n)
          if ok then
            local ok2, saida = pcall(calcFunc, { repSlotName = slot, repItem = novo })
            if ok2 then
              local m = cc_atr(saida)
              if cc_atr_mudou(m, base) then
                lista[#lista + 1] = { slot = slot, nome = runa.name, n = n, linhas = runa.lines, saem = saem, abre = abre or nil, m = m }
              end
            end
          end
        end
      end
    end
  end
  return cc_json.encode({ base = base, lista = lista })
end

-- A skill principal sem cada suporte que tem, e com cada suporte que caberia
function cc_atr_suportes()
  local tab = build.skillsTab
  local grupo = tab.socketGroupList[build.mainSocketGroup]
  local base = cc_atr(cc_recalcular())
  local r = { base = base, tirar = {}, por = {} }
  if not grupo or base.dano <= 0 then return cc_json.encode(r) end
  local tem, suportes = {}, {}
  for _, g in ipairs(grupo.gemList) do
    if g.gemId then tem[g.gemId] = true end
    local ef = g.gemData and g.gemData.grantedEffect
    if ef and ef.support and g.enabled ~= false then
      suportes[#suportes + 1] = g
      g.enabled = false
      local ok, s = pcall(function() tab:ProcessSocketGroup(grupo) return cc_recalcular() end)
      g.enabled = true
      if ok then r.tirar[#r.tirar + 1] = { nome = g.nameSpec, m = cc_atr(s) } end
    end
  end
  tab:ProcessSocketGroup(grupo)
  local ativos = grupo.displaySkillList or {}
  local nivel = build.characterLevel or 1
  for gemId, gd in pairs(build.data.gems) do
    local ef = gd.grantedEffect
    if ef and ef.support and not ef.fromItem and not ef.fromTree and not ef.legacy and not tem[gemId] and not (cc_fora and cc_fora[gd.name])
       and (ef.levels and ef.levels[1] and ef.levels[1].levelRequirement or 1) <= nivel then
      local serve = false
      for _, as in ipairs(ativos) do
        if calcLib.canGrantedEffectSupportActiveSkill(ef, as) then serve = true break end
      end
      if serve then
        table.insert(grupo.gemList, { nameSpec = gd.name, gemId = gemId, skillId = gd.grantedEffectId, level = 1, quality = 0, enabled = true,
                                      enableGlobal1 = true, enableGlobal2 = false, count = 1, statSet = { index = 1 }, statSetCalcs = { index = 1 } })
        local ok, s = pcall(function() tab:ProcessSocketGroup(grupo) return cc_recalcular() end)
        table.remove(grupo.gemList)
        if ok then
          local m = cc_atr(s)
          if m.mana - base.mana > 0.5 then r.por[#r.por + 1] = { nome = gd.name, gemId = gemId, linhagem = ef.isLineage and true or nil, m = m } end
        end
      end
    end
  end
  -- com os encaixes cheios não dá para só pôr: mede no lugar de cada suporte que a skill tem e fica a melhor troca
  r.cheio = #suportes >= CC_ENCAIXES
  if r.cheio then
    for _, x in ipairs(r.por) do
      local gd = build.data.gems[x.gemId]
      for _, sai in ipairs(suportes) do
        sai.enabled = false
        table.insert(grupo.gemList, { nameSpec = gd.name, gemId = x.gemId, skillId = gd.grantedEffectId, level = 1, quality = 0, enabled = true,
                                      enableGlobal1 = true, enableGlobal2 = false, count = 1, statSet = { index = 1 }, statSetCalcs = { index = 1 } })
        local ok, s = pcall(function() tab:ProcessSocketGroup(grupo) return cc_recalcular() end)
        table.remove(grupo.gemList)
        sai.enabled = true
        if ok then
          local m = cc_atr(s)
          if not x.troca or m.mana > x.troca.m.mana + 0.05 or (math.abs(m.mana - x.troca.m.mana) <= 0.05 and m.dano > x.troca.m.dano) then
            x.troca = { sai = sai.nameSpec, m = m }
          end
        end
      end
    end
  end
  for _, x in ipairs(r.por) do x.gemId = nil end
  tab:ProcessSocketGroup(grupo)
  cc_recalcular()
  return cc_json.encode(r)
end

-- As skills que ficam ligadas e cabem no espírito livre de hoje
function cc_atr_espirito()
  local tab = build.skillsTab
  local base = cc_atr(cc_recalcular())
  local r = { base = base, lista = {} }
  local tem, nivel = {}, build.characterLevel or 1
  for _, gr in ipairs(tab.socketGroupList) do
    for _, g in ipairs(gr.gemList) do if g.gemId then tem[g.gemId] = true end end
  end
  for gemId, gd in pairs(build.data.gems) do
    local ef = gd.grantedEffect
    if ef and not ef.support and not ef.fromItem and not ef.fromTree and not ef.legacy and gd.tags and gd.tags.persistent
       and not tem[gemId] and not (cc_fora and cc_fora[gd.name]) then
      local lv
      for i = 20, 1, -1 do
        local l = ef.levels and ef.levels[i]
        if l and (l.levelRequirement or 0) <= nivel then lv = i break end
      end
      local custo = lv and ef.levels[lv].spiritReservationFlat
      if custo and custo > 0 and custo <= base.livre then
        local grupo = { label = "", enabled = true, slotEnabled = true, gemList = { {
          nameSpec = gd.name, gemId = gemId, skillId = gd.grantedEffectId, level = lv, quality = 0, enabled = true,
          enableGlobal1 = true, enableGlobal2 = false, count = 1, statSet = { index = 1 }, statSetCalcs = { index = 1 } } } }
        table.insert(tab.socketGroupList, grupo)
        local ok, s = pcall(function() tab:ProcessSocketGroup(grupo) return cc_recalcular() end)
        table.remove(tab.socketGroupList)
        if ok then r.lista[#r.lista + 1] = { nome = gd.name, custo = custo, m = cc_atr(s) } end
      end
    end
  end
  cc_recalcular()
  return cc_json.encode(r)
end

-- Várias mudanças somadas, uma depois da outra: passivas (com o caminho) e suportes tirados da skill principal
function cc_atr_passos(pedido)
  local passos = cc_json.decode(pedido)
  local tab = build.skillsTab
  local grupo = tab.socketGroupList[build.mainSocketGroup]
  local itens = build.itemsTab
  local soma, desligados, guardados, r = {}, {}, {}, {}
  r[1] = cc_atr(cc_recalcular())
  for _, p in ipairs(passos) do
    if p.runa then
      local item = cc_equipado(p.runa.slot)
      if item then
        local base = item
        if (item.itemSocketCount or 0) == 0 then base = cc_copia(item); cc_abrir_encaixe(base) end
        local ok, novo = pcall(cc_com_runa, base, p.runa.nome, p.runa.n)
        if ok then
          novo.id = item.id
          if not guardados[item.id] then guardados[item.id] = item end
          itens.items[item.id] = novo
          cc_recalcular()
        end
      end
    elseif p.no then
      local n = build.spec.nodes[p.no]
      if n and n.path then
        for i = #n.path, 1, -1 do
          local pn = n.path[i]
          if not pn.alloc then soma[pn] = true end
        end
      end
    elseif p.tirar and grupo then
      for _, g in ipairs(grupo.gemList) do
        if g.nameSpec == p.tirar and g.enabled ~= false then
          g.enabled = false; desligados[#desligados + 1] = g
        end
      end
      tab:ProcessSocketGroup(grupo); cc_recalcular()
    end
    local calcFunc = build.calcsTab:GetMiscCalculator()
    local ok, saida = pcall(calcFunc, { addNodes = soma })
    r[#r + 1] = ok and cc_atr(saida) or false
  end
  for _, g in ipairs(desligados) do g.enabled = true end
  for id, item in pairs(guardados) do itens.items[id] = item end
  if grupo then tab:ProcessSocketGroup(grupo) end
  cc_recalcular()
  return cc_json.encode(r)
end

-- Peças no lugar das de hoje, uma por vez (as do guia), com tudo o que cada uma muda
function cc_atr_itens(pedido)
  local calcFunc, ref = build.calcsTab:GetMiscCalculator()
  local r = { base = cc_atr(ref), lista = {} }
  for i, x in ipairs(cc_json.decode(pedido)) do
    local ok, item = pcall(function() return new("Item"):Item(x.texto) end)
    if ok and item and item.base then
      local ok2, saida = pcall(calcFunc, { repSlotName = x.slot, repItem = item })
      if ok2 then r.lista[#r.lista + 1] = { i = i, m = cc_atr(saida) } end
    end
  end
  return cc_json.encode(r)
end

-- A outra mão de quem usa arma de duas mãos: com a Giant's Blood cabe um escudo, um cetro ou outra arma igual
function cc_atr_armas(pedido)
  local arma = cc_equipado("Weapon 1")
  local r = { lista = {} }
  if not arma or not CC_DUAS_MAOS[arma.type or ""] then return cc_json.encode(r) end
  local no
  for _, n in pairs(build.spec.nodes) do if n.dn == CC_GIGANTE then no = n break end end
  if not no or not (no.alloc or no.path) then return cc_json.encode(r) end
  local soma, ids = {}, {}
  if not no.alloc then
    for i = #no.path, 1, -1 do
      local pn = no.path[i]
      if not pn.alloc then soma[pn] = true; ids[#ids + 1] = pn.id end
    end
  end
  local calcFunc, ref = build.calcsTab:GetMiscCalculator()
  r.base, r.no, r.caminho, r.tem = cc_atr(ref), no.id, ids, no.alloc and true or false
  r.ocupada = cc_equipado("Weapon 2") and true or false
  local function medir(chave, item)
    local ok, saida = pcall(calcFunc, { addNodes = soma, repSlotName = "Weapon 2", repItem = item })
    if ok then r.lista[#r.lista + 1] = { chave = chave, m = cc_atr(saida) } end
  end
  local ok, copia = pcall(function() return new("Item"):Item(arma:BuildRaw()) end)
  if ok and copia and copia.base then medir("igual", copia) end
  for i, x in ipairs(cc_json.decode(pedido)) do
    local ok2, item = pcall(function() return new("Item"):Item(x.texto) end)
    if ok2 and item and item.base then medir(i, item) end
  end
  return cc_json.encode(r)
end

-- Recursos de classe (glória, cargas, fúria): quais as skills da build usam, e o que mexe em cada um
function cc_atr_recursos(pedido)
  local recursos = cc_json.decode(pedido)
  local spec = build.spec
  local asc = spec.curAscendClassName
  local calcFunc, ref = build.calcsTab:GetMiscCalculator()
  local dano = ref.CombinedDPS or 0
  local tem, minhas = {}, {}
  for _, gr in ipairs(build.skillsTab.socketGroupList) do
    if gr.enabled ~= false then
      for _, g in ipairs(gr.gemList) do
        local ef = g.gemData and g.gemData.grantedEffect
        if ef and g.enabled ~= false then
          if g.gemId then tem[g.gemId] = true end
          if not ef.support then minhas[#minhas + 1] = { nome = g.nameSpec, texto = (ef.description or ""):lower() } end
        end
      end
    end
  end
  local r = {}
  for _, rec in ipairs(recursos) do
    local usam = {}
    for _, s in ipairs(minhas) do if s.texto:find(rec.padrao) then usam[#usam + 1] = s.nome end end
    if #usam > 0 then
      local nos, gemas = {}, {}
      for _, n in pairs(spec.nodes) do
        if not n.alloc and n.path and n.pathDist and n.pathDist >= 1 and n.pathDist <= rec.alcance
           and (n.type == "Notable" or n.type == "Normal") and (not n.ascendancyName or n.ascendancyName == asc)
           and table.concat(n.sd or {}, " "):lower():find(rec.padrao) then
          local soma, ids = {}, {}
          for i = #n.path, 1, -1 do
            local pn = n.path[i]
            if not pn.alloc then soma[pn] = true; ids[#ids + 1] = pn.id end
          end
          local ok, saida = pcall(calcFunc, { addNodes = soma })
          nos[#nos + 1] = { id = n.id, nome = n.dn or "", efeitos = n.sd or {}, pontos = #ids, caminho = ids,
                            ascendencia = n.ascendancyName and true or nil,
                            dano = ok and dano > 0 and 100 * ((saida.CombinedDPS or 0) - dano) / dano or 0 }
        end
      end
      local nivel = build.characterLevel or 1
      for gemId, gd in pairs(build.data.gems) do
        local ef = gd.grantedEffect
        local texto = ef and (ef.description or ""):lower() or ""
        if ef and not tem[gemId] and not ef.fromItem and not ef.fromTree and not ef.legacy and not (cc_fora and cc_fora[gd.name])
           and (ef.levels and ef.levels[1] and ef.levels[1].levelRequirement or 1) <= nivel
           and texto:find(rec.padrao) and (texto:find("gain") or texto:find("grant") or texto:find("generat") or texto:find("build")) then
          gemas[#gemas + 1] = { nome = gd.name, suporte = ef.support and true or nil }
        end
      end
      r[#r + 1] = { chave = rec.chave, usam = usam, nos = nos, gemas = gemas }
    end
  end
  return cc_json.encode(r)
end

function cc_mana()
  local o = build.calcsTab.mainOutput
  return cc_json.encode({ mana = o.ManaUnreserved or o.Mana or 0, gasta = o.ManaPerSecondCost or 0,
                          volta = (o.ManaRegenRecovery or 0) + (o.ManaLeechGainRate or 0) })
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
        self._carregada: tuple | None = None
        self._ate = 0.0  # até quando fica carregado mesmo parado
        self._base: dict[str, float] = {}
        self._extras: dict[str, tuple[tuple[int, int], ...]] = {}  # (nó, set de armas) marcados no painel, por build
        self.trocadas: dict[tuple, tuple[int, str]] = {}  # skill que mede no lugar da marcada, por build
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
                if time.monotonic() < self._ate:
                    continue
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
                futuro.set_exception(MotorIndisponivel(self.erro or t("motor não iniciou")))
                continue
            try:
                futuro.set_result(funcao())
            except Exception as e:
                futuro.set_exception(e)

    def _executar(self, funcao, espera: float = 120):
        if not self.instalado():
            raise MotorIndisponivel(t("o código do PoB2 não está em motor/pob2"))
        with self._trava:
            if self._thread is None:
                self._thread = threading.Thread(target=self._laco, daemon=True, name="motor-pob2")
                self._thread.start()
        futuro: Future = Future()
        self._fila.put((funcao, futuro))
        return futuro.result(timeout=espera)

    # --- operações (rodam dentro da thread do Lua) -----------------------
    def _garantir_build(self, caminho: Path) -> None:
        chave = self.chave(caminho)
        _, _, extras, escolhida = chave
        if self._carregada != chave:
            g = self._lua.globals()
            xml = caminho.read_text(encoding="utf-8")
            self._base = dict(g.cc_carregar(xml, caminho.stem).items())
            if extras:
                ids, sets = (self._lua.table_from(list(x)) for x in zip(*extras, strict=True))
                self._base = dict(g.cc_alocar(ids, sets).items())
            if escolhida:
                self._base = dict(g.cc_principal(*escolhida).items())
            # nas cópias do guia e do plano a skill já foi escolhida
            elif caminho.parent in (config.PASTA_BUILDS, pob.IMPORTADAS) and (r := g.cc_principal_que_mede()):
                self._base = dict(r[0].items())
                self.trocadas[chave] = (int(r[1]), str(r[2]))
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
                raise ItemInvalido(t("Não reconheci a base do item. Copie com Ctrl+C dentro do jogo, com o mouse em cima da peça."))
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
    def chave(self, caminho: Path) -> tuple:
        """O que define os números desta build: arquivo, pontos marcados no painel e skill que mede o dano."""
        return (str(caminho), caminho.stat().st_mtime, self._extras.get(str(caminho), ()), principal.escolhida(caminho))

    def base(self, caminho: Path) -> dict:
        """Os números da build como ela está."""
        def tarefa():
            self._garantir_build(caminho)
            return dict(self._base)
        return self._executar(tarefa)

    def skill_trocada(self, caminho: Path) -> tuple[int, str] | None:
        """(posição, nome) da skill que mede no lugar da marcada na build, quando a marcada não mede dano."""
        def tarefa():
            self._garantir_build(caminho)
            return self.trocadas.get(self.chave(caminho))
        return self._executar(tarefa)

    def nome_da_skill(self, caminho: Path, grupo: int) -> str | None:
        def tarefa():
            self._garantir_build(caminho)
            return self._lua.globals().cc_nome_da_skill(grupo)
        return self._executar(tarefa)

    def segurar(self) -> None:
        """O jogador está avaliando itens: fica carregado por mais tempo."""
        self._ate = time.monotonic() + OCIOSO_AVALIANDO

    def marcar_alocados(self, caminho: Path, ids: tuple[int, ...], sets: dict[int, int] | None = None) -> None:
        """Nós que o jogador já pôs no jogo mas ainda não estão no XML do PoB2. `sets`: set de armas dos que são de um só."""
        self._extras[str(caminho)] = tuple((i, (sets or {}).get(i, 0)) for i in ids)

    def marcados(self, caminho: Path) -> tuple[tuple[int, int], ...]:
        return self._extras.get(str(caminho), ())

    # --- seguir build ------------------------------------------------------
    def dicionario(self, caminho: Path) -> dict:
        """Passivas e gemas pelos códigos do jogo, e o texto dos itens únicos."""
        def tarefa():
            self._garantir_build(caminho)
            return json.loads(self._lua.globals().cc_dicionario())
        return self._executar(tarefa)

    def nivel_da_gema(self, caminho: Path, gema: str, nivel: int) -> int:
        def tarefa():
            self._garantir_build(caminho)
            return int(self._lua.globals().cc_nivel_da_gema(gema, nivel))
        return self._executar(tarefa)

    def dano_por_skill(self, caminho: Path) -> list[dict]:
        def tarefa():
            self._garantir_build(caminho)
            r = json.loads(self._lua.globals().cc_dano_por_skill())
            return r if isinstance(r, list) else []
        return self._executar(tarefa, espera=300)

    def testar(self, caminho: Path, testes: list[tuple[list[int], str | None, str | None]]) -> list[dict | None]:
        """Os números da build em cada teste: (passivas a mais, slot, texto do item). O que o PoB2 não lê volta como None."""
        def tarefa():
            self._garantir_build(caminho)
            uma, saidas = self._lua.globals().cc_testar, []
            for ids, slot, texto in testes:
                try:
                    r = uma(self._lua.table_from(list(ids)), slot, texto)
                    saidas.append(dict(r.items()) if r is not None else None)
                except Exception:
                    saidas.append(None)
            return saidas
        return self._executar(tarefa, espera=300)

    # --- melhorar o que uso --------------------------------------------------
    def runas(self, caminho: Path, slot: str) -> dict | None:
        """O ganho de cada runa que cabe na peça do slot; None quando ela não leva runa."""
        return self._json_da_build(caminho, lambda g: g.cc_runas(slot))

    def passivas_do_amuleto(self, caminho: Path, nomes: list[str]) -> dict | None:
        """O ganho de cada passiva, entre as de `nomes` (em inglês), posta no amuleto de hoje."""
        return self._json_da_build(caminho, lambda g: g.cc_passivas_do_amuleto(self._lua.table_from(nomes)))

    def joias(self, caminho: Path) -> dict:
        """Quantos engastes da árvore estão sem joia e o ganho de cada mod de joia num deles."""
        return self._json_da_build(caminho, lambda g: g.cc_joias())

    def juntos(self, caminho: Path, pecas: dict[str, dict], joia: dict | None) -> dict:
        """Dano e vida efetiva com várias melhorias ao mesmo tempo. `joia`: a mesma em todos os engastes vazios."""
        return self._json_da_build(caminho, lambda g: g.cc_juntos(json.dumps({"pecas": pecas, "joia": joia})))

    def mana(self, caminho: Path) -> dict:
        return self._json_da_build(caminho, lambda g: g.cc_mana())

    def _json_da_build(self, caminho: Path, funcao):
        def tarefa():
            self._garantir_build(caminho)
            r = funcao(self._lua.globals())
            return json.loads(r) if r else None
        return self._executar(tarefa, espera=300)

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
                raise MotorIndisponivel(t("o PoB2 não conseguiu montar a build"))
            return str(xml)
        return self._executar(tarefa, espera=300)

    def por_bonus(self, xml: str, linhas: str, nome: str) -> str:
        """A mesma build com estes mods permanentes no lugar dos anteriores, recalculada."""
        def tarefa():
            self._carregada = None
            novo = self._lua.globals().cc_bonus(xml, nome, linhas)
            self._carregada = None
            if not novo:
                raise MotorIndisponivel(t("o PoB2 não conseguiu refazer a build"))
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
            g = self._lua.globals()
            g.cc_fora = self._lua.table_from(dict.fromkeys(fora_do_jogo.FORA, True))  # o jogo não dá mais
            return json.loads(g.cc_suportes(grupo))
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


    def _com_fora(self, caminho: Path, funcao, espera: float = 600, luta: bool = False):
        """`luta`: mede como no meio da luta (matou e acertou agora há pouco, fúria cheia) e devolve a build como estava."""
        def tarefa():
            self._garantir_build(caminho)
            g = self._lua.globals()
            g.cc_fora = self._lua.table_from(dict.fromkeys(fora_do_jogo.FORA, True))  # o jogo não dá mais
            if not luta:
                return json.loads(funcao(g))
            g.cc_luta(True)
            try:
                return json.loads(funcao(g))
            finally:
                g.cc_luta(False)
        return self._executar(tarefa, espera=espera)

    def atributos(self, caminho: Path, luta: bool = False) -> dict:
        """Os números da build que a tela Atributos julga: mana, resistências, golpe máximo, atributos e espírito."""
        return self._com_fora(caminho, lambda g: g.cc_atr_base(), 120, luta)

    def atributos_das_passivas(self, caminho: Path, alcance: int, luta: bool = False) -> dict:
        return self._com_fora(caminho, lambda g: g.cc_atr_passivas(alcance), luta=luta)

    def atributos_das_runas(self, caminho: Path, slots: list[str], luta: bool = False) -> dict:
        return self._com_fora(caminho, lambda g: g.cc_atr_runas(self._lua.table_from(slots)), luta=luta)

    def atributos_dos_suportes(self, caminho: Path, luta: bool = False) -> dict:
        return self._com_fora(caminho, lambda g: g.cc_atr_suportes(), luta=luta)

    def atributos_do_espirito(self, caminho: Path, luta: bool = False) -> dict:
        def medir(g):
            try:
                return g.cc_atr_espirito()
            finally:
                # pôr e tirar dezenas de skills deixa as contas seguintes bem mais lentas, com os mesmos números:
                # a build é aberta de novo no próximo pedido
                self._carregada = None
        return self._com_fora(caminho, medir, luta=luta)

    def atributos_somados(self, caminho: Path, passos: list[dict], luta: bool = False) -> list:
        """A build depois de cada passo, somando: {"no": id} põe a passiva, {"tirar": nome} tira o suporte,
        {"runa": {"slot", "nome", "n"}} põe a runa na peça."""
        return self._com_fora(caminho, lambda g: g.cc_atr_passos(json.dumps(passos)), luta=luta)

    def atributos_dos_itens(self, caminho: Path, itens: list[dict], luta: bool = False) -> dict:
        """Cada peça ({"slot", "texto"}) no lugar da de hoje; `i` é a posição dela no pedido, a partir de 1."""
        return self._com_fora(caminho, lambda g: g.cc_atr_itens(json.dumps(itens)), luta=luta)

    def atributos_das_armas(self, caminho: Path, itens: list[dict], luta: bool = False) -> dict:
        """A outra mão de quem usa arma de duas mãos, com a Giant's Blood: uma arma igual e cada peça de `itens`."""
        return self._com_fora(caminho, lambda g: g.cc_atr_armas(json.dumps(itens)), luta=luta)

    def recursos_de_classe(self, caminho: Path, recursos: list[dict], luta: bool = False) -> list:
        return self._com_fora(caminho, lambda g: g.cc_atr_recursos(json.dumps(recursos)), luta=luta)

motor = Motor()
