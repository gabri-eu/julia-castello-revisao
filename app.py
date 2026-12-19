"""Ponto de entrada do app: configura a página e a navegação.

Para rodar no computador:  streamlit run app.py

Cada ferramenta é uma página na pasta `paginas/`. Para criar uma ferramenta
nova, crie o arquivo da página e acrescente uma linha em PAGINAS abaixo.
"""

import streamlit as st

from utils.ui import aplicar_estilo

st.set_page_config(
    page_title="Mesa de Revisão",
    page_icon=":material/menu_book:",
    layout="centered",
    initial_sidebar_state="expanded",  # o app é usado no computador
)
aplicar_estilo()

PAGINAS = [
    st.Page("paginas/busca.py", title="Busca", icon=":material/search:", default=True),
    st.Page("paginas/pente_fino.py", title="Pente-fino", icon=":material/spellcheck:"),
    st.Page("paginas/consistencia.py", title="Consistência", icon=":material/rule:"),
    st.Page("paginas/legibilidade.py", title="Legibilidade", icon=":material/insights:"),
    st.Page("paginas/contador.py", title="Contador", icon=":material/format_list_numbered:"),
    st.Page("paginas/guia.py", title="Guia", icon=":material/help:"),
]

st.navigation(PAGINAS, position="top").run()
