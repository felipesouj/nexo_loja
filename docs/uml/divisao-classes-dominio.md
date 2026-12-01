# Nexo Loja — diagrama UML e divisão de classes

O diagrama completo está em [diagrama-classes-nexo-loja.svg](./diagrama-classes-nexo-loja.svg). Ele reúne as 22 classes previstas para o domínio, mostra atributos e operações principais, multiplicidades, associações, composição, agregação e as três hierarquias de herança.

## Divisão sugerida das classes de domínio

Esta distribuição busca garantir que cada integrante implemente classes de domínio. O grupo pode ajustá-la, mantendo a participação de todos nas entidades e regras do sistema.

| Integrante | Classes atribuídas |
| --- | --- |
| José Felipe dos Santos Souza | Loja, Usuario, Administrador, Atendente, Cliente, Categoria, Fornecedor, FabricaPoliticaReposicao |
| Davi de Oliveira Araujo Gregorio | Produto, Estoque, MovimentacaoEstoque, NotificadorEstoque, EntidadeIdentificavel, AuditavelMixin, ServicoReposicao |
| Maria Luiza Gonçalves Siqueira | Venda, ItemVenda, PedidoReposicao, ItemPedidoReposicao, PoliticaReposicao, ReposicaoPorEstoqueMinimo, ReposicaoPorConsumoMedio |

Registrem no repositório os responsáveis definidos pelo grupo e commits identificáveis para as classes implementadas por cada pessoa. A divisão acima é uma sugestão de trabalho e não altera as responsabilidades do domínio.

## Decisões visíveis no diagrama

- Usuario e PoliticaReposicao são abstrações; suas subclasses implementam permissões e cálculos distintos.
- Produto herda de EntidadeIdentificavel e AuditavelMixin, como prevê a proposta.
- Venda compõe ItemVenda; PedidoReposicao compõe ItemPedidoReposicao.
- Loja agrega Produto e Fornecedor, que mantêm identidade independente.
- ServicoReposicao usa a abstração de política; FabricaPoliticaReposicao cria a política selecionada.
- MovimentacaoEstoque gera o evento observado por NotificadorEstoque.
- As multiplicidades que não estavam definidas explicitamente foram inferidas a partir dos fluxos e responsabilidades descritos na proposta.

