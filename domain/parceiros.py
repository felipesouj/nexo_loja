"""Cadastros de clientes e fornecedores relacionados às operações da loja."""

from __future__ import annotations

from uuid import UUID

from .catalogo import Produto
from .identidade import EntidadeIdentificavel


def _validar_texto(valor: str, campo: str, *, vazio: bool = False) -> str:
    """Valida texto e o normaliza para os cadastros de parceiro.

    Args:
        valor: texto recebido.
        campo: nome do campo para compor mensagens de validação.
        vazio: permite string vazia quando o campo for opcional.

    Returns:
        Texto normalizado ou string vazia.

    Raises:
        TypeError: se valor não for str.
        ValueError: se valor obrigatório ficar vazio.
    """
    if not isinstance(valor, str):
        raise TypeError(f"{campo} deve ser uma string")
    normalizado = valor.strip()
    if not normalizado and not vazio:
        raise ValueError(f"{campo} não pode ser vazio")
    return normalizado


def _validar_opcional(valor: str | None, campo: str) -> str | None:
    """Normaliza contato opcional compartilhado pelos tipos de parceiro.

    Raises:
        TypeError: se valor não for string nem None.
    """
    if valor is None:
        return None
    texto = _validar_texto(valor, campo, vazio=True)
    return texto or None


class Cliente(EntidadeIdentificavel):
    """Pessoa que pode ser associada a uma venda, mas não é obrigatória.

    Cliente contém somente dados de cadastro. A consulta do histórico de
    vendas pertence a um caso de uso/repositório, evitando dependência de
    persistência no domínio.

    Atributos:
        _nome: nome obrigatório para identificação de exibição.
        _telefone: contato opcional, preservado como texto.
        _email: contato opcional sem regra externa de formato.
        id: UUID imutável herdado de EntidadeIdentificavel.
    """

    def __init__(
        self,
        nome: str,
        telefone: str | None = None,
        email: str | None = None,
        *,
        id: UUID | None = None,
    ) -> None:
        """Inicializa cadastro com nome e contatos validados.

        Args:
            nome: nome obrigatório.
            telefone: contato opcional.
            email: e-mail opcional.
            id: identidade existente ou None para gerar UUID.

        Raises:
            TypeError: se os campos tiverem tipos incompatíveis.
            ValueError: se nome estiver vazio.
        """
        self._nome = _validar_texto(nome, "nome")
        self._telefone = _validar_opcional(telefone, "telefone")
        self._email = _validar_opcional(email, "email")
        super().__init__(id=id)

    @property
    def nome(self) -> str:
        """Nome de exibição do cliente."""
        return self._nome

    @property
    def telefone(self) -> str | None:
        """Telefone informado ou None."""
        return self._telefone

    @property
    def email(self) -> str | None:
        """E-mail informado ou None."""
        return self._email

    def alterar_nome(self, nome: str) -> None:
        """Altera o nome obrigatório do cadastro.

        Args:
            nome: novo nome não vazio.

        Raises:
            TypeError: se nome não for string.
            ValueError: se nome estiver vazio.
        """
        self._nome = _validar_texto(nome, "nome")

    def alterar_contato(
        self, telefone: str | None, email: str | None
    ) -> None:
        """Atualiza telefone e e-mail somente depois de validar ambos.

        Args:
            telefone: novo contato telefônico ou None.
            email: novo endereço de e-mail ou None.

        Raises:
            TypeError: se algum valor não for texto nem None.
        """
        novo_telefone = _validar_opcional(telefone, "telefone")
        novo_email = _validar_opcional(email, "email")
        self._telefone, self._email = novo_telefone, novo_email


class Fornecedor(EntidadeIdentificavel):
    """Parceiro que fornece produtos a lojas e pode atender pedidos.

    Fornecedor mantém referências ao catálogo de produtos que oferece. A
    disponibilidade e condições de compra são registradas em PedidoReposicao,
    não inferidas do vínculo com um produto.

    Atributos:
        _nome: nome obrigatório do fornecedor.
        _contato: informação de contato opcional, sem formato imposto.
        _produtos: mapa de referências por UUID, exposto como tupla.
        id: UUID imutável herdado e compatível com FornecedorAssociavel.
    """

    def __init__(
        self,
        nome: str,
        contato: str | None = None,
        *,
        id: UUID | None = None,
    ) -> None:
        """Cria fornecedor com identidade e dados básicos.

        Args:
            nome: nome obrigatório.
            contato: referência de contato opcional.
            id: identidade existente ou None para gerar UUID.

        Raises:
            TypeError: se nome, contato ou id tiver tipo incompatível.
            ValueError: se nome estiver vazio.
        """
        self._nome = _validar_texto(nome, "nome")
        self._contato = _validar_opcional(contato, "contato")
        self._produtos: dict[UUID, Produto] = {}
        super().__init__(id=id)

    @property
    def nome(self) -> str:
        """Nome de identificação comercial."""
        return self._nome

    @property
    def contato(self) -> str | None:
        """Meio de contato informado ou None."""
        return self._contato

    @property
    def catalogo(self) -> tuple[Produto, ...]:
        """Produtos associados ao catálogo de fornecimento."""
        return tuple(self._produtos.values())

    def alterar_dados(self, nome: str, contato: str | None) -> None:
        """Atualiza nome e contato após validar todos os dados.

        Args:
            nome: novo nome obrigatório.
            contato: novo contato ou None.

        Raises:
            TypeError: para tipos inválidos.
            ValueError: se nome ficar vazio.
        """
        novo_nome = _validar_texto(nome, "nome")
        novo_contato = _validar_opcional(contato, "contato")
        self._nome, self._contato = novo_nome, novo_contato

    def adicionar_produto(self, produto: Produto) -> bool:
        """Associa produto ao catálogo oferecido pelo fornecedor.

        Args:
            produto: Produto já cadastrado no domínio.

        Returns:
            True se associou; False se a mesma instância já estava associada.

        Raises:
            TypeError: se produto não for Produto.
            ValueError: se outro objeto usar o mesmo UUID.
        """
        if not isinstance(produto, Produto):
            raise TypeError("produto deve ser Produto")
        existente = self._produtos.get(produto.id)
        if existente is produto:
            return False
        if existente is not None:
            raise ValueError("outro produto já está associado com esse UUID")
        self._produtos[produto.id] = produto
        return True

    def remover_produto(self, produto_id: UUID) -> bool:
        """Remove produto do catálogo sem apagar a entidade Produto.

        Args:
            produto_id: UUID do produto associado.

        Returns:
            True se havia associação; False caso contrário.

        Raises:
            TypeError: se produto_id não for UUID.
        """
        if not isinstance(produto_id, UUID):
            raise TypeError("produto_id deve ser UUID")
        return self._produtos.pop(produto_id, None) is not None

    def consultar_catalogo(self) -> tuple[Produto, ...]:
        """Retorna visão imutável do catálogo fornecido.

        Returns:
            Tupla dos produtos associados.
        """
        return self.catalogo
