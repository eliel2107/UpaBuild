import type { Economia, Log } from "./tipos";
import { classe, dataHora, duracao, hora, num, preco } from "./formato";
import { Arte, corDoGanho, pctComSinal } from "./base";

import { tr } from "./idioma";
export function TelaSessao({ log, economia }: { log: Log; economia: Economia | null }) {
  return <section className="grade"><Sessao log={log} /><Moedas economia={economia} /></section>;
}

function Sessao({ log }: { log: Log }) {
  const s = log.sessao, p = log.personagem;
  if (!log.encontrado) return <div className="bloco"><h1 className="titulo">{tr("Sem log do jogo")}</h1><p className="sub">{tr("Não achei o Client.txt em")} <span className="mono">{log.caminho}</span>.</p></div>;
  const total = s.visitas.reduce((n, v) => n + v.segundos, 0);
  const parado = s.visitas.filter((v) => v.cidade).reduce((n, v) => n + v.segundos, 0);
  return (
    <div className="bloco">
      <h1 className="titulo">{duracao(s.segundos)} {tr("de jogo")}</h1>
      <p className="sub">
        {s.encerrada ? tr("Sessão encerrada, das {0} às {1}.", hora(s.inicio), hora(s.ultima_linha)) : tr("Desde {0}.", dataHora(s.inicio))}
        {p && tr(" {0}, {1}, nível {2}.", p.nome, classe(p.classe), p.nivel)}
        {s.area_atual && tr(" {0}: {1}, monstros nível {2}.", s.encerrada ? tr("Última área") : tr("Agora em"), s.area_atual.nome, s.area_atual.nivel_area)}
      </p>
      <dl className="placar">
        <div><dt>{tr("Níveis")}</dt><dd className={s.niveis_ganhos ? "sit-ok" : undefined}>+{s.niveis_ganhos}</dd></div>
        <div><dt>{tr("Mortes")}</dt><dd>{s.mortes}</dd></div>
        <div><dt>{tr("Áreas")}</dt><dd>{s.total_visitas}</dd></div>
        {total > 0 && <div><dt>{tr("Na cidade ou esconderijo")}</dt><dd>{num((100 * parado) / total)}%</dd></div>}
      </dl>
      {s.visitas.length > 0 && <>
        <div className="linha-do-tempo" role="img" aria-label={tr("Tempo em cada uma das últimas {0} áreas", s.visitas.length)}>
          {s.visitas.map((v, i) => <i key={v.inicio + i} className={v.cidade ? undefined : "mapa-jogado"} style={{ flex: Math.max(1, v.segundos) }} title={`${v.nome}, ${duracao(v.segundos)}`} />)}
        </div>
        <p className="regra">{tr("Últimas")} {s.visitas.length} {tr("áreas,")} {duracao(total)} {tr("no total: em cor, onde você jogou; em cinza, cidade e esconderijo.")}</p>
        <div className="rolagem" style={{ marginTop: 14 }}>
          <table>
            <thead><tr><th scope="col">{tr("Área")}</th><th scope="col">{tr("Nível")}</th><th scope="col">{tr("Entrou")}</th><th scope="col">{tr("Ficou")}</th></tr></thead>
            <tbody>
              {[...s.visitas].reverse().filter((v) => !v.cidade).slice(0, 15).map((v, i) => (
                <tr key={v.inicio + i}><th scope="row">{v.nome}</th><td>{v.nivel_area}</td><td>{hora(v.inicio)}</td><td>{duracao(v.segundos)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </>}
    </div>
  );
}

function Moedas({ economia }: { economia: Economia | null }) {
  return (
    <div className="bloco">
      <h2>{tr("Moedas")}</h2>
      {!economia ? <div className="esqueleto" style={{ height: 240, marginTop: 14 }} />
        : economia.moedas.length === 0 ? <p className="sub">{tr("Sem dado:")} {economia.erro ?? tr("o poe.ninja não devolveu preços")}.</p>
        : <>
          <p className="sub">{tr("As")} {economia.moedas.length} {tr("mais negociadas na liga, pelo poe.ninja em")} {dataHora(economia.atualizado_em)}.{economia.erro ? tr(" {0}; mostrando o último valor guardado.", economia.erro) : ""}</p>
          <div className="rolagem" style={{ marginTop: 10 }}>
            <table>
              <thead><tr><th scope="col">{tr("Moeda")}</th><th scope="col">Exalted</th><th scope="col">{tr("7 dias")}</th></tr></thead>
              <tbody>
                {economia.moedas.map((m) => (
                  <tr key={m.id}>
                    <th scope="row"><span className="moeda">{m.imagem && <Arte src={m.imagem} />}{m.nome}</span></th>
                    <td>{preco(m.em_exalted)}</td>
                    <td className={m.variacao_7d == null ? "sit-neutra" : corDoGanho(m.variacao_7d)}>{m.variacao_7d == null ? "—" : pctComSinal(m.variacao_7d)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>}
    </div>
  );
}
