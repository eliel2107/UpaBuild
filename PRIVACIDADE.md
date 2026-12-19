# Privacidade

Última atualização: 19/12/2026.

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
| `Client.txt` do jogo | Mostrar nível, áreas visitadas e mortes da sessão |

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

Na pasta `%LOCALAPPDATA%\UpaBuild` (ou `meus-dados`, na versão portátil): as passivas e os bônus de campanha que você marcou, o orçamento
digitado, imagens e textos já baixados, e um registro de erros (`painel.log`). Com a
atualização automática ligada, também o nome do personagem acompanhado e as builds importadas. Nada disso sai do seu computador.
Para apagar tudo, remova essa pasta.

## O que sai do seu computador

Para funcionar, o programa faz pedidos pela internet a serviços de terceiros, a partir do seu computador:

| Serviço | O que é enviado | Para quê |
|---|---|---|
| poe.ninja | Nome da liga | Cotação das moedas |
| poe2db.tw | Nomes de itens e de gemas da sua build | Imagens e textos em português |
| pathofexile.com | A busca montada (filtros de item), só quando você clica num botão de busca | Abrir o trade oficial no seu navegador |
| api.pathofexile.com e pathofexile.com | O login feito no PoB2 e o nome do personagem, **só com a atualização automática ligada** | Ler os seus personagens e renovar o acesso |
| github.com | Nada além do acesso à página, quando você clica no link | Baixar o Path of Building 2 |

Como em qualquer acesso à internet, esses serviços veem o seu endereço IP e seguem as políticas de privacidade
deles. O nome do seu personagem e o login não são enviados a nenhum deles, fora o próprio site do Path of Exile, e só
com a atualização automática ligada.

## Seus direitos

Como o autor não trata dados pessoais seus, não há dados a consultar, corrigir ou apagar com ele. Os dados ficam
com você, no seu computador, e você os apaga quando quiser.

## Contato

Dúvidas sobre este texto: abra uma questão (issue) no repositório do projeto no GitHub.
