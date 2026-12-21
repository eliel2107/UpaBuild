"""Troca o ícone do Setup.exe: o IExpress põe sempre a caixa genérica do Windows e não tem opção para outro."""
import ctypes
import struct
import sys
from ctypes import wintypes as w
from pathlib import Path

ICONE, GRUPO, INGLES = 3, 14, 0x409
k = ctypes.WinDLL("kernel32", use_last_error=True)
k.LoadLibraryExW.restype = k.BeginUpdateResourceW.restype = w.HANDLE
k.UpdateResourceW.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, w.WORD, ctypes.c_char_p, w.DWORD]
k.EndUpdateResourceW.argtypes = [w.HANDLE, w.BOOL]
VISITA = ctypes.WINFUNCTYPE(w.BOOL, w.HMODULE, ctypes.c_void_p, ctypes.c_void_p, w.WORD, ctypes.c_void_p)
k.EnumResourceLanguagesW.argtypes = [w.HMODULE, ctypes.c_void_p, ctypes.c_void_p, VISITA, ctypes.c_void_p]
NOMES = ctypes.WINFUNCTYPE(w.BOOL, w.HMODULE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
k.EnumResourceNamesW.argtypes = [w.HMODULE, ctypes.c_void_p, NOMES, ctypes.c_void_p]


def certo(resposta) -> None:
    if not resposta:
        raise ctypes.WinError(ctypes.get_last_error())


def existentes(exe: str, tipo: int) -> list[tuple[int, int]]:
    """(número, idioma) de cada recurso do tipo."""
    modulo, saida = k.LoadLibraryExW(exe, None, 2), []
    certo(modulo)

    @NOMES
    def nome(m, t, n, _):
        @VISITA
        def lingua(_m, _t, _n, idioma, _p):
            saida.append((n, idioma))
            return True
        k.EnumResourceLanguagesW(m, t, n, lingua, None)
        return True
    k.EnumResourceNamesW(modulo, tipo, nome, None)
    k.FreeLibrary(w.HMODULE(modulo))
    return saida


exe, ico = sys.argv[1], Path(sys.argv[2]).read_bytes()
quantas = struct.unpack("<H", ico[4:6])[0]
grupos, antigos = existentes(exe, GRUPO), existentes(exe, ICONE)
troca = k.BeginUpdateResourceW(exe, False)
certo(troca)
for numero, idioma in antigos:
    certo(k.UpdateResourceW(troca, ICONE, numero, idioma, None, 0))
indice = ico[:6]
for i in range(quantas):
    entrada = ico[6 + 16 * i:22 + 16 * i]
    tamanho, onde = struct.unpack("<II", entrada[8:])
    certo(k.UpdateResourceW(troca, ICONE, i + 1, INGLES, ico[onde:onde + tamanho], tamanho))
    indice += entrada[:12] + struct.pack("<H", i + 1)
for numero, idioma in grupos:
    certo(k.UpdateResourceW(troca, GRUPO, numero, idioma, indice, len(indice)))
certo(k.EndUpdateResourceW(troca, False))
print(f"ícone trocado: {quantas} tamanhos")
