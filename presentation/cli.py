"""Interface CLI mínima para cadastrar e consultar produtos no SQLite."""

from __future__ import annotations

import argparse
import sqlite3
from decimal import Decimal, InvalidOperation
from typing import Sequence

from application import CadastrarProduto, ListarProdutos
from infrastructure import SQLiteProdutoRepositorio


def _criar_parser() -> argparse.ArgumentParser:
    """Monta comandos e argumentos da apresentação.

    Returns:
        Parser configurado para cadastrar ou listar produtos.
    """
    parser = argparse.ArgumentParser(
        prog="nexo-loja",
        description="Cadastro e consulta inicial do catálogo Nexo Loja.",
    )
    comandos = parser.add_subparsers(dest="comando", required=True)

    cadastrar = comandos.add_parser(
        "cadastrar-produto", help="cadastra um produto no catálogo"
    )
    cadastrar.add_argument("codigo", help="código de catálogo")
    cadastrar.add_argument("descricao", help="nome ou descrição comercial")
    cadastrar.add_argument("preco", help="valor decimal, por exemplo 19.90")
    cadastrar.add_argument("--estoque-minimo", type=int, default=0)
    cadastrar.add_argument("--db", default="nexo_loja.sqlite3")

    listar = comandos.add_parser("listar-produtos", help="lista o catálogo salvo")
    listar.add_argument("--db", default="nexo_loja.sqlite3")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Executa comando CLI e retorna código de saída.

    Args:
        argv: argumentos opcionais para testes; None usa sys.argv.

    Returns:
        0 em sucesso, 1 para dados/repositório inválidos e 2 para uso inválido
        detectado pelo argparse.
    """
    parser = _criar_parser()
    argumentos = parser.parse_args(argv)
    try:
        with SQLiteProdutoRepositorio(argumentos.db) as repositorio:
            if argumentos.comando == "cadastrar-produto":
                try:
                    preco = Decimal(argumentos.preco)
                except InvalidOperation:
                    raise ValueError("preço deve ser decimal válido") from None
                produto = CadastrarProduto(repositorio).executar(
                    argumentos.codigo,
                    argumentos.descricao,
                    preco,
                    estoque_minimo=argumentos.estoque_minimo,
                )
                print(f"Produto cadastrado: {produto.codigo} — {produto.descricao}")
                return 0

            produtos = ListarProdutos(repositorio).executar()
            if not produtos:
                print("Nenhum produto cadastrado.")
                return 0
            for produto in produtos:
                print(
                    f"{produto.codigo} | {produto.descricao} | "
                    f"R$ {produto.preco:.2f} | mínimo {produto.estoque_minimo}"
                )
            return 0
    except (TypeError, ValueError, sqlite3.Error, OSError) as erro:
        print(f"Erro: {erro}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
