"""Camada de domínio independente de interface e persistência.

Este pacote reúne entidades, políticas e contratos do Nexo Loja. Não importa
SQLite, CLI ou frameworks; essas dependências são implementadas em camadas
externas.
"""

from .acesso import Administrador, Atendente, Permissao, Usuario
from .catalogo import Categoria, Produto
from .estoque import (
    AlertaEstoque,
    Estoque,
    MovimentacaoEstoque,
    NotificadorEstoque,
    ObservadorEstoque,
    TipoMovimentacao,
)
from .identidade import AuditavelMixin, EntidadeIdentificavel, RegistroAuditoria
from .loja import FornecedorAssociavel, Loja
from .parceiros import Cliente, Fornecedor
from .pedidos import EstadoPedido, ItemPedidoReposicao, PedidoReposicao
from .reposicao import (
    ContextoReposicao,
    FabricaPoliticaReposicao,
    PoliticaReposicao,
    ReposicaoPorConsumoMedio,
    ReposicaoPorEstoqueMinimo,
    ServicoReposicao,
)
from .vendas import EstadoVenda, ItemVenda, Venda

__all__ = [
    "Administrador",
    "AlertaEstoque",
    "Atendente",
    "AuditavelMixin",
    "Categoria",
    "Cliente",
    "ContextoReposicao",
    "EntidadeIdentificavel",
    "Estoque",
    "EstadoPedido",
    "EstadoVenda",
    "FabricaPoliticaReposicao",
    "Fornecedor",
    "FornecedorAssociavel",
    "ItemPedidoReposicao",
    "ItemVenda",
    "Loja",
    "MovimentacaoEstoque",
    "NotificadorEstoque",
    "ObservadorEstoque",
    "PedidoReposicao",
    "Permissao",
    "PoliticaReposicao",
    "Produto",
    "ReposicaoPorConsumoMedio",
    "ReposicaoPorEstoqueMinimo",
    "RegistroAuditoria",
    "ServicoReposicao",
    "TipoMovimentacao",
    "Usuario",
    "Venda",
]
