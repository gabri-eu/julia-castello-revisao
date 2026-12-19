"""Página: Guia.

Mostra o guia de uso para o público geral. O texto fica em docs/GUIA.md,
que também pode ser lido direto no GitHub: para mudar o guia, edite só o arquivo.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

GUIA = Path(__file__).resolve().parent.parent / "docs" / "GUIA.md"

st.markdown(GUIA.read_text(encoding="utf-8"))
