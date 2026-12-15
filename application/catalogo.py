"""Casos de uso para cadastro e consulta do catálogo."""

from __future__ import annotations

from decimal import Decimal

from domain import Categoria, Produto

from .ports import ProdutoRepositorio


class CadastrarProduto:
    """Coordena criação validada e persistência de um produto.

    A construção e suas regras ficam em Produto; este caso de uso coordena a
    entidade com a porta de repositório injetada (DIP).

    Atributos:
        _repositorio: abstração para salvar o produto.
    """

    def __init__(self, repositorio: ProdutoRepositorio) -> None:
        """Injeta a porta de persistência do catálogo.

        Args:
            repositorio: implementação de ProdutoRepositorio.

        Raises:
            TypeError: se objeto não implementar o contrato necessário.
        """
        if not isinstance(repositorio, ProdutoRepositorio):
            raise TypeError("repositorio deve implementar ProdutoRepositorio")
        self._repositorio = repositorio

    def executar(
        self,
        codigo: str,
        descricao: str,
        preco: Decimal | int | str,
        categoria: Categoria | None = None,
        estoque_minimo: int = 0,
    ) -> Produto:
        """Cria produto, deixa o domínio validar e salva a entidade.

        Args:
            codigo: código de catálogo obrigatório.
            descricao: nome comercial obrigatório.
            preco: valor monetário decimal não negativo.
            categoria: classificação opcional.
            estoque_minimo: parâmetro inteiro não negativo de reposição.

        Returns:
            Produto validado e persistido.

        Raises:
            TypeError ou ValueError: validações executadas por Produto.
            Erros de persistência: propagados pelo repositório.
        """
        produto = Produto(
            codigo,
            descricao,
            preco,
            categoria,
            estoque_minimo,
        )
        self._repositorio.salvar(produto)
        return produto


class ListarProdutos:
    """Caso de uso de leitura do catálogo por meio de sua abstração."""

    def __init__(self, repositorio: ProdutoRepositorio) -> None:
        """Injeta a porta que fornece o catálogo.

        Args:
            repositorio: implementação de ProdutoRepositorio.

        Raises:
            TypeError: se objeto não implementar o contrato.
        """
        if not isinstance(repositorio, ProdutoRepositorio):
            raise TypeError("repositorio deve implementar ProdutoRepositorio")
        self._repositorio = repositorio

    def executar(self) -> tuple[Produto, ...]:
        """Retorna catálogo persistido em sequência imutável.

        Returns:
            Tupla de produtos do repositório.
        """
        return self._repositorio.listar()
