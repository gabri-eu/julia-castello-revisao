"""Pedaços de interface usados por mais de uma página (estilo visual)."""

from __future__ import annotations

import html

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
.pf-pares { background: #C6ECE6; }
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
/* Consistência: cada achado com as formas encontradas e exemplos. */
.cs-achado { margin: 0.2rem 0 0.4rem 0; }
.cs-titulo { font-family: Literata, Georgia, serif; font-weight: 600; font-size: 1.02rem; color: #1F2328; }
.cs-formas { margin-top: 0.35rem; }
.cs-formas li { margin-bottom: 0.5rem; }
.cs-forma { font-weight: 600; color: #1F2328; }
.cs-exemplo { display: block; margin-left: 0.15rem; }
mark.cs-marca { background: #FFE9A8; color: inherit; padding: 0 0.1em; border-radius: 3px; }
.cs-aviso { font-size: 0.76rem; color: #9A3B2E; border: 1px solid #E8C4BC; border-radius: 999px;
            padding: 0 0.45rem; margin-left: 0.2rem; }
/* Legibilidade: frases tingidas pelo tamanho; passiva e jargão sublinhados. */
.lg-atencao { background: #FFF1CC; }
.lg-longa { background: #FFD9D2; }
mark.lg-passiva { background: none; border-bottom: 2px solid #7A5C99; border-radius: 0; padding: 0; }
mark.lg-jargao { background: none; border-bottom: 2px dotted #B0642E; border-radius: 0; padding: 0; }
/* Botão "Copiar e abrir" (sites que não aceitam o termo pelo link, como o VOLP). */
.rv-copia { display: inline-flex; align-items: center; gap: 0.45rem; padding: 0.4rem 0.8rem;
            border: 1px solid #E2DED3; border-radius: 0.55rem; background: #FFFFFF;
            color: #1F2328 !important; text-decoration: none !important; font-size: 0.95rem; }
.rv-copia:hover { border-color: #1F5F8B; color: #1F5F8B !important; }
.rv-copia .rv-copia-icone { font-family: "Material Symbols Rounded"; font-size: 1.15rem; line-height: 1; }
/* Esconde dicas em inglês ("Press Enter to submit form", "200MB per file"). */
[data-testid="InputInstructions"] { display: none; }
[data-testid="stFileUploaderDropzoneInstructions"] { display: none; }
</style>
"""


# Uma cor por grupo de fontes (o mesmo agrupamento da barra lateral da Busca).
# Tons sóbrios, da família do azul-tinta dos links; usados só em detalhes finos.
CORES_GRUPO = {
    "ortografia": "#1F5F8B",  # azul-tinta
    "dicionario": "#3D7A5C",  # verde-sálvia
    "sinonimos": "#7A5C99",  # ameixa
    "estilo": "#B0642E",  # terracota
    "ingles": "#6B7785",  # ardósia
}
_COR_PADRAO = "#8A8478"


def chave_cartao(tipo: str, fonte_id: str) -> str:
    """Chave do contêiner de um cartão de resultado (o CSS pinta pelo grupo)."""
    return f"rvcard-{tipo}-{fonte_id}"


def css_grupos(grupos: dict[str, str]) -> str:
    """CSS das cores por grupo: barra à esquerda e nome do grupo nos cartões,
    e o ponto colorido nos títulos de grupo da barra lateral."""
    regras = [
        "[class*='st-key-rvcard-'] [data-testid='stExpander'] details, "
        "[class*='st-key-rvcard-'] [data-testid='stExpander'] summary "
        "{ box-shadow: inset 3px 0 0 0 var(--rv-cor); }",
        "[class*='st-key-rvcard-'] [data-testid='stExpander'] summary::after "
        "{ content: var(--rv-grupo); margin-left: auto; padding-left: 0.75rem; white-space: nowrap; "
        "font-size: 0.74rem; letter-spacing: 0.06em; text-transform: uppercase; color: var(--rv-cor); }",
        ".rv-grupo { display: flex; align-items: center; gap: 0.45rem; font-size: 0.875rem; "
        "color: #6B665C; margin: 0.35rem 0 0.1rem 0; }",
        ".rv-grupo::before { content: ''; width: 0.55rem; height: 0.55rem; border-radius: 50%; "
        "background: var(--rv-cor); }",
    ]
    for tipo, titulo in grupos.items():
        cor = CORES_GRUPO.get(tipo, _COR_PADRAO)
        rotulo = titulo.replace('"', "")
        regras.append(f"[class*='st-key-rvcard-{tipo}-'] {{ --rv-cor: {cor}; --rv-grupo: \"{rotulo}\"; }}")
        regras.append(f".rv-grupo-{tipo} {{ --rv-cor: {cor}; }}")
    return "<style>\n" + "\n".join(regras) + "\n</style>"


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


# Fixo (não leva nada do usuário): o termo vai num atributo data-, já escapado.
_JS_COPIAR_E_ABRIR = """
<script>
(function () {
  function copiar(texto) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(texto).catch(function () { copiarAntigo(texto); });
    }
    copiarAntigo(texto);
  }
  function copiarAntigo(texto) {
    var caixa = document.createElement("textarea");
    caixa.value = texto;
    caixa.style.position = "fixed";
    caixa.style.opacity = "0";
    document.body.appendChild(caixa);
    caixa.select();
    try { document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(caixa);
  }
  document.querySelectorAll("a.rv-copia:not([data-pronto])").forEach(function (botao) {
    botao.setAttribute("data-pronto", "1");
    botao.addEventListener("click", function (evento) {
      evento.preventDefault();
      copiar(botao.getAttribute("data-termo"));
      window.open(botao.getAttribute("href"), "_blank", "noopener");
      var rotulo = botao.querySelector(".rv-copia-rotulo");
      var original = rotulo.textContent;
      rotulo.textContent = "Termo copiado: no site, é só colar (Ctrl+V)";
      setTimeout(function () { rotulo.textContent = original; }, 6000);
    });
  });
})();
</script>
"""


def botao_copiar_e_abrir(termo: str, url: str) -> None:
    """Botão que copia o termo e abre o site numa nova aba (para sites como o VOLP,
    que não aceitam o termo pelo link): lá, basta colar na caixa de busca."""
    st.html(
        f'<a class="rv-copia" href="{html.escape(url)}" data-termo="{html.escape(termo)}">'
        '<span class="rv-copia-icone">content_paste_go</span>'
        f'<span class="rv-copia-rotulo">Copiar “{html.escape(termo)}” e abrir na fonte</span></a>'
        + _JS_COPIAR_E_ABRIR,
        width="content",
        unsafe_allow_javascript=True,
    )
