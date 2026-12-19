"""Página: Pente-fino.

Cole um texto (ou envie um .docx) e veja deslizes de digitação, pontuação,
grafia e estilo, cada um com a explicação. A lógica fica em ferramentas/pente_fino.py.
"""

from __future__ import annotations

import html
from collections import Counter

import streamlit as st

from ferramentas.contador import preparar
from ferramentas.pente_fino import CATEGORIAS, Achado, contexto, corrigir, numero_do_paragrafo, revisar
from utils.ui import campo_de_arquivo

MAX_CARACTERES = 100_000
MAX_POR_CATEGORIA = 60
# Categorias em que vale mostrar a troca sugerida ao lado da explicação.
COM_TROCA_VISIVEL = {"frequentes", "acordo", "redundancias", "repeticao"}

EXEMPLO = (
    "A idéia de lançar a nova linha surgiu há dois anos atrás , quando a equipe decidiu "
    "repensar a auto-estima da marca.Foi uma surpresa inesperada para todos.\n\n"
    "- Fazem dez anos que esperamos por isso, disse a diretora.\n\n"
    "O brinde grátis vale à partir de segunda-feira e e o desconto chega a 30 %. "
    "Quem quizer participar deve se inscrever até o dia 15 (as vagas são limitadas."
)


def _usar_exemplo() -> None:
    st.session_state["pf_texto"] = EXEMPLO


def _chave_categoria(categoria: str) -> str:
    return f"pf_cat_{categoria}"


def _marcar(categorias: set[str]) -> None:
    for categoria in CATEGORIAS:
        st.session_state[_chave_categoria(categoria)] = categoria in categorias


def _barra_lateral() -> list[str]:
    """As verificações ficam na barra lateral; devolve as marcadas."""
    with st.sidebar:
        st.markdown("#### O que verificar")
        col1, col2 = st.columns(2)
        col1.button("Marcar todas", on_click=_marcar, args=(set(CATEGORIAS),), width="stretch")
        col2.button("Limpar", on_click=_marcar, args=(set(),), width="stretch")
        for categoria, nome in CATEGORIAS.items():
            st.session_state.setdefault(_chave_categoria(categoria), True)
            st.checkbox(nome, key=_chave_categoria(categoria), persist_state="session")
    return [c for c in CATEGORIAS if st.session_state.get(_chave_categoria(c))]


def _visivel(trecho: str, categoria: str) -> str:
    """Mostra espaços como · quando o achado é sobre espaços."""
    if categoria in ("espacos", "aspas_tracos") or not trecho.strip():
        return trecho.replace(" ", "·").replace("\u00a0", "·").replace("\t", "→")
    return trecho


def _texto_marcado(texto: str, achados: list[Achado]) -> str:
    partes, pos = [], 0
    for a in achados:
        partes.append(html.escape(texto[pos:a.inicio]))
        dica = a.mensagem + (f" → {a.sugestao}" if a.sugestao and a.sugestao.strip() else "")
        trecho = html.escape(_visivel(texto[a.inicio:a.fim], a.categoria))
        partes.append(f'<mark class="pf-{a.categoria}" title="{html.escape(dica)}">{trecho}</mark>')
        pos = a.fim
    partes.append(html.escape(texto[pos:]))
    return f'<div class="pf-texto">{"".join(partes)}</div>'


def _lista(texto: str, achados: list[Achado]) -> str:
    itens = []
    for a in achados[:MAX_POR_CATEGORIA]:
        antes, trecho, depois = contexto(texto, a)
        paragrafo = numero_do_paragrafo(texto, a.inicio)
        troca = ""
        if a.categoria in COM_TROCA_VISIVEL and a.sugestao:
            troca = f" → <b>{html.escape(a.sugestao)}</b>"
        itens.append(
            f'<li><span class="pf-par">§ {paragrafo}</span>'
            f'<span class="pf-contexto">{html.escape(antes)}'
            f'<mark class="pf-{a.categoria}">{html.escape(_visivel(trecho, a.categoria))}</mark>'
            f"{html.escape(depois)}</span>"
            f'<span class="pf-msg">{html.escape(a.mensagem)}{troca}</span></li>'
        )
    resto = len(achados) - MAX_POR_CATEGORIA
    if resto > 0:
        itens.append(f'<li><span class="pf-msg">… e mais {resto} (veja na aba “Texto marcado”).</span></li>')
    return f'<ul class="pf-lista">{"".join(itens)}</ul>'


def _mostrar_lista(texto: str, achados: list[Achado]) -> None:
    por_categoria: dict[str, list[Achado]] = {}
    for a in achados:
        por_categoria.setdefault(a.categoria, []).append(a)
    for categoria, nome in CATEGORIAS.items():
        lista = por_categoria.get(categoria)
        if not lista:
            continue
        with st.expander(f"{nome} · {len(lista)}", expanded=len(lista) <= 8):
            st.html(_lista(texto, lista))
            termos = list(dict.fromkeys(a.conferir for a in lista if a.conferir))[:12]
            if termos:
                st.caption("Conferir nas fontes:")
                with st.container(horizontal=True, gap="small"):
                    for termo in termos:
                        st.page_link(
                            "paginas/busca.py", label=termo, icon=":material/search:", query_params={"q": termo}
                        )


def _mostrar_resultado(texto: str, escolhidas: list[str]) -> None:
    achados = revisar(texto, escolhidas)
    if not achados:
        st.success("Nada encontrado nas verificações marcadas.", icon=":material/task_alt:")
        return

    contagem = Counter(a.categoria for a in achados)
    chips = "".join(
        f'<span class="pf-chip pf-{c}">{html.escape(CATEGORIAS[c])} · {contagem[c]}</span>'
        for c in CATEGORIAS
        if contagem[c]
    )
    total = len(achados)
    st.markdown(f"**{total} {'ponto' if total == 1 else 'pontos'} para conferir**")
    st.html(f'<div class="pf-legenda">{chips}</div>')

    aba_lista, aba_texto, aba_corrigido = st.tabs(["Lista", "Texto marcado", "Texto corrigido"])
    with aba_lista:
        _mostrar_lista(texto, achados)
    with aba_texto:
        st.caption("Passe o mouse sobre um trecho marcado para ver a explicação.")
        st.html(_texto_marcado(texto, achados))
    with aba_corrigido:
        com_troca = sum(1 for a in achados if a.sugestao is not None)
        st.caption(
            f"Texto com as {com_troca} trocas sugeridas aplicadas. Os avisos sem troca "
            "(como parêntese sem par) ficam para você. Confira antes de usar."
        )
        corrigido = corrigir(texto, achados)
        st.code(corrigido, language=None, wrap_lines=True, height=320)
        st.download_button(
            "Baixar .txt",
            corrigido.encode("utf-8"),
            file_name="texto-corrigido.txt",
            mime="text/plain",
            icon=":material/download:",
            on_click="ignore",
        )


# --- Página ------------------------------------------------------------------------------

st.title("Pente-fino")
st.markdown(
    "Cole um texto e veja deslizes de digitação, pontuação, grafia e estilo, "
    "cada um com a explicação. Nada é trocado sem você ver."
)
st.caption(
    ":material/lock: O texto é analisado aqui mesmo no app: não é guardado nem repassado a outros sites."
)

with st.form("form_pente_fino", border=False):
    st.text_area(
        "Texto",
        key="pf_texto",
        height=220,
        max_chars=MAX_CARACTERES,
        placeholder="Cole aqui o texto…",
        persist_state="session",
    )
    st.form_submit_button("Passar o pente-fino", type="primary", icon=":material/manage_search:")

campo_de_arquivo("pf_texto", MAX_CARACTERES)

escolhidas = _barra_lateral()

texto = preparar(st.session_state.get("pf_texto") or "")
if not texto.strip():
    st.caption("Quer ver como funciona?")
    st.button("Usar um texto de exemplo", on_click=_usar_exemplo, icon=":material/description:")
elif not escolhidas:
    st.info("Marque pelo menos uma verificação na barra lateral.", icon=":material/info:")
else:
    _mostrar_resultado(texto, escolhidas)
