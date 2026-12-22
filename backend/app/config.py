"""Configuração do painel.

Cada valor vem, nesta ordem, de: variável de ambiente, `config.json` na pasta de dados do painel,
e por fim o que for achado no computador (pasta Documentos, bibliotecas da Steam).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

INSTALADO = bool(getattr(sys, "frozen", False))  # rodando pelo .exe, e não pelo código-fonte
RAIZ = Path(sys.executable).resolve().parent if INSTALADO else Path(__file__).resolve().parents[2]
DADOS = RAIZ / "dados"
try:
    VERSAO = (RAIZ / "VERSAO").read_text(encoding="utf-8").strip()
except OSError:
    VERSAO = "?"
FRONT_DIST = RAIZ / "frontend" / "dist"
# O que o painel grava (marcas da árvore, imagens guardadas, cópias). Fora da pasta do programa quando
# instalado, para sobreviver a uma atualização.
# Na versão portátil (marcada pelo arquivo portatil.txt) fica junto do programa, como no PoB2 portátil.
if not INSTALADO:
    ESTADO = RAIZ / "estado"
elif (RAIZ / "portatil.txt").is_file():
    ESTADO = RAIZ / "meus-dados"
else:
    ESTADO = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "UpaBuild"


def _arquivo_de_config() -> dict:
    try:
        d = json.loads((ESTADO / "config.json").read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def copia() -> str:
    """Qual cópia do programa é esta: a instalada, uma portátil ou a do código. Cada uma tem a sua pasta de dados."""
    return hashlib.sha256(str(ESTADO.resolve()).lower().encode()).hexdigest()[:16]


def _registro(chave: str, valor: str) -> str | None:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chave) as k:
            return os.path.expandvars(str(winreg.QueryValueEx(k, valor)[0]))
    except (ImportError, OSError):
        return None


def _achar_builds() -> Path:
    """Pasta de builds do PoB2, dentro de Documentos (que pode estar no OneDrive)."""
    documentos = [_registro(r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders", "Personal"),
                  Path.home() / "OneDrive" / "Documentos", Path.home() / "OneDrive" / "Documents", Path.home() / "Documents"]
    pastas = [Path(d) / "Path of Building (PoE2)" / "Builds" for d in documentos if d]
    return next((p for p in pastas if p.is_dir()), pastas[0])


def _achar_log() -> Path:
    """Client.txt do jogo: procura em todas as bibliotecas da Steam e na instalação própria da GGG.
    Havendo mais de um, vale o usado por último."""
    steam = Path(_registro(r"Software\Valve\Steam", "SteamPath") or r"C:\Program Files (x86)\Steam")
    bibliotecas = [steam]
    try:
        vdf = (steam / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        bibliotecas += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf)]
    except OSError:
        pass
    logs = [b / "steamapps" / "common" / "Path of Exile 2" / "logs" / "Client.txt" for b in bibliotecas]
    logs.append(Path(r"C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2\logs\Client.txt"))
    logs.append(Path(r"C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2 - poe2_production\logs\Client.txt"))
    existentes = [p for p in logs if p.is_file()]
    return max(existentes, key=lambda p: p.stat().st_mtime) if existentes else logs[0]


_ESCOLHAS = _arquivo_de_config()


def _valor(variavel: str, chave: str) -> str | None:
    return os.environ.get(variavel) or _ESCOLHAS.get(chave) or None


PASTA_BUILDS = Path(_valor("POE2CC_BUILDS", "builds") or _achar_builds())
CLIENT_TXT = Path(_valor("POE2CC_CLIENT_TXT", "client_txt") or _achar_log())
LIGA = _valor("POE2CC_LIGA", "liga") or "Conquerors of Wraeclast"
# Onde ficam os arquivos de preços, um por liga: endereço https ou pasta no computador (para testar).
PRECOS = _valor("POE2CC_PRECOS", "precos") or "https://raw.githubusercontent.com/eliel2107/UpaBuild/precos"

# O leitor de builds nunca abre este arquivo do PoB2: ele guarda o login da conta. Só `conta.py` o usa, com a
# atualização automática ligada pelo jogador.
ARQUIVOS_PROIBIDOS = {"settings.xml"}

CAP_RESISTENCIA = 75
