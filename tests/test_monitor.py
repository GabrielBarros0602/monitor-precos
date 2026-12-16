from decimal import Decimal
from pathlib import Path

import pytest

from monitor_precos import (
    URL_INICIAL_LOCAL,
    para_decimal,
    parse_pagina,
    proxima_pagina,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _html(dia: str, pagina: int) -> str:
    return (FIXTURES / dia / f"pagina-{pagina}.html").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "texto, esperado",
    [("£51.77", "51.77"), ("R$ 1.234,50", "1234.50"), ("£1,234.50", "1234.50"), ("19,99", "19.99"), ("12", "12")],
)
def test_para_decimal(texto, esperado):
    assert para_decimal(texto) == Decimal(esperado)


def test_para_decimal_invalido():
    with pytest.raises(ValueError):
        para_decimal("sem preço")


def test_parse_pagina_extrai_campos():
    produtos = parse_pagina(_html("dia1", 1), URL_INICIAL_LOCAL)
    assert len(produtos) == 10
    primeiro = produtos[0]
    assert primeiro.titulo == "O Cartógrafo de Marés"
    assert primeiro.preco == Decimal("51.77")
    assert primeiro.estrelas == 3
    assert primeiro.disponivel is True
    assert primeiro.url.startswith("https://loja.exemplo/")


def test_parse_pagina_detecta_fora_de_estoque():
    produtos = {p.titulo: p for p in parse_pagina(_html("dia1", 2), URL_INICIAL_LOCAL)}
    assert produtos["Poemas de uma Estrada Longa"].disponivel is False


def test_parse_pagina_ignora_cartao_malformado():
    html = '<article class="product_pod"><h3><a href="x/index.html" title="Sem preço">x</a></h3></article>'
    assert parse_pagina(html, URL_INICIAL_LOCAL) == []


def test_proxima_pagina():
    assert proxima_pagina(_html("dia1", 1), URL_INICIAL_LOCAL) == "https://loja.exemplo/pagina-2.html"
    assert proxima_pagina(_html("dia1", 2), "https://loja.exemplo/pagina-2.html") is None
