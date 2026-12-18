"""Pedaços de interface usados por mais de uma página (estilo visual)."""

from __future__ import annotations

import streamlit as st

# Classes usadas nos cartões de resultado e nas outras ferramentas.
# Literata é carregada pelo tema (.streamlit/config.toml); Georgia é a reserva.
_CSS = """
<style>
.rv-item { margin: 0.15rem 0 1.05rem 0; }
.rv-titulo { font-family: Literata, Georgia, serif; font-weight: 600;
             font-size: 1.08rem; color: #1F2328; }
.rv-titulo a { color: inherit; text-decoration: none;
               border-bottom: 1px solid #C9C3B6; }
.rv-titulo a:hover { border-bottom-color: #1F5F8B; color: #1F5F8B; }
.rv-detalhe { color: #6B665C; font-size: 0.86rem; margin-left: 0.4rem;
              font-style: italic; }
.rv-trecho { font-family: Literata, Georgia, serif; font-size: 1.0rem;
             line-height: 1.62; color: #2A2A2A; margin-top: 0.2rem; }
.rv-trecho mark, .rv-texto mark { background: #FFE9A8; color: inherit;
             padding: 0 0.12em; border-radius: 3px; }
.rv-nota { color: #6B665C; font-size: 0.86rem; }
/* Pente-fino: uma cor por tipo de achado. */
.pf-frequentes { background: #FFC9C2; }
.pf-acordo { background: #CFE5FF; }
.pf-redundancias { background: #D9F0CF; }
.pf-repeticao { background: #F6D2EA; }
.pf-pontuacao { background: #FFDDB8; }
.pf-aspas_tracos { background: #E4DCFF; }
.pf-espacos { background: #FFE9A8; }
.pf-texto { font-family: Literata, Georgia, serif; font-size: 1.0rem; line-height: 1.8;
            white-space: pre-wrap; background: #FFFFFF; border: 1px solid #E2DED3;
            border-radius: 0.55rem; padding: 0.9rem 1.1rem; color: #1F2328; }
.pf-texto mark, .pf-lista mark { color: inherit; padding: 0.04em 0.08em; border-radius: 3px; }
.pf-legenda { display: flex; flex-wrap: wrap; gap: 0.35rem; margin: 0.2rem 0 0.4rem 0; }
.pf-chip { font-size: 0.84rem; padding: 0.12rem 0.55rem; border-radius: 999px; color: #1F2328; }
.pf-lista { list-style: none; margin: 0; padding: 0; }
.pf-lista li { margin: 0 0 0.75rem 0; line-height: 1.55; }
.pf-contexto { font-family: Literata, Georgia, serif; font-size: 1.0rem; white-space: pre-wrap; }
.pf-msg { display: block; color: #4A463F; font-size: 0.88rem; }
.pf-par { color: #8A8478; font-size: 0.8rem; margin-right: 0.35rem; }
.ct-palavra { background: #EEEAE0; }
/* Esconde dicas em inglês ("Press Enter to submit form", "200MB per file"). */
[data-testid="InputInstructions"] { display: none; }
[data-testid="stFileUploaderDropzoneInstructions"] { display: none; }
</style>
"""


def aplicar_estilo() -> None:
    """Injeta o CSS do app (não ocupa espaço na tela)."""
    st.html(_CSS)


def campo_de_arquivo(chave_texto: str, max_caracteres: int) -> None:
    """Botão para enviar .docx/.txt: o texto do arquivo vai para a caixa `chave_texto`."""
    from ferramentas.arquivos import ArquivoInvalido, texto_de_arquivo

    chave = f"{chave_texto}_arquivo"

    def _ler() -> None:
        arquivo = st.session_state.get(chave)
        if arquivo is None:
            return
        try:
            texto = texto_de_arquivo(arquivo.name, arquivo.getvalue())
        except ArquivoInvalido as erro:
            st.session_state[f"{chave}_aviso"] = str(erro)
            return
        aviso = ""
        if len(texto) > max_caracteres:
            texto = texto[:max_caracteres]
            aviso = f"O arquivo é longo: entraram só os primeiros {max_caracteres:,} caracteres.".replace(",", ".")
        st.session_state[chave_texto] = texto
        st.session_state[f"{chave}_aviso"] = aviso

    st.file_uploader(
        "Ou envie um arquivo Word (.docx) ou de texto (.txt)",
        type=["docx", "txt"],
        key=chave,
        on_change=_ler,
        help="Entra o texto principal do arquivo, sem notas de rodapé. Até 20 MB.",
    )
    if aviso := st.session_state.get(f"{chave}_aviso"):
        st.caption(f":material/info: {aviso}")
