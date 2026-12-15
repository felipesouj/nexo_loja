"""Testes de fluxos, padrões e persistência do escopo implementado."""

from __future__ import annotations

import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from io import StringIO
from tempfile import TemporaryDirectory

from application import CadastrarProduto, RegistrarVenda
from domain import (
    Administrador,
    Atendente,
    Categoria,
    ContextoReposicao,
    EstadoPedido,
    EstadoVenda,
    Estoque,
    FabricaPoliticaReposicao,
    Fornecedor,
    ItemPedidoReposicao,
    Loja,
    MovimentacaoEstoque,
    NotificadorEstoque,
    PedidoReposicao,
    PoliticaReposicao,
    Produto,
    ReposicaoPorConsumoMedio,
    ReposicaoPorEstoqueMinimo,
    ServicoReposicao,
    TipoMovimentacao,
    Venda,
)
from infrastructure import SQLiteProdutoRepositorio
from presentation.cli import main as cli_main


class EstoqueTests(unittest.TestCase):
    """Verifica saldo, histórico e padrão Observer."""

    def setUp(self) -> None:
        self.loja = Loja("Loja de teste")
        self.produto = Produto("P-1", "Produto", Decimal("4.50"), estoque_minimo=3)
        self.estoque = Estoque(self.produto, self.loja)

    def test_entrada_cria_movimento_e_notifica_saldo_baixo(self) -> None:
        notificador = NotificadorEstoque()
        self.estoque.registrar_observador(notificador)

        movimento = self.estoque.registrar_entrada(2, "recebimento")

        self.assertEqual(self.estoque.saldo, 2)
        self.assertEqual(self.estoque.historico, (movimento,))
        self.assertEqual(movimento.tipo, TipoMovimentacao.ENTRADA)
        self.assertEqual(movimento.saldo_resultante, 2)
        self.assertTrue(notificador.verificar_saldo_baixo(self.estoque))
        self.assertEqual(len(notificador.alertas), 1)

    def test_saida_invalida_nao_altera_saldo_ou_historico(self) -> None:
        self.estoque.registrar_entrada(2, "inicial")

        with self.assertRaises(ValueError):
            self.estoque.registrar_saida(3, "venda")

        self.assertEqual(self.estoque.saldo, 2)
        self.assertEqual(len(self.estoque.historico), 1)

    def test_estoque_rejeita_quantidade_zero_e_motivo_vazio(self) -> None:
        with self.assertRaises(ValueError):
            self.estoque.registrar_entrada(0, "recebimento")
        with self.assertRaises(ValueError):
            self.estoque.registrar_entrada(1, "  ")
        self.assertEqual(self.estoque.saldo, 0)

    def test_notificador_pode_ser_removido(self) -> None:
        notificador = NotificadorEstoque()
        self.assertTrue(self.estoque.registrar_observador(notificador))
        self.assertFalse(self.estoque.registrar_observador(notificador))
        self.assertTrue(self.estoque.remover_observador(notificador))

        self.estoque.registrar_entrada(1, "recebimento")

        self.assertEqual(notificador.alertas, ())


class VendaTests(unittest.TestCase):
    """Verifica composição de itens e transições que alteram estoque."""

    def setUp(self) -> None:
        self.loja = Loja("Loja de teste")
        self.atendente = Atendente("Ana", "ana", "senha de teste")
        self.produto = Produto("P-2", "Café", Decimal("10.00"))
        self.estoque = Estoque(self.produto, self.loja, saldo=5)
        self.venda = Venda(self.atendente, self.loja)

    def test_finalizar_captura_preco_e_cria_saida(self) -> None:
        linha = self.venda.adicionar_item(self.produto, 2)
        self.produto.preco = Decimal("12.00")

        movimentos = RegistrarVenda().executar(
            self.atendente, self.venda, {self.produto.id: self.estoque}
        )

        self.assertEqual(linha.preco_unitario, Decimal("10.00"))
        self.assertEqual(self.venda.total, Decimal("20.00"))
        self.assertEqual(self.venda.estado, EstadoVenda.FINALIZADA)
        self.assertEqual(self.estoque.saldo, 3)
        self.assertEqual(movimentos[0].tipo, TipoMovimentacao.SAIDA)

    def test_cancelar_venda_finalizada_registra_estorno(self) -> None:
        self.venda.adicionar_item(self.produto, 2)
        self.venda.finalizar({self.produto.id: self.estoque})

        estornos = self.venda.cancelar({self.produto.id: self.estoque})

        self.assertEqual(self.venda.estado, EstadoVenda.CANCELADA)
        self.assertEqual(self.estoque.saldo, 5)
        self.assertEqual(estornos[0].tipo, TipoMovimentacao.ESTORNO)

    def test_saldo_insuficiente_nao_finaliza_venda(self) -> None:
        self.venda.adicionar_item(self.produto, 6)

        with self.assertRaises(ValueError):
            self.venda.finalizar({self.produto.id: self.estoque})

        self.assertEqual(self.venda.estado, EstadoVenda.RASCUNHO)
        self.assertEqual(self.estoque.saldo, 5)
        self.assertEqual(self.estoque.historico, ())

    def test_atendente_sem_permissao_nao_finaliza_venda(self) -> None:
        self.venda.adicionar_item(self.produto, 1)
        administrador = Administrador("Bia", "bia", "senha de teste")

        with self.assertRaises(TypeError):
            RegistrarVenda().executar(
                administrador,  # type: ignore[arg-type]
                self.venda,
                {self.produto.id: self.estoque},
            )

        self.assertEqual(self.venda.estado, EstadoVenda.RASCUNHO)
        self.assertEqual(self.estoque.saldo, 5)

    def test_venda_vazia_nao_finaliza(self) -> None:
        with self.assertRaises(ValueError):
            self.venda.finalizar({})


class PedidoTests(unittest.TestCase):
    """Verifica composição de itens e recebimentos parciais."""

    def test_pedido_recebe_em_parcelas_sem_exceder_quantidade(self) -> None:
        loja = Loja("Loja de teste")
        fornecedor = Fornecedor("Distribuidora")
        produto = Produto("P-3", "Arroz", Decimal("7.00"))
        estoque = Estoque(produto, loja)
        pedido = PedidoReposicao(loja, fornecedor)
        item = pedido.adicionar_item(produto, 5)
        pedido.enviar()

        pedido.registrar_recebimento(item, 2, estoque)
        self.assertEqual(pedido.estado, EstadoPedido.PARCIAL)
        self.assertEqual(item.quantidade_pendente(), 3)
        self.assertEqual(estoque.saldo, 2)
        with self.assertRaises(ValueError):
            pedido.registrar_recebimento(item, 4, estoque)
        self.assertEqual(estoque.saldo, 2)

        pedido.registrar_recebimento(item, 3, estoque)
        self.assertEqual(pedido.estado, EstadoPedido.RECEBIDO)
        self.assertEqual(estoque.saldo, 5)

    def test_pedido_vazio_nao_pode_ser_enviado(self) -> None:
        pedido = PedidoReposicao(Loja("Loja"), Fornecedor("Fornecedor"))
        with self.assertRaises(ValueError):
            pedido.enviar()

    def test_item_e_linha_componente_do_pedido(self) -> None:
        pedido = PedidoReposicao(Loja("Loja"), Fornecedor("Fornecedor"))
        item = pedido.adicionar_item(Produto("P-4", "Feijão", Decimal("8")), 1)

        self.assertIsInstance(item, ItemPedidoReposicao)
        self.assertEqual(pedido.itens, (item,))
        with self.assertRaises(AttributeError):
            pedido.itens.append(item)  # type: ignore[attr-defined]


class ReposicaoTests(unittest.TestCase):
    """Verifica Strategy, polimorfismo e Factory extensível."""

    def setUp(self) -> None:
        loja = Loja("Loja de teste")
        self.produto = Produto("P-5", "Leite", Decimal("5"), estoque_minimo=8)
        self.estoque = Estoque(self.produto, loja, saldo=3)

    def test_duas_estrategias_produzem_resultados_polimorficos(self) -> None:
        minimo = ServicoReposicao(ReposicaoPorEstoqueMinimo())
        consumo = ServicoReposicao(ReposicaoPorConsumoMedio(cobertura_dias=4))
        contexto = ContextoReposicao(Decimal("2.2"))

        sugestao_minimo = minimo.sugerir_reposicao([self.estoque])
        sugestao_consumo = consumo.sugerir_reposicao(
            [self.estoque], {self.produto.id: contexto}
        )

        self.assertEqual(sugestao_minimo, ((self.produto, 5),))
        self.assertEqual(sugestao_consumo, ((self.produto, 6),))

    def test_servico_pode_trocar_politica_sem_alterar_fluxo(self) -> None:
        servico = ServicoReposicao(ReposicaoPorEstoqueMinimo())
        servico.trocar_politica(ReposicaoPorConsumoMedio(cobertura_dias=2))

        resultado = servico.sugerir_reposicao(
            [self.estoque],
            {self.produto.id: ContextoReposicao(Decimal("3"))},
        )

        self.assertEqual(resultado, ((self.produto, 3),))

    def test_fabrica_cria_politicas_previstas(self) -> None:
        fabrica = FabricaPoliticaReposicao()

        self.assertIsInstance(
            fabrica.criar("estoque_minimo"), ReposicaoPorEstoqueMinimo
        )
        self.assertIsInstance(
            fabrica.criar("consumo_medio", {"cobertura_dias": 10}),
            ReposicaoPorConsumoMedio,
        )
        with self.assertRaises(ValueError):
            fabrica.criar("inexistente")

    def test_fabrica_aceita_nova_estrategia_por_registro(self) -> None:
        class PoliticaFixa(PoliticaReposicao):
            def calcular_quantidade(self, produto, estoque, contexto=None):
                return 2

        fabrica = FabricaPoliticaReposicao()
        fabrica.registrar("fixa", lambda _: PoliticaFixa())
        servico = ServicoReposicao(fabrica.criar("fixa"))

        self.assertEqual(
            servico.sugerir_reposicao([self.estoque]),
            ((self.produto, 2),),
        )

    def test_contexto_e_parametros_rejeitam_dados_invalidos(self) -> None:
        with self.assertRaises(ValueError):
            ContextoReposicao(Decimal("-1"))
        with self.assertRaises(ValueError):
            ReposicaoPorConsumoMedio(cobertura_dias=0)


class CamadasTests(unittest.TestCase):
    """Verifica DIP entre caso de uso e adaptador SQLite."""

    def test_caso_de_uso_persiste_e_reconstroi_produto_sqlite(self) -> None:
        categoria = Categoria("Mercearia")
        with SQLiteProdutoRepositorio(":memory:") as repositorio:
            produto = CadastrarProduto(repositorio).executar(
                "P-6", "Café", Decimal("9.75"), categoria, 4
            )
            reconstituido = repositorio.obter_por_id(produto.id)

            self.assertIsNotNone(reconstituido)
            assert reconstituido is not None
            self.assertEqual(reconstituido.id, produto.id)
            self.assertEqual(reconstituido.preco, Decimal("9.75"))
            assert reconstituido.categoria is not None
            self.assertEqual(reconstituido.categoria.nome, "Mercearia")
            self.assertEqual(len(repositorio.listar()), 1)

    def test_repositorio_fechado_rejeita_novas_consultas(self) -> None:
        repositorio = SQLiteProdutoRepositorio(":memory:")
        repositorio.close()

        with self.assertRaises(RuntimeError):
            repositorio.listar()

    def test_cli_cadastra_e_lista_usando_banco_sqlite(self) -> None:
        with TemporaryDirectory() as pasta_temporaria:
            banco = f"{pasta_temporaria}/catalogo.sqlite3"
            saida = StringIO()
            with redirect_stdout(saida):
                status_cadastro = cli_main(
                    [
                        "cadastrar-produto",
                        "CLI-1",
                        "Produto CLI",
                        "3.25",
                        "--db",
                        banco,
                    ]
                )
                status_listagem = cli_main(["listar-produtos", "--db", banco])

            self.assertEqual(status_cadastro, 0)
            self.assertEqual(status_listagem, 0)
            self.assertIn("Produto cadastrado: CLI-1", saida.getvalue())
            self.assertIn("CLI-1 | Produto CLI", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
