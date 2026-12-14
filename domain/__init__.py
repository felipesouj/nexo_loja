"""Camada de domínio independente de interface e persistência.

Este pacote reúne as entidades e os contratos de negócio implementados na
etapa inicial do Nexo Loja. Não importa SQLite, CLI ou frameworks.
"""

from .acesso import Administrador, Atendente, Permissao, Usuario
from .catalogo import Categoria, Produto
from .identidade import AuditavelMixin, EntidadeIdentificavel, RegistroAuditoria
from .loja import FornecedorAssociavel, Loja

__all__ = [
    "Administrador",
    "Atendente",
    "AuditavelMixin",
    "Categoria",
    "EntidadeIdentificavel",
    "FornecedorAssociavel",
    "Loja",
    "Permissao",
    "Produto",
    "RegistroAuditoria",
    "Usuario",
]
