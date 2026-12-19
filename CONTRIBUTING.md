# Como contribuir

Obrigado pelo interesse no UpaBuild. Toda ajuda é bem-vinda: avisar de um erro, dar uma ideia ou mandar código.

## Achei um erro ou tenho uma ideia

Abra uma [Issue](https://github.com/eliel2107/UpaBuild/issues/new/choose) e escolha o formulário:

- **Achei um erro**: conte o que você fez, o que esperava e o que aconteceu. A versão aparece em "Sobre e privacidade".
- **Tenho uma ideia**: conte o problema que ela resolve para você, mais do que a solução.

Antes, veja se já não existe uma Issue igual. **Nunca cole nas Issues** o conteúdo do `Settings.xml` do Path of
Building 2 nem o `painel.log` inteiro sem olhar: eles podem ter dados da sua conta. Em imagens de tela, cubra o nome
do personagem se não quiser que apareça.

## Quero mandar código

1. Para mudança grande, abra uma Issue antes e combine a ideia. Evita trabalho perdido.
2. Faça um fork, crie um ramo e prepare o ambiente como está em [Desenvolver](README.md#desenvolver).
3. Mude uma coisa por Pull Request. Como o projeto é organizado está em [docs/ARQUITETURA.md](docs/ARQUITETURA.md).
4. Antes de enviar, rode:

   ```powershell
   backend\.venv\Scripts\python -m ruff check backend --config backend\ruff.toml
   cd backend; .venv\Scripts\python -m pytest; cd ..
   cd frontend; npm run build; cd ..
   ```

5. Abra o Pull Request para o ramo `main` e preencha o modelo. Os mesmos testes rodam sozinhos no GitHub, e a mudança
   só entra depois de revisada e aprovada.

## Regras que não se negociam

Elas protegem a conta de quem usa. Pull Request que quebre uma delas não é aceito.

- **Só arquivos e links.** Nada de ler a memória do jogo, injetar código ou automatizar teclas e cliques.
- **O programa não consulta o trade.** Ele só monta o link; quem abre é o jogador.
- **Nada sai do computador** além do que a [política de privacidade](PRIVACIDADE.md) lista. Sem telemetria, sem
  estatística de uso, sem servidor próprio. Mudança que mande dado novo para fora ou leia arquivo novo precisa
  atualizar `PRIVACIDADE.md` no mesmo Pull Request.
- **O login da conta** só é usado por `backend/app/conta.py`, com a atualização automática ligada pelo jogador. Ele
  nunca aparece em tela, registro, erro, teste ou arquivo do programa. `POESESSID` não é usado.
- **Nada pessoal no repositório**: nem login, nem builds, nem nome de personagem, nem caminho do seu computador. Os
  testes usam dados inventados.
- **O servidor só atende este computador** (`so_este_computador` em `main.py`).
- **Aviso de não afiliação à GGG** e avisos de licença de terceiros ([AVISOS.md](AVISOS.md)) continuam visíveis.

## Estilo

- Tudo em português do Brasil: tela, nomes no código, comentários e mensagens de commit.
- Comentário explica o porquê, sem nome de pessoas.
- Mensagem de commit curta, dizendo o que mudou. Sem linhas de coautoria nem de ferramentas ("Co-Authored-By",
  "Generated with" e parecidas).
- Recurso novo vem com teste, quando der, e com o `README.md` e o `CHANGELOG.md` atualizados.
- A tela segue o que já existe: cores e medidas pelos tokens no topo de `frontend/src/estilo.css`, uma só cor de
  destaque, animação parada quando a janela perde o foco.

## Licença

Ao contribuir, você concorda que a sua contribuição entra sob a mesma [licença MIT](LICENSE) do projeto e declara que
tem o direito de enviá-la.
