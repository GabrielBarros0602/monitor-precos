"""Monitor de preços: coleta uma lista de produtos, guarda o histórico e aponta o que mudou.

Fluxo de uso:
    python monitor_precos.py coletar --paginas 3     # coleta e grava uma "foto" dos preços
    python monitor_precos.py comparar                # compara as duas coletas mais recentes
    python monitor_precos.py exportar                # gera um relatório em Excel

O site de demonstração é o books.toscrape.com, feito para treinar scraping.
Para testes e demonstrações sem internet existe a opção --fonte-local.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Protocol, cast
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.worksheet.worksheet import Worksheet
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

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


# --------------------------------------------------------------------------
# Fontes de dados (internet ou arquivos locais)
# --------------------------------------------------------------------------
class Fonte(Protocol):
    """Qualquer origem de páginas: a internet ou uma pasta de arquivos."""

    def obter(self, url: str) -> str: ...


class FonteHttp:
    """Baixa páginas respeitando o robots.txt, com pausa entre requisições e novas tentativas."""

    def __init__(self, atraso: float = 1.0, timeout: float = 15.0):
        self.atraso = atraso
        self.timeout = timeout
        self.sessao = requests.Session()
        self.sessao.headers["User-Agent"] = USER_AGENT
        tentativas = Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
        self.sessao.mount("https://", HTTPAdapter(max_retries=tentativas))
        self.sessao.mount("http://", HTTPAdapter(max_retries=tentativas))
        self._robots: dict[str, robotparser.RobotFileParser] = {}
        self._ultima = 0.0

    def _permitido(self, url: str) -> bool:
        partes = urlparse(url)
        origem = f"{partes.scheme}://{partes.netloc}"
        if origem not in self._robots:
            regras = robotparser.RobotFileParser()
            try:
                resposta = self.sessao.get(f"{origem}/robots.txt", timeout=self.timeout)
                regras.parse(resposta.text.splitlines() if resposta.ok else [])
            except requests.RequestException:
                regras.parse([])
            self._robots[origem] = regras
        return self._robots[origem].can_fetch(USER_AGENT, url)

    def obter(self, url: str) -> str:
        if not self._permitido(url):
            raise PermissionError(f"O robots.txt do site não permite coletar {url}")
        espera = self.atraso - (time.monotonic() - self._ultima)
        if espera > 0:
            time.sleep(espera)
        resposta = self.sessao.get(url, timeout=self.timeout)
        self._ultima = time.monotonic()
        resposta.raise_for_status()
        resposta.encoding = "utf-8"  # evita "Â£" quando o servidor não informa o charset
        return resposta.text


class FonteArquivo:
    """Lê páginas HTML salvas em uma pasta (testes e demonstração offline)."""

    def __init__(self, pasta: Path):
        self.pasta = Path(pasta)

    def obter(self, url: str) -> str:
        arquivo = self.pasta / Path(urlparse(url).path).name
        return arquivo.read_text(encoding="utf-8")


def coletar(fonte: Fonte, url_inicial: str, max_paginas: int = 50) -> list[Produto]:
    """Percorre as páginas seguindo o link 'próxima' até acabar ou atingir o limite."""
    produtos: dict[str, Produto] = {}
    url: str | None = url_inicial
    for _ in range(max_paginas):
        if url is None:
            break
        html = fonte.obter(url)
        for produto in parse_pagina(html, url):
            produtos[produto.url] = produto
        url = proxima_pagina(html, url)
    return list(produtos.values())


# --------------------------------------------------------------------------
# Histórico em SQLite
# --------------------------------------------------------------------------
def abrir_banco(caminho: Path | str) -> sqlite3.Connection:
    if str(caminho) != ":memory:":
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(caminho)
    conexao.executescript(
        """
        CREATE TABLE IF NOT EXISTS coletas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            coletado_em TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS precos (
            coleta_id INTEGER NOT NULL REFERENCES coletas(id),
            url TEXT NOT NULL,
            titulo TEXT NOT NULL,
            preco TEXT NOT NULL,          -- texto, para guardar o Decimal sem perda
            estrelas INTEGER NOT NULL,
            disponivel INTEGER NOT NULL,
            PRIMARY KEY (coleta_id, url)
        );
        """
    )
    return conexao


def salvar_coleta(conexao: sqlite3.Connection, produtos: list[Produto], quando: datetime | None = None) -> int:
    quando = quando or datetime.now()
    with conexao:
        coleta_id = conexao.execute(
            "INSERT INTO coletas (coletado_em) VALUES (?)", (quando.isoformat(timespec="seconds"),)
        ).lastrowid
        if coleta_id is None:  # pragma: no cover - o SQLite sempre devolve o id após um INSERT
            raise RuntimeError("o SQLite não devolveu o id da coleta")
        conexao.executemany(
            "INSERT INTO precos VALUES (?, ?, ?, ?, ?, ?)",
            [(coleta_id, p.url, p.titulo, str(p.preco), p.estrelas, int(p.disponivel)) for p in produtos],
        )
    return coleta_id


def carregar_coleta(conexao: sqlite3.Connection, coleta_id: int) -> dict[str, Produto]:
    linhas = conexao.execute(
        "SELECT url, titulo, preco, estrelas, disponivel FROM precos WHERE coleta_id = ?", (coleta_id,)
    )
    return {
        url: Produto(titulo, Decimal(preco), estrelas, bool(disp), url) for url, titulo, preco, estrelas, disp in linhas
    }


def ultimas_coletas(conexao: sqlite3.Connection, quantidade: int) -> list[tuple[int, str]]:
    """Devolve [(id, data)] das coletas mais recentes, da mais nova para a mais antiga."""
    return conexao.execute("SELECT id, coletado_em FROM coletas ORDER BY id DESC LIMIT ?", (quantidade,)).fetchall()


def _data_br(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")


# --------------------------------------------------------------------------
# Comparação entre coletas
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Variacao:
    titulo: str
    preco_anterior: Decimal
    preco_atual: Decimal

    @property
    def diferenca(self) -> Decimal:
        return self.preco_atual - self.preco_anterior

    @property
    def percentual(self) -> Decimal:
        return (self.diferenca / self.preco_anterior * 100).quantize(Decimal("0.1"))


@dataclass(frozen=True)
class Mudancas:
    aumentos: list[Variacao]
    reducoes: list[Variacao]
    novos: list[Produto]
    removidos: list[Produto]
    data_anterior: str
    data_atual: str


def comparar(conexao: sqlite3.Connection) -> Mudancas:
    coletas = ultimas_coletas(conexao, 2)
    if len(coletas) < 2:
        raise ValueError("É preciso ter pelo menos duas coletas para comparar. Rode 'coletar' de novo mais tarde.")
    (id_atual, data_atual), (id_anterior, data_anterior) = coletas
    atual, anterior = carregar_coleta(conexao, id_atual), carregar_coleta(conexao, id_anterior)

    variacoes = [
        Variacao(atual[url].titulo, anterior[url].preco, atual[url].preco)
        for url in atual.keys() & anterior.keys()
        if atual[url].preco != anterior[url].preco
    ]
    return Mudancas(
        aumentos=sorted((v for v in variacoes if v.diferenca > 0), key=lambda v: v.diferenca, reverse=True),
        reducoes=sorted((v for v in variacoes if v.diferenca < 0), key=lambda v: v.diferenca),
        novos=sorted((atual[u] for u in atual.keys() - anterior.keys()), key=lambda p: p.titulo),
        removidos=sorted((anterior[u] for u in anterior.keys() - atual.keys()), key=lambda p: p.titulo),
        data_anterior=data_anterior,
        data_atual=data_atual,
    )


# --------------------------------------------------------------------------
# Relatório em Excel
# --------------------------------------------------------------------------
def _cabecalho(aba, colunas: list[str], larguras: list[int]) -> None:
    aba.append(colunas)
    for indice, largura in enumerate(larguras, start=1):
        celula = aba.cell(row=1, column=indice)
        celula.font = Font(bold=True, color="FFFFFF")
        celula.fill = PatternFill("solid", fgColor=COR_CABECALHO)
        celula.alignment = Alignment(horizontal="center")
        aba.column_dimensions[get_column_letter(indice)].width = largura
    aba.freeze_panes = "A2"


def exportar_excel(conexao: sqlite3.Connection, destino: Path, moeda: str = "R$") -> None:
    ultima = ultimas_coletas(conexao, 1)
    if not ultima:
        raise ValueError("Nenhuma coleta encontrada. Rode 'coletar' primeiro.")
    id_atual, data_atual = ultima[0]
    produtos = sorted(carregar_coleta(conexao, id_atual).values(), key=lambda p: p.titulo)
    formato = f'"{moeda}"#,##0.00'

    wb = Workbook()
    resumo = cast(Worksheet, wb.active)
    resumo.title = "Resumo"
    resumo["A1"] = "Monitor de preços"
    resumo["A1"].font = Font(size=16, bold=True, color=COR_CABECALHO)
    linhas_resumo: list[tuple[str, str | int]] = [
        ("Última coleta", _data_br(data_atual)),
        ("Produtos monitorados", len(produtos)),
    ]

    try:
        mudancas = comparar(conexao)
        linhas_resumo += [
            ("Coleta anterior", _data_br(mudancas.data_anterior)),
            ("Preços que subiram", len(mudancas.aumentos)),
            ("Preços que caíram", len(mudancas.reducoes)),
            ("Produtos novos", len(mudancas.novos)),
            ("Produtos removidos", len(mudancas.removidos)),
        ]
    except ValueError:
        mudancas = None
    for linha, (rotulo, valor) in enumerate(linhas_resumo, start=3):
        resumo.cell(row=linha, column=1, value=rotulo)
        celula_valor = resumo.cell(row=linha, column=2, value=valor)
        celula_valor.font = Font(bold=True)
        celula_valor.alignment = Alignment(horizontal="right")
    resumo.column_dimensions["A"].width = 26
    resumo.column_dimensions["B"].width = 24

    atuais = wb.create_sheet("Preços atuais")
    _cabecalho(atuais, ["Título", "Preço", "Estrelas", "Em estoque", "Link"], [48, 12, 10, 12, 60])
    for p in produtos:
        atuais.append([p.titulo, float(p.preco), p.estrelas, "Sim" if p.disponivel else "Não", p.url])
        atuais.cell(row=atuais.max_row, column=2).number_format = formato

    if mudancas is not None:
        aba = wb.create_sheet("Mudanças")
        colunas = ["Tipo", "Título", "Preço anterior", "Preço atual", "Variação", "Variação %"]
        _cabecalho(aba, colunas, [12, 48, 16, 14, 12, 12])
        for tipo, itens in (("Subiu", mudancas.aumentos), ("Caiu", mudancas.reducoes)):
            for v in itens:
                aba.append(
                    [
                        tipo,
                        v.titulo,
                        float(v.preco_anterior),
                        float(v.preco_atual),
                        float(v.diferenca),
                        float(v.percentual) / 100,
                    ]
                )
                linha = aba.max_row
                for coluna in (3, 4, 5):
                    aba.cell(row=linha, column=coluna).number_format = formato
                aba.cell(row=linha, column=6).number_format = "0.0%"
        for p in mudancas.novos:
            aba.append(["Novo", p.titulo, None, float(p.preco)])
            aba.cell(row=aba.max_row, column=4).number_format = formato
        for p in mudancas.removidos:
            aba.append(["Removido", p.titulo, float(p.preco), None])
            aba.cell(row=aba.max_row, column=3).number_format = formato

    for aba_pronta in wb.worksheets:  # impressão: paisagem, cabendo na largura da página
        aba_pronta.page_setup.orientation = "landscape"
        aba_pronta.page_setup.fitToWidth = 1
        aba_pronta.page_setup.fitToHeight = 0
        aba_pronta.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)

    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)


# --------------------------------------------------------------------------
# Linha de comando
# --------------------------------------------------------------------------
def _brl(valor: Decimal) -> str:
    inteiro, centavos = f"{valor:.2f}".split(".")
    return f"R$ {int(inteiro):,}".replace(",", ".") + f",{centavos}"


def _imprimir_mudancas(m: Mudancas) -> None:
    print(f"Comparando {_data_br(m.data_anterior)} -> {_data_br(m.data_atual)}")
    print(
        f"  Subiram: {len(m.aumentos)} | Caíram: {len(m.reducoes)} | "
        f"Novos: {len(m.novos)} | Removidos: {len(m.removidos)}"
    )
    for rotulo, itens in (("Subiu", m.aumentos), ("Caiu", m.reducoes)):
        for v in itens:
            print(f"  [{rotulo}] {v.titulo}: {_brl(v.preco_anterior)} -> {_brl(v.preco_atual)} ({v.percentual:+}%)")
    for p in m.novos:
        print(f"  [Novo] {p.titulo}: {_brl(p.preco)}")
    for p in m.removidos:
        print(f"  [Removido] {p.titulo}")


def principal(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monitor de preços com histórico.")
    parser.add_argument("--db", type=Path, default=Path("dados/precos.db"), help="arquivo do banco SQLite")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_coletar = sub.add_parser("coletar", help="coleta os preços e grava no histórico")
    p_coletar.add_argument("--paginas", type=int, default=3, help="máximo de páginas (padrão: 3)")
    p_coletar.add_argument("--atraso", type=float, default=1.0, help="segundos entre requisições (padrão: 1)")
    p_coletar.add_argument("--fonte-local", type=Path, help="pasta com páginas HTML salvas (modo offline)")

    sub.add_parser("comparar", help="mostra o que mudou entre as duas últimas coletas")
    p_exportar = sub.add_parser("exportar", help="gera o relatório em Excel")
    p_exportar.add_argument("--saida", type=Path, default=Path("saida/relatorio_precos.xlsx"))
    p_exportar.add_argument(
        "--moeda", default="R$", help='símbolo da moeda no Excel (padrão: R$; use "£" no site de demonstração)'
    )

    args = parser.parse_args(argv)
    conexao = abrir_banco(args.db)
    try:
        if args.comando == "coletar":
            fonte: Fonte
            if args.fonte_local:
                fonte, inicio = FonteArquivo(args.fonte_local), URL_INICIAL_LOCAL
            else:
                fonte, inicio = FonteHttp(atraso=args.atraso), URL_INICIAL
            produtos = coletar(fonte, inicio, args.paginas)
            if not produtos:
                print("Erro: nenhum produto encontrado. O layout do site pode ter mudado.", file=sys.stderr)
                return 1
            salvar_coleta(conexao, produtos)
            print(f"{len(produtos)} produtos coletados e gravados em {args.db}")
        elif args.comando == "comparar":
            _imprimir_mudancas(comparar(conexao))
        else:
            exportar_excel(conexao, args.saida, args.moeda)
            print(f"Relatório gravado em {args.saida}")
    except (ValueError, PermissionError, requests.RequestException, FileNotFoundError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    finally:
        conexao.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
