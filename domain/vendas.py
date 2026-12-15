"""Vendas e linhas comerciais com preço registrado no momento da operação."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Mapping
from uuid import UUID

from .acesso import Atendente
from .catalogo import Produto
from .estoque import Estoque, MovimentacaoEstoque
from .identidade import EntidadeIdentificavel
from .loja import Loja
from .parceiros import Cliente


class EstadoVenda(str, Enum):
    """Estados permitidos para o ciclo de vida de uma venda."""

    RASCUNHO = "rascunho"
    FINALIZADA = "finalizada"
    CANCELADA = "cancelada"


@dataclass(frozen=True, slots=True)
class ItemVenda:
    """Linha imutável que registra quantidade e preço histórico do produto.

    A linha é componente do agregado Venda. Ela guarda uma referência ao
    produto para identificação e uma cópia do preço unitário para que futuras
    alterações do catálogo não reescrevam a operação.

    Atributos:
        produto: mercadoria associada à linha.
        quantidade: unidades inteiras positivas.
        preco_unitario: preço decimal capturado ao incluir a linha.
    """

    produto: Produto
    quantidade: int
    preco_unitario: Decimal

    def __post_init__(self) -> None:
        """Valida quantidade, produto e preço capturado.

        Raises:
            TypeError: se produto, quantidade ou preço tiverem tipo incorreto.
            ValueError: se quantidade não for positiva ou preço for negativo.
        """
        if not isinstance(self.produto, Produto):
            raise TypeError("produto deve ser Produto")
        if isinstance(self.quantidade, bool) or not isinstance(self.quantidade, int):
            raise TypeError("quantidade deve ser inteira")
        if self.quantidade <= 0:
            raise ValueError("quantidade deve ser positiva")
        if not isinstance(self.preco_unitario, Decimal):
            raise TypeError("preco_unitario deve ser Decimal")
        if not self.preco_unitario.is_finite() or self.preco_unitario < 0:
            raise ValueError("preco_unitario deve ser finito e não negativo")

    def subtotal(self) -> Decimal:
        """Calcula valor desta linha sem alterar o preço histórico.

        Returns:
            Quantidade multiplicada pelo preço unitário.
        """
        return self.preco_unitario * self.quantidade


class Venda(EntidadeIdentificavel):
    """Operação comercial que compõe itens e controla estados permitidos.

    Venda é responsável por registrar itens, calcular total e pedir movimentos
    ao Estoque ao finalizar/cancelar. Cada saldo valida sua saída; a chamada
    valida todas as linhas antes de mutar qualquer estoque. Persistência
    transacional entre múltiplos saldos será garantida pelo caso de uso quando
    o adaptador de infraestrutura suportar transações.

    Atributos:
        _atendente: perfil que registrou a venda.
        _loja: estabelecimento da operação.
        _cliente: cliente opcional identificado no atendimento.
        _estado: estado da máquina de estados da venda.
        _criada_em: instante UTC de criação.
        _itens: componentes ItemVenda, mantidos exclusivamente pelo agregado.
        id: UUID herdado de EntidadeIdentificavel.
    """

    def __init__(
        self,
        atendente: Atendente,
        loja: Loja,
        cliente: Cliente | None = None,
        *,
        id: UUID | None = None,
        criada_em: datetime | None = None,
    ) -> None:
        """Cria venda em rascunho com seu responsável e estabelecimento.

        Args:
            atendente: perfil responsável pela operação.
            loja: estabelecimento no qual ocorre a venda.
            cliente: cadastro opcional do comprador.
            id: UUID existente ou None para gerar identidade.
            criada_em: instante UTC persistido ou instante atual.

        Raises:
            TypeError: se as referências ou data tiverem tipo incorreto.
            ValueError: se criada_em não tiver fuso horário.
        """
        if not isinstance(atendente, Atendente):
            raise TypeError("atendente deve ser Atendente")
        if not isinstance(loja, Loja):
            raise TypeError("loja deve ser Loja")
        if cliente is not None and not isinstance(cliente, Cliente):
            raise TypeError("cliente deve ser Cliente ou None")
        instante = criada_em or datetime.now(timezone.utc)
        if not isinstance(instante, datetime):
            raise TypeError("criada_em deve ser datetime")
        if instante.tzinfo is None or instante.utcoffset() is None:
            raise ValueError("criada_em deve conter fuso horário")
        self._atendente = atendente
        self._loja = loja
        self._cliente = cliente
        self._estado = EstadoVenda.RASCUNHO
        self._criada_em = instante.astimezone(timezone.utc)
        self._itens: list[ItemVenda] = []
        super().__init__(id=id)

    @property
    def atendente(self) -> Atendente:
        """Atendente que originou a operação."""
        return self._atendente

    @property
    def loja(self) -> Loja:
        """Loja à qual a venda pertence."""
        return self._loja

    @property
    def cliente(self) -> Cliente | None:
        """Cliente identificado ou None para venda sem identificação."""
        return self._cliente

    @property
    def estado(self) -> EstadoVenda:
        """Estado atual da venda."""
        return self._estado

    @property
    def criada_em(self) -> datetime:
        """Instante UTC em que a venda foi aberta."""
        return self._criada_em

    @property
    def itens(self) -> tuple[ItemVenda, ...]:
        """Linhas da venda em tupla, sem expor a lista interna."""
        return tuple(self._itens)

    @property
    def total(self) -> Decimal:
        """Soma calculada dos subtotais, nunca armazenada separadamente."""
        return self.calcular_total()

    def adicionar_item(self, produto: Produto, quantidade: int) -> ItemVenda:
        """Adiciona item ao rascunho capturando o preço atual.

        Linhas repetidas do mesmo Produto são consolidadas para evitar saídas
        de estoque fragmentadas.

        Args:
            produto: mercadoria a vender.
            quantidade: unidades inteiras positivas.

        Returns:
            Linha criada ou substituída com a quantidade consolidada.

        Raises:
            TypeError: para produto ou quantidade de tipo incorreto.
            ValueError: se a venda não estiver em rascunho ou quantidade não
                for positiva.
        """
        self._exigir_rascunho()
        if not isinstance(produto, Produto):
            raise TypeError("produto deve ser Produto")
        if isinstance(quantidade, bool) or not isinstance(quantidade, int):
            raise TypeError("quantidade deve ser inteira")
        if quantidade <= 0:
            raise ValueError("quantidade deve ser positiva")
        for indice, item in enumerate(self._itens):
            if item.produto.id == produto.id:
                if item.produto is not produto:
                    raise ValueError("UUID do produto já está ligado a outro objeto")
                linha = ItemVenda(
                    produto, item.quantidade + quantidade, item.preco_unitario
                )
                self._itens[indice] = linha
                return linha
        linha = ItemVenda(produto, quantidade, produto.preco)
        self._itens.append(linha)
        return linha

    def remover_item(self, item: ItemVenda) -> bool:
        """Retira linha de um rascunho, sem apagar o produto do catálogo.

        Args:
            item: linha que pertence a esta venda.

        Returns:
            True se a linha foi removida; False se não pertencia ao agregado.

        Raises:
            TypeError: se item não for ItemVenda.
            ValueError: se a venda já tiver sido finalizada ou cancelada.
        """
        self._exigir_rascunho()
        if not isinstance(item, ItemVenda):
            raise TypeError("item deve ser ItemVenda")
        for indice, existente in enumerate(self._itens):
            if existente is item:
                del self._itens[indice]
                return True
        return False

    def calcular_total(self) -> Decimal:
        """Calcula total com base nos preços snapshots das linhas.

        Returns:
            Soma decimal dos subtotais; venda vazia tem total zero.
        """
        return sum((item.subtotal() for item in self._itens), start=Decimal("0"))

    def finalizar(
        self, estoques: Mapping[UUID, Estoque]
    ) -> tuple[MovimentacaoEstoque, ...]:
        """Finaliza venda e registra saídas nos estoques correspondentes.

        Args:
            estoques: mapa de UUID de Produto para saldo da Loja da venda.

        Returns:
            Movimentações de saída criadas para cada linha da venda.

        Raises:
            TypeError: se estoques não for um mapping.
            ValueError: se não houver itens, estado não permitir finalização,
                faltar saldo, o estoque pertencer a outra loja/produto ou o
                saldo ser insuficiente.
        """
        if self._estado is not EstadoVenda.RASCUNHO:
            raise ValueError("somente venda em rascunho pode ser finalizada")
        if not self._itens:
            raise ValueError("venda precisa ter ao menos um item")
        movimentacoes = self._resolver_estoques(estoques)
        quantidades: dict[UUID, int] = {}
        for item, estoque in movimentacoes:
            quantidades[item.produto.id] = (
                quantidades.get(item.produto.id, 0) + item.quantidade
            )
            estoque.validar_saida(quantidades[item.produto.id])
        registros = tuple(
            estoque.registrar_saida(item.quantidade, f"venda:{self.id}")
            for item, estoque in movimentacoes
        )
        self._estado = EstadoVenda.FINALIZADA
        return registros

    def cancelar(
        self, estoques: Mapping[UUID, Estoque] | None = None
    ) -> tuple[MovimentacaoEstoque, ...]:
        """Cancela rascunho ou estorna venda finalizada.

        Args:
            estoques: saldos necessários se a venda já foi finalizada.

        Returns:
            Movimentos de estorno; vazio para rascunho cancelado.

        Raises:
            ValueError: se já estiver cancelada ou faltarem estoques para
                reverter uma venda finalizada.
        """
        if self._estado is EstadoVenda.CANCELADA:
            raise ValueError("venda já está cancelada")
        registros: tuple[MovimentacaoEstoque, ...] = ()
        if self._estado is EstadoVenda.FINALIZADA:
            if estoques is None:
                raise ValueError("estoques são necessários para estornar a venda")
            movimentacoes = self._resolver_estoques(estoques)
            registros = tuple(
                estoque.registrar_estorno(item.quantidade, f"cancelamento:{self.id}")
                for item, estoque in movimentacoes
            )
        self._estado = EstadoVenda.CANCELADA
        return registros

    def _exigir_rascunho(self) -> None:
        """Impede edição de linhas depois de uma transição final.

        Raises:
            ValueError: se a venda não estiver em rascunho.
        """
        if self._estado is not EstadoVenda.RASCUNHO:
            raise ValueError("itens só podem ser alterados em rascunho")

    def _resolver_estoques(
        self, estoques: Mapping[UUID, Estoque]
    ) -> tuple[tuple[ItemVenda, Estoque], ...]:
        """Valida correspondência entre cada linha e seu saldo local.

        Args:
            estoques: mapa de produto para estoque.

        Returns:
            Pares de linha e estoque, na ordem original da venda.

        Raises:
            TypeError: se o argumento não implementar Mapping.
            ValueError: se faltar estoque, ou se produto/loja não corresponder.
        """
        if not isinstance(estoques, Mapping):
            raise TypeError("estoques deve ser um mapping")
        resultado: list[tuple[ItemVenda, Estoque]] = []
        for item in self._itens:
            estoque = estoques.get(item.produto.id)
            if not isinstance(estoque, Estoque):
                raise ValueError(f"estoque não informado para {item.produto.codigo}")
            if estoque.produto.id != item.produto.id:
                raise ValueError("estoque pertence a outro produto")
            if estoque.loja.id != self.loja.id:
                raise ValueError("estoque pertence a outra loja")
            resultado.append((item, estoque))
        return tuple(resultado)
