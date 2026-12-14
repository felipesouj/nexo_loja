"""Entidade Loja e associações controladas com seu contexto operacional."""

from __future__ import annotations

from typing import Protocol, TypeVar, runtime_checkable
from uuid import UUID

from .acesso import Usuario
from .catalogo import Produto
from .identidade import EntidadeIdentificavel


@runtime_checkable
class FornecedorAssociavel(Protocol):
    """Contrato mínimo para associar um fornecedor ainda não implementado.

    A próxima implementação de Fornecedor deve expor um UUID ``id``. O
    protocolo mantém Loja independente da classe futura e permite substituí-la
    por doubles nos testes sem antecipar campos ou regras que o grupo ainda
    precisa validar.
    """

    @property
    def id(self) -> UUID:
        """Identidade estável usada para registrar a associação."""
        ...


_Associavel = TypeVar("_Associavel", Produto, Usuario, FornecedorAssociavel)


class Loja(EntidadeIdentificavel):
    """Estabelecimento e raiz de referências ao catálogo, usuários e parceiros.

    Loja mantém associações por UUID, com propriedades que expõem tuplas para
    impedir que código externo altere as coleções sem validação. Agregar
    produtos e fornecedores expressa vínculo de catálogo e relacionamento
    comercial, não propriedade de ciclo de vida: remover associação não
    apaga a entidade. Loja não movimenta Estoque e não realiza Venda.

    Atributos:
        _nome: nome obrigatório do estabelecimento.
        _endereco: endereço opcional, tratado como informação de cadastro.
        _telefone: contato telefônico opcional, mantido sem formato imposto.
        _email: contato de e-mail opcional, sem validação externa de formato.
        _produtos: mapa de identidade para produtos associados ao catálogo.
        _usuarios: mapa de identidade para usuários autorizados na loja.
        _fornecedores: mapa de identidade para parceiros que fornecem à loja.
        id: UUID imutável herdado de EntidadeIdentificavel.

    Objetos utilizados: Produto, Usuario e o contrato FornecedorAssociavel.
    Futuras vendas e estoques referenciam dados da loja por casos de uso; a
    classe não contém regras desses componentes.
    """

    def __init__(
        self,
        nome: str,
        *,
        endereco: str | None = None,
        telefone: str | None = None,
        email: str | None = None,
        id: UUID | None = None,
    ) -> None:
        """Cria loja e valida nome e dados de contato opcionais.

        Args:
            nome: identificação nominal não vazia do estabelecimento.
            endereco: endereço opcional.
            telefone: telefone opcional, sem presumir padrão nacional.
            email: e-mail opcional; o formato será validado pela camada de
                entrada quando houver requisito definido.
            id: UUID persistido ou ``None`` para gerar uma identidade.

        Raises:
            TypeError: se um texto não opcional tiver tipo errado ou o id não
                for UUID.
            ValueError: se nome estiver vazio.
        """
        self._nome = self._texto_obrigatorio(nome, "nome")
        self._endereco = self._texto_opcional(endereco, "endereco")
        self._telefone = self._texto_opcional(telefone, "telefone")
        self._email = self._texto_opcional(email, "email")
        self._produtos: dict[UUID, Produto] = {}
        self._usuarios: dict[UUID, Usuario] = {}
        self._fornecedores: dict[UUID, FornecedorAssociavel] = {}
        super().__init__(id=id)

    @staticmethod
    def _texto_obrigatorio(valor: str, nome: str) -> str:
        """Valida texto obrigatório de identificação.

        Args:
            valor: texto recebido.
            nome: campo usado na mensagem de erro.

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

    @staticmethod
    def _texto_opcional(valor: str | None, nome: str) -> str | None:
        """Valida e normaliza campo textual opcional.

        Args:
            valor: texto ou None.
            nome: campo usado na mensagem de erro.

        Returns:
            Texto normalizado ou None quando vazio/não informado.

        Raises:
            TypeError: se valor não for str nem None.
        """
        if valor is None:
            return None
        if not isinstance(valor, str):
            raise TypeError(f"{nome} deve ser uma string ou None")
        return valor.strip() or None

    @property
    def nome(self) -> str:
        """Nome público do estabelecimento."""
        return self._nome

    @property
    def endereco(self) -> str | None:
        """Endereço informado, ou None quando não cadastrado."""
        return self._endereco

    @property
    def telefone(self) -> str | None:
        """Telefone informado, ou None quando não cadastrado."""
        return self._telefone

    @property
    def email(self) -> str | None:
        """E-mail informado, ou None quando não cadastrado."""
        return self._email

    @property
    def produtos(self) -> tuple[Produto, ...]:
        """Produtos associados, em tupla que não expõe o mapa privado."""
        return tuple(self._produtos.values())

    @property
    def usuarios(self) -> tuple[Usuario, ...]:
        """Usuários associados à loja, sem expor a coleção mutável."""
        return tuple(self._usuarios.values())

    @property
    def fornecedores(self) -> tuple[FornecedorAssociavel, ...]:
        """Fornecedores associados por seu contrato mínimo de identidade."""
        return tuple(self._fornecedores.values())

    def alterar_nome(self, nome: str) -> None:
        """Altera o nome obrigatório da loja.

        Args:
            nome: novo nome não vazio.

        Raises:
            TypeError: se o valor não for texto.
            ValueError: se o valor for vazio.
        """
        self._nome = self._texto_obrigatorio(nome, "nome")

    def alterar_contato(
        self,
        *,
        endereco: str | None,
        telefone: str | None,
        email: str | None,
    ) -> None:
        """Substitui os campos de contato de forma validada e atômica.

        Args:
            endereco: novo endereço opcional.
            telefone: novo telefone opcional.
            email: novo e-mail opcional.

        Raises:
            TypeError: se algum campo não for string nem None. Os três valores
                são validados antes de qualquer um ser aplicado.
        """
        novos = (
            self._texto_opcional(endereco, "endereco"),
            self._texto_opcional(telefone, "telefone"),
            self._texto_opcional(email, "email"),
        )
        self._endereco, self._telefone, self._email = novos

    @staticmethod
    def _adicionar(
        colecao: dict[UUID, _Associavel], associavel: _Associavel
    ) -> bool:
        """Insere associação sem duplicar identidade ou trocar instância.

        Args:
            colecao: mapa interno de identidade para objeto associado.
            associavel: entidade que fornece propriedade id do tipo UUID.

        Returns:
            True se inseriu; False se o mesmo objeto já estava associado.

        Raises:
            TypeError: se o objeto não fornecer UUID.
            ValueError: se outro objeto já ocupar a mesma identidade.
        """
        identificador = getattr(associavel, "id", None)
        if not isinstance(identificador, UUID):
            raise TypeError("o objeto associado deve fornecer id do tipo UUID")
        existente = colecao.get(identificador)
        if existente is associavel:
            return False
        if existente is not None:
            raise ValueError("já existe uma associação com esse UUID")
        colecao[identificador] = associavel
        return True

    @staticmethod
    def _remover(colecao: dict[UUID, _Associavel], identificador: UUID) -> bool:
        """Remove vínculo por UUID, sem apagar o objeto de domínio.

        Args:
            colecao: mapa interno de identidade para objeto associado.
            identificador: UUID do vínculo a remover.

        Returns:
            True se existia associação; False se não foi encontrada.

        Raises:
            TypeError: se identificador não for UUID.
        """
        if not isinstance(identificador, UUID):
            raise TypeError("identificador deve ser UUID")
        return colecao.pop(identificador, None) is not None

    def adicionar_produto(self, produto: Produto) -> bool:
        """Associa produto ao catálogo da loja.

        Args:
            produto: entidade Produto existente.

        Returns:
            True se a associação foi criada; False se o mesmo objeto já
            estava associado.

        Raises:
            TypeError: se o argumento não for Produto.
            ValueError: se outro objeto já usar o mesmo UUID associado.
        """
        if not isinstance(produto, Produto):
            raise TypeError("produto deve ser Produto")
        return self._adicionar(self._produtos, produto)

    def remover_produto(self, produto_id: UUID) -> bool:
        """Remove um produto do catálogo sem apagar o produto.

        Args:
            produto_id: UUID do produto associado.

        Returns:
            True se havia associação, False se não havia.

        Raises:
            TypeError: se produto_id não for UUID.
        """
        return self._remover(self._produtos, produto_id)

    def adicionar_usuario(self, usuario: Usuario) -> bool:
        """Associa usuário à loja sem ativá-lo nem ampliar suas permissões.

        Args:
            usuario: instância concreta de Usuario.

        Returns:
            True se a associação foi criada; False se o mesmo objeto já
            estava associado.

        Raises:
            TypeError: se usuario não for uma subclasse concreta de Usuario.
            ValueError: se outro objeto já usar o mesmo UUID associado.
        """
        if not isinstance(usuario, Usuario):
            raise TypeError("usuario deve ser uma implementação concreta de Usuario")
        return self._adicionar(self._usuarios, usuario)

    def remover_usuario(self, usuario_id: UUID) -> bool:
        """Remove associação do usuário sem excluir sua identidade.

        Args:
            usuario_id: UUID do usuário associado.

        Returns:
            True se havia associação, False se não havia.

        Raises:
            TypeError: se usuario_id não for UUID.
        """
        return self._remover(self._usuarios, usuario_id)

    def adicionar_fornecedor(self, fornecedor: FornecedorAssociavel) -> bool:
        """Associa fornecedor por meio do contrato de identidade UUID.

        Args:
            fornecedor: objeto futuro compatível com FornecedorAssociavel.

        Returns:
            True se a associação foi criada; False se o mesmo objeto já
            estava associado.

        Raises:
            TypeError: se o objeto não expuser id UUID.
            ValueError: se outro objeto já usar o mesmo UUID associado.
        """
        if not isinstance(fornecedor, FornecedorAssociavel):
            raise TypeError("fornecedor deve expor uma propriedade id UUID")
        return self._adicionar(self._fornecedores, fornecedor)

    def remover_fornecedor(self, fornecedor_id: UUID) -> bool:
        """Remove associação comercial sem apagar o cadastro do fornecedor.

        Args:
            fornecedor_id: UUID do fornecedor associado.

        Returns:
            True se havia associação, False se não havia.

        Raises:
            TypeError: se fornecedor_id não for UUID.
        """
        return self._remover(self._fornecedores, fornecedor_id)
