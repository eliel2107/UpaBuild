"""Gemas de suporte que o jogo não dá mais, mas que o PoB2 ainda conhece.

Lista tirada das notas oficiais da versão 1.0.0 do Path of Exile 2 ("Can no longer be obtained"). O painel não as
recomenda; quando o guia usa uma delas, avisa.
"""
from __future__ import annotations

_FAMILIAS = {
    "Alignment": ("I", "II", "III"), "Armour Break": ("I", "II", "III"), "Barbs": ("III",),
    "Bleed": ("I", "II", "III", "IV"), "Bounty": ("II",), "Fire Penetration": ("II",),
    "Inexorable Critical": ("I", "II"), "Persistent Ground": ("III",), "Pin": ("II", "III"),
    "Poison": ("I", "II", "III"), "Practical Magic": ("II",), "Projectile Acceleration": ("III",),
    "Rapid Attacks": ("III",), "Reinforced Totems": ("I", "II"), "Remnant Potency": ("III",),
    "Upwelling": ("I", "II"), "Urgent Totems": ("III",),
}
_AVULSAS = (
    "Admixture", "Blindside", "Branching Fissures", "Brutus' Brain", "Catha's Brilliance", "Catharsis",
    "Cold Penetration", "Commiserate", "Crackling Barrier", "Excise", "Execrate", "Fire Penetration", "Incision",
    "Lightning Penetration", "Overreach", "Pinpoint Critical", "Refutation", "Rending Apex", "Syzygy", "Volatility",
)
FORA = frozenset({f"{nome} {grau}" for nome, graus in _FAMILIAS.items() for grau in graus} | set(_AVULSAS))


def fora(nome: str) -> bool:
    """Se a gema não cai mais no jogo."""
    return nome in FORA
