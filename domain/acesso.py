"""Usuários do sistema e seus contratos de autorização."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from abc import ABC, abstractmethod
from enum import Enum
from uuid import UUID

from .identidade import EntidadeIdentificavel


class Permissao(str, Enum):
    """Operações de negócio que podem ser verificadas sem acoplar a UI.

    Cada membro nomeia uma capacidade explícita. Os casos de uso da camada
    application devem consultar ``Usuario.pode`` antes de executar essas
    operações; a enumeração, por si só, não executa cadastro ou venda.
    """

    CADASTRAR_PRODUTO = "cadastrar_produto"  # Criar e alterar produtos.
    CADASTRAR_FORNECEDOR = "cadastrar_fornecedor"  # Gerir fornecedores.
    GERENCIAR_USUARIOS = "gerenciar_usuarios"  # Gerir usuários da loja.
    # Configurar os parâmetros usados pelas estratégias de reposição.
    ALTERAR_PARAMETROS_REPOSICAO = "alterar_parametros_reposicao"
    REGISTRAR_VENDA = "registrar_venda"  # Registrar operação comercial.
    CONSULTAR_PRODUTO = "consultar_produto"  # Ler o catálogo.
    CONSULTAR_ESTOQUE = "consultar_estoque"  # Ler saldos de estoque.


class Usuario(EntidadeIdentificavel, ABC):
    """Base abstrata para identidades que acessam uma ou mais lojas.

    Senhas nunca são mantidas em texto puro: o construtor deriva um hash
    PBKDF2 com salt aleatório e guarda somente o formato codificado em campo
    privado. O login é normalizado com ``casefold``; a unicidade global deverá
    ser imposta pelo repositório na etapa de persistência.

    Atributos:
        _nome: nome de exibição obrigatório.
        _login: login obrigatório normalizado para comparação sem caixa.
        _senha_hash: hash PBKDF2 com salt e fator de trabalho, não senha pura.
        _ativo: estado que bloqueia autenticação e autorização quando falso.
        _ALGORITMO: identificador do algoritmo de derivação usado no formato.
        _ITERACOES: custo de PBKDF2 aplicado às credenciais novas.
        _TAMANHO_SALT: quantidade de bytes aleatórios por salt.
        id: identidade UUID herdada de EntidadeIdentificavel.

    Objetos utilizados: subclasses Administrador e Atendente, além do enum
    Permissao. Loja pode manter referências de usuários, mas Usuario não
    executa casos de uso de venda nem cadastro.
    """

    _ALGORITMO: str = "pbkdf2_sha256"
    _ITERACOES: int = 600_000
    _TAMANHO_SALT: int = 16

    def __init__(
        self,
        nome: str,
        login: str,
        senha: str,
        *,
        ativo: bool = True,
        id: UUID | None = None,
    ) -> None:
        """Inicializa identidade, credencial derivada e estado de acesso.

        Args:
            nome: nome de exibição não vazio.
            login: identificador não vazio, armazenado em caixa normalizada.
            senha: segredo inicial não vazio; somente o hash é armazenado.
            ativo: define se autenticação e autorização estão habilitadas.
            id: UUID preexistente ou ``None`` para gerar identidade.

        Raises:
            TypeError: se os textos ou ``ativo`` tiverem tipo incorreto.
            ValueError: se algum texto obrigatório estiver vazio.
        """
        self._nome = self._texto_obrigatorio(nome, "nome")
        self._login = self._texto_obrigatorio(login, "login").casefold()
        if not isinstance(ativo, bool):
            raise TypeError("ativo deve ser bool")
        self._validar_senha(senha)
        self._senha_hash = self._derivar_hash(senha)
        self._ativo = ativo
        super().__init__(id=id)

    @staticmethod
    def _texto_obrigatorio(valor: str, nome: str) -> str:
        """Valida texto não vazio e remove espaços externos.

        Args:
            valor: texto recebido.
            nome: campo usado na mensagem de erro.

        Returns:
            Texto normalizado.

        Raises:
            TypeError: se valor não for str.
            ValueError: se valor ficar vazio.
        """
        if not isinstance(valor, str):
            raise TypeError(f"{nome} deve ser uma string")
        normalizado = valor.strip()
        if not normalizado:
            raise ValueError(f"{nome} não pode ser vazio")
        return normalizado

    @staticmethod
    def _validar_senha(senha: str) -> str:
        """Valida que a senha seja texto e não esteja vazia.

        Args:
            senha: segredo recebido, preservado sem normalização.

        Returns:
            O mesmo segredo validado.

        Raises:
            TypeError: se senha não for str.
            ValueError: se senha for vazia ou contiver apenas espaços.
        """
        if not isinstance(senha, str):
            raise TypeError("senha deve ser uma string")
        if not senha.strip():
            raise ValueError("senha não pode ser vazia")
        return senha

    @classmethod
    def _derivar_hash(cls, senha: str) -> str:
        """Deriva credencial PBKDF2 com salt aleatório.

        Args:
            senha: segredo validado que não será armazenado em texto puro.

        Returns:
            Algoritmo, fator de trabalho, salt e hash codificados em string.

        Raises:
            UnicodeEncodeError: se senha não puder ser codificada em UTF-8.
        """
        salt = secrets.token_bytes(cls._TAMANHO_SALT)
        derivado = hashlib.pbkdf2_hmac(
            "sha256", senha.encode("utf-8"), salt, cls._ITERACOES
        )
        salt_texto = base64.urlsafe_b64encode(salt).decode("ascii")
        hash_texto = base64.urlsafe_b64encode(derivado).decode("ascii")
        return f"{cls._ALGORITMO}${cls._ITERACOES}${salt_texto}${hash_texto}"

    def _senha_confere(self, senha: str) -> bool:
        """Compara segredo apresentado com o hash em tempo constante.

        Args:
            senha: segredo a verificar.

        Returns:
            True se algoritmo, salt e hash forem válidos e conferirem.

        Raises:
            Nenhuma para entradas de tipo incorreto ou hash corrompido; retorna
            False nesses casos.
        """
        if not isinstance(senha, str):
            return False
        try:
            algoritmo, iteracoes_texto, salt_texto, hash_texto = self._senha_hash.split(
                "$", maxsplit=3
            )
            if algoritmo != self._ALGORITMO:
                return False
            iteracoes = int(iteracoes_texto)
            salt = base64.urlsafe_b64decode(salt_texto.encode("ascii"))
            esperado = base64.urlsafe_b64decode(hash_texto.encode("ascii"))
        except (ValueError, UnicodeError):
            return False
        recebido = hashlib.pbkdf2_hmac(
            "sha256", senha.encode("utf-8"), salt, iteracoes
        )
        return hmac.compare_digest(recebido, esperado)

    @property
    def nome(self) -> str:
        """Nome de exibição do usuário."""
        return self._nome

    @property
    def login(self) -> str:
        """Login normalizado, sem expor qualquer dado de credencial."""
        return self._login

    @property
    def ativo(self) -> bool:
        """Indica se o usuário pode autenticar e receber permissões."""
        return self._ativo

    def autenticar(self, senha: str) -> bool:
        """Verifica senha e estado de ativação.

        Args:
            senha: segredo apresentado no fluxo de autenticação.

        Returns:
            True somente quando o hash confere e o usuário está ativo.

        Raises:
            Nenhuma para senha de tipo incorreto; nesse caso retorna False.
        """
        return self._ativo and self._senha_confere(senha)

    def alterar_senha(self, senha_atual: str, nova_senha: str) -> bool:
        """Substitui o hash após validar o segredo atual.

        Args:
            senha_atual: segredo que deve corresponder à credencial existente.
            nova_senha: novo segredo não vazio.

        Returns:
            True se a credencial mudou; False se a senha atual não confere.

        Raises:
            TypeError: se a nova senha não for texto.
            ValueError: se a nova senha for vazia.
        """
        self._validar_senha(nova_senha)
        if not self._senha_confere(senha_atual):
            return False
        self._senha_hash = self._derivar_hash(nova_senha)
        return True

    def ativar(self) -> None:
        """Habilita autenticação e consulta de permissões.

        Args:
            Nenhum.

        Returns:
            None; altera o estado ativo no próprio usuário.

        Raises:
            Nenhuma.
        """
        self._ativo = True

    def desativar(self) -> None:
        """Bloqueia autenticação e autorização sem remover a identidade.

        Args:
            Nenhum.

        Returns:
            None; mantém o cadastro e muda o estado ativo.

        Raises:
            Nenhuma.
        """
        self._ativo = False

    @abstractmethod
    def pode(self, permissao: Permissao) -> bool:
        """Responde se o perfil ativo concede uma permissão explícita.

        Args:
            permissao: capacidade de negócio a consultar.

        Returns:
            True se o perfil concede a capacidade e está ativo.

        Raises:
            TypeError: se o argumento não for membro de Permissao.
        """
        raise NotImplementedError


class Administrador(Usuario):
    """Perfil com capacidades administrativas explícitas.

    Representa quem cadastra produtos e fornecedores, gerencia usuários e
    configura parâmetros de reposição. Também pode consultar catálogo e
    estoque para administração. Não recebe a permissão de registrar venda;
    os casos de uso continuam separados do modelo de identidade.

    Atributos:
        _PERMISSOES: conjunto imutável das seis capacidades administrativas
            e de consulta concedidas a este perfil.
        Os demais atributos são herdados de Usuario; não amplia estado.
    Objetos utilizados: enum Permissao. Loja associa a instância ao
    estabelecimento autorizado.
    """

    _PERMISSOES = frozenset(
        {
            Permissao.CADASTRAR_PRODUTO,
            Permissao.CADASTRAR_FORNECEDOR,
            Permissao.GERENCIAR_USUARIOS,
            Permissao.ALTERAR_PARAMETROS_REPOSICAO,
            Permissao.CONSULTAR_PRODUTO,
            Permissao.CONSULTAR_ESTOQUE,
        }
    )

    def pode(self, permissao: Permissao) -> bool:
        """Verifica permissão administrativa sem autorizar venda.

        Args:
            permissao: capacidade declarada em Permissao.

        Returns:
            True para capacidade administrativa permitida ao perfil ativo.

        Raises:
            TypeError: se permissao não for Permissao.
        """
        if not isinstance(permissao, Permissao):
            raise TypeError("permissao deve ser Permissao")
        return self.ativo and permissao in self._PERMISSOES


class Atendente(Usuario):
    """Perfil de atendimento com operações comerciais limitadas.

    Pode registrar vendas e consultar produtos e estoque. Não recebe
    automaticamente nenhuma capacidade de administração de cadastros ou de
    parâmetros de reposição.

    Atributos:
        _PERMISSOES: conjunto imutável das três capacidades de atendimento.
        Os demais atributos são herdados de Usuario; não amplia estado.
    Objetos utilizados: enum Permissao. A camada application executa venda e
    consulta após verificar esta autorização.
    """

    _PERMISSOES = frozenset(
        {
            Permissao.REGISTRAR_VENDA,
            Permissao.CONSULTAR_PRODUTO,
            Permissao.CONSULTAR_ESTOQUE,
        }
    )

    def pode(self, permissao: Permissao) -> bool:
        """Verifica apenas as permissões de atendimento do perfil.

        Args:
            permissao: capacidade declarada em Permissao.

        Returns:
            True para capacidade concedida ao atendente ativo.

        Raises:
            TypeError: se permissao não for Permissao.
        """
        if not isinstance(permissao, Permissao):
            raise TypeError("permissao deve ser Permissao")
        return self.ativo and permissao in self._PERMISSOES
