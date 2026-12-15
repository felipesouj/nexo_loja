"""Casos de uso que autorizam vendas e delegam cálculos de reposição."""

from __future__ import annotations

from typing import Mapping
from uuid import UUID

from domain import (
    Atendente,
    ContextoReposicao,
    Estoque,
    MovimentacaoEstoque,
    Produto,
    ServicoReposicao,
    Venda,
    Permissao,
)


class RegistrarVenda:
    """Autoriza atendente e coordena a finalização de uma venda.

    Atributos: não mantém estado; a operação é recebida em executar.
    """

    def executar(
        self,
        atendente: Atendente,
        venda: Venda,
        estoques: Mapping[UUID, Estoque],
    ) -> tuple[MovimentacaoEstoque, ...]:
        """Valida perfil responsável e conclui baixa dos itens.

        Args:
            atendente: usuário que solicita a operação.
            venda: agregado em rascunho registrado por esse atendente.
            estoques: saldos locais indexados por produto.

        Returns:
            Movimentações de saída criadas na finalização.

        Raises:
            TypeError: se ator, venda ou mapeamento forem incompatíveis.
            PermissionError: se usuário estiver inativo, sem permissão ou não
                for o responsável registrado na venda.
            ValueError: para estados, itens ou saldos inválidos.
        """
        if not isinstance(atendente, Atendente):
            raise TypeError("atendente deve ser Atendente")
        if not isinstance(venda, Venda):
            raise TypeError("venda deve ser Venda")
        if venda.atendente.id != atendente.id:
            raise PermissionError("atendente não é o responsável desta venda")
        if not atendente.pode(Permissao.REGISTRAR_VENDA):
            raise PermissionError("atendente não pode registrar venda")
        return venda.finalizar(estoques)


class SugerirReposicao:
    """Caso de uso que delega cálculo ao serviço e à política injetada."""

    def __init__(self, servico: ServicoReposicao) -> None:
        """Injeta serviço que usa a abstração PoliticaReposicao.

        Args:
            servico: serviço de domínio configurado com estratégia.

        Raises:
            TypeError: se argumento não for ServicoReposicao.
        """
        if not isinstance(servico, ServicoReposicao):
            raise TypeError("servico deve ser ServicoReposicao")
        self._servico = servico

    def executar(
        self,
        estoques: tuple[Estoque, ...] | list[Estoque],
        dados_consumo: Mapping[UUID, ContextoReposicao] | None = None,
    ) -> tuple[tuple[Produto, int], ...]:
        """Retorna sugestões sem alterar saldos nem criar pedidos.

        Args:
            estoques: posições de estoque que serão analisadas.
            dados_consumo: dados de cálculo opcionais por produto.

        Returns:
            Pares de produto e quantidade positiva a repor.
        """
        return self._servico.sugerir_reposicao(estoques, dados_consumo)
