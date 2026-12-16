from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib import robotparser

import pytest
from openpyxl import load_workbook

from monitor_precos import (
    URL_INICIAL_LOCAL,
    FonteArquivo,
    abrir_banco,
    carregar_coleta,
    coletar,
    comparar,
    exportar_excel,
    para_decimal,
    parse_pagina,
    principal,
    proxima_pagina,
    salvar_coleta,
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


def test_coletar_percorre_todas_as_paginas():
    produtos = coletar(FonteArquivo(FIXTURES / "dia1"), URL_INICIAL_LOCAL)
    assert len(produtos) == 20


def test_coletar_respeita_limite_de_paginas():
    produtos = coletar(FonteArquivo(FIXTURES / "dia1"), URL_INICIAL_LOCAL, max_paginas=1)
    assert len(produtos) == 10


def _banco_com_duas_coletas():
    conexao = abrir_banco(":memory:")
    salvar_coleta(conexao, coletar(FonteArquivo(FIXTURES / "dia1"), URL_INICIAL_LOCAL), datetime(2026, 12, 1, 9, 0))
    salvar_coleta(conexao, coletar(FonteArquivo(FIXTURES / "dia2"), URL_INICIAL_LOCAL), datetime(2026, 12, 2, 9, 0))
    return conexao


def test_historico_guarda_preco_sem_perda():
    conexao = _banco_com_duas_coletas()
    primeira = carregar_coleta(conexao, 1)
    assert len(primeira) == 20
    assert any(p.preco == Decimal("51.77") for p in primeira.values())


def test_comparar_detecta_todas_as_mudancas():
    mudancas = comparar(_banco_com_duas_coletas())

    # aumentos ordenados do maior para o menor (+4,50, +2,50, +0,50)
    assert [v.titulo for v in mudancas.aumentos] == [
        "Código e Ofício",
        "Manual do Jardim Urbano",
        "Viagem ao Interior do Café",
    ]
    # reduções ordenadas da maior queda para a menor (-6,50, -6,34)
    assert [v.titulo for v in mudancas.reducoes] == ["Fundamentos de Dados", "A Última Estação"]
    assert [p.titulo for p in mudancas.novos] == ["Introdução à Cerâmica"]
    assert [p.titulo for p in mudancas.removidos] == ["Matemática Sem Medo"]

    codigo = mudancas.aumentos[0]
    assert codigo.diferenca == Decimal("4.50")
    assert codigo.percentual == Decimal("10.0")


def test_comparar_exige_duas_coletas():
    conexao = abrir_banco(":memory:")
    salvar_coleta(conexao, coletar(FonteArquivo(FIXTURES / "dia1"), URL_INICIAL_LOCAL))
    with pytest.raises(ValueError, match="pelo menos duas coletas"):
        comparar(conexao)


def test_exportar_excel_gera_abas_e_valores(tmp_path):
    destino = tmp_path / "relatorio.xlsx"
    exportar_excel(_banco_com_duas_coletas(), destino)

    wb = load_workbook(destino)
    assert wb.sheetnames == ["Resumo", "Preços atuais", "Mudanças"]
    assert wb["Preços atuais"].max_row == 1 + 20  # cabeçalho + 20 produtos da coleta mais recente
    tipos = [linha[0] for linha in wb["Mudanças"].iter_rows(min_row=2, values_only=True)]
    assert sorted(tipos) == sorted(["Subiu"] * 3 + ["Caiu"] * 2 + ["Novo", "Removido"])


def test_robots_txt_bloqueia_caminho_proibido():
    regras = robotparser.RobotFileParser()
    regras.parse(["User-agent: *", "Disallow: /privado/"])
    assert regras.can_fetch("monitor-precos-estudo", "https://site.exemplo/catalogo/")
    assert not regras.can_fetch("monitor-precos-estudo", "https://site.exemplo/privado/x")


def test_cli_fluxo_completo_offline(tmp_path, capsys):
    db = str(tmp_path / "precos.db")
    assert principal(["--db", db, "coletar", "--fonte-local", str(FIXTURES / "dia1")]) == 0
    assert principal(["--db", db, "coletar", "--fonte-local", str(FIXTURES / "dia2")]) == 0
    assert principal(["--db", db, "comparar"]) == 0
    saida = capsys.readouterr().out
    assert "Subiram: 3 | Caíram: 2 | Novos: 1 | Removidos: 1" in saida
    destino = tmp_path / "r.xlsx"
    assert principal(["--db", db, "exportar", "--saida", str(destino)]) == 0
    assert destino.exists()


def test_cli_comparar_sem_historico_devolve_erro(tmp_path, capsys):
    assert principal(["--db", str(tmp_path / "vazio.db"), "comparar"]) == 1
    assert "pelo menos duas coletas" in capsys.readouterr().err
