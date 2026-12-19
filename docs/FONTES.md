# Notas técnicas das fontes

Como cada fonte é lida (verificado em dezembro de 2026). Quando um site mudar e o teste ao vivo (`pytest -m online`) falhar, comece por aqui. Os exemplos reais salvos estão em `tests/fixtures/` (origem de cada um em `tests/fixtures/LEIAME.md`).

Todas as fontes respeitam o `robots.txt` dos sites, fazem no máximo 1 requisição por segundo por site (`utils/http.py`) e guardam o resultado por 24 h (erros, por 2 min).

## ABL (VOLP), `fontes/abl.py`

- A página do VOLP usa AngularJS e um formulário POST com token. A busca vem de um endpoint JSON simples:
  `GET https://www.academia.org.br/ajax/abl/buscar-palavras?form=vocabulario&palavra=<termo>`
- Resposta: `{"header": [...], "rows": [{"palavra": "<span class=item-palavra>…</span><span class=descricao> s.f.</span>"}]}`. Estrangeirismos e topônimos vêm com classes próprias.
- Comportamento: ignora acentos, busca por prefixo (até 100 linhas) e não traz grafias abolidas. Por isso o app filtra as formas iguais ao termo. Se não houver nenhuma, a resposta é "não registra". Com hífen e sem resultado, tenta de novo sem o hífen (auto-estima → autoestima).
- O link não leva o termo (a página só busca por formulário).

## Priberam, `fontes/priberam.py`

- URL: `https://dicionario.priberam.org/pt-br/<termo>` (o termo precisa ir codificado, senão o site redireciona com caracteres trocados; sem `/pt-br/` abre a versão de Portugal).
- Não encontrado: código 404, com sugestões em `.pb-sugestoes-proximas a`. Se a primeira sugestão for o mesmo termo sem acento, o app a segue (excecao → exceção).
- Verbetes em `#resultados div.dp-definicao`; acepções em `div.dp-definicao-linha`; locuções têm `h3`; notas em `div.dp-notas`. O app remove `.varpt` (variante de Portugal) e `.aAO` (grafia anterior ao Acordo).

## Michaelis, `fontes/michaelis.py`

- URL: `https://michaelis.uol.com.br/busca?r=0&f=0&t=0&palavra=<termo>` (ignora acentos).
- Verbete em `#content div.verbete`, com tags próprias (o lxml as deixa em minúsculas): `e1` palavra, `ei` número do homônimo, `cg` classe, `acn` número da acepção, `abt`/`abf` citações (removidas), `ra`/`rn` rubricas, `sx` início de EXPRESSÕES, `ex` expressão, `sm` etimologia. Partes separadas por `<br>`.
- Não encontrado: `#sugestoes-lista a`. Expressões ficam dentro do verbete da palavra principal; para "a fim de", o app busca "fim" e procura a expressão na seção EXPRESSÕES.

## Aulete, `fontes/aulete.py`

- URL: `https://www.aulete.com.br/<termo>` (sempre código 200; a página declara iso-8859-1, mas vem em UTF-8).
- Verbete atualizado em `#definicao_verbete_homologado form`, um `p` por linha: cabeçalho do homônimo (`<strong>manga</strong><sup>1</sup>`), classe (`p.classificacao1`), acepções (`span.numdef` + `span.textodef`, exemplos em `span.ex`, removidos), notas (`p.notaverb`; a etimologia `[F.: …]` fica de fora) e locuções (`p.marginNoloc`, nome em `span.noloc`). O bloco `…_original` é a 1ª edição, com grafia antiga: ignorado.
- Não encontrado: "Não foi encontrado o verbete … o verbete mais próximo do pesquisado ?" e, em seguida, o verbete mais próximo na ordem alfabética. Se ele for a mesma palavra sem acento ou com grafia antiga (excecao, idéia), o app mostra esse verbete com o aviso.
- Expressões não têm página: o app busca a palavra principal ("fim") e procura a locução. Nomes como "A fim (de)" e "Fim de/do mundo" valem para todas as formas.

## Sinônimos (Dicio), `fontes/sinonimos.py`

- O botão "Sinônimos" do Dicio leva a outro site do mesmo grupo, o sinonimos.com.br. A página da palavra no próprio Dicio só tem uma linha de sinônimos, sem os sentidos. (O endereço `dicio.com.br/sinonimos/<palavra>/` não existe: abre o verbete da palavra "sinônimos".)
- Busca: `https://www.sinonimos.com.br/busca.php?q=<termo>`, que redireciona para a página da palavra. Aceita expressões e grafia sem acento.
- Cada sentido é um `div.content-detail` com `p.syn-list`: nome em `.content-detail--subtitle` (às vezes falta), sinônimos em `a.sinonimo` (com página) e `span` (sem página), exemplo em `span.content-info`. A lista "aparece também nas seguintes entradas" (`.other-entries--list`) é ignorada.
- Não encontrado: "Lamentamos, mas ainda não temos sinônimos de …". Mostra até 6 sentidos.

## Manual de Comunicação do Senado, `fontes/senado.py`

- Primeiro consulta o manual **dentro do app**: `dicionarios/senado_manual.json`, extraído do PDF (edição 2023, 424 verbetes, categorias "estilo" e "vocabulário"). Não usa internet, traz a página e o link abre o PDF nela (`…/manual_comunicacao.pdf#page=46`). A referência ABNT leva a página.
- Só se o manual não tiver o termo, recorre à busca do site (que tem seções fora do PDF, como as respostas do editor e o guia jurídico):
- Busca: `https://www12.senado.leg.br/manualdecomunicacao/@@search?SearchableText=<termo>`. Resultados em `#search-results a.manual-lista__link`. PDFs costumam vir primeiro e são pulados.
- Verbete: `article.box-page`, com categoria em `a.manual-card__selo`, título em `h1` e texto em `div.box-page__texto`. Quando falta a categoria, ela é deduzida do endereço.

## Manuais da Câmara e da Presidência, `fontes/manuais.py`

- Consultados só **dentro do app**, sem internet: `dicionarios/camara_manual.json` (Manual de redação: documentos administrativos, 2. ed., 2023, 50 verbetes) e `dicionarios/presidencia_manual.json` (Manual de Redação da Presidência da República, 3. ed., 2018, 304 verbetes).
- Mostram o trecho com a categoria do manual e a página impressa. O link abre o PDF oficial já na página do verbete, e o botão copia o termo para procurar no PDF com Ctrl+F. A referência ABNT leva a página.
- Na Câmara, o PDF não tem as páginas em branco da edição impressa, então a página do arquivo fica 1 a 4 números abaixo da impressa. O verbete guarda as duas (`paginas` e `pagina_pdf`).
- PDFs oficiais: Câmara em `https://bd-rest.camara.leg.br/server/api/core/bitstreams/53dcada1-41d5-47f9-b404-8a616fe55284/content` (ficha em bd.camara.leg.br); Presidência em `https://www4.planalto.gov.br/centrodeestudos/assuntos/manual-de-redacao-da-presidencia-da-republica/manual-de-redacao.pdf`.
- `FonteManual` serve para qualquer manual novo: basta o JSON em `dicionarios/` e uma classe de 6 linhas com `id`, `nome`, `manual` e `descricao`.

## Manual de Redação do Estadão, `fontes/estadao.py`

- Não tem busca. O app lê as páginas: `/manualredacao/esclareca/<letra>`, `/certo/<letra>` (`ul.listaPalavras li`; `*` marca palavra estrangeira), `/erro` e `/graves` (`<p>N - <b>erro</b> explicação`) e `/crase` (locuções com e sem crase).
- O manual on-line usa a grafia anterior ao Acordo de 1990: o app avisa na tela.

## Blog da Dad Squarisi, `fontes/dad.py`

- API do WordPress: `https://blogs.correiobraziliense.com.br/dad/wp-json/wp/v2/posts?search=<termo>&orderby=relevance&per_page=6&_fields=date,link,title,excerpt,content`. O total vem no cabeçalho `X-WP-Total`.
- Pede 6 posts e mostra até 3, descartando republicações (mesmo título).

## Merriam-Webster, `fontes/mw.py`

- API oficial (o site responde 403 a acessos automáticos): `https://www.dictionaryapi.com/api/v3/references/collegiate/json/<termo>?key=<MW_API_KEY>`.
- Encontrado: lista de objetos com `hwi.hw`, `fl`, `shortdef`. Não encontrado: lista de textos (sugestões) ou `[]`. Chave errada ou ausente: texto simples em vez de JSON.
- Uso gratuito: não comercial, até 1.000 consultas por dia.

## Dicionários locais, `dicionarios/`

Obras extraídas de PDF e guardadas no projeto. Todas seguem o mesmo contrato: um JSON com os dados da obra (`obra`, `autor`, `local_editora_ano`, `pdf`, `categorias` com o nome de cada categoria na tela) e a lista `verbetes`, cada um com `titulo`, `categoria`, `conteudo` e `paginas` (impressas, `[início, fim]`); `pagina_pdf` só aparece quando a página do arquivo difere da impressa. A busca (`Dicionario.buscar`) é a mesma para todos: título igual ao termo, depois título que contém o termo, depois verbetes que citam o termo no texto. Ela ignora acentos, maiúsculas e hífens.

Para trocar ou acrescentar uma obra a partir de uma extração nova (arquivo .py com `DICIONARIO[categoria][titulo]`):

    python -m dicionarios.importar caminho/extracao.py senado_manual --ajuste-paginas -2

O importador junta as palavras partidas no fim da linha e corrige a numeração de páginas. Na extração do manual do Senado, as páginas vinham 2 a mais que as impressas, o que foi conferido no PDF em 423 verbetes. Se o Senado publicar edição nova, é preciso extrair e importar de novo.

Com o PDF à mão, o importador confere a extração nele (precisa do `pdftotext`, do pacote poppler-utils):

    python -m dicionarios.importar extracao_camara.py camara_manual --pdf manual_camara.pdf
    python -m dicionarios.importar extracao_presidencia.py presidencia_manual --pdf manual_presidencia.pdf

O PDF serve para três coisas: ler a página impressa no rodapé de cada folha; decidir, pelo vocabulário do próprio PDF, se uma quebra de linha partiu uma palavra ("obri" + "gatoriedade") ou separou duas; e ler o sumário, de onde vêm as seções. Os ajustes próprios de cada manual ficam em `dicionarios/ajustes.py`: cortar cabeçalhos, modelos e bibliografia, separar seções que vieram juntas, transformar cada par de parônimos da Presidência num verbete e restaurar nº, 1º e 3ª.
