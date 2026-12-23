"""Converte dados do Path of Building 2 (Lua) para JSON.
Fonte: instalação local do PoB2 (MIT). Dados de jogo (c) Grinding Gear Games.
Uso: python3 extrair_dados_pob2.py <pasta_pob2> <pasta_saida>
"""
import json, sys, os
from lupa import LuaRuntime, lua_type

pob, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
lua = LuaRuntime(unpack_returned_tuples=True)

def conv(v, depth=0):
    if lua_type(v) == 'table':
        keys = list(v.keys())
        if keys and all(isinstance(k, (int, float)) for k in keys) and sorted(keys) == list(range(1, len(keys)+1)):
            return [conv(v[i], depth+1) for i in range(1, len(keys)+1)]
        d = {}
        for k in keys:
            d[str(k)] = conv(v[k], depth+1)
        return d
    return v

def run_file(rel):
    with open(os.path.join(pob, rel), encoding='utf-8') as f:
        return lua.execute(f.read())

def save(name, data):
    p = os.path.join(out, name)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print(name, os.path.getsize(p)//1024, 'KB')

# áreas
areas = lua.table()
fn = run_file('Data/WorldAreas.lua')
fn(areas)
save('areas.json', conv(areas))

# mods de item
save('mods_item.json', conv(run_file('Data/ModItem.lua')))
# stats do trade
save('trade_stats.json', conv(run_file('Data/TradeSiteStats.lua')))

# bases de item (todas as categorias)
import glob
bases = lua.table()
for path in sorted(glob.glob(os.path.join(pob, 'Data', 'Bases', '*.lua'))):
    with open(path, encoding='utf-8') as f:
        src = f.read()
    try:
        fn = lua.execute(src)
        fn(bases)
    except Exception as e:
        print('falha em', os.path.basename(path), e)
save('bases.json', conv(bases))

# gems
save('gems.json', conv(run_file('Data/Gems.lua')))

# essências: o mod que cada uma garante em cada tipo de item
mods_todos = {**conv(run_file('Data/ModItem.lua')), **conv(run_file('Data/ModItemExclusive.lua'))}
essencias = {}
for e in conv(run_file('Data/Essence.lua')).values():
    garante = {}
    for tipo, id_ in e['mods'].items() if isinstance(e['mods'], dict) else ():
        m = mods_todos.get(id_)
        if m and '1' in m:
            hashes = m.get('tradeHashes') or {}
            garante[tipo] = {'texto': m['1'], 'lado': m.get('type'), 'trade': next(iter(hashes), None)}
    if garante:
        essencias[e['name']] = dict(sorted(garante.items()))
save('essencias.json', dict(sorted(essencias.items())))
