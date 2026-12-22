"""Procura nos downloads prontos o nome e as pastas do computador que os gerou. Sai com erro se achar."""
import io
import re
import socket
import sys
import zipfile
from pathlib import Path

saida = Path(sys.argv[1])
usuario = Path.home().name
termos = [socket.gethostname(), str(Path.home()), f"Users\\\\{usuario}", f"Users__{usuario}", str(Path(__file__).resolve().parent.parent)]
termos += [t.replace("\\", "/") for t in termos] + [re.sub(r"[^A-Za-z0-9_.]", "_", t) for t in termos if len(t) > 12]
marcas = {t.lower().encode(c) for t in termos for c in ("utf-8", "utf-16-le")}


def achados(nome: str, dados: bytes) -> list[str]:
    baixo = dados.lower()
    lista = [nome] if any(m in baixo for m in marcas) else []
    if nome.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            lista += [x for i in z.infolist() for x in achados(f"{nome}!{i.filename}", z.read(i))]
    return lista


# O .cab do Setup.exe é comprimido, por isso o .msi que vai dentro dele é conferido à parte
ruins = [x for n in ("UpaBuild-Portable.zip", "UpaBuild.msi", "UpaBuild-Setup.exe") for x in achados(n, (saida / n).read_bytes())]
if ruins:
    sys.exit("há dados deste computador em: " + ", ".join(ruins[:5]))
print("nenhum dado deste computador nos downloads")
