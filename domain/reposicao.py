"""Políticas Strategy, cálculo de sugestões e Factory de reposição."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable, Mapping, cast
from uuid import UUID

from .catalogo import Produto
from .estoque import Estoque


@dataclass(frozen=True, slots=True)
class ContextoReposicao:
    """Dados variáveis observados para um cálculo de reposição.

    Atributos:
        consumo_medio_diario: unidades médias por dia ou None quando ainda
            não há série histórica suficiente.
        dias_cobertura: horizonte opcional que substitui o padrão da estratégia.
    """

    consumo_medio_diario: Decimal | None = None
    dias_cobertura: int | None = None

    def __post_init__(self) -> None:
        """Valida consumo informado como Decimal finito não negativo.

        Raises:
            TypeError: se valor não for Decimal nem None.
            ValueError: se valor for negativo ou não finito.
        """
        consumo = self.consumo_medio_diario
        if self.dias_cobertura is not None:
            _validar_dias(self.dias_cobertura, "dias_cobertura")
        if consumo is None:
            return
        if not isinstance(consumo, Decimal):
            raise TypeError("consumo_medio_diario deve ser Decimal ou None")
        if not consumo.is_finite() or consumo < 0:
            raise ValueError("consumo médio deve ser finito e não negativo")


class PoliticaReposicao(ABC):
    """Contrato abstrato para calcular quantidades sem alterar o estoque.

    As subclasses fornecem algoritmos substituíveis. A interface não consulta
    repositórios e não cria pedidos, permitindo que o serviço use qualquer
    estratégia compatível (Strategy e LSP).
    """

    @abstractmethod
    def calcular_quantidade(
        self,
        produto: Produto,
        estoque: Estoque,
        contexto: ContextoReposicao | None = None,
    ) -> int:
        """Calcula quantidade sugerida para o produto e seu saldo.

        Args:
            produto: mercadoria com parâmetros do catálogo.
            estoque: saldo local para a loja e produto.
            contexto: métricas variáveis de consumo da estratégia.

        Returns:
            Quantidade inteira não negativa, sem modificar os argumentos.

        Raises:
            NotImplementedError: a classe base não possui algoritmo.
            TypeError: se produto, estoque ou contexto tiverem tipos inválidos.
        """
        raise NotImplementedError("subclasses devem implementar a política")


class ReposicaoPorEstoqueMinimo(PoliticaReposicao):
    """Sugere completar o saldo até o mínimo informado em Produto.

    Atributos: nenhum; o nível de referência pertence ao produto, não à
    estratégia nem ao estoque.
    """

    def calcular_quantidade(
        self,
        produto: Produto,
        estoque: Estoque,
        contexto: ContextoReposicao | None = None,
    ) -> int:
        """Calcula diferença entre estoque mínimo e saldo corrente.

        Args:
            produto: produto que informa o mínimo desejado.
            estoque: saldo do mesmo produto.
            contexto: ignorado por esta política.

        Returns:
            Maior entre zero e mínimo menos saldo.

        Raises:
            TypeError: se produto/estoque forem inválidos ou não relacionados.
        """
        _validar_par_produto_estoque(produto, estoque, contexto)
        return max(0, produto.estoque_minimo - estoque.saldo)


class ReposicaoPorConsumoMedio(PoliticaReposicao):
    """Sugere cobertura futura a partir de uma média diária fornecida.

    A quantidade final é arredondada para cima porque não é possível pedir
    fração de unidade. O prazo escolhido para a janela histórica e o tratamento
    de ruptura/devolução precisam ser definidos pela equipe que produzirá o
    ContextoReposicao.

    Atributos:
        _janela_dias: número de dias de histórico esperado pelo cálculo da
            média que alimenta o contexto.
        _cobertura_dias: dias de consumo que a sugestão deve cobrir.
    """

    def __init__(self, janela_dias: int = 30, cobertura_dias: int = 7) -> None:
        """Configura janela e horizonte de cálculo.

        Args:
            janela_dias: dias usados pela consulta que forma a média.
            cobertura_dias: dias de consumo que o saldo deve cobrir.

        Raises:
            TypeError: se algum parâmetro não for inteiro ou for bool.
            ValueError: se algum parâmetro não for positivo.
        """
        self._janela_dias = _validar_dias(janela_dias, "janela_dias")
        self._cobertura_dias = _validar_dias(cobertura_dias, "cobertura_dias")

    @property
    def janela_dias(self) -> int:
        """Tamanho configurado da janela histórica em dias."""
        return self._janela_dias

    @property
    def cobertura_dias(self) -> int:
        """Horizonte de consumo que a reposição deve cobrir."""
        return self._cobertura_dias

    def calcular_quantidade(
        self,
        produto: Produto,
        estoque: Estoque,
        contexto: ContextoReposicao | None = None,
    ) -> int:
        """Calcula consumo da cobertura menos o saldo disponível.

        Args:
            produto: produto a repor.
            estoque: saldo do mesmo produto.
            contexto: deve conter consumo médio diário.

        Returns:
            Quantidade inteira não negativa arredondada para cima.

        Raises:
            TypeError: se os argumentos tiverem tipos incompatíveis.
            ValueError: se contexto ou média estiverem ausentes.
        """
        _validar_par_produto_estoque(produto, estoque, contexto)
        if contexto is None or contexto.consumo_medio_diario is None:
            raise ValueError("consumo médio diário é necessário para esta política")
        dias_cobertura = contexto.dias_cobertura or self._cobertura_dias
        necessidade = contexto.consumo_medio_diario * dias_cobertura - estoque.saldo
        return max(0, math.ceil(necessidade))


class ServicoReposicao:
    """Aplica uma estratégia a saldos e retorna sugestões sem mutação.

    A política é injetada no construtor e pode ser trocada sem modificar o
    serviço. Esse ponto de extensão evidencia Strategy e inversão de
    dependência: o serviço conhece somente a abstração.

    Atributos:
        _politica: estratégia que calcula quantidades.
    """

    def __init__(self, politica: PoliticaReposicao) -> None:
        """Cria serviço com uma implementação do contrato de política.

        Args:
            politica: algoritmo para calcular cada sugestão.

        Raises:
            TypeError: se politica não for PoliticaReposicao.
        """
        if not isinstance(politica, PoliticaReposicao):
            raise TypeError("politica deve ser PoliticaReposicao")
        self._politica = politica

    @property
    def politica(self) -> PoliticaReposicao:
        """Estratégia atualmente injetada."""
        return self._politica

    def trocar_politica(self, politica: PoliticaReposicao) -> None:
        """Substitui o algoritmo sem alterar o fluxo do serviço.

        Args:
            politica: nova estratégia compatível.

        Raises:
            TypeError: se politica não implementar a abstração.
        """
        if not isinstance(politica, PoliticaReposicao):
            raise TypeError("politica deve ser PoliticaReposicao")
        self._politica = politica

    def sugerir_reposicao(
        self,
        estoques: tuple[Estoque, ...] | list[Estoque],
        dados_consumo: Mapping[UUID, ContextoReposicao] | None = None,
    ) -> tuple[tuple[Produto, int], ...]:
        """Calcula sugestões positivas para uma coleção de saldos.

        Args:
            estoques: posições de estoque a avaliar.
            dados_consumo: métricas indexadas por UUID de produto.

        Returns:
            Tupla imutável de pares (Produto, quantidade sugerida).

        Raises:
            TypeError: se uma posição ou contexto tiver tipo incorreto.
            ValueError: se uma estratégia retornar quantidade inválida.
        """
        if not isinstance(estoques, (tuple, list)):
            raise TypeError("estoques deve ser uma lista ou tupla")
        contexto_por_produto = dados_consumo or {}
        if not isinstance(contexto_por_produto, Mapping):
            raise TypeError("dados_consumo deve ser um mapping")
        sugestoes: list[tuple[Produto, int]] = []
        for estoque in estoques:
            if not isinstance(estoque, Estoque):
                raise TypeError("cada posição deve ser Estoque")
            contexto = contexto_por_produto.get(estoque.produto.id)
            if contexto is not None and not isinstance(contexto, ContextoReposicao):
                raise TypeError("dados_consumo deve mapear para ContextoReposicao")
            quantidade = self._politica.calcular_quantidade(
                estoque.produto, estoque, contexto
            )
            if isinstance(quantidade, bool) or not isinstance(quantidade, int):
                raise ValueError("a política deve retornar quantidade inteira")
            if quantidade < 0:
                raise ValueError("a política não pode sugerir quantidade negativa")
            if quantidade:
                sugestoes.append((estoque.produto, quantidade))
        return tuple(sugestoes)


PoliticaCriadora = Callable[[Mapping[str, object]], PoliticaReposicao]


class FabricaPoliticaReposicao:
    """Cria políticas por chave configurável e permite registrar extensões.

    O registro evita condicionais acopladas a cada novo algoritmo: um novo
    criador pode ser adicionado por ``registrar`` sem alterar o serviço que
    usa a abstração.

    Atributos:
        _criadores: mapa de nome normalizado para função construtora.
    """

    def __init__(self) -> None:
        """Registra os dois algoritmos previstos pelo domínio."""
        self._criadores: dict[str, PoliticaCriadora] = {
            "estoque_minimo": self._criar_por_minimo,
            "consumo_medio": self._criar_por_consumo,
        }

    @staticmethod
    def _criar_por_minimo(
        configuracao: Mapping[str, object]
    ) -> PoliticaReposicao:
        """Cria a política de estoque mínimo sem configuração extra."""
        if configuracao:
            raise ValueError("estoque_minimo não aceita configuração")
        return ReposicaoPorEstoqueMinimo()

    @staticmethod
    def _criar_por_consumo(
        configuracao: Mapping[str, object]
    ) -> PoliticaReposicao:
        """Cria política por consumo, validando parâmetros conhecidos."""
        permitidas = {"janela_dias", "cobertura_dias"}
        desconhecidas = set(configuracao) - permitidas
        if desconhecidas:
            raise ValueError(f"configurações desconhecidas: {sorted(desconhecidas)}")
        janela = cast(int, configuracao.get("janela_dias", 30))
        cobertura = cast(int, configuracao.get("cobertura_dias", 7))
        return ReposicaoPorConsumoMedio(
            janela_dias=janela,
            cobertura_dias=cobertura,
        )

    def registrar(
        self, tipo: str, criador: PoliticaCriadora
    ) -> None:
        """Adiciona um tipo de política sem modificar a fábrica.

        Args:
            tipo: chave única não vazia.
            criador: função que valida configuração e retorna uma política.

        Raises:
            TypeError: se tipo ou criador tiver tipo inválido.
            ValueError: se tipo vazio ou já registrado.
        """
        if not isinstance(tipo, str):
            raise TypeError("tipo deve ser string")
        chave = tipo.strip().casefold()
        if not chave:
            raise ValueError("tipo não pode ser vazio")
        if not callable(criador):
            raise TypeError("criador deve ser callable")
        if chave in self._criadores:
            raise ValueError(f"política já registrada: {chave}")
        self._criadores[chave] = criador

    def criar(
        self,
        tipo: str,
        configuracao: Mapping[str, object] | None = None,
    ) -> PoliticaReposicao:
        """Instancia política identificada pela chave e configuração.

        Args:
            tipo: ``estoque_minimo`` ou ``consumo_medio`` por padrão.
            configuracao: parâmetros aceitos pelo criador selecionado.

        Returns:
            Instância compatível com PoliticaReposicao.

        Raises:
            TypeError: se os argumentos tiverem tipos incompatíveis.
            ValueError: se tipo for desconhecido ou configuração inválida.
        """
        if not isinstance(tipo, str):
            raise TypeError("tipo deve ser string")
        if configuracao is None:
            configuracao = {}
        if not isinstance(configuracao, Mapping):
            raise TypeError("configuracao deve ser um mapping")
        chave = tipo.strip().casefold()
        if not chave:
            raise ValueError("tipo não pode ser vazio")
        criador = self._criadores.get(chave)
        if criador is None:
            raise ValueError(f"política desconhecida: {chave}")
        politica = criador(dict(configuracao))
        if not isinstance(politica, PoliticaReposicao):
            raise TypeError("o criador deve retornar PoliticaReposicao")
        return politica


def _validar_dias(valor: int, campo: str) -> int:
    """Valida parâmetro de período em dias.

    Raises:
        TypeError: se valor não for inteiro ou for bool.
        ValueError: se valor não for positivo.
    """
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise TypeError(f"{campo} deve ser inteiro")
    if valor <= 0:
        raise ValueError(f"{campo} deve ser positivo")
    return valor


def _validar_par_produto_estoque(
    produto: Produto,
    estoque: Estoque,
    contexto: ContextoReposicao | None,
) -> None:
    """Verifica que política recebe referências e posição compatíveis.

    Raises:
        TypeError: se produto, estoque ou contexto tiverem tipo inválido.
        ValueError: se o saldo pertencer a outro produto.
    """
    if not isinstance(produto, Produto):
        raise TypeError("produto deve ser Produto")
    if not isinstance(estoque, Estoque):
        raise TypeError("estoque deve ser Estoque")
    if contexto is not None and not isinstance(contexto, ContextoReposicao):
        raise TypeError("contexto deve ser ContextoReposicao ou None")
    if estoque.produto.id != produto.id:
        raise ValueError("estoque pertence a outro produto")
