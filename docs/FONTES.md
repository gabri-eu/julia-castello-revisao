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

## Manual de Comunicação do Senado, `fontes/senado.py`

- Busca: `https://www12.senado.leg.br/manualdecomunicacao/@@search?SearchableText=<termo>`. Resultados em `#search-results a.manual-lista__link`. PDFs costumam vir primeiro e são pulados.
- Verbete: `article.box-page`, com categoria em `a.manual-card__selo`, título em `h1` e texto em `div.box-page__texto`. Quando falta a categoria, ela é deduzida do endereço.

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
