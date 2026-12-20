import { useEffect, useState, type CSSProperties } from "react";
import type { Painel } from "./tipos";
import { num } from "./formato";
import { ArteDaPeca, RESISTENCIAS, corDoGanho, medida, nomeDoItem, type Motor } from "./base";

import { tr } from "./idioma";
interface Medida {
  chave: string; rotulo: string; valor: string; nota: string; situacao: string; cor: string;
  tipo?: "pct" | "vel" | "dec"; cheio?: number;
}

/** Faixa de medidas. Cada uma é um botão: abre as peças do equipamento e quanto cada uma dá daquela medida. */
export function Faixa({ painel, motor, verEquipamento }: { painel: Painel; motor: Motor | null; verEquipamento: () => void }) {
  const b = painel.build!, s = b.stats, cap = painel.cap_resistencia;
  const livre = s.SpiritUnreserved ?? 0;
  const [aberta, setAberta] = useState<string | null>(null);
  useEffect(() => setAberta(null), [b.arquivo]);

  const medidas: Medida[] = [
    ...RESISTENCIAS.map((r): Medida => {
      const v = s[r.stat] ?? 0, caos = r.stat === "ChaosResist", ok = v >= cap;
      return {
        chave: r.stat, rotulo: r.nome, valor: `${num(v)}%`, tipo: "pct", cor: r.cor, cheio: Math.max(0, Math.min(100, (100 * v) / cap)),
        nota: ok ? tr("✓ No limite") : caos ? tr("Faltam {0} (opcional)", num(cap - v)) : tr("✕ Faltam {0}", num(cap - v)),
        situacao: ok ? "sit-ok" : caos ? "sit-neutra" : cap - v >= 30 ? "sit-erro" : "sit-atencao",
      };
    }),
    { chave: "Life", rotulo: tr("Vida"), valor: "Life" in s ? num(s.Life) : tr("sem dado"), cor: "var(--erro)", nota: tr("{0} de regeneração", num(s.LifeRegenRecovery ?? 0)), situacao: "sit-neutra" },
    (s.EnergyShield ?? 0) > (s.Armour ?? 0)
      ? { chave: "EnergyShield", rotulo: tr("Escudo"), valor: num(s.EnergyShield), cor: "var(--gelo)", nota: tr("Evasão {0}", num(s.Evasion ?? 0)), situacao: "sit-neutra" }
      : { chave: "Armour", rotulo: tr("Armadura"), valor: num(s.Armour ?? 0), cor: "var(--texto-2)", situacao: "sit-neutra",
          nota: tr("Evasão {0}{1}", num(s.Evasion ?? 0), s.EnergyShield ? tr(", escudo {0}", num(s.EnergyShield)) : "") },
    { chave: "Spirit", rotulo: tr("Espírito"), valor: num(livre), cor: "var(--caos)", nota: livre < 0 ? tr("✕ Passou dos {0}", num(s.Spirit ?? 0)) : tr("livres de {0}", num(s.Spirit ?? 0)), situacao: livre < 0 ? "sit-erro" : "sit-neutra" },
    { chave: "CombinedDPS", rotulo: tr("Dano/s"), valor: num(s.CombinedDPS ?? s.TotalDPS ?? 0), tipo: "dec", cor: "var(--brasa)", nota: b.skill_principal ?? tr("skill principal"), situacao: "sit-neutra" },
  ];
  const m = medidas.find((x) => x.chave === aberta);
  // Quanto cada peça dá da medida aberta: a build calculada pelo PoB2 com e sem a peça
  const pecas = m ? painel.slots.filter((p) => p.item).map((p) => ({ p, v: motor?.valor?.[p.slot]?.[m.chave] ?? 0 })).sort((x, y) => y.v - x.v) : [];
  const maior = Math.max(1, ...pecas.map((x) => Math.abs(x.v)));

  return (
    <>
      <section className="faixa" aria-label={tr("Medidas da build")}>
        {medidas.map((x) => (
          <button key={x.chave} className={"medida" + (aberta === x.chave ? " aberta" : "")} style={{ "--cor": x.cor } as CSSProperties}
            aria-expanded={aberta === x.chave} title={tr("Ver de quais peças vem")} onClick={() => setAberta(aberta === x.chave ? null : x.chave)}>
            <span className="rotulo">{x.rotulo}</span>
            <span className="valor">{x.valor}</span>
            {x.cheio !== undefined && <span className="trilho" aria-hidden="true"><i style={{ width: `${x.cheio}%` }} /></span>}
            <small className={x.situacao}>{x.nota}</small>
          </button>
        ))}
      </section>
      {m && (
        <section className="bloco pecas-da-medida" style={{ "--cor": m.cor } as CSSProperties}>
          <header>
            <h2>{tr("De onde vem:")} {m.rotulo.toLowerCase()}</h2>
            <span className="rotulo">
              {!motor ? tr("medindo com o PoB2…") : motor.disponivel ? tr("{0} das peças", medida(pecas.reduce((n, x) => n + x.v, 0), m.tipo, true)) : tr("motor do PoB2 desligado")}
            </span>
          </header>
          {motor?.disponivel === false ? <p className="vazio">{tr("Sem o motor do PoB2 não dá para medir peça por peça:")} {motor.motivo}.</p> : (
            <ul>
              {pecas.map(({ p, v }) => {
                const nada = Math.abs(v) < 0.005;
                return (
                  <li key={p.slot} className={nada ? "nada" : undefined}>
                    <span className="arte"><ArteDaPeca build={b.arquivo} versao={b.modificado} slot={p.slot} /></span>
                    <span className="quem"><b>{p.rotulo}</b><small>{nomeDoItem(p.item!)}</small></span>
                    <span className={"mono " + corDoGanho(v)}>{!motor ? "…" : nada ? tr("não dá") : medida(v, m.tipo, true)}</span>
                    <span className="trilho" aria-hidden="true"><i style={{ width: `${(Math.abs(v) / maior) * 100}%` }} /></span>
                  </li>
                );
              })}
            </ul>
          )}
          <footer>
            <p className="regra">{tr("Quanto a build perde se você tirar cada peça. O resto vem da árvore, dos atributos e da campanha. O que passa do limite não aparece aqui.")}</p>
            <button className="botao" onClick={verEquipamento}>{tr("Ver o equipamento")}</button>
          </footer>
        </section>
      )}
    </>
  );
}
