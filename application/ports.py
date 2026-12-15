"""Contratos de persistência consumidos pelos casos de uso."""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from domain import Produto


@runtime_checkable
class ProdutoRepositorio(Protocol):
    """Porta para salvar e consultar produtos sem escolher tecnologia.

    Adaptadores, como SQLite, implementam este contrato. A camada application
    e o domínio não importam o adaptador concreto.
    """

    def salvar(self, produto: Produto) -> None:
        """Persiste produto e a categoria relacionada quando houver.

        Args:
            produto: entidade validada pelo domínio.

        Returns:
            None.

        Raises:
            Erros de persistência específicos do adaptador.
        """
        ...

    def obter_por_id(self, produto_id: UUID) -> Produto | None:
        """Localiza produto por identidade persistida.

        Args:
            produto_id: UUID do produto.

        Returns:
            Produto reconstituído ou None quando não existe.

        Raises:
            Erros de persistência específicos do adaptador.
        """
        ...

    def listar(self) -> tuple[Produto, ...]:
        """Lista produtos persistidos em ordem determinística."""
        ...
