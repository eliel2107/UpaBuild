"""Gera dados/galeria.json: onde fica a figura de cada classe e ascendência nas folhas do PoB2, com o nome em cada idioma.

Com isso o fundo das telas aparece sem esperar o motor. Refazer quando `motor/pob2` mudar de versão.
Uso, na raiz do projeto: backend\\.venv\\Scripts\\python ferramentas/gerar_galeria.py <uma build do PoB2>.xml
"""
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
from app import traducao  # noqa: E402
from app.motor import motor  # noqa: E402

arte = motor.arte(Path(sys.argv[1]).resolve())
salas = [{"classe": s["classe"], "nome": s["nome"], "img": s["img"]} for s in arte["galeria"]]
for lingua in ("pt", "es"):
    nomes = {n: traducao._pagina(n, lingua) or n for s in salas for n in (s["nome"], s["classe"])}
    for s in salas:
        s[lingua] = nomes[s["nome"]]
        s["classe_" + lingua] = nomes[s["classe"]]
saida = {"versao": arte["versao"], "figuras": {s["img"]: arte["sprites"][s["img"]] for s in salas}, "salas": salas}
(RAIZ / "dados" / "galeria.json").write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print(f"{len(salas)} figuras, árvore {arte['versao']}")
sys.stdout.flush()
os._exit(0)  # a thread do motor não termina sozinha
