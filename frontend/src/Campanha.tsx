import { Fragment, useState } from "react";
import type { Painel, Recompensa } from "./tipos";
import { num } from "./formato";
import { enviar } from "./base";
import { tr } from "./idioma";

export const NOME_DO_ATO = (ato: number) => (ato === 7 ? tr("Depois da campanha") : tr("Ato {0}", ato));

/** Quanto o bônus ainda soma nas resistências até o limite. 0 = não é de resistência; -1 = só daria resistência que já está no limite. */
export function rendeDeRes(o: Recompensa["opcoes"][number], stats: Record<string, number>, cap: number): number {
  const res = Object.entries(o.res);
  if (res.length === 0) return 0;
  return res.reduce((soma, [stat, v]) => soma + Math.max(0, Math.min(v, cap - (stats[stat] ?? 0))), 0) || -1;
}

/** O que falta pegar e já dá, com a melhor opção de cada um: primeiro as resistências que faltam, por último as que já estão no limite. */
export function faltamPegar(painel: Painel): { r: Recompensa; texto: string; rende: number }[] {
  return painel.campanha.recompensas.filter((r) => r.marcada === null && r.ao_alcance && r.ato !== 7)
    .map((r) => {
      const [melhor] = r.opcoes.map((o) => ({ texto: o.texto, rende: rendeDeRes(o, painel.build!.stats, painel.cap_resistencia) }))
        .sort((a, b) => b.rende - a.rende);
      return { r, ...melhor };
    })
    .sort((a, b) => b.rende - a.rende);
}

/** Tela Personagem: marcar os bônus já pegos e ver onde e como pegar os outros. */
export function BonusDaCampanha({ painel, aoSalvar }: { painel: Painel; aoSalvar: () => void }) {
  const { editavel, recompensas } = painel.campanha;
  const b = painel.build!;
  const salvas = Object.fromEntries(recompensas.filter((r) => r.marcada !== null).map((r) => [r.id, r.marcada!]));
  const [marcas, setMarcas] = useState<Record<string, number>>(salvas);
  const [salvando, setSalvando] = useState(false);
  const [tudo, setTudo] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const jaSalvas = Object.keys(salvas).length;
  const visiveis = tudo ? recompensas : recompensas.filter((r) => !(r.id in salvas));
  const mudou = recompensas.some((r) => marcas[r.id] !== salvas[r.id]);
  const pegas = Object.keys(marcas).length;
  // resistência com a marcação da tela: o que a build tem, sem o que estava salvo, com o que está marcado agora
  const resistencia = (stat: string) => recompensas.reduce((v, r) =>
    v - (r.id in salvas ? r.opcoes[salvas[r.id]].res[stat] ?? 0 : 0) + (r.id in marcas ? r.opcoes[marcas[r.id]].res[stat] ?? 0 : 0),
  (b.stats[stat] ?? 0) + (b.stats[stat + "OverCap"] ?? 0));
  const marcar = (id: string, opcao: number | null) => setMarcas((m) => {
    const { [id]: _, ...resto } = m;
    return opcao === null ? resto : { ...resto, [id]: opcao };
  });
  async function salvar() {
    setSalvando(true); setErro(null);
    try { await enviar("/api/campanha", { build: b.arquivo, marcas }); aoSalvar(); }
    catch (e) { setErro(e instanceof Error ? e.message : tr("Não deu para salvar.")); }
    finally { setSalvando(false); }
  }
  return (
    <section className="bloco campanha" id="campanha">
      <header>
        <h2>{tr("Bônus permanentes da campanha")}</h2>
        {editavel && <span className="rotulo">{pegas} {tr("de")} {recompensas.length} {tr("marcados")}</span>}
      </header>
      {editavel ? (
        <div className="campanha-topo">
          <p>{tr("O site do jogo não informa estes bônus. Marque os que você já pegou até as resistências abaixo baterem com as da tela do personagem no jogo.")}</p>
          <p className="campanha-res" aria-live="polite">
            {RESISTENCIAS_DA_CAMPANHA.map(([stat, nome]) => <span key={stat}>{nome} <b>{num(Math.min(painel.cap_resistencia, resistencia(stat)))}%</b></span>)}
          </p>
          <button className="botao solido" disabled={!mudou || salvando} onClick={salvar}>
            {salvando ? tr("Refazendo os números…") : tr("Salvar e refazer os números")}
          </button>
          {erro && <p className="aviso" role="alert"><b>{tr("Não salvou.")}</b> {erro}</p>}
        </div>
      ) : (
        <p className="regra">{tr("Esta build é um arquivo do PoB2, que o UpaBuild não altera. Marque lá, em Configuration, Quest Rewards, e salve. Abaixo, onde fica cada bônus.")}</p>
      )}
      {[...new Set(visiveis.map((r) => r.ato))].map((ato) => (
        <Fragment key={ato}>
          <h3 className="secao-titulo">{NOME_DO_ATO(ato)}</h3>
          <ul>
            {visiveis.filter((r) => r.ato === ato).map((r) => {
              const pega = r.id in marcas;
              const texto = r.opcoes.map((o) => o.texto).join(" ou ");
              return (
                <li key={r.id} className={pega ? "pega" : ""}>
                  {editavel && r.opcoes.length === 1 && (
                    <input type="checkbox" id={"bonus-" + r.id} checked={pega} onChange={(e) => marcar(r.id, e.target.checked ? 0 : null)} />
                  )}
                  <div>
                    <label htmlFor={editavel ? "bonus-" + r.id : undefined}>{texto}</label>
                    {editavel && r.opcoes.length > 1 && (
                      <select id={"bonus-" + r.id} value={marcas[r.id] ?? ""} onChange={(e) => marcar(r.id, e.target.value === "" ? null : Number(e.target.value))}>
                        <option value="">{tr("Ainda não peguei")}</option>
                        {r.opcoes.map((o, i) => <option key={i} value={i}>{tr("Peguei:")} {o.texto}</option>)}
                      </select>
                    )}
                    {pega ? <small>{tr("✓ Já pego ·")} {r.area}</small>
                      : <small><b>{r.area}</b>{r.ao_alcance ? "" : tr(" · mais adiante, área de nível {0}", r.nivel)}. {r.como}</small>}
                  </div>
                </li>
              );
            })}
          </ul>
        </Fragment>
      ))}
      {jaSalvas > 0 && (
        <button className="botao" aria-expanded={tudo} onClick={() => setTudo(!tudo)}>
          {tudo ? tr("Recolher os já pegos") : tr("Mostrar os já pegos ({0})", jaSalvas)}
        </button>
      )}
    </section>
  );
}

export const RESISTENCIAS_DA_CAMPANHA = [["FireResist", tr("Fogo")], ["ColdResist", tr("Gelo")], ["LightningResist", tr("Raio")]] as const;
