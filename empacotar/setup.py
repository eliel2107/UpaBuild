"""Gera o programa e o .msi com o cx_Freeze. Use `empacotar/gerar.ps1`, que prepara tudo antes e monta os downloads."""
import sys
from pathlib import Path

from cx_Freeze import Executable, setup

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
POB = RAIZ / "motor" / "pob2"
VERSAO = (RAIZ / "VERSAO").read_text(encoding="utf-8").strip()
sys.path.insert(0, str(RAIZ / "backend"))


def arquivos() -> list[tuple[str, str]]:
    """Só o que o painel usa: do PoB2 ficam de fora o histórico, os executáveis, o exportador
    e as imagens das árvores antigas (a estrutura delas vai, para abrir builds de ligas passadas)."""
    lista = [(RAIZ / "dados", "dados"), (RAIZ / "frontend" / "dist", "frontend/dist"), (RAIZ / "motor" / "shim", "motor/shim"),
             (POB / "LICENSE.md", "motor/pob2/LICENSE.md"), (POB / "manifest.xml", "motor/pob2/manifest.xml"),
             (POB / "runtime" / "lua", "motor/pob2/runtime/lua"), *[(RAIZ / n, n) for n in ("AVISOS.md", "README.md", "LICENSE", "TERMOS.md", "PRIVACIDADE.md", "VERSAO")]]
    for item in (POB / "src").iterdir():
        if item.name not in ("Export", "TreeData"):
            lista.append((item, f"motor/pob2/src/{item.name}"))
    for versao in (POB / "src" / "TreeData").iterdir():
        destino = f"motor/pob2/src/TreeData/{versao.name}"
        if versao.name == "1_0":
            lista.append((versao, destino))
        elif versao.is_dir():
            lista += [(a, f"{destino}/{a.name}") for a in versao.iterdir() if a.suffix in (".lua", ".json")]
    return [(str(origem), destino) for origem, destino in lista if origem.exists()]


setup(
    name="UpaBuild",
    version=VERSAO,
    description="UpaBuild",
    author="Eliel",
    options={
        "build_exe": {
            "build_exe": str(AQUI / "saida" / "programa"),
            "packages": ["app", "uvicorn", "lupa", "httpx", "anyio", "websockets", "httptools", "webview", "clr_loader", "pythonnet"],
            "excludes": ["tkinter", "pytest", "unittest", "PIL", "test", "uvloop"],
            "include_files": arquivos(),
            "include_msvcr": True,
            "replace_paths": [("*", "")],  # não grava no programa os caminhos do computador que o gerou
        },
        "bdist_msi": {
            "dist_dir": str(AQUI / "saida"),
            "bdist_dir": str(AQUI / "saida" / "msi-tmp"),
            "upgrade_code": "{6F0B0C52-6E0D-4B5B-9C1E-2D6E2C1B8A41}",  # fixo: é o que faz a versão nova substituir a antiga
            "all_users": False,  # instala só para o usuário, sem pedir administrador
            "initial_target_dir": r"[LocalAppDataFolder]\Programs\UpaBuild",
            "install_icon": str(AQUI / "icone.ico"),
            "output_name": "UpaBuild.msi",
            "summary_data": {"author": "Eliel", "comments": "Painel de apoio para Path of Exile 2. Sem afiliação com a GGG."},
        },
    },
    executables=[Executable(
        str(RAIZ / "backend" / "painel.py"), base="gui", target_name="UpaBuild.exe", icon=str(AQUI / "icone.ico"),
        shortcut_name="UpaBuild", shortcut_dir="ProgramMenuFolder",
    )],
)
