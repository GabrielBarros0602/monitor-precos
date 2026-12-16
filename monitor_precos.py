"""Monitor de preços: coleta uma lista de produtos, guarda o histórico e aponta o que mudou."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

URL_INICIAL = "https://books.toscrape.com/catalogue/page-1.html"
URL_INICIAL_LOCAL = "https://loja.exemplo/pagina-1.html"
USER_AGENT = "monitor-precos-estudo/1.0 (projeto de portfolio)"
NOTAS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
COR_CABECALHO = "1F4E78"


# --------------------------------------------------------------------------
# Modelo e interpretação do HTML
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Produto:
    titulo: str
    preco: Decimal
    estrelas: int
    disponivel: bool
    url: str


def para_decimal(texto: str) -> Decimal:
    """'£51.77', 'R$ 1.234,50' ou '1,234.50' -> Decimal. Levanta ValueError se inválido."""
    limpo = re.sub(r"[^\d.,]", "", texto)
    if "," in limpo and "." in limpo:
        if limpo.rfind(",") > limpo.rfind("."):  # 1.234,50
            limpo = limpo.replace(".", "").replace(",", ".")
        else:  # 1,234.50
            limpo = limpo.replace(",", "")
    elif "," in limpo:
        limpo = limpo.replace(",", ".")
    try:
        return Decimal(limpo)
    except InvalidOperation as erro:
        raise ValueError(f"Preço inválido: {texto!r}") from erro


def _atributo(tag: Tag, nome: str) -> str:
    """Lê um atributo do HTML sempre como texto (o BeautifulSoup devolve lista em `class`)."""
    valor = tag.get(nome)
    if isinstance(valor, list):
        return " ".join(valor)
    return valor or ""


def parse_pagina(html: str, url_base: str) -> list[Produto]:
    """Extrai os produtos de uma página de listagem. Cartões malformados são ignorados."""
    soup = BeautifulSoup(html, "html.parser")
    produtos = []
    for cartao in soup.select("article.product_pod"):
        link = cartao.select_one("h3 a")
        preco = cartao.select_one("p.price_color")
        if link is None or preco is None or not _atributo(link, "href"):
            continue
        try:
            valor = para_decimal(preco.get_text(strip=True))
        except ValueError:
            continue
        classes_nota = cartao.select_one("p.star-rating")
        classes = _atributo(classes_nota, "class").split() if classes_nota else []
        estrelas = next((NOTAS[c] for c in classes if c in NOTAS), 0)
        estoque = cartao.select_one("p.availability")
        produtos.append(
            Produto(
                titulo=(_atributo(link, "title") or link.get_text(strip=True)).strip(),
                preco=valor,
                estrelas=estrelas,
                disponivel=bool(estoque and "in stock" in estoque.get_text().lower()),
                url=urljoin(url_base, _atributo(link, "href")),
            )
        )
    return produtos


def proxima_pagina(html: str, url_base: str) -> str | None:
    link = BeautifulSoup(html, "html.parser").select_one("li.next a")
    href = _atributo(link, "href") if link else ""
    return urljoin(url_base, href) if href else None
