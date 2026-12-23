# Histórico de versões

## 1.9.2 (23/12/2026)

- Modo campanha: arraste a janelinha para qualquer lugar da tela, e ela lembra onde ficou. Para voltar ao lugar de antes,
  escolha o lado em Ajustes.
- Modo campanha: transparência da janelinha, de nenhuma a 60%, em Ajustes. Começa em 15%.

## 1.9.1 (23/12/2026)

- Atributos e dano: quando a skill marcada na build era um arauto ou outro buff, o painel media por ele, com 0 de dano e
  "a mana não acaba". Agora mede pela skill de maior dano, e a escolha feita em Personagem continua valendo.
- Atributos: se a skill medida não gasta mana, a tela diz isso, e dá para trocar de skill dali.

## 1.9.0 (23/12/2026)

- Modo campanha, do Ato 1 ao 6: uma janelinha por cima do jogo com o próximo passo, o que ele dá e se dá para pular.
  Troca sozinha quando você muda de área. Vem desligada: ligue em Ajustes, com o jogo em janela, com ou sem borda.
- Começa em uma linha e abre completa num clique, com os outros passos da área, para onde ir depois, as gemas e o próximo
  ponto da build que você segue, o tempo e as mortes. Os passos é você que marca.
- Onde a ordem é livre (desertos do Ato 2, ilhas do Ato 4 e sonhos do Ato 6), ela indica a primeira área que falta.
- Avisa quando o seu nível está baixo para a área e marca o que dá bônus permanente, pontos de passiva e espírito.
- Ela só mostra informação: não aperta nada no jogo.

## 1.8.6 (23/12/2026)

- Avaliar: a aba **Criar em cima** diz se o item é uma boa base para craft e até onde os mods chegam no nível dele.
- Base branca ou azul: o caminho até o raro com o custo de cada passo, a conta de quantas tentativas a venda paga e as
  suas tentativas anotadas, com o lucro até agora.
- Peça rara: profanação, Exaltado, Caos, essências, Anulação, Talhador e Vaal, com custo, risco e presságios. O botão
  abre o simulador do Craft of Exile com o item e a escolha já marcados.

## 1.8.5 (22/12/2026)

- Janela: com outra cópia do UpaBuild aberta (a portátil junto da instalada), o programa abria no Edge, com o ícone dele
  e com os dados da outra cópia. Agora cada cópia abre na janela própria, com os dados dela.
- Abrir o programa duas vezes seguidas não abre mais duas janelas: a segunda vez só mostra a primeira.

## 1.8.4 (22/12/2026)

- Seguir build: o Equipamento do guia mostra os frascos e os patuás da etapa, com o que cada patuá faz e a busca no
  trade. A busca vai pela base e pelos mods do guia que você marcar, todos obrigatórios; se o guia não pede mod, só pela
  base. Builds já adicionadas precisam ser adicionadas de novo para eles aparecerem.

## 1.8.3 (22/12/2026)

- Instalador: o Defender acusava e apagava o `UpaBuild-Setup.exe` da 1.8.2, por causa da troca do ícone do arquivo. O
  download principal agora é o `UpaBuild.msi`, e o `Setup.exe` fica com o ícone genérico do Windows.
- O programa passa a se atualizar pelo `.msi`.
- A geração examina os downloads com o Defender e para se algum for acusado.

## 1.8.2 (22/12/2026)

- Seguir build: a busca de uma peça rara do guia abre o trade só com os mods marcados, todos obrigatórios, como na tela
  Equipamento. Antes o link pedia dois terços dos mods da peça, e o site filtrava por contagem ("Count").
- A aba "O que procurar" virou uma lista para marcar os mods, com o ganho de cada um, o valor mínimo, o teto de preço e
  a opção de ver só o que o seu nível equipa. A busca já vem com os dois mods que mais rendem, e o painel lembra a sua
  escolha.
- Mods de "reduzido" que o trade guarda ao contrário ficam fora da busca, com aviso na tela.

## 1.8.1 (22/12/2026)

- Instalador e portátil: o programa não leva mais o nome nem as pastas do computador em que foi gerado, e a geração
  para se encontrar algum.

## 1.8.0 (22/12/2026)

- Tela nova, Atributos: mostra os pontos fracos da build em ordem de urgência (resistências, mana, golpe máximo,
  força/destreza/inteligência, espírito) e o que resolve cada um, medido no PoB2: runas, passivas, suportes, as
  peças do guia e a outra mão de quem usa arma de duas mãos.
- Cada sugestão avisa o que ela piora em outro lugar (a vida que passa a cair, o atributo que passa a faltar) e,
  para quem segue um guia, se a passiva está nele. As runas trazem o preço e o link do trade; as passivas abrem
  direto na árvore.
- Pacote: as mudanças que resolvem juntas a mana ou as resistências, medidas juntas, passo a passo.
- Recurso da classe: glória, frenesi, fúria e as outras cargas que as suas skills usam, com o que mexe em cada um.
  O que o PoB2 não calcula vem marcado como explicado, sem número.
- Dá para medir parado ou em luta (fúria cheia e os bônus de quem acabou de matar e de acertar).
- O menu mostra quantos pontos fracos urgentes a build tem.
- Seguir build no formato da Atributos, em abas: Passos, Equipamento do guia, Skills e suportes e Evolução. As etapas
  viraram uma faixa no topo, e a página deixa de ser uma coluna comprida.
- Passos: só passivas e skills, com o passo aberto ao lado (por quê, e o que fazer se ainda não dá).
  Cada passo tem o desenho da passiva ou da gema, e o passo de árvore mostra o caminho num recorte da árvore.
- Equipamento do guia: o set da etapa montado no boneco, como na tela Equipamento. Clicar numa peça mostra por que
  ela está na build, quanto cada mod rende para você, o que procurar no trade, a sua ao lado da do guia e os únicos
  que servem no lugar. As peças que hoje não melhoram a sua build ficam apagadas.
- O painel passa a ler as armas do set II do guia, com um seletor de set em cima do boneco. Quem já segue um guia
  precisa adicioná-lo de novo para o set II aparecer.
- Personagem no mesmo formato: as medidas viraram cards no topo (resistências, vida, golpe máximo, armadura, mana,
  espírito, atributos e dano), as skills ficam à esquerda com o desenho e os encaixes de suporte, e o que está aberto
  aparece ao lado. Clicar num card mostra de quais peças aquilo vem, com um atalho para a tela Atributos.
- Personagem: os suportes que mais aumentam o dano de uma skill só são testados quando você pede, para não
  prender as outras contas do PoB2.
- Árvore do guia: agora é desenhada como a sua, com os pontos do guia acesos e os sets de armas dele nas cores do
  jogo (I vermelho, II verde, III azul). A comparação com a sua árvore virou o botão "Comparar com a minha".
- Árvore do guia: a barra de cima ganhou o botão de voltar ao Seguir build.
- Guias com três sets de armas (Mestre de Armas): a árvore do guia passa a mostrar em azul os pontos do set III que
  o arquivo baixado traz. O arquivo não marca esse set e, em algumas etapas, vem com poucos pontos dele.
  Quem já segue um guia precisa adicioná-lo de novo.

## 1.7.7 (21/12/2026)

- Seguir build: ao abrir uma skill, os suportes que a build usa aparecem com nome e ícone; toque num deles para ler o
  que ele faz. A lista dos outros suportes que aumentam o dano fica recolhida até você abrir.
- Gemas que não podem mais ser obtidas desde a versão 1.0 do jogo (como Sangramento I a IV e Envenenamento I a III)
  não são mais recomendadas. Quando o guia usa uma delas, o app avisa que ela não cai mais.

## 1.7.6 (21/12/2026)

- Quando o GitHub limita as consultas deste computador, o aviso de versão diz isso e a hora em que o programa procura
  de novo, e ele tenta sozinho nessa hora. Antes o aviso mandava ver a internet.
- Abrir o programa no meio da instalação de uma versão nova não registra mais que ela falhou.

## 1.7.5 (21/12/2026)

- Árvore: o painel da esquerda pode ser escondido, para ver a árvore inteira. A escolha fica guardada.
- Seguir build: botão Ver na árvore no topo, e as skills da build com um encaixe por suporte. Ao abrir uma skill, os
  suportes do guia que faltam e os que mais aumentam o dano dela, testados no PoB2.

## 1.7.4 (21/12/2026)

- Builds coladas como código (do Mobalytics, por exemplo) entram com os itens. Antes vinham sem nenhum.

## 1.7.3 (21/12/2026)

- O menu mostra a versão em uso e se ela está em dia. Um clique abre a situação, com o botão Procurar agora.
- Registro de atualizações: de qual versão para qual, quando, se foi pelo app ou à mão e se deu certo. Fica só no seu
  computador e começa nesta versão.

## 1.7.2 (20/12/2026)

- Janela própria: o painel não abre mais pelo Edge. A janela é do UpaBuild, com o nome e o ícone dele na barra de
  tarefas, e fixar na barra abre o programa. Tema, idioma e orçamento vêm junto. Num Windows sem o WebView2, segue
  abrindo pelo Edge ou Chrome.
- Abrir o programa com ele já aberto traz a janela para a frente, em vez de abrir outra.
- O instalador tem o ícone do UpaBuild.
- Correção: Seguir build não fica mais parado em "Medindo no seu personagem" depois de adicionar outra build.
- Aviso de versão nova: um botão discreto acima de Ajustes mostra o que mudou, baixa e instala com um clique, na hora ou
  quando você fechar o programa. Na portátil, leva ao download. Dá para desligar em Ajustes.
- A tela Agora passou a se chamar Início.
- Fundo: as figuras dos personagens aparecem logo ao abrir, sem esperar as medições. Cada aba volta a ter a figura dela,
  que tinha trocado quando entraram telas novas no menu.
- Janela com altura menor: o menu inteiro cabe, sem "Sobre e privacidade" escondido atrás da barra de baixo.

## 1.7.1 (20/12/2026)

- Criar build: dá para desmarcar a skill de mapa ou de chefe, clicando de novo no botão ou em Tirar, no cartão dela.
- Correção: com o Mestre de Armas, as maestrias de arma grátis não contam mais como pontos de passiva parados.

## 1.7.0 (20/12/2026)

- Criar build: monte a sua própria build, sem seguir ninguém. Escolha classe, arma, a skill de limpar mapa e a de
  chefe; o painel explica o que faz cada uma crescer e monta um roteiro por ato, com o próximo passo medido no motor
  do PoB2 (suporte, passiva, arma ou peça). Dá para voltar a um ato, trocar a skill no meio do caminho, tirar um
  suporte, colar a peça que caiu no jogo e salvar a build para o PoB2.
- Evolução por ato: uma foto da build a cada ato, com o dano no mapa, no chefe e a vida efetiva, e o que mais pesou
  de um ato para o outro. Aparece no Criar build e no fim do Seguir build, onde mostra também a distância até a etapa
  do guia.

## 1.6.1 (20/12/2026)

- Avaliar reconhece moedas, runas e essências copiadas do jogo em espanhol, com preço e link do trade.
- Nomes de áreas, chefes e itens da campanha conferidos com os textos oficiais em inglês e espanhol.
- Mensagens de erro ao ler um item saem no idioma escolhido.
- "Skills" virou "Habilidades" no painel em espanhol.

## 1.6.0 (20/12/2026)

- Idiomas: o painel agora fala português, inglês e espanhol. Escolha em Ajustes; na primeira vez vale o idioma do
  Windows. Números e datas seguem o idioma escolhido.
- Em espanhol, mods, gemas, bases, únicos e passivas aparecem com os textos do próprio jogo; em inglês, como no PoB2.
- Avaliar lê o equipamento copiado do jogo em espanhol (moedas e runas ainda só em português e inglês).
- Correção: a lista de passos do Seguir build não quebra mais com um passo de espera desconhecido.

## 1.5.0 (20/12/2026)

- Visual novo: uma tela por vez, letra nova e quatro temas de cor (Brasa, Divino, Vaal e Gelo), em Ajustes.
- Avaliar: copie um item no jogo com Ctrl+C e o painel diz se ele serve para a sua build, se vale vender ou se é para
  deixar. Únicos, moedas, runas, essências, gemas e tabuletas vêm com o preço do poe.ninja; raros e azuis abrem a busca
  de parecidos no trade. Lista "Pra vender" para somar o que separou.
- Seguir build: traga a build de quem você acompanha (arquivo do Mobalytics, ou link ou código do Path of Building) e
  receba o passo a passo até ela, etapa por etapa, medido no seu personagem. Dá para guardar várias, dar nome a cada
  uma e escolher qual personagem segue qual. Links aceitos: pobb.in, Maxroll, pob.codes e poe2db.
- Melhorar o que uso: runas, passiva do amuleto e joias que mais rendem sem trocar nenhuma peça.
- Preços pelo arquivo do repositório, atualizado de hora em hora: o programa não chama mais o poe.ninja.
- A atualização automática segue a build aberta no menu, de 15 em 15 minutos e ao voltar à janela.
- Textos da árvore em português sem marcação do jogo no meio.

## 1.4.1 (19/12/2026)

- O aviso de bônus da campanha deixa por último os de resistência que já está no limite.

## 1.4.0 (19/12/2026)

- Bônus permanentes da campanha: marque na tela Personagem os que você já pegou, e resistências, vida, mana e espírito
  passam a bater com o jogo. O site do jogo não informa esses bônus na importação.
- A tela Agora avisa quantos bônus faltam e diz qual pegar primeiro, em que área e o que fazer.

## 1.3.2 (19/12/2026)

- "Monte a sua busca" não achava nada para amuleto, anel, cinto e aljava: o limite de atributos, que eles não pedem,
  fazia o trade esconder todos.
- Os mods recomendados ficam numa lista só, do que mais rende ao que menos rende, sem separar prefixo de sufixo.

## 1.3.1 (19/12/2026)

- "Monte a sua busca" mostra só os mods recomendados para a build; os outros abrem e recolhem num botão.
- Escolha da moeda na busca: qualquer uma, ou só anúncios em Exalted, Chaos ou Divine, com ou sem teto de preço.
  Antes o teto escondia, sem avisar, o que estava anunciado em outra moeda.

## 1.3.0 (19/12/2026)

- "Monte a sua busca": marque os mods que o item precisa ter, com o valor mínimo de cada um, e o trade abre com o campo
  "Stat Filters" preenchido só com eles. Já vem com os dois que mais rendem e mostra o que a sua peça de hoje tem.
- Opção "Só o que consigo equipar": limita a busca pela Força, Destreza e Inteligência que você tem.
- "Buscar itens assim" ficou mais curta: só os mods recomendados, e o item precisa ter dois terços deles.

## 1.2.0 (19/12/2026)

- "E se eu trocar por este item?" lê o item copiado do jogo (Ctrl+C) em português ou inglês, escolhe o slot pela peça e
  mostra quanto cada mod rende na sua build. Linha que ele não reconhece é avisada e fica fora da conta.
  Serve também o texto do site de trade, mesmo sem o nome da base, e avisa quando falta nível ou atributo para equipar.
- Busca no trade: os mods de "+nível das habilidades" agora entram nas armas; mod de dano "de X a Y" usa a média, como
  o site (o dano elétrico pesava demais); cada mod de "Buscar itens assim" vai com valor mínimo; itens fracos saem da lista.

## 1.1.2 (19/12/2026)

- Trocar de aba abre a tela nova no topo; antes ela ficava na rolagem da aba anterior.

## 1.1.1 (19/12/2026)

- Atualização automática: na primeira conexão traz o personagem da vez e os outros da mesma liga, sem importar nada no
  PoB2. Sem personagem no log do jogo, acompanha o de maior nível.
- Guia dentro do programa para o único passo no PoB2 (Authorize), com figura. O UpaBuild percebe sozinho quando a conta
  foi autorizada.

## 1.1.0 (19/12/2026)

- Atualização automática: com a opção ligada, o UpaBuild busca o personagem no site a cada 30 minutos e refaz a build,
  usando o login que você fez no Path of Building 2. Vem **desligada** e só liga depois de um aviso.
- A build automática fica num arquivo à parte: as salvas no PoB2 não são alteradas.
- Termos, privacidade e README explicam o uso do login e o risco.

## 1.0.2 (19/12/2026)

- Ícone do UpaBuild ao lado do nome, no menu.
- Documentação: links diretos de download, passo a passo ilustrado e descrição da organização do projeto.

## 1.0.1 (19/12/2026)

- Saiu a importação de personagens pelo painel: o UpaBuild não usa mais o login da conta. A importação é feita no
  Path of Building 2.
- Ícone novo.
- Termos de uso, política de privacidade e licença; aviso na primeira abertura.
- O painel passa a recusar pedidos que não venham do próprio computador.
- Bem mais leve: sem foco na janela quase não usa processador, e o motor sai da memória quando ocioso.

## 1.0.0 (19/12/2026)

Primeira versão. Motor do Path of Building 2 na versão 0.26.0.

- Telas Agora, Árvore, Equipamento, Personagem e Sessão.
- Item recomendado para cada slot e para os sets de armas II e III, com busca no trade oficial e limite de preço.
- Instalador e versão portátil.
