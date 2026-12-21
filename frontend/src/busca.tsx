import { useEffect, useState } from "react";
import type { Economia, Painel, Slot } from "./tipos";
import { num } from "./formato";
import { LinkTrade, buscar, pct, type Motor } from "./base";
import { LOCAL, tr } from "./idioma";

export interface ModMedido { texto: string; ganho_dano: number; ganho_defesa: number; id_trade: string; tier?: number; valor: number; menor: number; atual: number | null }

export interface Recomendado {
  prefixos: ModMedido[]; sufixos: ModMedido[]; antes: Record<string, number>; depois: Record<string, number>;
  skills: { grupo: number; nome: string; pt?: string; principal: boolean; antes: number; depois: number }[]; url: string | null;
}

export interface BuscaPesada {
  url: string | null;
  base_testada: string | null;
  recomendado?: Recomendado | null;
  mods: ModMedido[];
  outros?: ModMedido[];
  atributos?: Record<string, number>;
  testados: number;
  minimo: number;
  item_atual: number;
  observacao: string | null;
  conjunto?: number;
  skill?: string | null;
  base_do_set1?: boolean;
}

/** Moeda e teto de preço por peça, guardados no navegador; valem para todas as buscas do trade.
 *  No site, escolher a moeda mostra só os anúncios nela; com "qualquer", o teto vale em Exalted, convertido. */
export type Moeda = "qualquer" | "exalted" | "chaos" | "divine";

export interface Orcamento { preco: number; moeda: Moeda }  // preco 0 = sem teto

export const MOEDA_NOME: Record<Moeda, string> = { qualquer: tr("Qualquer moeda"), exalted: "Exalted", chaos: "Chaos", divine: "Divine" };

export const lerOrcamento = (): Orcamento | null => {
  try {
    const o = JSON.parse(localStorage.getItem("orcamento") ?? "null");
    return o && o.moeda in MOEDA_NOME && (o.preco > 0 || o.moeda !== "qualquer") ? o : null;
  } catch { return null; }
};

export function useOrcamento(): [Orcamento | null, (o: Orcamento | null) => void] {
  const [o, setO] = useState<Orcamento | null>(lerOrcamento);
  useEffect(() => {
    const ouvir = () => setO(lerOrcamento());
    window.addEventListener("orcamento", ouvir);
    return () => window.removeEventListener("orcamento", ouvir);
  }, []);
  const gravar = (novo: Orcamento | null) => {
    if (novo) localStorage.setItem("orcamento", JSON.stringify(novo)); else localStorage.removeItem("orcamento");
    window.dispatchEvent(new Event("orcamento"));
  };
  return [o, gravar];
}

export const comOrcamento = (o: Orcamento | null) => (o ? `&moeda=${o.moeda}${o.preco > 0 ? `&preco=${o.preco}` : ""}` : "");

/** Os campos de teto e moeda. Aparecem em mais de um lugar e mudam juntos. */
export function CamposDePreco() {
  const [o, gravar] = useOrcamento();
  const [texto, setTexto] = useState(o?.preco ? String(o.preco) : "");
  const valor = (t: string) => Math.max(0, Number(t.replace(",", ".")) || 0);
  useEffect(() => { if (valor(texto) !== (o?.preco ?? 0)) setTexto(o?.preco ? String(o.preco) : ""); }, [o?.preco]);
  const moeda = o?.moeda ?? "qualquer";
  const aplicar = (preco: number, m: Moeda) => gravar(preco > 0 || m !== "qualquer" ? { preco, moeda: m } : null);
  return (
    <span className="orcamento-campos">
      <input inputMode="decimal" placeholder={tr("sem teto")} value={texto} aria-label={tr("Preço máximo por peça")}
        onChange={(e) => { setTexto(e.target.value); aplicar(valor(e.target.value), moeda); }} />
      <select value={moeda} aria-label={tr("Moeda")} onChange={(e) => aplicar(valor(texto), e.target.value as Moeda)}>
        {(Object.keys(MOEDA_NOME) as Moeda[]).map((m) => <option key={m} value={m}>{MOEDA_NOME[m]}</option>)}
      </select>
    </span>
  );
}

/** O que a escolha de moeda e teto faz na busca, em uma frase. */
export const frasePreco = (o: Orcamento | null) =>
  !o ? tr("Anúncios em qualquer moeda e de qualquer preço.")
    : o.moeda === "qualquer" ? tr("Anúncios em qualquer moeda, até o equivalente a {0} Exalted.", num(o.preco))
    : o.preco > 0 ? tr("Só anúncios em {0}, até {1}. O que está em outra moeda não aparece.", MOEDA_NOME[o.moeda], num(o.preco))
    : tr("Só anúncios em {0}, de qualquer preço.", MOEDA_NOME[o.moeda]);

export function CampoDeOrcamento({ economia }: { economia: Economia | null }) {
  const [o] = useOrcamento();
  const emExalted = (m: Moeda) => (m === "exalted" || m === "qualquer" ? 1 : economia?.moedas.find((x) => x.id === m)?.em_exalted ?? null);
  const taxa = o ? emExalted(o.moeda) : null;
  const divine = emExalted("divine");
  return (
    <div>
      <div className="orcamento-linha"><span className="rotulo">{tr("Orçamento por peça, em todas as buscas")}</span><CamposDePreco /></div>
      <p className="regra">
        {frasePreco(o)}
        {o && o.preco > 0 && taxa && divine ? tr(" São ≈ {0} Exalted ou {1} Divine pelo poe.ninja.", num(o.preco * taxa), (o.preco * taxa / divine).toLocaleString(LOCAL, { maximumFractionDigits: 2 })) : ""}
      </p>
    </div>
  );
}

/** Uma medição por slot e orçamento: o resumo da linha e o detalhe aberto dividem a mesma resposta. */
export const buscasPedidas = new Map<string, Promise<BuscaPesada>>();

export function pedirBusca(build: string, slot: string, o: Orcamento | null): Promise<BuscaPesada> {
  const url = `/api/motor/busca?build=${encodeURIComponent(build)}&slot=${encodeURIComponent(slot)}${comOrcamento(o)}`;
  let p = buscasPedidas.get(url);
  if (!p) {
    p = buscar<BuscaPesada>(url);
    buscasPedidas.set(url, p);
    p.catch(() => buscasPedidas.delete(url));
    if (buscasPedidas.size > 80) buscasPedidas.delete(buscasPedidas.keys().next().value!);
  }
  return p;
}

/** Ganho do item recomendado sobre a build de hoje, em %: dano por segundo e vida efetiva. */
export function ganhoRecomendado(r: Recomendado): { dano: number; vida: number } {
  const g = (chave: string) => (r.antes[chave] ? (100 * ((r.depois[chave] ?? 0) - r.antes[chave])) / r.antes[chave] : 0);
  return { dano: g("CombinedDPS"), vida: g("TotalEHP") };
}

/** Ganho do item recomendado de cada slot (% dano + % vida efetiva); null até todos estarem medidos.
 *  Slot sem medida fica com -Infinity. `versao` muda quando a build é salva de novo ou um ponto é marcado. */
export interface GanhoDoSlot { dano: number; vida: number; soma: number }
const SEM_GANHO: GanhoDoSlot = { dano: 0, vida: 0, soma: -Infinity };
export function useGanhos(build: string, slots: Slot[], motor: Motor | null, versao = ""): Record<string, GanhoDoSlot> | null {
  const [orcamento] = useOrcamento();
  const [ganhos, setGanhos] = useState<Record<string, GanhoDoSlot> | null>(null);
  const comMotor = motor?.disponivel === true;
  const nomes = slots.map((s) => s.slot).join("|");
  useEffect(() => {
    if (!comMotor) return;
    let vivo = true;
    Promise.all(nomes.split("|").map(async (slot): Promise<[string, GanhoDoSlot]> => {
      try {
        const r = (await pedirBusca(build, slot, orcamento)).recomendado;
        if (!r) return [slot, SEM_GANHO];
        const { dano, vida } = ganhoRecomendado(r);
        return [slot, { dano, vida, soma: dano + vida }];
      } catch { return [slot, SEM_GANHO]; }
    })).then((pares) => vivo && setGanhos(Object.fromEntries(pares)));
    return () => { vivo = false; };
  }, [build, nomes, comMotor, versao, orcamento?.preco, orcamento?.moeda]);
  return ganhos;
}

/** Slot em destaque na tela Início: o que mais rende na troca. Sem motor (ou sem ganho medido), o de pior nota. */
export interface Escolha { slot: Slot | undefined; ganho: GanhoDoSlot | null; medindo: boolean; ganhos: Record<string, GanhoDoSlot> | null }

export function useSlotEscolhido(painel: Painel, motor: Motor | null, versao = ""): Escolha {
  const ganhos = useGanhos(painel.build!.arquivo, painel.slots, motor, versao);
  const medindo = motor === null || (motor.disponivel && ganhos === null);
  let slot = painel.slots.find((s) => s.mais_fraco), ganho: GanhoDoSlot | null = null;
  if (motor?.disponivel && ganhos) {
    for (const s of painel.slots) {
      const g = ganhos[s.slot];
      if (g && g.soma > (ganho?.soma ?? 0)) { slot = s; ganho = g; }
    }
  }
  return { slot, ganho, medindo, ganhos };
}

export const ganhoDoMod = (m: ModMedido) =>
  [m.ganho_dano > 0.05 ? tr("+{0} dano", pct(m.ganho_dano)) : "", m.ganho_defesa > 0.05 ? tr("+{0} vida efetiva", pct(m.ganho_defesa)) : ""].filter(Boolean).join(" · ");

/** Busca do jogador: ele marca os mods que o item precisa ter, e o link do trade sai só com eles, todos obrigatórios. */
export function MontarBusca({ build, slot, busca }: { build: string; slot: string; busca: BuscaPesada }) {
  const chave = `exigidos|${build}|${slot}`;
  const minimoDe = (m: ModMedido) => String(m.atual ?? m.menor);
  // Começa com os dois mods que mais rendem; depois vale o que o jogador deixou marcado
  const [marcados, setMarcados] = useState<Record<string, string>>(() => {
    try {
      const guardado = JSON.parse(localStorage.getItem(chave) ?? "null");
      if (guardado) return guardado;
    } catch { /* guardado ilegível: começa de novo */ }
    return Object.fromEntries(busca.mods.slice(0, 2).map((m) => [m.id_trade, minimoDe(m)]));
  });
  const [soEquipavel, setSoEquipavel] = useState(true);
  const [todos, setTodos] = useState(false);
  const [url, setUrl] = useState<string | null>(null);
  const [orcamento] = useOrcamento();
  const lista = [...busca.mods, ...(busca.outros ?? [])];
  const n = lista.filter((m) => m.id_trade in marcados).length;
  const pedido = JSON.stringify({
    build, slot, so_equipavel: soEquipavel, moeda: orcamento?.moeda ?? "qualquer", preco: orcamento?.preco || null,
    mods: lista.filter((m) => m.id_trade in marcados)
      .map((m) => ({ id: m.id_trade, minimo: Number(marcados[m.id_trade].replace(",", ".")) || m.menor })),
  });
  useEffect(() => {
    setUrl(null);
    if (n === 0) return;
    let vivo = true;
    fetch("/api/motor/busca/exata", { method: "POST", headers: { "Content-Type": "application/json" }, body: pedido })
      .then((r) => (r.ok ? r.json() : null)).then((r) => vivo && setUrl(r?.url ?? null)).catch(() => {});
    return () => { vivo = false; };
  }, [pedido, n]);
  const gravar = (novo: Record<string, string>) => { setMarcados(novo); localStorage.setItem(chave, JSON.stringify(novo)); };
  const alternar = (m: ModMedido) => {
    const { [m.id_trade]: tinha, ...resto } = marcados;
    gravar(tinha === undefined ? { ...marcados, [m.id_trade]: minimoDe(m) } : resto);
  };
  // À vista, só os recomendados e o que o jogador marcou; o resto abre e recolhe no botão
  const { prefixos, sufixos } = busca.recomendado!;
  // Numa lista só, do que mais rende ao que menos rende: a busca não liga se o mod é prefixo ou sufixo
  const ganhoTotal = (m: ModMedido) => m.ganho_dano + m.ganho_defesa;
  const listaRec = [...prefixos, ...sufixos].sort((a, b) => ganhoTotal(b) - ganhoTotal(a));
  const recomendados = new Set(listaRec.map((m) => m.id_trade));
  const outros = lista.filter((m) => !recomendados.has(m.id_trade))
    .sort((a, b) => Number(b.atual !== null) - Number(a.atual !== null));  // primeiro os que a peça de hoje já tem
  const outrosAVista = todos ? outros : outros.filter((m) => m.id_trade in marcados);
  const exige = busca.atributos ?? {};
  const grupo = (titulo: string, mods: ModMedido[], semValor = false) => mods.length > 0 && (
    <div>
      <p className="rotulo">{titulo}</p>
      <ul>
        {mods.map((m) => {
          const ligado = m.id_trade in marcados, nome = m.texto.replace(/[+−-]?\d+(?:[.,]\d+)?/g, "#");
          const ganho = ganhoDoMod(m);
          return (
            <li key={m.id_trade} className={ligado ? "ligado" : undefined}>
              <label>
                <input type="checkbox" checked={ligado} onChange={() => alternar(m)} />
                <span>{semValor ? nome : m.texto}<small>
                  {ganho ? <span className="sit-ok">{ganho}{semValor && ` com ${num(m.valor)}`}</span> : tr("não muda dano nem vida efetiva")}
                  {m.atual !== null && tr(" · na sua peça: {0}", num(m.atual))}
                </small></span>
              </label>
              {ligado && (
                <label className="minimo" title={tr("Valor mínimo na busca")}><span className="mono" aria-hidden="true">≥</span>
                  <input inputMode="decimal" value={marcados[m.id_trade]} aria-label={tr("Valor mínimo de {0}", nome)}
                    onChange={(e) => gravar({ ...marcados, [m.id_trade]: e.target.value })} />
                </label>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
  return (
    <fieldset className="montar-busca">
      <legend className="secao-titulo">{tr("O que procurar")}</legend>
      <p className="regra">{tr("Os mods recomendados para a sua build. Marque os que o item precisa ter: o trade abre só com eles, do mais barato ao mais caro.")}</p>
      <div><div className="orcamento-linha"><span className="rotulo">{tr("Pagar até")}</span><CamposDePreco /></div>
        <p className="regra">{frasePreco(orcamento)}</p></div>
      {n > 0 && url
        ? <LinkTrade className="botao solido" href={url}>{tr("Buscar com")} {n === 1 ? tr("este mod") : tr("estes {0} mods", n)} <span aria-hidden="true">↗</span></LinkTrade>
        : <button type="button" className="botao solido" disabled>{n === 0 ? tr("Marque pelo menos um mod") : tr("Montando a busca…")}</button>}
      {grupo(tr("Recomendados, do que mais rende ao que menos rende"), listaRec)}
      {grupo(tr("Outros mods"), outrosAVista, true)}
      {outros.length > 0 && (
        <button type="button" className="botao contorno" aria-expanded={todos} onClick={() => setTodos(!todos)}>
          {todos ? tr("Recolher os outros mods") : tr("Escolher outro mod ({0})", outros.length)}
        </button>
      )}
      {busca.atributos && Object.keys(busca.atributos).length > 0 && <label className="so-equipavel">
        <input type="checkbox" checked={soEquipavel} onChange={(e) => setSoEquipavel(e.target.checked)} />
        <span>{tr("Só o que consigo equipar")}<small>{tr("até")} {num(exige.Str ?? 0)} {tr("de Força,")} {num(exige.Dex ?? 0)} {tr("de Destreza e")} {num(exige.Int ?? 0)} {tr("de Inteligência (o que você tem sem esta peça)")}</small></span>
      </label>}
      <p className="regra">{tr("Poucos resultados? Baixe os mínimos ou desmarque um mod. Um item com todos os recomendados é raríssimo: comece por 2 ou 3.")}</p>
    </fieldset>
  );
}

/** O item que mais melhoraria o slot, pelo PoB2: 3 prefixos + 3 sufixos, com os números de antes e depois. */
export function ItemRecomendado({ build, slot, rotulo }: { build: string; slot: string; rotulo: string }) {
  const [busca, setBusca] = useState<BuscaPesada | null>(null);
  const [falhou, setFalhou] = useState(false);
  const [orcamento] = useOrcamento();
  useEffect(() => {
    let vivo = true;
    setFalhou(false);
    pedirBusca(build, slot, orcamento)
      .then((b) => vivo && setBusca(b)).catch(() => vivo && setFalhou(true));
    return () => { vivo = false; };
  }, [build, slot, orcamento?.preco, orcamento?.moeda]);
  if (falhou) return <p className="regra">{tr("Não consegui medir este slot agora.")}</p>;
  if (!busca) return <div className="esqueleto" style={{ height: 180, marginTop: 12 }} aria-busy="true" aria-label={tr("Testando cada mod no PoB2")} />;
  const r = busca.recomendado;
  if (!r) return <p className="regra" style={{ marginTop: 12 }}>{busca.observacao ?? tr("Nenhum mod deste slot melhorou a build no cálculo do PoB2.")}</p>;
  const troca = (chave: string, sufixo = "") => {
    const a = r.antes[chave] ?? 0, d = r.depois[chave] ?? 0;
    if (Math.abs(d - a) < 0.5) return null;
    const pc = a > 0 && !sufixo ? ` (${d >= a ? "+" : "−"}${pct(Math.abs((100 * (d - a)) / a))})` : "";
    return <><span className="mono">{num(a)}{sufixo}</span> <span aria-hidden="true">→</span> <b className={"mono " + (d >= a ? "sit-ok" : "sit-erro")}>{num(d)}{sufixo}</b><span className="mono">{pc}</span></>;
  };
  const linhas: [string, ReturnType<typeof troca>][] = [
    [tr("Dano por segundo"), troca("CombinedDPS")], [tr("Vida efetiva"), troca("TotalEHP")], [tr("Vida"), troca("Life")],
    [tr("Res. fogo"), troca("FireResist", "%")], [tr("Res. gelo"), troca("ColdResist", "%")], [tr("Res. raio"), troca("LightningResist", "%")], [tr("Res. caos"), troca("ChaosResist", "%")],
  ];
  const skills = r.skills.filter((s) => Math.abs(s.depois - s.antes) / Math.max(1, s.antes) > 0.005)
    .filter((s, i, todas) => todas.findIndex((x) => x.nome === s.nome) === i)
    .filter((s) => s.depois > s.antes)
    .sort((a, b) => b.depois / Math.max(1, b.antes) - a.depois / Math.max(1, a.antes));
  return (
    <>
      <MontarBusca key={`${build}|${slot}`} build={build} slot={slot} busca={busca} />
      <details className="mais-do-item">
        <summary>{tr("Como a build fica com um item assim")}</summary>
        {(busca.conjunto ?? 1) > 1 && (
          <p className="regra">
            {tr("Calculado com o set")} {["", "I", "II", "III"][busca.conjunto!]} {tr("na mão e os pontos de passiva dele. Dano medido em")} {busca.skill}.
            {busca.base_do_set1 && tr(" O set está vazio, então testei o mesmo tipo de arma do set I ({0}).", busca.base_testada)}
          </p>
        )}
        <table className="muda"><tbody>
          {linhas.filter(([, v]) => v).map(([nome, v]) => <tr key={nome}><th scope="row">{nome}</th><td>{v}</td></tr>)}
        </tbody></table>
        {skills.length > 0 && (
          <table className="muda"><thead><tr><th scope="col">{tr("Skills que ganham com ele")}</th><th scope="col">{tr("Dano por segundo")}</th></tr></thead><tbody>
            {skills.slice(0, 6).map((s) => (
              <tr key={s.grupo}>
                <th scope="row">{s.pt ?? s.nome}{s.principal && <small className="sit-neutra"> {tr("mede o dano")}</small>}</th>
                <td>{num(s.antes)} → <b className="sit-ok">{num(s.depois)}</b>{s.antes > 0 && ` (+${pct((100 * (s.depois - s.antes)) / s.antes)})`}</td>
              </tr>
            ))}
          </tbody></table>
        )}
        <p className="regra">
          {tr("Os três melhores prefixos e os três melhores sufixos que cabem em")} {rotulo.toLowerCase()}{tr(", no melhor tier do seu nível, testados juntos numa")} {busca.base_testada}{busca.base_do_set1 ? "" : tr(" no lugar do item de hoje")}{tr(". É um alvo, não um item à venda.")}
        </p>
        <div className="acoes">
          {r.url && <LinkTrade className="botao" href={r.url}>{tr("Buscar itens assim ↗")}</LinkTrade>}
          {busca.url && <LinkTrade className="botao" href={busca.url}>{tr("Busca ampla por ganho ↗")}</LinkTrade>}
        </div>
        <p className="regra">{tr("\"Buscar itens assim\" pede dois terços desses mods, do mais barato ao mais caro. Na \"Busca ampla por ganho\", clique em \"Sum\" num item para ver do maior ganho ao menor.")}</p>
      </details>
    </>
  );
}
