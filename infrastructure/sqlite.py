"""Adaptador SQLite para a porta de persistência do catálogo."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from uuid import UUID

from domain import Categoria, Produto


class SQLiteProdutoRepositorio:
    """Implementa ProdutoRepositorio com a biblioteca sqlite3.

    A classe implementa somente persistência do catálogo. Movimentos de
    auditoria ainda permanecem em memória; criação e última atualização são
    persistidas para preservar metadados básicos na reconstrução da entidade.

    Atributos:
        _conexao: conexão SQLite usada pelas operações do repositório.
        _fechado: evita reutilizar conexão depois de close.
    """

    def __init__(self, banco: str | Path = "nexo_loja.sqlite3") -> None:
        """Abre banco e cria tabelas necessárias ao catálogo.

        Args:
            banco: caminho do arquivo SQLite ou ``:memory:`` para memória.

        Raises:
            sqlite3.Error: para falha ao conectar ou preparar esquema.
        """
        self._conexao = sqlite3.connect(str(banco))
        self._conexao.row_factory = sqlite3.Row
        self._conexao.execute("PRAGMA foreign_keys = ON")
        self._fechado = False
        self._criar_esquema()

    def _criar_esquema(self) -> None:
        """Cria tabelas de categorias e produtos se ainda não existirem."""
        self._conexao.executescript(
            """
            CREATE TABLE IF NOT EXISTS categorias (
                id TEXT PRIMARY KEY,
                nome TEXT NOT NULL,
                descricao TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS produtos (
                id TEXT PRIMARY KEY,
                codigo TEXT NOT NULL,
                descricao TEXT NOT NULL,
                preco TEXT NOT NULL,
                estoque_minimo INTEGER NOT NULL CHECK (estoque_minimo >= 0),
                categoria_id TEXT NULL REFERENCES categorias(id),
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            """
        )
        self._conexao.commit()

    def salvar(self, produto: Produto) -> None:
        """Insere ou atualiza produto e categoria na mesma transação.

        Args:
            produto: entidade validada pelo domínio.

        Returns:
            None.

        Raises:
            TypeError: se produto não for Produto.
            sqlite3.Error: se transação ou comandos falharem.
        """
        self._exigir_aberto()
        if not isinstance(produto, Produto):
            raise TypeError("produto deve ser Produto")
        categoria = produto.categoria
        with self._conexao:
            categoria_id = None
            if categoria is not None:
                categoria_id = str(categoria.id)
                self._conexao.execute(
                    """INSERT INTO categorias (id, nome, descricao)
                       VALUES (?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET
                           nome = excluded.nome,
                           descricao = excluded.descricao""",
                    (categoria_id, categoria.nome, categoria.descricao),
                )
            self._conexao.execute(
                """INSERT INTO produtos
                   (id, codigo, descricao, preco, estoque_minimo,
                    categoria_id, criado_em, atualizado_em)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                       codigo = excluded.codigo,
                       descricao = excluded.descricao,
                       preco = excluded.preco,
                       estoque_minimo = excluded.estoque_minimo,
                       categoria_id = excluded.categoria_id,
                       atualizado_em = excluded.atualizado_em""",
                (
                    str(produto.id),
                    produto.codigo,
                    produto.descricao,
                    str(produto.preco),
                    produto.estoque_minimo,
                    categoria_id,
                    produto.criado_em.isoformat(),
                    produto.atualizado_em.isoformat(),
                ),
            )

    def obter_por_id(self, produto_id: UUID) -> Produto | None:
        """Busca e reconstrói um produto pelo UUID.

        Args:
            produto_id: identidade UUID do produto.

        Returns:
            Produto reconstituído ou None se não existir.

        Raises:
            TypeError: se produto_id não for UUID.
            sqlite3.Error: se consulta falhar.
        """
        self._exigir_aberto()
        if not isinstance(produto_id, UUID):
            raise TypeError("produto_id deve ser UUID")
        linha = self._consultar_um(str(produto_id))
        return self._reconstruir(linha) if linha is not None else None

    def listar(self) -> tuple[Produto, ...]:
        """Lista produtos por código e UUID em ordem determinística.

        Returns:
            Tupla de produtos reconstituídos.

        Raises:
            sqlite3.Error: se consulta falhar.
        """
        self._exigir_aberto()
        linhas = self._conexao.execute(
            self._consulta_base() + " ORDER BY p.codigo, p.id"
        ).fetchall()
        return tuple(self._reconstruir(linha) for linha in linhas)

    def close(self) -> None:
        """Fecha a conexão; chamadas repetidas não produzem erro."""
        if not self._fechado:
            self._conexao.close()
            self._fechado = True

    def __enter__(self) -> SQLiteProdutoRepositorio:
        """Permite usar o repositório em bloco ``with``.

        Returns:
            Esta instância aberta.

        Raises:
            RuntimeError: se conexão já tiver sido fechada.
        """
        self._exigir_aberto()
        return self

    def __exit__(self, *_: object) -> None:
        """Fecha conexão no fim do bloco gerenciado.

        Args:
            *_: informações padrão da exceção do gerenciador de contexto.

        Returns:
            None; exceções do bloco continuam propagadas.
        """
        self.close()

    def _consultar_um(self, produto_id: str) -> sqlite3.Row | None:
        """Executa consulta por ID, incluindo dados da categoria."""
        return self._conexao.execute(
            self._consulta_base() + " WHERE p.id = ?", (produto_id,)
        ).fetchone()

    @staticmethod
    def _consulta_base() -> str:
        """Consulta produto e campos relacionados de Categoria."""
        return """SELECT p.id, p.codigo, p.descricao, p.preco,
                         p.estoque_minimo, p.criado_em, p.atualizado_em,
                         c.id AS categoria_id, c.nome AS categoria_nome,
                         c.descricao AS categoria_descricao
                  FROM produtos AS p
                  LEFT JOIN categorias AS c ON c.id = p.categoria_id"""

    @staticmethod
    def _reconstruir(linha: sqlite3.Row) -> Produto:
        """Recria produto e categoria a partir de linha SQL.

        Raises:
            TypeError ou ValueError: se dados persistidos violarem o domínio.
        """
        categoria = None
        if linha["categoria_id"] is not None:
            categoria = Categoria(
                linha["categoria_nome"],
                linha["categoria_descricao"],
                id=UUID(linha["categoria_id"]),
            )
        return Produto(
            linha["codigo"],
            linha["descricao"],
            linha["preco"],
            categoria,
            linha["estoque_minimo"],
            id=UUID(linha["id"]),
            criado_em=datetime.fromisoformat(linha["criado_em"]),
            atualizado_em=datetime.fromisoformat(linha["atualizado_em"]),
        )

    def _exigir_aberto(self) -> None:
        """Garante que operações usem conexão ainda aberta.

        Raises:
            RuntimeError: se repositório já tiver sido fechado.
        """
        if self._fechado:
            raise RuntimeError("repositório SQLite está fechado")
