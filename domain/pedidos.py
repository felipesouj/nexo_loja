"""Pedidos de reposição e itens recebidos parcialmente."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import UUID

from .catalogo import Produto
from .estoque import Estoque, MovimentacaoEstoque
from .identidade import EntidadeIdentificavel
from .loja import Loja
from .parceiros import Fornecedor


class EstadoPedido(str, Enum):
    """Estados que controlam envio, recebimento e cancelamento do pedido."""

    RASCUNHO = "rascunho"
    ENVIADO = "enviado"
    PARCIAL = "parcial"
    RECEBIDO = "recebido"
    CANCELADO = "cancelado"


class ItemPedidoReposicao:
    """Linha componente de PedidoReposicao, com contagem recebida acumulada.

    O item não tem ciclo de vida independente. Pedido mantém e expõe as linhas
    por tupla, e cada item permite somente progresso de recebimento.

    Atributos:
        _produto: mercadoria encomendável.
        _quantidade_solicitada: unidades originalmente pedidas.
        _quantidade_recebida: unidades já conferidas e incorporadas ao saldo.
    """

    def __init__(
        self, produto: Produto, quantidade_solicitada: int
    ) -> None:
        """Cria linha com quantidade positiva e recebimento inicial zero.

        Args:
            produto: mercadoria solicitada.
            quantidade_solicitada: unidades inteiras positivas.

        Raises:
            TypeError: se produto ou quantidade tiverem tipo inválido.
            ValueError: se quantidade não for positiva.
        """
        if not isinstance(produto, Produto):
            raise TypeError("produto deve ser Produto")
        _validar_quantidade(quantidade_solicitada)
        self._produto = produto
        self._quantidade_solicitada = quantidade_solicitada
        self._quantidade_recebida = 0

    @property
    def produto(self) -> Produto:
        """Produto desta linha do pedido."""
        return self._produto

    @property
    def quantidade_solicitada(self) -> int:
        """Quantidade original, imutável depois da criação da linha."""
        return self._quantidade_solicitada

    @property
    def quantidade_recebida(self) -> int:
        """Total de unidades já incorporadas ao estoque."""
        return self._quantidade_recebida

    def quantidade_pendente(self) -> int:
        """Calcula unidades ainda aguardadas do fornecedor.

        Returns:
            Quantidade solicitada menos quantidade recebida.
        """
        return self._quantidade_solicitada - self._quantidade_recebida

    def validar_recebimento(self, quantidade: int) -> None:
        """Confirma se um recebimento cabe no saldo pendente.

        Args:
            quantidade: unidades a conferir agora.

        Returns:
            None se quantidade for válida.

        Raises:
            TypeError: se quantidade não for inteira.
            ValueError: se não for positiva ou exceder o pendente.
        """
        _validar_quantidade(quantidade)
        if quantidade > self.quantidade_pendente():
            raise ValueError("recebimento excede quantidade pendente")

    def _registrar_recebimento(self, quantidade: int) -> int:
        """Acumula parcela validada quando o pedido aplica o recebimento.

        Este método é interno ao agregado: o chamador público deve ser
        ``PedidoReposicao.registrar_recebimento``, que também atualiza Estoque.

        Args:
            quantidade: unidades recebidas nesta parcela.

        Returns:
            Quantidade que ainda falta receber.

        Raises:
            TypeError: se quantidade não for inteira.
            ValueError: se quantidade não for positiva ou exceder o pedido.
        """
        self.validar_recebimento(quantidade)
        self._quantidade_recebida += quantidade
        return self.quantidade_pendente()


class PedidoReposicao(EntidadeIdentificavel):
    """Pedido para um fornecedor e loja, composto por linhas de produto.

    O pedido controla estado e recebimentos parciais. Cada recebimento gera
    uma entrada por meio de Estoque; a linha registra o progresso após a
    movimentação ser criada.

    Atributos:
        _loja: estabelecimento destino.
        _fornecedor: parceiro selecionado para o pedido.
        _estado: estado controlado por métodos de transição.
        _criado_em: instante UTC de criação.
        _itens: componentes ItemPedidoReposicao do pedido.
        id: UUID imutável herdado de EntidadeIdentificavel.
    """

    def __init__(
        self,
        loja: Loja,
        fornecedor: Fornecedor,
        *,
        id: UUID | None = None,
        criado_em: datetime | None = None,
    ) -> None:
        """Cria pedido em rascunho para uma loja e fornecedor.

        Args:
            loja: local que receberá os produtos.
            fornecedor: fornecedor responsável pelo pedido.
            id: identidade preexistente ou None para gerar UUID.
            criado_em: instante UTC existente ou data atual.

        Raises:
            TypeError: se loja, fornecedor, id ou data tiverem tipo incorreto.
            ValueError: se a data não contiver fuso horário.
        """
        if not isinstance(loja, Loja):
            raise TypeError("loja deve ser Loja")
        if not isinstance(fornecedor, Fornecedor):
            raise TypeError("fornecedor deve ser Fornecedor")
        self._loja = loja
        self._fornecedor = fornecedor
        self._estado = EstadoPedido.RASCUNHO
        instante = criado_em or datetime.now(timezone.utc)
        if not isinstance(instante, datetime):
            raise TypeError("criado_em deve ser datetime")
        if instante.tzinfo is None or instante.utcoffset() is None:
            raise ValueError("criado_em deve conter fuso horário")
        self._criado_em = instante.astimezone(timezone.utc)
        self._itens: list[ItemPedidoReposicao] = []
        super().__init__(id=id)

    @property
    def loja(self) -> Loja:
        """Estabelecimento que receberá o pedido."""
        return self._loja

    @property
    def fornecedor(self) -> Fornecedor:
        """Parceiro responsável por atender o pedido."""
        return self._fornecedor

    @property
    def estado(self) -> EstadoPedido:
        """Estado atual do ciclo de vida do pedido."""
        return self._estado

    @property
    def criado_em(self) -> datetime:
        """Instante UTC em que o pedido foi criado."""
        return self._criado_em

    @property
    def itens(self) -> tuple[ItemPedidoReposicao, ...]:
        """Linhas componentes em tupla somente para leitura."""
        return tuple(self._itens)

    def adicionar_item(
        self, produto: Produto, quantidade: int
    ) -> ItemPedidoReposicao:
        """Inclui produto enquanto pedido permanece em rascunho.

        Args:
            produto: mercadoria a encomendar.
            quantidade: unidades inteiras positivas solicitadas.

        Returns:
            O novo item componente.

        Raises:
            TypeError: para referências ou quantidades com tipo incorreto.
            ValueError: se o pedido não estiver em rascunho ou quantidade
                não for positiva.
        """
        self._exigir_rascunho()
        item = ItemPedidoReposicao(produto, quantidade)
        self._itens.append(item)
        return item

    def enviar(self) -> None:
        """Transiciona pedido não vazio de rascunho para enviado.

        Raises:
            ValueError: se estado não for rascunho ou não houver linhas.
        """
        self._exigir_rascunho()
        if not self._itens:
            raise ValueError("pedido precisa ter ao menos um item")
        self._estado = EstadoPedido.ENVIADO

    def registrar_recebimento(
        self,
        item: ItemPedidoReposicao,
        quantidade: int,
        estoque: Estoque,
    ) -> tuple[MovimentacaoEstoque, ...]:
        """Recebe uma parcela e soma as unidades no estoque correspondente.

        Args:
            item: linha que pertence a este pedido.
            quantidade: unidades conferidas nesta parcela.
            estoque: saldo da mesma loja e produto da linha.

        Returns:
            Tupla com a entrada criada no estoque.

        Raises:
            TypeError: se item ou estoque tiverem tipo incorreto.
            ValueError: se pedido não aceitar recebimento, item não pertencer,
                quantidade exceder o restante ou estoque não corresponder.
        """
        if self._estado not in {EstadoPedido.ENVIADO, EstadoPedido.PARCIAL}:
            raise ValueError("pedido não está aguardando recebimento")
        if not isinstance(item, ItemPedidoReposicao):
            raise TypeError("item deve ser ItemPedidoReposicao")
        if not any(candidato is item for candidato in self._itens):
            raise ValueError("item não pertence a este pedido")
        if not isinstance(estoque, Estoque):
            raise TypeError("estoque deve ser Estoque")
        if estoque.produto.id != item.produto.id:
            raise ValueError("estoque pertence a outro produto")
        if estoque.loja.id != self.loja.id:
            raise ValueError("estoque pertence a outra loja")
        item.validar_recebimento(quantidade)
        movimento = estoque.registrar_entrada(
            quantidade, f"pedido_reposicao:{self.id}"
        )
        item._registrar_recebimento(quantidade)
        if all(linha.quantidade_pendente() == 0 for linha in self._itens):
            self._estado = EstadoPedido.RECEBIDO
        else:
            self._estado = EstadoPedido.PARCIAL
        return (movimento,)

    def cancelar(self) -> None:
        """Cancela rascunho ou saldo ainda não recebido do pedido.

        Raises:
            ValueError: se pedido já estiver recebido ou cancelado.
        """
        if self._estado in {EstadoPedido.RECEBIDO, EstadoPedido.CANCELADO}:
            raise ValueError("pedido recebido ou cancelado não pode ser cancelado")
        self._estado = EstadoPedido.CANCELADO

    def _exigir_rascunho(self) -> None:
        """Verifica se o pedido ainda permite inclusão de itens.

        Raises:
            ValueError: se o pedido já tiver sido enviado ou transicionado.
        """
        if self._estado is not EstadoPedido.RASCUNHO:
            raise ValueError("itens só podem ser adicionados em rascunho")


def _validar_quantidade(quantidade: Any) -> None:
    """Valida quantidade inteira estritamente positiva.

    Raises:
        TypeError: se quantidade não for int ou for bool.
        ValueError: se quantidade for zero ou negativa.
    """
    if isinstance(quantidade, bool) or not isinstance(quantidade, int):
        raise TypeError("quantidade deve ser inteira")
    if quantidade <= 0:
        raise ValueError("quantidade deve ser positiva")
