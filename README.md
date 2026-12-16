# Monitor de preços com histórico

Script em Python que coleta preços de uma loja online, guarda cada coleta em um banco SQLite e mostra o que mudou entre uma coleta e outra: preços que subiram, preços que caíram, produtos novos e produtos que saíram do catálogo. No fim gera um relatório em Excel.

Serve de base para quem precisa acompanhar preços de concorrentes, fornecedores ou de produtos que quer comprar na hora certa.

## O que ele faz

- Percorre a listagem página por página, seguindo o link "próxima".
- Lê título, preço, avaliação (estrelas) e disponibilidade de cada produto.
- Grava cada coleta com data e hora no SQLite, sem apagar as anteriores.
- Compara as duas coletas mais recentes e lista as mudanças, com valor e porcentagem.
- Exporta um Excel com três abas: Resumo, Preços atuais e Mudanças.

## Como o scraping é feito com respeito ao site

- Lê o `robots.txt` e não coleta o que ele proíbe.
- Espera 1 segundo entre requisições (ajustável com `--atraso`).
- Identifica-se com um User-Agent próprio.
- Tenta de novo, com espera crescente, quando o site responde com erro temporário (429, 500, 502, 503, 504).
- Páginas ou produtos com defeito são ignorados, sem derrubar a coleta inteira.
- Se nenhum produto for encontrado, avisa que o layout do site pode ter mudado, em vez de gravar uma coleta vazia.

## Como usar

```bash
pip install -r requirements.txt

python monitor_precos.py coletar --paginas 3      # coleta e grava
python monitor_precos.py comparar                 # compara as duas últimas coletas
python monitor_precos.py exportar                 # gera saida/relatorio_precos.xlsx (use --moeda £ no site de demonstração)
```

O site de demonstração é o [books.toscrape.com](https://books.toscrape.com), criado para treinar scraping.

Para testar sem internet, há duas coletas de exemplo em `tests/fixtures`:

```bash
python monitor_precos.py coletar --fonte-local tests/fixtures/dia1
python monitor_precos.py coletar --fonte-local tests/fixtures/dia2
python monitor_precos.py comparar
```

Saída esperada:

```
Subiram: 3 | Caíram: 2 | Novos: 1 | Removidos: 1
[Subiu] Código e Ofício: R$ 45,00 -> R$ 49,50 (+10.0%)
...
```

## Para agendar a coleta

Para acompanhar de verdade, rode `coletar` todo dia. No Windows, use o Agendador de Tarefas; no Linux/Mac, o `cron`:

```
0 9 * * *  cd /caminho/do/projeto && python monitor_precos.py coletar
```

## Testes

```bash
pytest
```

São 19 testes: leitura de preços em vários formatos, extração do HTML, paginação, histórico no banco, detecção de cada tipo de mudança, relatório em Excel e o fluxo completo pela linha de comando. Nenhum teste acessa a internet.

## Adaptando para outro site

Os seletores CSS ficam em duas funções (`parse_pagina` e `proxima_pagina`). Para monitorar outra loja, troque os seletores, a URL inicial e a moeda; o histórico, a comparação e o relatório continuam iguais. Antes de coletar qualquer site, confira os termos de uso e o `robots.txt`.

## Tecnologias

Python, requests, BeautifulSoup, SQLite, openpyxl, pytest.

## Desenvolvimento

```powershell
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
mypy
pytest --cov --cov-fail-under=80
```

A integração contínua roda os mesmos comandos a cada push. As decisões de arquitetura estão
registradas em [`docs/adr/`](docs/adr/README.md), as convenções de commit e de branch em
[`CONTRIBUTING.md`](CONTRIBUTING.md) e os próximos passos em [`docs/backlog.md`](docs/backlog.md).
A cobertura mínima exigida pelo CI é 80%.

## English

A price-monitoring tool for small online shops. It collects a product list, stores every run in SQLite, reports which prices rose, dropped, appeared or vanished since the previous run, and exports an Excel report. Collection follows robots.txt and pauses between requests. The demo target is books.toscrape.com, a site built for scraping practice; all data is public demo data. Run `python monitor_precos.py coletar --paginas 2`, then `comparar` and `exportar`.
