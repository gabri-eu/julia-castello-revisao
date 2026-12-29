"""Testes da página Consistência, que também aponta os deslizes de escrita (sem internet)."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from ferramentas import consistencia, pente_fino

RAIZ = Path(__file__).resolve().parent.parent


def _abrir_com_exemplo() -> AppTest:
    # Abre pelo app.py, como no uso real: os atalhos para a Busca só existem com o menu montado.
    app = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)
    app.switch_page("paginas/consistencia.py").run()
    assert not app.exception
    exemplo = next(b for b in app.button if b.label == "Usar um texto de exemplo")
    exemplo.click().run()
    assert not app.exception
    return app


def _rotulos(app: AppTest) -> list[str]:
    return [e.label.split(" · ")[0] for e in app.expander]


def test_menu_nao_tem_mais_a_aba_pente_fino():
    menu = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert "pente_fino" not in menu
    assert "paginas/consistencia.py" in menu
    assert not (RAIZ / "paginas" / "pente_fino.py").exists()


def test_exemplo_mostra_variacoes_e_deslizes():
    app = _abrir_com_exemplo()
    textos = [m.value for m in app.markdown]
    assert "##### Variações" in textos
    assert "##### Deslizes de escrita" in textos
    rotulos = _rotulos(app)
    assert any(r in consistencia.CATEGORIAS.values() for r in rotulos)
    assert any(r in pente_fino.CATEGORIAS.values() for r in rotulos)
    assert [t.label for t in app.tabs] == ["Lista", "Texto marcado", "Texto corrigido"]
    corrigido = app.code[0].value
    assert "ideia" in corrigido and "idéia" not in corrigido


def test_sem_deslizes_marcados_fica_so_a_consistencia():
    app = _abrir_com_exemplo()
    for caixa in app.checkbox:
        if caixa.key.startswith("cs_pf_"):
            caixa.uncheck()
    app.run()
    assert not app.exception
    rotulos = _rotulos(app)
    assert not any(r in pente_fino.CATEGORIAS.values() for r in rotulos)
    assert any(r in consistencia.CATEGORIAS.values() for r in rotulos)
    assert not app.tabs  # sem deslizes, não há texto marcado nem corrigido


def test_so_deslizes_marcados():
    app = _abrir_com_exemplo()
    for caixa in app.checkbox:
        if caixa.key.startswith("cs_cat_"):
            caixa.uncheck()
    app.run()
    assert not app.exception
    rotulos = _rotulos(app)
    assert any(r in pente_fino.CATEGORIAS.values() for r in rotulos)
    assert not any(r in consistencia.CATEGORIAS.values() for r in rotulos)


def test_limpar_desmarca_tudo():
    app = _abrir_com_exemplo()
    app.button(key="cs_limpar").click().run()
    assert not app.exception
    assert [i.value for i in app.info] == ["Marque pelo menos uma verificação na barra lateral."]
    caixas = [c for c in app.checkbox if c.key.startswith(("cs_cat_", "cs_pf_"))]
    assert len(caixas) == len(consistencia.CATEGORIAS) + len(pente_fino.CATEGORIAS)
    assert not any(c.value for c in caixas)


def test_guia_nao_fala_mais_de_uma_aba_pente_fino():
    guia = (RAIZ / "docs" / "GUIA.md").read_text(encoding="utf-8")
    assert "## Pente-fino" not in guia
    assert "quatro ferramentas" in guia
