"""Saldo por loja/produto, movimentos imutáveis e observação de estoque baixo."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Protocol, Callable, runtime_checkable
from uuid import UUID, uuid4

from .catalogo import Produto
from .identidade import EntidadeIdentificavel
from .loja import Loja

_LOGGER = logging.getLogger(__name__)


class TipoMovimentacao(str, Enum):
    """Classifica o efeito de uma operação sobre o saldo de estoque."""

    ENTRADA = "entrada"  # Soma unidades disponíveis.
    SAIDA = "saida"  # Subtrai unidades disponíveis.
    ESTORNO = "estorno"  # Registra a reversão de uma operação anterior.


@dataclass(frozen=True, slots=True)
class MovimentacaoEstoque:
    """Fato imutável de entrada, saída ou estorno no inventário.

    A instância é armazenada pelo Estoque que a criou e registra IDs em vez
    de referências mutáveis a Produto/Loja. Corrigir uma movimentação exige
    outra movimentação inversa, preservando o histórico.

    Atributos:
        id: identificador único do evento.
        estoque_id: identidade do saldo que originou o evento.
        produto_id: identidade do produto movimentado.
        loja_id: identidade do estabelecimento dono do saldo.
        tipo: natureza de entrada, saída ou estorno.
        quantidade: magnitude positiva da operação.
        ocorrido_em: instante UTC do evento.
        motivo: origem funcional, sem texto vazio.
        saldo_resultante: saldo depois da operação.
    """

    id: UUID
    estoque_id: UUID
    produto_id: UUID
    loja_id: UUID
    tipo: TipoMovimentacao
    quantidade: int
    ocorrido_em: datetime
    motivo: str
    saldo_resultante: int

    def __post_init__(self) -> None:
        """Valida invariantes do evento antes de torná-lo imutável.

        Raises:
            TypeError: para IDs, tipo, quantidade, data ou saldo incompatíveis.
            ValueError: para quantidade não positiva, motivo vazio, data sem
                fuso horário ou saldo resultante negativo.
        """
        ids = (self.id, self.estoque_id, self.produto_id, self.loja_id)
        if any(not isinstance(identificador, UUID) for identificador in ids):
            raise TypeError("os identificadores da movimentação devem ser UUID")
        if not isinstance(self.tipo, TipoMovimentacao):
            raise TypeError("tipo deve ser TipoMovimentacao")
        _validar_quantidade(self.quantidade)
        _validar_quantidade(self.saldo_resultante, permitir_zero=True)
        if not isinstance(self.motivo, str):
            raise TypeError("motivo deve ser uma string")
        if not self.motivo.strip():
            raise ValueError("motivo não pode ser vazio")
        if not isinstance(self.ocorrido_em, datetime):
            raise TypeError("ocorrido_em deve ser datetime")
        if self.ocorrido_em.tzinfo is None or self.ocorrido_em.utcoffset() is None:
            raise ValueError("ocorrido_em deve conter fuso horário")
        object.__setattr__(self, "motivo", self.motivo.strip())
        object.__setattr__(
            self, "ocorrido_em", self.ocorrido_em.astimezone(timezone.utc)
        )


@runtime_checkable
class ObservadorEstoque(Protocol):
    """Contrato para consumidores notificados depois de um movimento válido."""

    def ao_registrar_movimentacao(
        self, movimentacao: MovimentacaoEstoque, estoque: Estoque
    ) -> None:
        """Recebe o fato e o saldo associado.

        Args:
            movimentacao: registro imutável recém-criado.
            estoque: saldo que originou o registro.

        Returns:
            None.

        Raises:
            Implementações podem levantar exceções; Estoque as registra sem
            desfazer uma movimentação já aplicada.
        """
        ...


@dataclass(frozen=True, slots=True)
class AlertaEstoque:
    """Aviso de que o saldo de uma loja atingiu valor inferior ao mínimo.

    Atributos:
        loja_id: estabelecimento cujo saldo precisa de atenção.
        produto_id: produto abaixo do limite.
        saldo: unidades restantes no momento do alerta.
        estoque_minimo: limite configurado em Produto.
        criado_em: instante UTC em que o alerta foi detectado.
    """

    loja_id: UUID
    produto_id: UUID
    saldo: int
    estoque_minimo: int
    criado_em: datetime


class NotificadorEstoque:
    """Observador que coleta e opcionalmente encaminha alertas de saldo baixo.

    O notificador não envia e-mail nem acessa CLI. Um callback pode entregar
    o valor a uma camada de aplicação; sem callback, alertas ficam disponíveis
    como tupla para consulta. O saldo e o limite continuam pertencendo a
    Estoque e Produto.

    Atributos:
        _alertas: alertas emitidos desde a criação do notificador.
        _entregar: callback opcional de encaminhamento, injetado pela camada
            externa e sem dependência de infraestrutura concreta.
    """

    def __init__(
        self, entregar: Callable[[AlertaEstoque], None] | None = None
    ) -> None:
        """Inicializa canal de encaminhamento opcional.

        Args:
            entregar: callback que recebe alertas; None mantém alertas locais.

        Raises:
            TypeError: se entregar não for callable nem None.
        """
        if entregar is not None and not callable(entregar):
            raise TypeError("entregar deve ser callable ou None")
        self._entregar = entregar
        self._alertas: list[AlertaEstoque] = []

    @property
    def alertas(self) -> tuple[AlertaEstoque, ...]:
        """Retorna cópia imutável dos alertas coletados."""
        return tuple(self._alertas)

    def verificar_saldo_baixo(self, estoque: Estoque) -> bool:
        """Compara saldo e mínimo, sem alterar nenhum dos dois.

        Args:
            estoque: saldo de uma loja para um produto.

        Returns:
            True quando o saldo está estritamente abaixo do mínimo.

        Raises:
            TypeError: se estoque não for Estoque.
        """
        if not isinstance(estoque, Estoque):
            raise TypeError("estoque deve ser Estoque")
        return estoque.saldo < estoque.produto.estoque_minimo

    def ao_registrar_movimentacao(
        self, movimentacao: MovimentacaoEstoque, estoque: Estoque
    ) -> None:
        """Cria alerta após movimento que deixa saldo abaixo do mínimo.

        Args:
            movimentacao: fato recém-registrado pelo estoque.
            estoque: saldo atualizado do mesmo produto e estabelecimento.

        Returns:
            None; guarda o alerta e chama o callback, se configurado.

        Raises:
            TypeError: se os argumentos não forem os tipos esperados.
            ValueError: se movimento e estoque tiverem IDs incompatíveis.
            Exceções do callback: são propagadas para Estoque registrá-las.
        """
        if not isinstance(movimentacao, MovimentacaoEstoque):
            raise TypeError("movimentacao deve ser MovimentacaoEstoque")
        if not isinstance(estoque, Estoque):
            raise TypeError("estoque deve ser Estoque")
        if movimentacao.estoque_id != estoque.id:
            raise ValueError("movimentação não pertence a este estoque")
        if not self.verificar_saldo_baixo(estoque):
            return
        alerta = AlertaEstoque(
            loja_id=estoque.loja.id,
            produto_id=estoque.produto.id,
            saldo=estoque.saldo,
            estoque_minimo=estoque.produto.estoque_minimo,
            criado_em=datetime.now(timezone.utc),
        )
        self._alertas.append(alerta)
        if self._entregar is not None:
            self._entregar(alerta)


class Estoque(EntidadeIdentificavel):
    """Saldo mutável para um par único de produto e loja.

    O estoque é o único objeto que aplica entradas e saídas. Ele guarda o
    histórico de movimentos (composição) e publica cada evento para
    observadores registrados, sem conhecer implementações concretas de
    notificação.

    Atributos:
        _produto: produto acompanhado; seu estoque_minimo é parâmetro de regra.
        _loja: estabelecimento dono deste saldo local.
        _saldo: unidades disponíveis, sempre inteiro não negativo.
        _historico: movimentos criados por este estoque.
        _observadores: assinantes do contrato ObservadorEstoque.
    """

    def __init__(
        self,
        produto: Produto,
        loja: Loja,
        saldo: int = 0,
        *,
        id: UUID | None = None,
    ) -> None:
        """Cria saldo inicial para uma loja e produto.

        Args:
            produto: mercadoria acompanhada.
            loja: estabelecimento dono do saldo.
            saldo: quantidade inicial não negativa.
            id: identidade existente ou None para gerar UUID.

        Raises:
            TypeError: se referências, saldo ou id tiverem tipo inválido.
            ValueError: se saldo inicial for negativo.
        """
        if not isinstance(produto, Produto):
            raise TypeError("produto deve ser Produto")
        if not isinstance(loja, Loja):
            raise TypeError("loja deve ser Loja")
        _validar_quantidade(saldo, permitir_zero=True)
        if id is not None and not isinstance(id, UUID):
            raise TypeError("id deve ser UUID ou None")
        self._produto = produto
        self._loja = loja
        self._saldo = saldo
        self._historico: list[MovimentacaoEstoque] = []
        self._observadores: list[ObservadorEstoque] = []
        super().__init__(id=id)

    @property
    def produto(self) -> Produto:
        """Produto acompanhado por este saldo."""
        return self._produto

    @property
    def loja(self) -> Loja:
        """Loja à qual este saldo pertence."""
        return self._loja

    @property
    def saldo(self) -> int:
        """Quantidade disponível; alterações ocorrem apenas por movimento."""
        return self._saldo

    @property
    def historico(self) -> tuple[MovimentacaoEstoque, ...]:
        """Movimentos associados, expostos sem mutabilidade externa."""
        return tuple(self._historico)

    @property
    def observadores(self) -> tuple[ObservadorEstoque, ...]:
        """Assinantes atuais, expostos como tupla somente para leitura."""
        return tuple(self._observadores)

    def registrar_observador(self, observador: ObservadorEstoque) -> bool:
        """Assina observador do fluxo de movimentos.

        Args:
            observador: objeto compatível com ObservadorEstoque.

        Returns:
            True se foi adicionado; False se a mesma instância já estava
            inscrita.

        Raises:
            TypeError: se o objeto não implementar o método do protocolo.
        """
        if not isinstance(observador, ObservadorEstoque):
            raise TypeError("observador deve implementar ObservadorEstoque")
        if any(item is observador for item in self._observadores):
            return False
        self._observadores.append(observador)
        return True

    def remover_observador(self, observador: ObservadorEstoque) -> bool:
        """Remove uma assinatura pelo objeto, sem alterar histórico.

        Args:
            observador: instância que será removida.

        Returns:
            True se havia inscrição; False caso contrário.

        Raises:
            TypeError: se o objeto não implementar ObservadorEstoque.
        """
        if not isinstance(observador, ObservadorEstoque):
            raise TypeError("observador deve implementar ObservadorEstoque")
        for indice, item in enumerate(self._observadores):
            if item is observador:
                del self._observadores[indice]
                return True
        return False

    def validar_saida(self, quantidade: int) -> None:
        """Confirma que uma saída positiva cabe no saldo atual.

        Args:
            quantidade: unidades que serão retiradas.

        Returns:
            None quando a operação é possível.

        Raises:
            TypeError: se quantidade não for inteiro ou for bool.
            ValueError: se quantidade não for positiva ou superar o saldo.
        """
        _validar_quantidade(quantidade)
        if quantidade > self._saldo:
            raise ValueError("saldo insuficiente para registrar saída")

    def registrar_entrada(
        self, quantidade: int, motivo: str
    ) -> MovimentacaoEstoque:
        """Soma unidades e registra fato de entrada.

        Args:
            quantidade: unidades inteiras positivas recebidas.
            motivo: origem textual não vazia da entrada.

        Returns:
            A movimentação imutável criada e adicionada ao histórico.

        Raises:
            TypeError: se quantidade não for inteiro.
            ValueError: se quantidade for não positiva ou motivo vazio.
        """
        _validar_quantidade(quantidade)
        motivo_validado = _validar_motivo(motivo)
        return self._aplicar_movimento(
            TipoMovimentacao.ENTRADA, quantidade, motivo_validado
        )

    def registrar_saida(
        self, quantidade: int, motivo: str
    ) -> MovimentacaoEstoque:
        """Subtrai unidades disponíveis e registra fato de saída.

        Args:
            quantidade: unidades inteiras positivas retiradas.
            motivo: origem textual não vazia da saída.

        Returns:
            A movimentação imutável criada e adicionada ao histórico.

        Raises:
            TypeError: se quantidade não for inteiro.
            ValueError: se quantidade não for positiva, motivo vazio ou saldo
                insuficiente.
        """
        self.validar_saida(quantidade)
        motivo_validado = _validar_motivo(motivo)
        return self._aplicar_movimento(
            TipoMovimentacao.SAIDA, quantidade, motivo_validado
        )

    def registrar_estorno(self, quantidade: int, motivo: str) -> MovimentacaoEstoque:
        """Soma unidades por reversão registrada como estorno.

        Args:
            quantidade: unidades estornadas, positivas.
            motivo: explicação não vazia da reversão.

        Returns:
            O evento de estorno anexado ao histórico.

        Raises:
            TypeError: se quantidade não for inteiro.
            ValueError: se quantidade não for positiva ou motivo vazio.
        """
        _validar_quantidade(quantidade)
        motivo_validado = _validar_motivo(motivo)
        return self._aplicar_movimento(
            TipoMovimentacao.ESTORNO, quantidade, motivo_validado
        )

    def consultar_saldo(self) -> int:
        """Retorna quantidade atual sem permitir alteração externa.

        Returns:
            Saldo inteiro corrente.
        """
        return self._saldo

    def _aplicar_movimento(
        self, tipo: TipoMovimentacao, quantidade: int, motivo: str
    ) -> MovimentacaoEstoque:
        """Atualiza saldo, anexa evento e notifica assinantes.

        Args:
            tipo: tipo de movimento já validado.
            quantidade: unidades positivas.
            motivo: texto validado.

        Returns:
            Evento imutável criado após a aplicação do movimento.

        Raises:
            Nenhuma para estado previamente validado; falhas dos observadores
            são registradas e não revertem o saldo aplicado.
        """
        saldo_resultante = (
            self._saldo - quantidade
            if tipo is TipoMovimentacao.SAIDA
            else self._saldo + quantidade
        )
        movimento = MovimentacaoEstoque(
            id=uuid4(),
            estoque_id=self.id,
            produto_id=self.produto.id,
            loja_id=self.loja.id,
            tipo=tipo,
            quantidade=quantidade,
            ocorrido_em=datetime.now(timezone.utc),
            motivo=motivo,
            saldo_resultante=saldo_resultante,
        )
        self._saldo = saldo_resultante
        self._historico.append(movimento)
        for observador in tuple(self._observadores):
            try:
                observador.ao_registrar_movimentacao(movimento, self)
            except Exception:
                _LOGGER.exception(
                    "Falha ao notificar observador de movimentação %s", movimento.id
                )
        return movimento


def _validar_quantidade(quantidade: int, *, permitir_zero: bool = False) -> None:
    """Valida quantidade inteira positiva ou, quando permitido, não negativa.

    Raises:
        TypeError: se quantidade não for int ou for bool.
        ValueError: se quantidade não satisfizer o limite escolhido.
    """
    if isinstance(quantidade, bool) or not isinstance(quantidade, int):
        raise TypeError("quantidade deve ser inteira")
    if quantidade < 0 or (quantidade == 0 and not permitir_zero):
        comparacao = "não pode ser negativa" if permitir_zero else "deve ser positiva"
        raise ValueError(f"quantidade {comparacao}")


def _validar_motivo(motivo: str) -> str:
    """Valida e normaliza a descrição de origem de um movimento.

    Raises:
        TypeError: se motivo não for string.
        ValueError: se motivo estiver vazio.
    """
    if not isinstance(motivo, str):
        raise TypeError("motivo deve ser uma string")
    normalizado = motivo.strip()
    if not normalizado:
        raise ValueError("motivo não pode ser vazio")
    return normalizado
