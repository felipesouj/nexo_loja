"""Casos de uso independentes dos adaptadores externos."""

from .catalogo import CadastrarProduto, ListarProdutos
from .vendas import RegistrarVenda, SugerirReposicao

__all__ = ["CadastrarProduto", "ListarProdutos", "RegistrarVenda", "SugerirReposicao"]
