"""Testes das classes implementadas na etapa inicial do domínio."""

from __future__ import annotations

import unittest
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4

from domain import (
    Administrador,
    Atendente,
    AuditavelMixin,
    Categoria,
    EntidadeIdentificavel,
    Loja,
    Permissao,
    Produto,
)


class ProdutoTests(unittest.TestCase):
    """Cobre validações de catálogo e comportamento auditável de Produto."""

    def criar_produto(self, **alteracoes: object) -> Produto:
        """Cria produto válido, permitindo substituir campos num teste."""
        dados: dict[str, object] = {
            "codigo": "ABC-1",
            "descricao": "Café em grãos",
            "preco": Decimal("19.90"),
            "categoria": Categoria("Mercearia"),
            "estoque_minimo": 4,
        }
        dados.update(alteracoes)
        return Produto(**dados)  # type: ignore[arg-type]

    def test_criacao_valida_preserva_decimal_categoria_e_mro(self) -> None:
        categoria = Categoria("Bebidas")
        produto = Produto("CAF-01", "Café", "12.50", categoria, 3)

        self.assertEqual(produto.codigo, "CAF-01")
        self.assertEqual(produto.preco, Decimal("12.50"))
        self.assertIs(produto.categoria, categoria)
        self.assertEqual(produto.estoque_minimo, 3)
        self.assertIsInstance(produto, EntidadeIdentificavel)
        self.assertIsInstance(produto, AuditavelMixin)
        self.assertLess(
            Produto.__mro__.index(EntidadeIdentificavel),
            Produto.__mro__.index(AuditavelMixin),
        )

    def test_rejeita_preco_negativo_e_float(self) -> None:
        with self.assertRaises(ValueError):
            self.criar_produto(preco=Decimal("-0.01"))
        with self.assertRaises(TypeError):
            self.criar_produto(preco=1.25)

    def test_rejeita_codigo_e_descricao_vazios(self) -> None:
        with self.assertRaises(ValueError):
            self.criar_produto(codigo="  ")
        with self.assertRaises(ValueError):
            self.criar_produto(descricao="\t ")

    def test_alteracoes_validam_e_registram_auditoria(self) -> None:
        produto = self.criar_produto()
        criado_em = produto.criado_em

        produto.preco = Decimal("20.00")
        produto.descricao = "Café torrado"
        produto.estoque_minimo = 8

        self.assertEqual(produto.preco, Decimal("20.00"))
        self.assertEqual(produto.descricao, "Café torrado")
        self.assertEqual(produto.estoque_minimo, 8)
        self.assertEqual(
            [registro.campo for registro in produto.historico_alteracoes],
            ["preco", "descricao", "estoque_minimo"],
        )
        self.assertGreater(produto.atualizado_em, criado_em)
        self.assertEqual(
            produto.atualizado_em,
            produto.historico_alteracoes[-1].ocorrido_em,
        )

    def test_alteracao_sem_mudanca_nao_adiciona_evento(self) -> None:
        produto = self.criar_produto()
        instante = produto.atualizado_em

        produto.alterar_codigo(produto.codigo)

        self.assertEqual(produto.historico_alteracoes, ())
        self.assertEqual(produto.atualizado_em, instante)

    def test_categoria_nao_expone_colecao_inversa(self) -> None:
        categoria = Categoria("Limpeza")
        self.criar_produto(categoria=categoria)

        self.assertFalse(hasattr(categoria, "produtos"))


class CategoriaTests(unittest.TestCase):
    """Cobre identidade e alteração controlada de categoria."""

    def test_criar_e_alterar_categoria(self) -> None:
        categoria = Categoria("  Higiene  ", "  Cuidados pessoais ")
        categoria.nome = "Perfumaria"
        categoria.alterar_descricao("")

        self.assertEqual(categoria.nome, "Perfumaria")
        self.assertEqual(categoria.descricao, "")
        with self.assertRaises(ValueError):
            categoria.alterar_nome(" ")

    def test_entidades_recebem_identidades_uuid_unicas_e_imutaveis(self) -> None:
        primeira = Categoria("A")
        segunda = Categoria("B")

        self.assertIsInstance(primeira.id, UUID)
        self.assertNotEqual(primeira.id, segunda.id)
        with self.assertRaises(AttributeError):
            primeira.id = uuid4()  # type: ignore[misc]

    def test_rejeita_id_de_tipo_incorreto(self) -> None:
        with self.assertRaises(TypeError):
            Categoria("A", id="nao-e-uuid")  # type: ignore[arg-type]


@dataclass
class FornecedorDeTeste:
    """Implementa estruturalmente o contrato mínimo de fornecedor."""

    id: UUID


class LojaTests(unittest.TestCase):
    """Cobre associações de loja e exposição somente para leitura."""

    def test_adiciona_e_remove_associacoes_sem_apagar_objetos(self) -> None:
        loja = Loja("Nexo Centro")
        produto = Produto("P-1", "Produto", Decimal("1.00"))
        atendente = Atendente("Ana", "ana", "segredo")
        fornecedor = FornecedorDeTeste(uuid4())

        self.assertTrue(loja.adicionar_produto(produto))
        self.assertFalse(loja.adicionar_produto(produto))
        self.assertTrue(loja.adicionar_usuario(atendente))
        self.assertTrue(loja.adicionar_fornecedor(fornecedor))
        self.assertEqual(loja.produtos, (produto,))
        self.assertEqual(loja.usuarios, (atendente,))
        self.assertEqual(loja.fornecedores, (fornecedor,))

        self.assertTrue(loja.remover_produto(produto.id))
        self.assertTrue(loja.remover_usuario(atendente.id))
        self.assertTrue(loja.remover_fornecedor(fornecedor.id))
        self.assertEqual(loja.produtos, ())
        self.assertEqual(produto.codigo, "P-1")

    def test_rejeita_associacoes_de_tipo_incorreto(self) -> None:
        loja = Loja("Nexo Centro")
        with self.assertRaises(TypeError):
            loja.adicionar_produto("produto")  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            loja.remover_usuario("id")  # type: ignore[arg-type]

    def test_contato_valida_tudo_antes_de_alterar(self) -> None:
        loja = Loja("Nexo Centro", endereco="Rua Um")
        with self.assertRaises(TypeError):
            loja.alterar_contato(
                endereco="Rua Dois", telefone=123, email=None  # type: ignore[arg-type]
            )

        self.assertEqual(loja.endereco, "Rua Um")
        self.assertIsNone(loja.telefone)


class UsuarioTests(unittest.TestCase):
    """Cobre credencial derivada e separação de capacidades por perfil."""

    def test_administrador_e_atendente_tem_permissoes_distintas(self) -> None:
        administrador = Administrador("Bia", "Bia.Admin", "senha segura")
        atendente = Atendente("Caio", "caio", "outra senha")

        self.assertTrue(administrador.pode(Permissao.CADASTRAR_PRODUTO))
        self.assertTrue(administrador.pode(Permissao.GERENCIAR_USUARIOS))
        self.assertFalse(administrador.pode(Permissao.REGISTRAR_VENDA))
        self.assertTrue(atendente.pode(Permissao.REGISTRAR_VENDA))
        self.assertTrue(atendente.pode(Permissao.CONSULTAR_ESTOQUE))
        self.assertFalse(atendente.pode(Permissao.CADASTRAR_PRODUTO))
        self.assertFalse(atendente.pode(Permissao.ALTERAR_PARAMETROS_REPOSICAO))

    def test_senha_nao_fica_em_texto_puro_e_usuario_inativo_nao_autoriza(self) -> None:
        atendente = Atendente("Dani", "  DANI  ", "senha secreta")

        self.assertEqual(atendente.login, "dani")
        self.assertNotIn("senha secreta", atendente._senha_hash)
        self.assertTrue(atendente.autenticar("senha secreta"))
        self.assertFalse(atendente.autenticar("incorreta"))

        atendente.desativar()
        self.assertFalse(atendente.autenticar("senha secreta"))
        self.assertFalse(atendente.pode(Permissao.REGISTRAR_VENDA))

    def test_senha_altera_com_validacao_da_atual(self) -> None:
        administrador = Administrador("Eli", "eli", "senha original")

        self.assertFalse(administrador.alterar_senha("errada", "nova senha"))
        self.assertTrue(administrador.alterar_senha("senha original", "nova senha"))
        self.assertTrue(administrador.autenticar("nova senha"))

    def test_usuario_abstrato_nao_pode_ser_instanciado(self) -> None:
        from domain.acesso import Usuario

        with self.assertRaises(TypeError):
            Usuario("Pessoa", "pessoa", "senha")  # type: ignore[abstract]

    def test_rejeita_permissao_que_nao_seja_enum(self) -> None:
        usuario = Atendente("Fê", "fe", "senha")

        with self.assertRaises(TypeError):
            usuario.pode("cadastrar_produto")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
