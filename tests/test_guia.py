"""Testes da página Guia: ela abre e o guia fala de todas as ferramentas do menu."""

from __future__ import annotations

import ast
from pathlib import Path

from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parent.parent


def _titulos_do_menu() -> list[str]:
    """Títulos das páginas em PAGINAS, no app.py (sem executar o app)."""
    arvore = ast.parse((RAIZ / "app.py").read_text(encoding="utf-8"))
    titulos = []
    for no in ast.walk(arvore):
        if isinstance(no, ast.Call) and getattr(no.func, "attr", "") == "Page":
            for kw in no.keywords:
                if kw.arg == "title":
                    titulos.append(kw.value.value)
    return titulos


def test_pagina_guia_abre_e_mostra_o_texto():
    app = AppTest.from_file(str(RAIZ / "paginas" / "guia.py")).run()
    assert not app.exception
    texto = "\n".join(m.value for m in app.markdown)
    assert "Guia da Mesa de Revisão" in texto


def test_guia_tem_uma_secao_por_ferramenta():
    guia = (RAIZ / "docs" / "GUIA.md").read_text(encoding="utf-8")
    secoes = {linha[3:].strip() for linha in guia.splitlines() if linha.startswith("## ")}
    ferramentas = [t for t in _titulos_do_menu() if t != "Guia"]
    assert ferramentas, "não achei as páginas no app.py"
    faltando = [t for t in ferramentas if t not in secoes]
    assert not faltando, f"Ferramentas sem seção no docs/GUIA.md: {faltando}"
