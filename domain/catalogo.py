"""Entidades do catálogo de produtos e categorias do Nexo Loja."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from .identidade import AuditavelMixin, EntidadeIdentificavel


def _texto_obrigatorio(valor: str, nome: str) -> str:
    """Valida texto obrigatório e remove espaços externos.

    Args:
        valor: texto a validar.
        nome: nome do campo usado na mensagem de erro.

    Returns:
        Texto normalizado.

    Raises:
        TypeError: se valor não for str.
        ValueError: se valor ficar vazio após normalização.
    """
    if not isinstance(valor, str):
        raise TypeError(f"{nome} deve ser uma string")
    normalizado = valor.strip()
    if not normalizado:
        raise ValueError(f"{nome} não pode ser vazio")
    return normalizado


def _descricao_opcional(valor: str, nome: str) -> str:
    """Valida e normaliza texto descritivo opcional.

    Args:
        valor: texto que pode estar vazio.
        nome: nome do campo usado na mensagem de erro.

    Returns:
        Texto sem espaços externos, possivelmente vazio.

    Raises:
        TypeError: se valor não for str.
    """
    if not isinstance(valor, str):
        raise TypeError(f"{nome} deve ser uma string")
    return valor.strip()


class Categoria(EntidadeIdentificavel):
    """Agrupamento comercial ao qual produtos podem ser associados.

    A categoria guarda apenas seus próprios dados. A relação é mantida em
    Produto, que aponta para uma categoria, evitando listas duplicadas e
    inconsistência entre os dois lados da associação.

    Atributos:
        _nome: nome obrigatório e normalizado do agrupamento.
        _descricao: texto opcional; string vazia representa ausência.
        id: UUID imutável herdado de EntidadeIdentificavel.

    Objetos utilizados: Produto pode referenciar uma Categoria. A categoria
    não mantém coleção de produtos nem depende de Loja ou persistência.
    """

    def __init__(
        self,
        nome: str,
        descricao: str = "",
        *,
        id: UUID | None = None,
    ) -> None:
        """Cria categoria depois de validar nome e descrição.

        Args:
            nome: nome obrigatório da categoria.
            descricao: explicação opcional do agrupamento.
            id: UUID preexistente ou ``None`` para gerar identidade.

        Raises:
            TypeError: se nome, descrição ou id tiverem tipos inválidos.
            ValueError: se o nome estiver vazio.
        """
        self._nome = _texto_obrigatorio(nome, "nome")
        self._descricao = _descricao_opcional(descricao, "descricao")
        super().__init__(id=id)

    @property
    def nome(self) -> str:
        """Nome comercial da categoria."""
        return self._nome

    @nome.setter
    def nome(self, valor: str) -> None:
        """Altera o nome por meio da validação da entidade."""
        self.alterar_nome(valor)

    @property
    def descricao(self) -> str:
        """Descrição da categoria, vazia quando não informada."""
        return self._descricao

    @descricao.setter
    def descricao(self, valor: str) -> None:
        """Altera a descrição depois de validar o tipo recebido."""
        self.alterar_descricao(valor)

    def alterar_nome(self, nome: str) -> None:
        """Atualiza o nome da categoria.

        Args:
            nome: novo nome não vazio.

        Raises:
            TypeError: se o valor não for texto.
            ValueError: se o valor ficar vazio após normalização.
        """
        self._nome = _texto_obrigatorio(nome, "nome")

    def alterar_descricao(self, descricao: str) -> None:
        """Atualiza a descrição opcional da categoria.

        Args:
            descricao: novo texto; vazio remove a descrição.

        Raises:
            TypeError: se o valor não for texto.
        """
        self._descricao = _descricao_opcional(descricao, "descricao")


class Produto(EntidadeIdentificavel, AuditavelMixin):
    """Mercadoria catalogada, com preço, classificação e limite de reposição.

    Produto possui UUID estável, preço decimal e pode referenciar uma
    Categoria. A categoria é opcional durante o cadastro inicial; a equipe
    deve confirmar se produtos comercializáveis sempre precisarão dela. O
    estoque disponível e seus movimentos pertencem à futura classe Estoque;
    ``estoque_minimo`` permanece aqui como parâmetro do produto que a política
    de reposição poderá consultar.

    A herança múltipla combina identidade e auditoria cooperativamente: a
    ordem ``EntidadeIdentificavel, AuditavelMixin`` é intencional porque a
    primeira encaminha os argumentos restantes para o mixin usando
    ``super()``.

    Atributos:
        _codigo: código de catálogo obrigatório, normalizado e mutável.
        _descricao: nome ou descrição comercial obrigatória.
        _preco: preço como Decimal finito não negativo.
        _categoria: associação opcional à entidade Categoria.
        _estoque_minimo: quantidade inteira não negativa para reposição.
        id: identidade UUID herdada.
        criado_em, atualizado_em, historico_alteracoes: auditoria herdada.

    Objetos utilizados: Categoria. O futuro Estoque será associado ao produto
    e consultará seu limite, mas não é importado nesta etapa.
    """

    def __init__(
        self,
        codigo: str,
        descricao: str,
        preco: Decimal | int | str,
        categoria: Categoria | None = None,
        estoque_minimo: int = 0,
        *,
        id: UUID | None = None,
        criado_em: datetime | None = None,
        atualizado_em: datetime | None = None,
    ) -> None:
        """Cria produto validando os dados antes de estabelecer a auditoria.

        Args:
            codigo: código obrigatório para identificação no catálogo.
            descricao: nome comercial obrigatório.
            preco: valor decimal, inteiro ou texto decimal; floats são
                recusados para evitar imprecisão binária monetária.
            categoria: agrupamento opcional ao qual este produto pertence.
            estoque_minimo: limite inteiro não negativo usado na reposição.
            id: identidade UUID existente ou ``None`` para gerar uma.
            criado_em: instante UTC inicial opcional para reconstituição.
            atualizado_em: instante UTC opcional para reconstituição.

        Raises:
            TypeError: se algum dado tiver tipo não aceito.
            ValueError: se código ou descrição forem vazios, preço negativo
                ou quantidade mínima inválida.
        """
        codigo_validado = _texto_obrigatorio(codigo, "codigo")
        descricao_validada = _texto_obrigatorio(descricao, "descricao")
        preco_validado = self._validar_preco(preco)
        categoria_validada = self._validar_categoria(categoria)
        estoque_validado = self._validar_estoque_minimo(estoque_minimo)

        super().__init__(id=id, criado_em=criado_em, atualizado_em=atualizado_em)
        self._codigo = codigo_validado
        self._descricao = descricao_validada
        self._preco = preco_validado
        self._categoria = categoria_validada
        self._estoque_minimo = estoque_validado

    @staticmethod
    def _validar_preco(valor: Decimal | int | str) -> Decimal:
        """Converte e valida preço decimal finito não negativo.

        Args:
            valor: Decimal, inteiro ou texto decimal.

        Returns:
            Preço convertido para Decimal.

        Raises:
            TypeError: para bool, float ou tipo não suportado.
            ValueError: para texto inválido, valor não finito ou negativo.
        """
        if isinstance(valor, bool) or isinstance(valor, float):
            raise TypeError("preco deve ser Decimal, int ou string decimal")
        if not isinstance(valor, (Decimal, int, str)):
            raise TypeError("preco deve ser Decimal, int ou string decimal")
        try:
            preco = Decimal(valor)
        except (InvalidOperation, ValueError):
            raise ValueError("preco deve representar um valor decimal válido") from None
        if not preco.is_finite():
            raise ValueError("preco deve ser finito")
        if preco < 0:
            raise ValueError("preco não pode ser negativo")
        return preco

    @staticmethod
    def _validar_categoria(categoria: Categoria | None) -> Categoria | None:
        """Valida referência de Categoria sem alterar a associação.

        Args:
            categoria: categoria relacionada ou None.

        Returns:
            A referência recebida.

        Raises:
            TypeError: se o valor não for Categoria nem None.
        """
        if categoria is not None and not isinstance(categoria, Categoria):
            raise TypeError("categoria deve ser Categoria ou None")
        return categoria

    @staticmethod
    def _validar_estoque_minimo(valor: int) -> int:
        """Valida que o limite seja quantidade inteira não negativa.

        Args:
            valor: limite a validar.

        Returns:
            O limite validado, sem conversão.

        Raises:
            TypeError: se valor não for int ou for bool.
            ValueError: se valor for negativo.
        """
        if isinstance(valor, bool) or not isinstance(valor, int):
            raise TypeError("estoque_minimo deve ser um inteiro")
        if valor < 0:
            raise ValueError("estoque_minimo não pode ser negativo")
        return valor

    @property
    def codigo(self) -> str:
        """Código usado para localizar o produto no catálogo."""
        return self._codigo

    @codigo.setter
    def codigo(self, valor: str) -> None:
        """Altera o código usando validação e registro de auditoria."""
        self.alterar_codigo(valor)

    @property
    def descricao(self) -> str:
        """Nome ou descrição comercial obrigatória do produto."""
        return self._descricao

    @descricao.setter
    def descricao(self, valor: str) -> None:
        """Altera a descrição usando validação e registro de auditoria."""
        self.alterar_descricao(valor)

    @property
    def preco(self) -> Decimal:
        """Preço decimal atual, sem conversão para ponto flutuante."""
        return self._preco

    @preco.setter
    def preco(self, valor: Decimal | int | str) -> None:
        """Altera o preço após validar sinal, tipo e finitude."""
        self.alterar_preco(valor)

    @property
    def categoria(self) -> Categoria | None:
        """Categoria associada, ou None enquanto o produto não foi agrupado."""
        return self._categoria

    @categoria.setter
    def categoria(self, valor: Categoria | None) -> None:
        """Altera a associação com categoria e audita os UUIDs relacionados."""
        self.alterar_categoria(valor)

    @property
    def estoque_minimo(self) -> int:
        """Quantidade mínima de referência para políticas de reposição."""
        return self._estoque_minimo

    @estoque_minimo.setter
    def estoque_minimo(self, valor: int) -> None:
        """Altera o limite mínimo depois de validar quantidade inteira."""
        self.alterar_estoque_minimo(valor)

    def _alterar(self, campo: str, atributo: str, novo_valor: Any) -> None:
        """Aplica um novo valor e audita somente quando ele muda.

        Args:
            campo: nome funcional gravado no histórico.
            atributo: atributo privado já validado que será atualizado.
            novo_valor: novo valor validado pela operação pública.

        Returns:
            None. A atualização é feita in-place.

        Raises:
            TypeError ou ValueError: podem ser propagadas pela auditoria se
                campo não tiver nome válido.
        """
        anterior = getattr(self, atributo)
        if anterior != novo_valor:
            setattr(self, atributo, novo_valor)
            self.registrar_alteracao(campo, anterior, novo_valor)

    def alterar_codigo(self, codigo: str) -> None:
        """Troca o código do catálogo.

        Args:
            codigo: novo código obrigatório.

        Raises:
            TypeError: se o valor não for texto.
            ValueError: se o valor ficar vazio.
        """
        self._alterar("codigo", "_codigo", _texto_obrigatorio(codigo, "codigo"))

    def alterar_descricao(self, descricao: str) -> None:
        """Troca o nome ou a descrição comercial.

        Args:
            descricao: novo texto não vazio.

        Raises:
            TypeError: se o valor não for texto.
            ValueError: se o valor ficar vazio.
        """
        self._alterar(
            "descricao", "_descricao", _texto_obrigatorio(descricao, "descricao")
        )

    def alterar_preco(self, preco: Decimal | int | str) -> None:
        """Troca o preço comercial sem aceitar valor negativo ou impreciso.

        Args:
            preco: novo valor como Decimal, inteiro ou texto decimal.

        Raises:
            TypeError: para tipos não aceitos, incluindo float e bool.
            ValueError: para valor inválido, infinito ou negativo.
        """
        self._alterar("preco", "_preco", self._validar_preco(preco))

    def alterar_categoria(self, categoria: Categoria | None) -> None:
        """Define ou remove a classificação comercial.

        Args:
            categoria: Categoria existente ou None para retirar associação.

        Raises:
            TypeError: se o valor não for Categoria nem None.
        """
        anterior = self._categoria
        nova = self._validar_categoria(categoria)
        if anterior is not nova:
            self._categoria = nova
            self.registrar_alteracao(
                "categoria",
                anterior.id if anterior is not None else None,
                nova.id if nova is not None else None,
            )

    def alterar_estoque_minimo(self, quantidade: int) -> None:
        """Altera o limite de reposição do produto.

        Args:
            quantidade: novo limite inteiro maior ou igual a zero.

        Raises:
            TypeError: se o valor não for inteiro ou for bool.
            ValueError: se o valor for negativo.
        """
        self._alterar(
            "estoque_minimo",
            "_estoque_minimo",
            self._validar_estoque_minimo(quantidade),
        )
