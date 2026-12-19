# Privacidade

Última atualização: 19/12/2026.

Este texto explica, de forma direta, o que o UpaBuild faz com dados. Ele foi escrito pensando na Lei Geral de
Proteção de Dados (LGPD, Lei 13.709/2018).

## Resumo

- O UpaBuild roda inteiro no seu computador. Não tem cadastro, conta, servidor próprio, anúncios nem telemetria.
- **O autor não coleta, não recebe e não guarda nenhum dado seu.** Não há para onde o programa mandar.
- O programa não pede e não lê a senha nem o login da sua conta do Path of Exile.

## O que o programa lê no seu computador

| O quê | Para quê |
|---|---|
| Builds salvas do Path of Building 2 (`.xml`) | Calcular e mostrar a sua build |
| `Client.txt` do jogo | Mostrar nível, áreas visitadas e mortes da sessão |

Do `Client.txt` o programa usa só as linhas de nível, área, morte e abertura/fechamento do jogo. As linhas de
conversa (chat) são ignoradas e não são copiadas. O arquivo `Settings.xml` do Path of Building 2, que guarda o login
da sua conta, nunca é aberto.

## O que o programa guarda

Na pasta `%LOCALAPPDATA%\UpaBuild` (ou `meus-dados`, na versão portátil): as passivas que você marcou, o orçamento
digitado, imagens e textos já baixados, e um registro de erros (`painel.log`). Nada disso sai do seu computador.
Para apagar tudo, remova essa pasta.

## O que sai do seu computador

Para funcionar, o programa faz pedidos pela internet a serviços de terceiros, a partir do seu computador:

| Serviço | O que é enviado | Para quê |
|---|---|---|
| poe.ninja | Nome da liga | Cotação das moedas |
| poe2db.tw | Nomes de itens e de gemas da sua build | Imagens e textos em português |
| pathofexile.com | A busca montada (filtros de item), só quando você clica num botão de busca | Abrir o trade oficial no seu navegador |
| github.com | Nada além do acesso à página, quando você clica no link | Baixar o Path of Building 2 |

Como em qualquer acesso à internet, esses serviços veem o seu endereço IP e seguem as políticas de privacidade
deles. O nome do seu personagem e o da sua conta não são enviados a nenhum deles pelo programa.

## Seus direitos

Como o autor não trata dados pessoais seus, não há dados a consultar, corrigir ou apagar com ele. Os dados ficam
com você, no seu computador, e você os apaga quando quiser.

## Contato

Dúvidas sobre este texto: abra uma questão (issue) no repositório do projeto no GitHub.
