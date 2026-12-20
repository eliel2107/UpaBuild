import { useRef, useState } from "react";
import type { Economia, Item, Painel, Slot } from "./tipos";
import { num } from "./formato";
import { ArteDaPeca, Ganho, LinkTrade, MEDIDAS, RARIDADE, RARIDADE_NOME, comArtigo, corDoGanho, medida, nomeDoItem, pctComSinal, type Motor } from "./base";
import { CampoDeOrcamento, ItemRecomendado, useSlotEscolhido, type Escolha } from "./busca";
import { SimularNaPeca } from "./Simulacao";
import { Melhorar } from "./Melhorar";
import { LUGARES } from "./lugares";

import { tr } from "./idioma";
const ROMANO = ["", "I", "II", "III"];

/** Uma peça aberta: do set I, com nota e medidas, ou de outro set de armas, só com o item. */
interface Peca { slot: string; rotulo: string; item: Item | null; doSet?: number; avaliada?: Slot }

interface Dados { painel: Painel; motor: Motor | null; economia: Economia | null; versao: string; pedida: string | null }

/** Duas formas de melhorar o equipamento: trocar a peça ou pôr algo na que já está em uso. */
export function TelaEquipamento(dados: Dados) {
  const [parte, setParte] = useState<"trocar" | "melhorar">(() => (!dados.pedida && localStorage.getItem("equipamento") === "melhorar" ? "melhorar" : "trocar"));
  const [pedida, setPedida] = useState(dados.pedida);
  const mudar = (p: "trocar" | "melhorar") => { setParte(p); localStorage.setItem("equipamento", p); };
  return (
    <>
      <div className="segmentos partes" role="group" aria-label={tr("O que fazer com as peças")}>
        <button aria-pressed={parte === "trocar"} onClick={() => mudar("trocar")}>{tr("Trocar peça")}</button>
        <button aria-pressed={parte === "melhorar"} onClick={() => mudar("melhorar")}>{tr("Melhorar o que uso")}</button>
      </div>
      {parte === "trocar" ? <TrocarPeca {...dados} pedida={pedida} />
        : <Melhorar painel={dados.painel} motor={dados.motor} versao={dados.versao} verTroca={(s) => { setPedida(s); mudar("trocar"); }} />}
    </>
  );
}

function TrocarPeca({ painel, motor, economia, versao, pedida }: Dados) {
  const escolha = useSlotEscolhido(painel, motor, versao);
  const sets = painel.sets_de_armas ?? [];
  const [setArmas, setSetArmas] = useState(1);
  const [clicada, setClicada] = useState<string | null>(pedida);
  const ficha = useRef<HTMLDivElement>(null);
  // A peça aberta é a clicada; sem clique, a que mais rende na troca
  const slot = clicada ?? (escolha.medindo ? null : escolha.slot?.slot ?? painel.slots[0]?.slot ?? null);
  const pecaDe = (s: string): Peca | null => {
    const avaliada = painel.slots.find((x) => x.slot === s);
    if (avaliada) return { slot: s, rotulo: avaliada.rotulo, item: avaliada.item, avaliada };
    for (const st of sets) {
      const p = st.pecas.find((x) => x.slot === s);
      if (p) return { ...p, doSet: st.set };
    }
    return null;
  };
  const noLugar = (s: string): Peca | null => {
    if (setArmas === 1 || !s.startsWith("Weapon")) return pecaDe(s);
    const p = sets.find((x) => x.set === setArmas)?.pecas[s === "Weapon 1" ? 0 : 1];
    return p ? { ...p, doSet: setArmas } : null;
  };
  const abrir = (s: string) => {
    setClicada(s);
    // em tela estreita a ficha fica embaixo do boneco: leva até ela
    requestAnimationFrame(() => { const r = ficha.current?.getBoundingClientRect(); if (r && (r.top < 0 || r.top > innerHeight * 0.6)) ficha.current!.scrollIntoView({ block: "start", behavior: "smooth" }); });
  };
  const trocarSet = (n: number) => {
    setSetArmas(n);
    setClicada(n === 1 ? "Weapon 1" : sets.find((x) => x.set === n)?.pecas[0]?.slot ?? null);
  };
  const aberta = slot ? pecaDe(slot) : null;
  const b = painel.build!;
  return (
    <>
      <section className="grade equipamento">
        <div className="coluna">
          <div className="bloco">
            <header>
              <h2>{tr("Equipamento")}</h2>
              {sets.length > 0 && (
                <div className="segmentos" role="group" aria-label={tr("Set de armas")}>
                  {[1, ...sets.map((x) => x.set)].map((n) => <button key={n} aria-pressed={setArmas === n} aria-label={tr("Set {0}", ROMANO[n])} onClick={() => trocarSet(n)}>{ROMANO[n]}</button>)}
                </div>
              )}
            </header>
            <div className="boneco">
              {LUGARES.map((l) => {
                const p = noLugar(l.slot), item = p?.item ?? null;
                return (
                  <button key={l.slot} className={"vaga " + (item ? RARIDADE[item.raridade] ?? "normal" : "")} style={{ gridArea: l.area }} disabled={!p}
                    aria-pressed={!!p && p.slot === slot} aria-label={`${p?.rotulo ?? l.curto}: ${item ? nomeDoItem(item) : tr("vazio")}`} onClick={() => p && abrir(p.slot)}>
                    {item ? <ArteDaPeca build={b.arquivo} versao={b.modificado} slot={p!.slot} alternativa={item.base_pt ?? item.base} /> : l.curto}
                    {!escolha.medindo && p?.avaliada && escolha.slot?.slot === p.slot && <em>{escolha.ganho ? tr("trocar") : tr("fraca")}</em>}
                  </button>
                );
              })}
            </div>
            <p className="regra" style={{ marginTop: 14 }}>{tr("Clique numa peça para ver o que procurar no lugar dela ou simular um item que você achou.")}</p>
          </div>
          <div className="bloco"><CampoDeOrcamento economia={economia} /></div>
        </div>
        <div className="bloco" ref={ficha}>
          {aberta ? <Ficha key={aberta.slot} peca={aberta} painel={painel} motor={motor} escolha={escolha} />
            : <div className="esqueleto" style={{ height: 420 }} aria-busy="true" aria-label={tr("Medindo qual peça trocar primeiro")} />}
        </div>
      </section>
      <PorOndeComecar painel={painel} motor={motor} escolha={escolha} aberta={slot} abrir={abrir} />
    </>
  );
}

function Ficha({ peca, painel, motor, escolha }: { peca: Peca; painel: Painel; motor: Motor | null; escolha: Escolha }) {
  const { item, avaliada, doSet } = peca, build = painel.build!.arquivo;
  const ganho = escolha.ganhos?.[peca.slot], mede = ganho && ganho.soma > 0;
  const comMotor = motor?.disponivel === true;
  const valor = avaliada && motor?.valor?.[peca.slot];
  const daHoje = valor ? MEDIDAS.filter((m) => m.chave !== "TotalEHP" && valor[m.chave]).map((m) => `${medida(valor[m.chave], m.tipo, true)} ${m.nome.toLowerCase()}`) : [];
  const oQueTem = (
    <div>
      <h3>{tr("O que você usa")}</h3>
      {!item ? <p className="vazio">{tr("Nada equipado.")}</p> : (
        <ul className="mods">
          {item.implicitos.map((m, i) => <li key={"i" + i}><span>{m}</span><span>{tr("implícito")}</span></li>)}
          {(avaliada?.mods ?? item.mods.map((texto) => ({ texto, tier: null, total_tiers: null }))).map((m, i) => (
            <li key={i}><span>{m.texto}</span>{m.tier && <span>{tr("tier")} {m.tier} {tr("de")} {m.total_tiers}</span>}</li>
          ))}
        </ul>
      )}
      {avaliada?.nota != null && <p className="regra">{tr("Nota")} {num(avaliada.nota)} {tr("de 100: quão perto cada mod está do melhor tier que cabe no seu nível. Tier 1 é o melhor.")}</p>}
      {daHoje.length > 0 && <p className="regra">{tr("Hoje ela te dá:")} {daHoje.join(", ")}.</p>}
    </div>
  );
  const procurar = (
    <div className="par">
      {oQueTem}
      <div>
        {comMotor ? <ItemRecomendado build={build} slot={peca.slot} rotulo={peca.rotulo} /> : <>
          <h3>{tr("O que procurar")}</h3>
          {avaliada?.busca.url ? <>
            <ul className="mods">{avaliada.busca.filtros.map((f) => <li key={f.id_trade}><span>{f.rotulo}</span><span>≥ {f.minimo}</span></li>)}</ul>
            <div className="acoes"><LinkTrade className="botao solido" href={avaliada.busca.url}>{tr("Buscar no trade ↗")}</LinkTrade></div>
          </> : <p className="vazio">{avaliada?.busca.observacao ?? tr("A busca precisa do motor do PoB2.")}</p>}
          {motor && <p className="regra">{tr("Motor do PoB2 desligado:")} {motor.motivo}.</p>}
        </>}
      </div>
    </div>
  );
  return (
    <div className={item ? RARIDADE[item.raridade] ?? "normal" : undefined}>
      <h1 className="titulo">{peca.rotulo}</h1>
      <p className="porque">
        {item ? <><span className="nome-do-item">{nomeDoItem(item)}</span>{(item.base_pt ?? item.base) !== nomeDoItem(item) && `, ${item.base_pt ?? item.base}`}. </> : tr("Nada equipado aqui. ")}
        {mede && <>{tr("O item recomendado dá")} <Ganho dano={ganho.dano} vida={ganho.vida} />.</>}
      </p>
      {item && (item.nome_pt || item.base_pt) && <p className="regra">{RARIDADE_NOME[item.raridade] ?? item.raridade}{tr(". No jogo em inglês:")} {item.nome}{item.nome !== item.base && `, ${item.base}`}</p>}
      {doSet && <p className="cuidado">{tr("Peça do set")} {ROMANO[doSet]}{tr(". Os números do painel são do set I; aqui a conta é com este set na mão.")}</p>}
      {comMotor && !doSet
        ? <SimularNaPeca build={build} slot={peca.slot} vazia={procurar} outra={comArtigo} />
        : procurar}
    </div>
  );
}

function PorOndeComecar({ painel, motor, escolha, aberta, abrir }: { painel: Painel; motor: Motor | null; escolha: Escolha; aberta: string | null; abrir: (s: string) => void }) {
  const { ganhos } = escolha, comMotor = motor?.disponivel !== false;
  const g = (s: Slot) => ganhos?.[s.slot].soma ?? -Infinity;
  // Só reordena quando todas as peças estão medidas, para as linhas não pularem; até lá vale a ordem da nota
  const emOrdem = ganhos ? [...painel.slots].sort((a, b) => (g(a) === g(b) ? 0 : g(b) - g(a))) : painel.slots;
  return (
    <section className="bloco">
      <h2>{tr("Qual peça trocar primeiro")}</h2>
      <div className="rolagem" style={{ marginTop: 10 }}>
        <table className="troca-de-peca">
          <thead><tr><th scope="col">{tr("Peça")}</th>{comMotor && <><th scope="col">{tr("Dano")}</th><th scope="col">{tr("Vida efetiva")}</th></>}<th scope="col">{tr("Nota")}</th></tr></thead>
          <tbody>
            {emOrdem.map((s) => {
              const v = ganhos?.[s.slot], mediu = v && v.soma > -Infinity;
              return (
                <tr key={s.slot} className={aberta === s.slot ? "ativa" : undefined} onClick={() => abrir(s.slot)}>
                  <th scope="row"><button>{s.rotulo}</button><small>{s.item ? nomeDoItem(s.item) : tr("vazio")}</small></th>
                  {comMotor && (["dano", "vida"] as const).map((k) => <td key={k} className={mediu ? corDoGanho(v[k]) : "sit-neutra"}>{mediu ? pctComSinal(v[k]) : ganhos ? tr("sem ganho") : "…"}</td>)}
                  <td>{s.nota === null ? <span className="sit-neutra">{s.item?.raridade === "UNIQUE" ? tr("único") : "—"}</span> : num(s.nota)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="regra" style={{ marginTop: 12 }}>
        {comMotor ? tr("Ganho do item recomendado contra a peça de hoje, medido no PoB2{0}. ", painel.build!.skill_principal ? tr(" pela skill {0}", painel.build!.skill_principal) : "") : tr("Motor do PoB2 desligado: {0}. ", motor?.motivo)}
        {tr("A nota, de 0 a 100, é só a qualidade dos mods. Imagens e nomes: poe2db.tw. Nome de item raro é sorteado pelo jogo e fica em inglês.")}
      </p>
    </section>
  );
}
