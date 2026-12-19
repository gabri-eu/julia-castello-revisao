"""Manuais guardados no próprio app (dicionarios/*.json): Câmara e Presidência.

Todos seguem o mesmo contrato de dados (veja dicionarios/__init__.py), então a
consulta é sempre igual: procura o termo nos verbetes, mostra o trecho com a
categoria e a página, e o link abre o PDF oficial já na página do verbete.
Não depende de internet. O Manual do Senado usa a mesma base (fontes/senado.py).
"""

from __future__ import annotations

from datetime import date

from dicionarios import Dicionario, Verbete, carregar
from fontes.base import Fonte, Item, Resultado, data_abnt, hoje, url_legivel
from utils.texto import trecho_com_termo


class FonteManual(Fonte):
    """Fonte que consulta um manual de dicionarios/<manual>.json."""

    manual: str = ""  # nome do JSON, sem .json
    tipo = "estilo"
    tem_nivel2 = True
    link_leva_termo = False  # abre o PDF; o botão copia o termo para o Ctrl+F

    @property
    def dicionario(self) -> Dicionario:
        return carregar(self.manual)

    def url_busca(self, termo: str) -> str:
        return self.dicionario.pdf or self.site

    def _consultar(self, termo: str) -> Resultado:
        achados = self.dicionario.buscar(termo)
        if not achados:
            return self.sem_resultado_no_manual(termo)
        itens = [self.item_do_manual(v, termo) for v in achados[: self.max_itens]]
        mensagem = ""
        if len(achados) > self.max_itens:
            resto = len(achados) - self.max_itens
            mensagem = f"O manual cita o termo em mais {resto} {'verbete' if resto == 1 else 'verbetes'}."
        return self.resultado_ok(termo, itens, mensagem=mensagem)

    def sem_resultado_no_manual(self, termo: str) -> Resultado:
        return self.resultado_vazio(termo, mensagem="O manual não trata deste termo.")

    def item_do_manual(self, verbete: Verbete, termo: str) -> Item:
        manual = self.dicionario
        categoria = manual.nome_da_categoria(verbete)
        paginas = verbete.paginas_texto
        return Item(
            verbete.titulo,
            trecho_com_termo(verbete.conteudo, termo, 360),
            manual.url_da_pagina(verbete),
            detalhe=f"{categoria} · p. {paginas}" if paginas else categoria,
            paginas=paginas,
        )

    def referencia(self, item: Item, acesso: date | None = None) -> str:
        """Verbete do manual em PDF: referência de parte de obra, com a página.

        Ex.: A FIM DE/AFIM. In: BRASIL. Senado Federal. Secretaria de Comunicação
        Social. Manual de comunicação. Brasília, DF: Senado Federal, 2023. p. 46.
        Disponível em: https://... Acesso em: 19 dez. 2026.
        """
        if not item.paginas:
            return super().referencia(item, acesso)
        manual = self.dicionario
        return (
            f"{item.titulo.upper()}. In: {manual.autor}. {manual.obra}. {manual.local_editora_ano}. "
            f"p. {item.paginas}. Disponível em: {url_legivel(manual.pdf)}. "
            f"Acesso em: {data_abnt(acesso or hoje())}."
        )


class Camara(FonteManual):
    id = "camara"
    nome = "Manual da Câmara"
    manual = "camara_manual"
    descricao = (
        "Manual de redação da Câmara dos Deputados (2023): linguagem oficial, números, "
        "destaques, siglas e documentos administrativos. Consultado no próprio app."
    )
    site = "https://bd.camara.leg.br/bd/items/295c80b2-890d-419a-9c6f-81180292aaf6"
    obra = "Manual de redação: documentos administrativos"


class Presidencia(FonteManual):
    id = "presidencia"
    nome = "Manual da Presidência"
    manual = "presidencia_manual"
    descricao = (
        "Manual de Redação da Presidência da República (3ª ed., 2018): redação oficial, "
        "gramática, parônimos e expressões a evitar. Consultado no próprio app."
    )
    site = "https://www.gov.br/pt-br/servicos/consultar-o-manual-de-redacao-da-presidencia-da-republica"
    obra = "Manual de redação da Presidência da República"
