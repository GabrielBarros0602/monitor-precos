"""Monitor de preços: coleta uma lista de produtos, guarda o histórico e aponta o que mudou."""

from __future__ import annotations

import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Protocol
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag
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
