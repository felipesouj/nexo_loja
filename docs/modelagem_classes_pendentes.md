# Especificação das classes de domínio pendentes

Este documento complementa o diagrama PlantUML em [docs/uml/nexo_loja.puml](uml/nexo_loja.puml). As classes abaixo aparecem no modelo completo, mas não foram implementadas nesta etapa. Os tipos são contratos previstos, não imports disponíveis no pacote Python atual.

## Convenções do modelo

- `Produto.estoque_minimo` é o parâmetro de reposição; `Estoque` guarda saldo por par loja/produto. Isso evita duas fontes para o mesmo limite.
- Um `Estoque` pertence a exatamente uma loja e representa exatamente um produto. Uma mesma referência de produto pode aparecer no inventário de lojas diferentes.
- `Loja` agrega referências ao catálogo e a fornecedores, sem ser dona do ciclo de vida dessas entidades. Loja, usuários, produtos e fornecedores podem ter associações em mais de um estabelecimento.
- `Categoria` não mantém lista inversa de produtos. `Produto.categoria` é a fonte da associação, evitando sincronização duplicada.
- Vendas e pedidos de reposição são raízes de agregado: seus itens não têm ciclo de vida separado e preservam os dados comerciais acordados no momento da operação.
- Datas são instantes com fuso; valores monetários usam `Decimal`; quantidades de unidades são inteiros positivos.
- Regras de retenção, numeração fiscal, formatos de documento e integrações externas ainda dependem de validação do grupo.

## Estoque

**Responsabilidade:** manter o saldo de um produto em uma loja e ser o único ponto que aplica entradas e saídas de unidades. Não calcula preço nem decide quando comprar.

**Atributos:**
- `id: UUID` — identidade do registro do par produto/loja.
- `produto: Produto` — produto cujo saldo é acompanhado.
- `loja: Loja` — estabelecimento cujo inventário é acompanhado.
- `saldo: int` — unidades disponíveis; nunca negativo.
- `observadores: list[ObservadorEstoque]` — assinantes do fluxo de movimentações; a coleção deve ser encapsulada.

**Métodos:**
- `registrar_entrada(quantidade: int, motivo: str) -> MovimentacaoEstoque` — soma unidades após validação e cria registro imutável da operação.
- `registrar_saida(quantidade: int, motivo: str) -> MovimentacaoEstoque` — subtrai unidades somente se o saldo for suficiente.
- `consultar_saldo() -> int` — retorna o saldo corrente.
- `registrar_observador(observador: ObservadorEstoque) -> None` / `remover_observador(observador) -> bool` — gerencia assinantes sem duplicar a mesma instância.
- `publicar(movimentacao: MovimentacaoEstoque) -> None` — entrega o fato depois que saldo e movimento forem criados com sucesso.

**Relacionamentos:**
- `Produto 1 — 0..* Estoque` e `Loja 1 — 0..* Estoque`; cada estoque representa um par produto/loja. É associação, pois produto e loja têm identidade fora do estoque.
- `Estoque 1 *— 0..* MovimentacaoEstoque`; composição: cada movimento pertence a um único histórico de estoque.
- `Estoque ..> ObservadorEstoque`; dependência de publicação para aplicar Observer sem acoplar saldo a notificações.

**Regras de negócio:** saldo não pode ficar negativo; quantidade de entrada/saída deve ser positiva; movimentação registrada não deve ser editada; transação de saldo e movimento deve ser atômica. Se houver venda concorrente, a persistência deverá impedir corrida entre leitura e baixa. A entrega síncrona ou assíncrona e o tratamento de falha do observador precisam ser definidos antes da implementação.

**Dependências:** `Produto`, `Loja`, `MovimentacaoEstoque` e contrato `ObservadorEstoque`. Não depende de SQLite; repositório/serviço de aplicação cuidará de atomicidade entre objetos persistidos.

## MovimentacaoEstoque

**Responsabilidade:** representar um fato imutável de entrada, saída ou estorno, com a quantidade e o saldo resultante usados para auditoria e eventos.

**Atributos:**
- `id: UUID` — identifica o fato registrado.
- `estoque: Estoque` — referência ao saldo ao qual a operação pertence.
- `tipo: TipoMovimentacao` — enum futura para entrada, saída ou estorno.
- `quantidade: int` — magnitude positiva da movimentação.
- `ocorrido_em: datetime` — instante UTC do fato.
- `motivo: str` — origem funcional, como recebimento, venda ou cancelamento.
- `saldo_resultante: int` — saldo depois da operação, para consumidores do evento.

**Métodos:**
- A entidade é imutável após criação; não expõe método para editar ou apagar o fato.
- `criar(...) -> MovimentacaoEstoque` — fábrica/construtor valida quantidade, data e saldo resultante; validações devem impedir saldo negativo.

**Relacionamentos:**
- `Estoque 1 *— 0..* MovimentacaoEstoque`; composição do histórico.
- `MovimentacaoEstoque ..> ObservadorEstoque`; o evento é entregue a observadores por meio do publicador, sem armazenar uma referência direta ao notificador concreto.

**Regras de negócio:** entrada/saída é definida pelo tipo, enquanto quantidade sempre permanece positiva; correção ocorre por novo estorno, nunca por edição retroativa. Política de retenção e inclusão de usuário de origem ficam pendentes.

**Dependências:** identidade UUID, relógio injetável ou instante UTC, `Estoque` e enum de tipo a definir.

## Tipos auxiliares planejados

Os enums abaixo aparecem no UML porque são tipos dos atributos das classes planejadas; eles não ampliam a lista de entidades prioritárias para implementação nesta etapa.

- `TipoMovimentacao`: `ENTRADA`, `SAIDA` e `ESTORNO`; magnitude sempre positiva. O estorno referencia a operação original quando essa rastreabilidade for aprovada.
- `EstadoVenda`: `RASCUNHO`, `FINALIZADA` e `CANCELADA`; a matriz de transições e cancelamento após finalização precisa ser validada.
- `EstadoPedido`: `RASCUNHO`, `ENVIADO`, `PARCIAL`, `RECEBIDO` e `CANCELADO`; recebimento parcial é previsto, mas limites de transição permanecem pendentes.
- `ContextoReposicao`: valor imutável passado à estratégia com `consumo_medio_diario: Decimal | None` e `dias_cobertura: int | None`. A estratégia por estoque mínimo pode ignorá-lo; origem e janela dos dados de consumo devem ser validadas.

## Venda

**Responsabilidade:** representar uma operação comercial e coordenar seus itens e estado. Casos de uso da camada application verificam autorização e executam baixas no estoque.

**Atributos:**
- `id: UUID` — identidade da venda.
- `loja: Loja` — estabelecimento que registra a operação.
- `atendente: Atendente` — usuário responsável por registrar a venda.
- `cliente: Cliente | None` — cliente identificado, quando informado.
- `estado: EstadoVenda` — rascunho, finalizada ou cancelada; enum e transições ainda devem ser aprovados.
- `criada_em: datetime` — instante de abertura.
- `itens: list[ItemVenda]` — linhas que compõem a venda.
- `total: Decimal` — soma dos subtotais calculada a partir dos preços capturados.

**Métodos:**
- `adicionar_item(produto: Produto, quantidade: int) -> ItemVenda` — em rascunho, cria linha e captura o preço atual; quantidade deve ser positiva.
- `remover_item(item: ItemVenda) -> bool` — remove linha apenas em rascunho.
- `calcular_total() -> Decimal` — soma os subtotais sem aceitar alterações manuais no total.
- `finalizar() -> None` — exige ao menos um item e solicita baixa de estoque; deve falhar integralmente se algum item não tiver saldo.
- `cancelar() -> None` — aplica transição permitida; venda já finalizada exige movimentos inversos, não exclusão do histórico.

**Relacionamentos:**
- `Venda 1 *— 0..* ItemVenda`; composição, permitindo rascunho vazio, mas finalização exige linhas.
- `Atendente 1 — 0..* Venda`; associação, cada venda registra um responsável.
- `Cliente 0..1 — 0..* Venda`; cliente é opcional na venda e pode ter histórico de várias.
- `Venda ..> Estoque`; dependência de aplicação para efetuar baixa/estorno.
- `Loja 1 — 0..* Venda`; cada venda pertence a uma loja.

**Regras de negócio:** preço unitário é snapshot para que mudança futura no catálogo não reescreva o histórico; o total é derivado; finalizar deve ser atômico; a política para descontos, impostos, pagamento parcial e emissão fiscal está pendente.

**Dependências:** `ItemVenda`, `Produto`, `Atendente`, `Cliente`, `Loja`, `Estoque`, enum de estado e contratos de repositório da camada application.

## ItemVenda

**Responsabilidade:** guardar uma linha comercial da venda e o preço praticado na operação.

**Atributos:**
- `produto: Produto` — item vendido; a referência não torna a linha proprietária do produto.
- `quantidade: int` — unidades vendidas, inteira e maior que zero.
- `preco_unitario: Decimal` — preço capturado ao incluir o produto na venda.

**Métodos:**
- `subtotal() -> Decimal` — multiplica quantidade pelo preço unitário registrado.
- Construtor valida quantidade e preço não negativos; mudanças em item só são permitidas enquanto a venda estiver em rascunho.

**Relacionamentos:**
- `Venda 1 *— 0..* ItemVenda`; composição da linha pelo agregado Venda.
- `Produto 1 — 0..* ItemVenda`; cada linha aponta para um produto e o produto pode aparecer em muitas vendas.

**Regras de negócio:** preço histórico não acompanha alteração posterior de Produto; subtotal usa `Decimal`; exclusão de venda finalizada não remove a linha histórica.

**Dependências:** `Produto` e `Decimal`.

## Cliente

**Responsabilidade:** manter identificação e contatos opcionais de quem compra, sem ser obrigatório para uma venda.

**Atributos:**
- `id: UUID` — identidade interna do cadastro.
- `nome: str` — nome de exibição obrigatório.
- `telefone: str | None` — contato opcional, armazenado sem impor formatação ainda não definida.
- `email: str | None` — contato opcional.

**Métodos:**
- `alterar_contato(telefone, email) -> None` — atualiza os contatos após validação de tipos.
- `alterar_nome(nome) -> None` — substitui o nome depois de validar texto não vazio.

**Relacionamentos:**
- `Cliente 0..1 — 0..* Venda`; uma venda pode não identificar cliente; um cliente pode estar em várias vendas.

**Regras de negócio:** cadastro de cliente não deve ser exigido para registrar venda; pedidos de exclusão/anonimização devem preservar os comprovantes conforme política legal a definir.

**Dependências:** UUID e consultas mediadas pela camada application.

## Fornecedor

**Responsabilidade:** representar parceiro comercial capaz de fornecer produtos à loja.

**Atributos:**
- `id: UUID` — identidade independente, compatível com `FornecedorAssociavel` já exposto por Loja.
- `nome: str` — nome de identificação obrigatório.
- `contato: str | None` — meio de contato opcional; quais campos adicionais guardar é decisão pendente.
- `catalogo: conjunto de Produto` — itens que o fornecedor declara oferecer; preço de compra e disponibilidade podem variar e não devem ser assumidos como preço de venda.

**Métodos:**
- `alterar_dados(nome, contato) -> None` — valida e atualiza dados básicos.
- `adicionar_produto(produto: Produto) -> None` / `remover_produto(produto_id: UUID) -> bool` — gerencia referências ao catálogo fornecido.
- `consultar_catalogo() -> tuple[Produto, ...]` — expõe visão imutável do catálogo associado.

**Relacionamentos:**
- `Loja 0..* o— 0..* Fornecedor`; agregação/associação compartilhável: lojas podem manter fornecedores independentes.
- `Fornecedor 1 — 0..* PedidoReposicao`; um pedido aponta para um fornecedor; fornecedor pode atender vários pedidos.
- `FornecedorAssociavel`; deve satisfazer o contrato estrutural de propriedade `id: UUID`.

**Regras de negócio:** produto ofertado não implica preço ou disponibilidade garantidos; confirmação de compra e condições comerciais são registradas no pedido. Unicidade por documento fiscal e dados legais precisam de validação da equipe.

**Dependências:** `Produto`, `PedidoReposicao` e contrato `FornecedorAssociavel`.

## PedidoReposicao

**Responsabilidade:** registrar uma solicitação de compra para um fornecedor e controlar o recebimento destinado ao estoque de uma loja.

**Atributos:**
- `id: UUID` — identidade do pedido.
- `loja: Loja` — destino do recebimento.
- `fornecedor: Fornecedor` — parceiro escolhido para o pedido inteiro.
- `estado: EstadoPedido` — rascunho, enviado, parcial, recebido ou cancelado; transições devem ser validadas.
- `criado_em: datetime` — data UTC de criação.
- `itens: list[ItemPedidoReposicao]` — linhas que fazem parte do pedido.

**Métodos:**
- `adicionar_item(produto, quantidade) -> ItemPedidoReposicao` — inclui linha positiva enquanto rascunho.
- `enviar() -> None` — impede envio sem linhas e congela fornecedor/quantidades solicitadas.
- `registrar_recebimento(item: ItemPedidoReposicao, quantidade: int) -> tuple[MovimentacaoEstoque, ...]` — aceita quantidade recebida positiva e gera entrada no Estoque correspondente à loja/produto.
- `cancelar() -> None` — cancela somente se estado permitir; recebimentos prévios não são apagados.

**Relacionamentos:**
- `PedidoReposicao 1 *— 0..* ItemPedidoReposicao`; composição, pedido rascunho pode estar vazio.
- `Fornecedor 1 — 0..* PedidoReposicao`; fornecedor único por pedido.
- `Loja 1 — 0..* PedidoReposicao`; cada pedido tem uma loja de destino.
- `PedidoReposicao ..> Estoque`; dependência usada durante recebimento.

**Regras de negócio:** recebimento pode ser parcial; não pode ultrapassar quantidades solicitadas sem regra autorizada; operação idempotente precisa registrar quantidades já recebidas por linha. Campos de custo de compra, frete, imposto e prazo precisam de validação.

**Dependências:** `Fornecedor`, `Loja`, `ItemPedidoReposicao`, `Estoque` e `MovimentacaoEstoque`.

## ItemPedidoReposicao

**Responsabilidade:** representar uma linha pedida e acompanhar o que já chegou.

**Atributos:**
- `produto: Produto` — mercadoria encomendada.
- `quantidade_solicitada: int` — unidades pedidas, maior que zero.
- `quantidade_recebida: int` — acumulado recebido, inicia em zero e não excede o solicitado sem autorização.

**Métodos:**
- `registrar_recebimento(quantidade: int) -> int` — soma recebimento válido e retorna saldo restante; rejeita valor não positivo e excesso.
- `quantidade_pendente() -> int` — retorna solicitada menos recebida.

**Relacionamentos:**
- `PedidoReposicao 1 *— 0..* ItemPedidoReposicao`; composição, a linha não existe sem pedido.
- `Produto 1 — 0..* ItemPedidoReposicao`; uma linha é para um produto.

**Regras de negócio:** produto e quantidade solicitada não mudam depois de enviado o pedido; recebimentos parciais devem atualizar estoque e contador no mesmo limite transacional.

**Dependências:** `Produto` e agregado `PedidoReposicao`.

## PoliticaReposicao (abstrata)

**Responsabilidade:** definir contrato intercambiável para calcular sugestão de compra a partir de produto e saldo.

**Atributos:** não exige estado comum; configurações específicas pertencem às estratégias concretas.

**Métodos:**
- `calcular_quantidade(produto: Produto, estoque: Estoque, contexto: ContextoReposicao) -> int` — contrato abstrato; retorna quantidade sugerida não negativa, sem alterar estoque nem criar pedido.

**Relacionamentos:**
- `PoliticaReposicao <|— ReposicaoPorEstoqueMinimo` e `PoliticaReposicao <|— ReposicaoPorConsumoMedio`; herança substituível (Strategy).
- `ServicoReposicao 1 — 1 PoliticaReposicao`; associação por injeção, trocável sem alterar o serviço.
- `FabricaPoliticaReposicao ..> PoliticaReposicao`; dependência de criação para o contrato.

**Regras de negócio:** estratégia é pura quanto a escrita de estoque/pedido; deve retornar inteiro não negativo. Limites de arredondamento, estoque reservado e quantidade mínima por fornecedor precisam de decisão.

**Dependências:** `Produto`, `Estoque`, `ContextoReposicao` e Decimal para métricas de consumo.

## ReposicaoPorEstoqueMinimo

**Responsabilidade:** implementar estratégia que sugere unidades suficientes para alcançar o mínimo configurado no Produto.

**Atributos:** nenhum obrigatório; o limite fica em `Produto.estoque_minimo`.

**Métodos:**
- `calcular_quantidade(produto, estoque, contexto) -> int` — proposta de cálculo: `max(0, produto.estoque_minimo - estoque.saldo)`.

**Relacionamentos:** implementa PoliticaReposicao; lê Produto e Estoque sem modificá-los.

**Regras de negócio:** nunca sugere valor negativo. Definir se considerar reservas, pedidos abertos ou margem adicional permanece pendente.

**Dependências:** `Produto`, `Estoque` e abstração `PoliticaReposicao`.

## ReposicaoPorConsumoMedio

**Responsabilidade:** estimar necessidade futura usando consumo observado e uma janela de cobertura configurada.

**Atributos:**
- `janela_dias: int` — período considerado para calcular média, maior que zero.
- `cobertura_dias: int` — dias que a sugestão deve cobrir, maior que zero.

**Métodos:**
- `calcular_quantidade(produto, estoque, contexto) -> int` — usa média diária e saldo; interface não cria pedido nem altera inventário.

**Relacionamentos:** implementa PoliticaReposicao; consulta vendas/itens de venda via serviço ou projeção de leitura para obter consumo, sem acoplar-se a SQLite.

**Regras de negócio:** período de devoluções, cancelamentos, ruptura e arredondamento não estão definidos. Proposta inicial é usar consumo líquido e arredondar para cima para unidades inteiras, mas a equipe deve aprovar a regra antes da implementação.

**Dependências:** abstração `PoliticaReposicao`, `Produto`, `Estoque` e projeção de consumo a definir.

## ServicoReposicao

**Responsabilidade:** aplicar a política escolhida às posições de estoque e produzir sugestões sem misturar cálculo de estratégia com persistência.

**Atributos:**
- `politica: PoliticaReposicao` — estratégia injetada no serviço.

**Métodos:**
- `sugerir_reposicao(estoques: Sequence[Estoque], dados_consumo: Mapping[UUID, ContextoReposicao]) -> tuple[tuple[Produto, int], ...]` — calcula apenas sugestões positivas e devolve resultado imutável.
- `trocar_politica(politica: PoliticaReposicao) -> None` — substitui estratégia depois de validar o contrato.

**Relacionamentos:** `ServicoReposicao 1 — 1 PoliticaReposicao`; dependências de Produto, Estoque, ContextoReposicao e leitura de consumo para a estratégia média.

**Regras de negócio:** serviço não realiza venda nem altera saldo; criação de pedido é etapa separada e exige fornecedor escolhido.

**Dependências:** `PoliticaReposicao`, `ContextoReposicao` e contratos de consulta definidos pela camada application.

## FabricaPoliticaReposicao

**Responsabilidade:** construir a estratégia concreta correspondente a uma configuração validada.

**Atributos:** nenhum obrigatório; pode manter registro explícito de criadores se aprovado.

**Métodos:**
- `criar(tipo: str, configuracao: Mapping[str, object]) -> PoliticaReposicao` — valida identificador e parâmetros, instancia estratégia conhecida e falha claramente para tipo não registrado.

**Relacionamentos:** dependência de criação para `PoliticaReposicao` e suas duas implementações; o serviço recebe a interface, não a fábrica.

**Regras de negócio:** Factory centraliza seleção; ao incluir nova política, extensão deve ocorrer por registro/novo criador sem alterar os algoritmos existentes (OCP). Persistência do tipo de estratégia e migração de configuração precisam ser validadas.

**Dependências:** `ReposicaoPorEstoqueMinimo`, `ReposicaoPorConsumoMedio` e abstração `PoliticaReposicao`.

## NotificadorEstoque

**Responsabilidade:** reagir a movimentações observadas e formar um alerta quando o saldo cair abaixo do limite do produto.

**Atributos:** nenhum canal de entrega é assumido nesta etapa. Configuração de destinatários e deduplicação depende do meio de notificação escolhido.

**Métodos:**
- `ao_registrar_movimentacao(movimentacao: MovimentacaoEstoque) -> None` — implementação de ObservadorEstoque; avalia o saldo resultante e emite um alerta funcional ao detectar estoque baixo.
- `verificar_saldo_baixo(estoque: Estoque) -> bool` — compara saldo e mínimo do produto sem modificar inventário.

**Relacionamentos:** implementa interface `ObservadorEstoque`; recebe dependência de MovimentacaoEstoque publicada por Estoque/serviço. Não é dono do movimento nem envia e-mail diretamente.

**Regras de negócio:** compara saldo pós-movimento com `Produto.estoque_minimo`; definir se alerta ocorre só na transição de acima para abaixo ou a cada movimento, e definir canal e deduplicação. A forma concreta de entregar o alerta é pendente e deve ser injetada por uma abstração, sem supor e-mail ou CLI.

**Dependências:** contrato `ObservadorEstoque`, `MovimentacaoEstoque`, `Estoque` e configuração de saída a definir.

## Padrões e princípios planejados

- **Strategy:** `ServicoReposicao` depende de `PoliticaReposicao` e pode receber `ReposicaoPorEstoqueMinimo` ou `ReposicaoPorConsumoMedio`; novos cálculos podem ser adicionados sem alterar o fluxo do serviço.
- **Factory:** `FabricaPoliticaReposicao` valida configuração e instancia a implementação selecionada, mantendo a escolha fora da lógica de aplicação.
- **Observer:** `Estoque` publica movimentações pelo contrato `ObservadorEstoque`; `NotificadorEstoque` reage ao evento sem ser importado pelo estoque. A entrega não deve depender de CLI, e-mail ou banco.
- **SOLID:** o saldo pertence a Estoque, venda a Venda e permissão ao perfil; dependências das camadas application/infrastructure devem ser expressas por abstrações e repositórios, sem referências de domínio ao SQLite ou à apresentação.

## Contrato auxiliar proposto: ObservadorEstoque

O contrato aparece no UML para preservar inversão de dependência no Observer. Define `ao_registrar_movimentacao(movimentacao: MovimentacaoEstoque) -> None`; `NotificadorEstoque` o implementará, e Estoque ou um serviço de aplicação publicará o fato sem importar a implementação concreta. O protocolo/interfaces serão definidos junto da implementação de Estoque.

## Decisões pendentes para validação da equipe

1. Se todo produto vendável deve obrigatoriamente pertencer a uma categoria.
2. Se código de produto é único globalmente ou único por loja; a camada de repositório deverá aplicar a restrição escolhida.
3. Quais transições e estados finais devem existir para Venda e PedidoReposicao.
4. Como tratar reservas, pedidos abertos, descontos, devoluções, impostos e arredondamento do consumo médio.
5. Se recebimento parcial e excedente são permitidos e como lidar com divergência fornecedor/pedido.
6. Se o atendente pode finalizar venda sem pagamento confirmado e se um administrador poderá registrar venda.
7. Quais contatos/documentos de Cliente e Fornecedor são necessários, além dos períodos de retenção e anonimização.
8. Como serão publicados eventos de estoque e onde serão entregues notificações; não acoplar domínio a CLI, e-mail ou SQLite.
