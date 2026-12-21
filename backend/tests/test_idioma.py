"""Idiomas do painel: português (origem), inglês e espanhol."""
from app import arvore, colar, idioma, traducao
from app.idioma import t


def _no(lingua: str):
    return idioma.definir(lingua)


def test_texto_sem_traducao_fica_em_portugues():
    marca = _no("en")
    try:
        assert t("Frase que ninguém traduziu {0}", 3) == "Frase que ninguém traduziu 3"
    finally:
        idioma._atual.reset(marca)


def test_idioma_desconhecido_vale_portugues():
    marca = _no("xx")
    try:
        assert idioma.atual() == "pt"
    finally:
        idioma._atual.reset(marca)


def test_valores_e_textos_conhecidos(monkeypatch):
    monkeypatch.setattr(idioma, "dicionario", lambda _l: {"Olá, {0}": "Hello, {0}", "motor parado": "engine stopped"})
    marca = _no("en")
    try:
        assert t("Olá, {0}", "motor parado") == "Hello, engine stopped"
        assert idioma.traduzir_textos({"a": ["motor parado", 2], "b": "outro"}) == {"a": ["engine stopped", 2], "b": "outro"}
    finally:
        idioma._atual.reset(marca)


def test_em_ingles_os_textos_do_jogo_ficam_no_original():
    marca = _no("en")
    try:
        assert traducao.mod("+20 to maximum Mana") == "+20 to maximum Mana"
        assert traducao.gema("Fireball") == "Fireball"
        assert arvore._pt() == {}
    finally:
        idioma._atual.reset(marca)


def test_em_espanhol_os_textos_do_jogo_vem_do_jogo():
    marca = _no("es")
    try:
        assert traducao.gema("Fireball") == "Bola de fuego"
        assert traducao.mod("30% increased Evasion Rating") == "Evasión aumentada un 30%"
        assert arvore._pt()
    finally:
        idioma._atual.reset(marca)


def test_item_copiado_em_espanhol():
    item = colar.ler("""Clase de objeto: Armaduras corporales
Rareza: Raro
Grito Funesto
Jubón de cuero
--------
Evasión: 120
--------
Requiere: Nivel 38, 61 Des
--------
Nivel de objeto: 80
--------
Evasión aumentada un 30%
--------
Corrupto
""")
    assert (item.raridade, item.base) == ("Rare", "Leather Vest")
    assert item.campos["Requires"] == "Level 38, 61 Dex"
    assert item.estados == ["Corrupted"]
    assert [m.ingles for m in item.mods] == ["30% increased Evasion Rating"]
    assert not item.nao_lidas


def test_api_responde_no_idioma_do_cookie():
    from fastapi.testclient import TestClient

    from app.main import app
    cliente = TestClient(app, base_url="http://127.0.0.1")
    cliente.cookies.set("idioma", "en")
    r = cliente.get("/api/arvore/no", params={"build": "nao-existe.xml", "id": 1})
    assert r.status_code == 404
    assert r.json()["detail"] == idioma.dicionario("en").get("Build não encontrada na pasta do PoB2", "Build não encontrada na pasta do PoB2")


def test_moeda_runa_e_essencia_em_espanhol():
    from app import avulsos
    idioma.definir("es")
    try:
        a = avulsos.ler("Rareza: Objeto monetario\nOrbe divino\n--------\nTamaño de la pila: 3/20\n")
        assert (a.nome, a.nome_pt, a.quantidade) == ("Divine Orb", "Orbe divino", 3)
        assert avulsos.ler("Rareza: Objeto monetario\nRuna desértica menor\n").nome == "Lesser Desert Rune"
        assert avulsos.ler("Rareza: Objeto monetario\nEsencia del cuerpo superior\n").nome == "Greater Essence of the Body"
    finally:
        idioma.definir("pt")
