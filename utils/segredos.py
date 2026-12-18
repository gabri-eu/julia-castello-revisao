"""Leitura de chaves de API sem deixá-las no código.

Procura primeiro nas variáveis de ambiente e depois em `.streamlit/secrets.toml`
(no Streamlit Cloud: Settings > Secrets). Nunca coloque chaves no GitHub.
"""

from __future__ import annotations

import os


def obter_segredo(nome: str) -> str:
    """Devolve o valor do segredo `nome`, ou "" se não estiver configurado."""
    valor = os.environ.get(nome, "").strip()
    if valor:
        return valor
    try:
        import streamlit as st

        return str(st.secrets.get(nome, "")).strip()
    except Exception:  # sem arquivo de segredos, ou fora do Streamlit
        return ""
