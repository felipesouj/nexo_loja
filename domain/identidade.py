"""Identidade e auditoria reutilizáveis pelas entidades do domínio."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class RegistroAuditoria:
    """Representa uma mudança registrada por um objeto auditável.

    É imutável para preservar o histórico depois que a alteração ocorre.
    ``campo`` identifica o dado alterado; ``antes`` e ``depois`` guardam
    retratos fornecidos pelo objeto chamador; ``ocorrido_em`` registra o
    instante UTC em que a mudança foi anotada.
    """

    campo: str
    antes: Any
    depois: Any
    ocorrido_em: datetime


class EntidadeIdentificavel:
    """Classe-base concreta que fornece identidade UUID imutável.

    A classe é concreta porque uma identidade UUID é comportamento completo e
    reutilizável, não um contrato que exija operações específicas. Produto,
    Categoria, Loja e Usuario a usam para terem identidade independente da
    descrição ou de atributos que possam mudar. O ``id`` pode ser informado
    na reconstrução de uma entidade persistida ou gerado automaticamente.

    Atributos:
        _id: UUID privado; a propriedade pública não permite sua alteração.

    Objetos relacionados: subclasses de domínio. A classe não conhece
    Produto, banco de dados nem qualquer serviço externo.
    """

    def __init__(self, *, id: UUID | None = None, **kwargs: Any) -> None:
        """Inicializa uma identidade e encaminha argumentos cooperativos.

        Args:
            id: UUID existente ou ``None`` para gerar um novo identificador.
            **kwargs: argumentos destinados às próximas classes da MRO, como
                os campos de auditoria de Produto.

        Raises:
            TypeError: se ``id`` não for UUID nem ``None``.
        """
        if id is not None and not isinstance(id, UUID):
            raise TypeError("id deve ser um UUID ou None")
        self._id = id or uuid4()
        super().__init__(**kwargs)

    @property
    def id(self) -> UUID:
        """Identificador estável da entidade, usado para referências."""
        return self._id


class AuditavelMixin:
    """Adiciona datas UTC e histórico genérico de alterações.

    O mixin não interpreta as regras de nenhuma entidade. A classe concreta
    valida seus próprios dados e chama ``registrar_alteracao`` após uma
    mudança válida. Ele participa cooperativamente da herança múltipla com
    ``super()``; em Produto, a ordem é EntidadeIdentificavel e depois este
    mixin, permitindo que ambos inicializem sem interromper a cadeia.

    Atributos:
        _criado_em: instante UTC em que o objeto foi criado.
        _atualizado_em: instante UTC da última alteração registrada.
        _historico_alteracoes: lista privada de registros imutáveis.

    Objetos relacionados: subclasses auditáveis e RegistroAuditoria.
    """

    def __init__(
        self,
        *,
        criado_em: datetime | None = None,
        atualizado_em: datetime | None = None,
        **kwargs: Any,
    ) -> None:
        """Inicializa os marcos de auditoria e continua a cadeia ``super``.

        Args:
            criado_em: data de criação existente ou instante UTC atual.
            atualizado_em: última atualização existente; por padrão igual à
                data de criação.
            **kwargs: argumentos cooperativos destinados à próxima classe.

        Raises:
            TypeError: se alguma data não for ``datetime`` ou ``None``.
            ValueError: se uma data não tiver fuso ou a atualização anteceder
                a criação.
        """
        self._criado_em = self._normalizar_instante(
            criado_em if criado_em is not None else datetime.now(timezone.utc),
            "criado_em",
        )
        instante_atualizacao = (
            atualizado_em if atualizado_em is not None else self._criado_em
        )
        self._atualizado_em = self._normalizar_instante(
            instante_atualizacao, "atualizado_em"
        )
        if self._atualizado_em < self._criado_em:
            raise ValueError("atualizado_em não pode anteceder criado_em")
        self._historico_alteracoes: list[RegistroAuditoria] = []
        super().__init__(**kwargs)

    @staticmethod
    def _normalizar_instante(valor: datetime, nome: str) -> datetime:
        """Valida um instante e o converte para UTC.

        Args:
            valor: data a validar.
            nome: nome do campo usado na mensagem de erro.

        Returns:
            O mesmo instante convertido para UTC.

        Raises:
            TypeError: se valor não for datetime.
            ValueError: se valor não contiver informação de fuso horário.
        """
        if not isinstance(valor, datetime):
            raise TypeError(f"{nome} deve ser datetime")
        if valor.tzinfo is None or valor.utcoffset() is None:
            raise ValueError(f"{nome} deve conter informação de fuso horário")
        return valor.astimezone(timezone.utc)

    @property
    def criado_em(self) -> datetime:
        """Instante UTC imutável de criação do objeto."""
        return self._criado_em

    @property
    def atualizado_em(self) -> datetime:
        """Instante UTC da alteração mais recente registrada."""
        return self._atualizado_em

    @property
    def historico_alteracoes(self) -> tuple[RegistroAuditoria, ...]:
        """Cópia imutável do histórico, sem expor a lista interna."""
        return tuple(self._historico_alteracoes)

    def registrar_alteracao(self, campo: str, antes: Any, depois: Any) -> None:
        """Registra uma alteração válida e avança ``atualizado_em``.

        Args:
            campo: nome não vazio do atributo alterado.
            antes: retrato do valor anterior, preparado pela entidade.
            depois: retrato do novo valor, preparado pela entidade.

        Raises:
            TypeError: se ``campo`` não for texto.
            ValueError: se ``campo`` estiver vazio após remoção de espaços.
        """
        if not isinstance(campo, str):
            raise TypeError("campo deve ser uma string")
        campo_normalizado = campo.strip()
        if not campo_normalizado:
            raise ValueError("campo não pode ser vazio")

        agora = datetime.now(timezone.utc)
        if agora <= self._atualizado_em:
            agora = self._atualizado_em + timedelta(microseconds=1)
        self._historico_alteracoes.append(
            RegistroAuditoria(campo_normalizado, antes, depois, agora)
        )
        self._atualizado_em = agora
