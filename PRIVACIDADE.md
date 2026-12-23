# Privacidade

Última atualização: 23/12/2026.

Este texto explica, de forma direta, o que o UpaBuild faz com dados. Ele foi escrito pensando na Lei Geral de
Proteção de Dados (LGPD, Lei 13.709/2018).

## Resumo

- O UpaBuild roda inteiro no seu computador. Não tem cadastro, conta, servidor próprio, anúncios nem telemetria.
- **O autor não coleta, não recebe e não guarda nenhum dado seu.** Não há para onde o programa mandar.
- O programa nunca pede a sua senha. Ele só usa o login da sua conta do Path of Exile se você ligar a atualização
  automática, que vem **desligada**, e mesmo assim esse login não sai do seu computador, a não ser para o próprio site
  do Path of Exile.

## O que o programa lê no seu computador

| O quê | Para quê |
|---|---|
| Builds salvas do Path of Building 2 (`.xml`) | Calcular e mostrar a sua build |
| `Client.txt` do jogo | Mostrar nível, áreas visitadas e mortes da sessão, e saber em que parte da campanha você está |
| O título, o tamanho e a posição da janela que está na frente, com o modo campanha ligado | Mostrar a janelinha só por cima do jogo |
| Área de transferência (o que você copiou), só com o jogo na frente, quando você aperta o atalho ou copia com a tela Avaliar aberta | Avaliar o item copiado |
| Arquivos `.zip` e `.build` dos últimos dois dias na sua pasta de downloads, só com a tela Seguir build aberta, na hora de adicionar uma build | Achar sozinho a build que você baixou |
| O arquivo ou o código de build que você escolher na tela Seguir build | Comparar com a sua build e montar os passos |
| Uma cópia de cada build sua por ato, guardada na pasta de dados do programa | Mostrar a evolução da build de um ato para o outro |

Dos downloads, o programa olha só arquivos pequenos (até 5 MB) desses dois tipos, e descarta na hora os que não forem
uma build. Nada é extraído, alterado nem enviado.

A área de transferência é lida uma vez a cada toque no atalho e, com a tela Avaliar aberta, uma vez a cada cópia feita
com o jogo na frente. O que você copia em outros programas não é lido. O que não for um item do jogo é
descartado na hora, e o texto não é gravado nem enviado. As duas formas podem ser desligadas em Ajustes.

Do `Client.txt` o programa usa só as linhas de nível, área, morte e abertura/fechamento do jogo. As linhas de
conversa (chat) são ignoradas e não são copiadas. Com a atualização
automática desligada, o arquivo `Settings.xml` do Path of Building 2, que guarda o login da sua conta, não é aberto.

## Se você ligar a atualização automática

- O programa lê, no `Settings.xml` do Path of Building 2, os três campos do login que você fez lá (o acesso, a renovação
  e a validade). Nada mais desse arquivo é usado.
- Com esse login, pede ao site do Path of Exile a lista dos seus personagens e os dados do personagem acompanhado
  (itens, skills, passivas e nível). Na primeira vez, também os dos outros personagens da mesma liga.
- Quando o acesso vence, o programa o renova no site do Path of Exile e grava os três campos novos no mesmo arquivo,
  para o Path of Building 2 continuar ligado à conta.
- O login não é mostrado, não vai para o registro de erros e não é copiado para outro arquivo do programa.
- Para parar, desligue a opção. Para cortar o acesso de vez, remova a autorização do Path of Building nas configurações
  da sua conta, no site do Path of Exile.

## O que o programa guarda

Na pasta `%LOCALAPPDATA%\UpaBuild` (ou `meus-dados`, na versão portátil): as passivas e os bônus de campanha que você marcou, o progresso na campanha (nome do personagem, nível, áreas, tempo, mortes e passos marcados), as opções da janelinha do modo campanha, o orçamento
digitado, imagens e textos já baixados, a lista "Pra vender", as melhorias que você marcou como feitas, a skill escolhida para medir o dano, as builds que você guardou para seguir, quem segue cada uma e os passos que marcou, as builds que você cria (com as suas anotações) e uma cópia de cada build sua por ato, para a evolução, a tecla do atalho, o tema, se você quer o aviso de versão nova, o registro das atualizações (versões e datas) e o instalador da versão nova até ser usado, e um registro de erros (`painel.log`). As tentativas de craft que você anota ficam guardadas na janela do programa, também no seu computador. Com a
atualização automática ligada, também o nome do personagem acompanhado e as builds importadas. Nada disso sai do seu computador.
Para apagar tudo, remova essa pasta.

## O que sai do seu computador

Para funcionar, o programa faz pedidos pela internet a serviços de terceiros, a partir do seu computador:

| Serviço | O que é enviado | Para quê |
|---|---|---|
| github.com (raw.githubusercontent.com) | Nome da liga | Baixar o arquivo de preços, que o repositório do UpaBuild monta de hora em hora com os dados do poe.ninja: cotação das moedas e preços de únicos e de itens que se trocam (runas, essências, gemas, tabuletas e outros). A lista vem inteira e a comparação é feita no seu computador: ninguém fica sabendo qual item você avaliou |
| poe2db.tw | Nomes de itens e de gemas da sua build, da build que você segue e dos itens que você avaliar, e das runas e emoções líquidas sugeridas | Imagens e textos no idioma escolhido (português ou espanhol; em inglês, só a descrição das gemas), e as figuras dos passos do modo campanha |
| pathofexile.com | A busca montada (filtros de item), só quando você clica num botão de busca | Abrir o trade oficial no seu navegador |
| beta.craftofexile.com | O item que você está avaliando (nome, base, nível e mods), o craft e os presságios escolhidos, só quando você clica em Simular | Abrir o simulador de craft no seu navegador com o item pronto |
| api.pathofexile.com e pathofexile.com | O login feito no PoB2 e o nome do personagem, **só com a atualização automática ligada** | Ler os seus personagens e renovar o acesso |
| mobalytics.gg e poe.ninja (páginas de builds) | Nada além do acesso à página, quando você clica no botão | Abrir no seu navegador para você escolher uma build. O programa não lê essas páginas |
| pobb.in, maxroll.gg, pob.codes e poe2db.tw (builds por link) | O código da build que está no link, só quando você cola um link em Seguir build | Baixar a build para montar o passo a passo |
| api.github.com | Nada além do pedido, que leva a versão do UpaBuild em uso. Ao abrir o programa e a cada 6 horas com ele aberto, e quando você clica em Procurar agora. Dá para desligar em Ajustes | Saber se saiu versão nova do UpaBuild |
| github.com (e githubusercontent.com, onde ele guarda os arquivos) | Nada além do pedido, só quando você clica em Atualizar | Baixar o instalador da versão nova. O arquivo só é usado se for idêntico ao publicado |
| github.com | Nada além do acesso à página, quando você clica no link | Baixar o Path of Building 2 ou o UpaBuild |

Como em qualquer acesso à internet, esses serviços veem o seu endereço IP e seguem as políticas de privacidade
deles. O nome do seu personagem e o login não são enviados a nenhum deles, fora o próprio site do Path of Exile, e só
com a atualização automática ligada.

## Seus direitos

Como o autor não trata dados pessoais seus, não há dados a consultar, corrigir ou apagar com ele. Os dados ficam
com você, no seu computador, e você os apaga quando quiser.

## Contato

Dúvidas sobre este texto: abra uma questão (issue) no repositório do projeto no GitHub.
