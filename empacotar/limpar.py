"""Tira dos .pyc do programa os caminhos do computador que o gerou e confere que não sobrou nenhum."""
import marshal
import sys
from pathlib import Path
from types import CodeType

lib = Path(sys.argv[1]) / "lib"
usuario = str(Path.home())
marcas = [m.encode() for m in (usuario, usuario.replace("\\", "/"), usuario.replace("\\", "\\\\"))]


def sem_caminho(codigo: CodeType, nome: str) -> CodeType:
    internos = tuple(sem_caminho(c, nome) if isinstance(c, CodeType) else c for c in codigo.co_consts)
    return codigo.replace(co_filename=nome, co_consts=internos)


limpos = 0
for arquivo in lib.rglob("*.pyc"):
    dados = arquivo.read_bytes()
    if any(m in dados for m in marcas):
        nome = arquivo.relative_to(lib).with_suffix(".py").as_posix()
        arquivo.write_bytes(dados[:16] + marshal.dumps(sem_caminho(marshal.loads(dados[16:]), nome)))
        limpos += 1
sobrou = [a for a in lib.parent.rglob("*") if a.is_file() and "pob2" not in a.parts and any(m in a.read_bytes() for m in marcas)]
print(f"{limpos} arquivos limpos")
if sobrou:
    sys.exit("ainda há caminho deste computador em: " + ", ".join(str(a) for a in sobrou[:5]))
