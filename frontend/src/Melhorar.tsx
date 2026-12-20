import { useEffect, useRef, useState } from "react";
import type { Painel } from "./tipos";
import { preco } from "./formato";
import { Arte, ArteDaPeca, LinkTrade, RARIDADE, comArtigo, corDoGanho, enviar, nomeDoItem, pctComSinal, type Motor } from "./base";
import { LUGARES } from "./lugares";

interface Posta { nome: string; pt: string; linhas: string[]; imagem?: string | null }
interface Compra { nome: string; pt: string; n: number; exalted: number | null; url: string }
interface Opcao {
  id: string; nome: string; pt: string; n: number; dano: number; vida: number; linhas: string[];
  exalted: number | null; compras: Compra[]; contra: string[]; imagem: string | null;
}
interface Alvo { abre: boolean; vagas: number; hoje: Posta[]; escolhida: string | null; sugerida: string | null; opcoes: Opcao[] }
interface Joia { base: string; base_pt: string; dano: number; vida: number; mods: { texto: string; dano: number; vida: number }[]; contra: string[]; url: string }
interface Melhorias {
  alvos: Record<string, Alvo>; engastes: number; joia: Joia | null; total: { dano: number; vida: number };
  feitos: string[]; precos: boolean; exalted_por_divine: number | null;
}
type Modo = "dano" | "dois" | "vida";
interface Linha { slot: string; titulo: string; onde: string; dano: number; vida: number; exalted: number | null | undefined }

const ONDE: Record<string, string> = {
  "Weapon 1": "na arma", "Weapon 2": "na mão secundária", Helmet: "no elmo", "Body Armour": "no peitoral", Gloves: "nas luvas", Boots: "nas botas", Amulet: "no amuleto",
};
const VALOR: Record<Modo, (x: { dano: number; vida: number }) => number> = { dano: (x) => x.dano, dois: (x) => x.dano + x.vida, vida: (x) => x.vida };
const imagemDe = (nome: string) => `/api/icone/item?base=${encodeURIComponent(nome)}`;
const mudou = (v: number) => (Math.abs(v) < 0.05 ? "não muda" : pctComSinal(v));

function Escolher<T extends string | number>({ titulo, valor, opcoes, aoMudar }: { titulo: string; valor: T; opcoes: [T, string][]; aoMudar: (v: T) => void }) {
  return (
    <div className="escolher"><span className="rotulo">{titulo}</span>
      <div className="segmentos" role="group" aria-label={titulo}>
        {opcoes.map(([v, nome]) => <button key={v} aria-pressed={v === valor} onClick={() => aoMudar(v)}>{nome}</button>)}
      </div>
    </div>
  );
}

const Furo = ({ src, tipo = "" }: { src?: string | null; tipo?: "" | "vazio" | "nao" }) => <i className={"furo " + tipo}>{src && <Arte key={src} src={src} />}</i>;

/** Runas, passiva do amuleto e joias: o que rende mais sem trocar nenhuma peça. */
export function Melhorar({ painel, motor, versao, verTroca }: { painel: Painel; motor: Motor | null; versao: string; verTroca: (slot: string) => void }) {
  const b = painel.build!;
  const [modo, setModo] = useState<Modo>("dois");
  const [teto, setTeto] = useState(100);  // em Exalted, por peça; 0 = sem limite
  const [trocas, setTrocas] = useState<Record<string, string>>({});
  const [dados, setDados] = useState<Melhorias | null>(null);
  const [medindo, setMedindo] = useState(true);
  const [erro, setErro] = useState<string | null>(null);
  const [aberta, setAberta] = useState<string | null>(null);
  const ficha = useRef<HTMLDivElement>(null);
  const desligado = motor?.disponivel === false;

  useEffect(() => {
    if (desligado) return;
    let vivo = true;
    setMedindo(true);
    setErro(null);
    enviar<Melhorias>("/api/melhorar", { build: b.arquivo, modo, teto: teto || null, trocas })
      .then((r) => { if (vivo) { setDados(r); setMedindo(false); } })
      .catch((e) => { if (vivo) { setErro(e instanceof Error ? e.message : "Não deu certo."); setMedindo(false); } });
    return () => { vivo = false; };
  }, [b.arquivo, versao, modo, teto, trocas, desligado]);

  if (desligado) return <p className="aviso"><b>Sem medição.</b> O motor do PoB2 está desligado: {motor!.motivo}.</p>;
  if (erro && !dados) return <p className="aviso" role="alert"><b>Não consegui medir.</b> {erro}</p>;
  if (!dados) return (
    <section className="bloco" aria-busy="true">
      <h1 className="titulo">Medindo as suas peças</h1>
      <p className="porque">Estou testando cada runa, passiva de amuleto e joia na sua build. Na primeira vez leva até meio minuto.</p>
      <div className="esqueleto" style={{ height: 300, marginTop: 22 }} />
    </section>
  );

  const { alvos, joia, feitos } = dados;
  const escolhidaDe = (s: string) => alvos[s]?.opcoes.find((x) => x.id === alvos[s].escolhida);
  const linhas: Linha[] = Object.keys(alvos).flatMap((s) => {
    const x = escolhidaDe(s);
    return x ? [{ slot: s, titulo: x.pt, onde: ONDE[s] + (alvos[s].abre ? ", abrindo um encaixe" : ""), dano: x.dano, vida: x.vida, exalted: x.exalted }] : [];
  });
  const quantasJoias = dados.engastes === 1 ? "1 joia" : `${dados.engastes} joias`;
  if (joia) linhas.push({ slot: "joias", titulo: `${quantasJoias} de ${joia.base_pt}`, onde: "nos engastes vazios da árvore", dano: joia.dano, vida: joia.vida, exalted: undefined });
  linhas.sort((x, y) => VALOR[modo](y) - VALOR[modo](x));
  const proxima = linhas.find((l) => !feitos.includes(l.slot))?.slot ?? linhas[0]?.slot ?? Object.keys(alvos)[0] ?? "Weapon 1";
  const slot = aberta ?? proxima;

  const emMoeda = (v: number | null | undefined) =>
    v === null || v === undefined ? "sem preço"
      : dados.exalted_por_divine && v >= 2 * dados.exalted_por_divine ? `${preco(v / dados.exalted_por_divine)} Divine` : `${preco(v)} Ex`;
  const abrir = (s: string) => {
    setAberta(s);
    requestAnimationFrame(() => { const r = ficha.current?.getBoundingClientRect(); if (r && (r.top < 0 || r.top > innerHeight * 0.6)) ficha.current!.scrollIntoView({ block: "start", behavior: "smooth" }); });
  };
  const recomecar = () => { setTrocas({}); setAberta(null); };
  const marcar = (s: string, feita: boolean) => {
    enviar<{ feitos: string[] }>("/api/melhorar/feita", { build: b.arquivo, slot: s, feita })
      .then((r) => { setDados((d) => d && { ...d, feitos: r.feitos }); if (feita) setAberta(null); else setAberta(s); })
      .catch((e) => setErro(e instanceof Error ? e.message : "Não deu certo."));
  };
  const trocar = (s: string, id: string) => {
    const { [s]: _, ...resto } = trocas;
    setAberta(s);
    setTrocas(id === alvos[s].sugerida ? resto : { ...resto, [s]: id });
  };

  const { dano, vida } = dados.total;
  const ganhos = [dano >= 0.05 && <em key="d">{pctComSinal(dano)} de dano</em>, vida >= 0.05 && <em key="v">{pctComSinal(vida)} de vida efetiva</em>].filter(Boolean);
  const gasto = linhas.reduce((t, l) => t + (l.exalted ?? 0), 0);

  const marca = (s: string) => {
    const k = linhas.findIndex((l) => l.slot === s);
    return k < 0 ? null : feitos.includes(s) ? <em className="feita">✓</em> : <em className={s === proxima ? undefined : "outra"}>{k + 1}</em>;
  };
  const furos = (s: string) => {
    const a = alvos[s];
    if (!a) return null;
    const x = feitos.includes(s) ? escolhidaDe(s) : undefined;
    if (s === "Amulet") return <span className="furos"><Furo src={x?.imagem ?? a.hoje[0]?.imagem} tipo={x || a.hoje.length ? "" : "vazio"} /></span>;
    if (a.abre) return <span className="furos"><Furo src={x && imagemDe(x.nome)} tipo={x ? "" : "nao"} /></span>;
    // a runa nova entra primeiro nos encaixes vazios, como na medição
    let faltam = x?.n ?? 0;
    const depois = a.hoje.map((h) => (h.nome === "None" && faltam > 0 ? (faltam--, x!.nome) : h.nome));
    const todos = depois.map((n, i) => (a.hoje[i].nome !== "None" && faltam > 0 ? (faltam--, x!.nome) : n));
    return <span className="furos">{todos.map((n, i) => <Furo key={i} src={n === "None" ? null : imagemDe(n)} tipo={n === "None" ? "vazio" : ""} />)}</span>;
  };

  return (
    <>
      <section className="melhorar-topo">
        <h1 className="titulo">{ganhos.length ? <>Sem trocar nenhuma peça, você ganha {ganhos[0]}{ganhos[1] && <> e {ganhos[1]}</>}</> : "Nada a melhorar com esse objetivo e esse teto"}</h1>
        <div className="melhorar-ajustes">
          <Escolher titulo="O que você quer" valor={modo} opcoes={[["dano", "Mais dano"], ["dois", "Os dois"], ["vida", "Mais vida"]]} aoMudar={(v) => { setModo(v); recomecar(); }} />
          <Escolher titulo="Gastar até, por peça" valor={teto} opcoes={[[20, "20 Ex"], [100, "100 Ex"], [0, "Sem limite"]]} aoMudar={(v) => { setTeto(v); recomecar(); }} />
        </div>
      </section>
      {erro && <p className="aviso" role="alert">{erro}</p>}
      {!dados.precos && <p className="aviso"><b>Sem preços agora.</b> Sem eles não dá para escolher a mais barata: abra uma peça para ver o que existe e confira o valor no trade.</p>}
      <section className={"grade equipamento" + (medindo ? " medindo" : "")} aria-busy={medindo}>
        <div className="bloco">
          <header><h2>As suas peças</h2></header>
          <div className="boneco">
            {LUGARES.map((l) => {
              const s = painel.slots.find((x) => x.slot === l.slot), item = s?.item ?? null;
              return (
                <button key={l.slot} className={"vaga " + (item ? RARIDADE[item.raridade] ?? "normal" : "") + (linhas.some((x) => x.slot === l.slot) ? "" : " quieta")} style={{ gridArea: l.area }}
                  disabled={!item} aria-pressed={slot === l.slot} aria-label={`${s?.rotulo ?? l.curto}: ${item ? nomeDoItem(item) : "vazio"}`} onClick={() => abrir(l.slot)}>
                  {item ? <ArteDaPeca build={b.arquivo} versao={b.modificado} slot={l.slot} alternativa={item.base_pt ?? item.base} /> : l.curto}
                  {marca(l.slot)}{furos(l.slot)}
                </button>
              );
            })}
          </div>
          {dados.engastes > 0 && (
            <button className="vaga engastes" aria-pressed={slot === "joias"} onClick={() => abrir("joias")} disabled={!joia}>
              {marca("joias")}
              {Array.from({ length: Math.min(6, dados.engastes) }, (_, i) => <Furo key={i} src={joia && feitos.includes("joias") ? imagemDe(joia.base) : null} tipo={feitos.includes("joias") ? "" : "vazio"} />)}
              <span>{dados.engastes === 1 ? "1 engaste vazio na árvore" : `${dados.engastes} engastes vazios na árvore`}</span>
            </button>
          )}
          <ul className="chave-dos-furos">
            <li><Furo tipo="vazio" />vazio</li><li><Furo tipo="nao" />dá para abrir</li><li>O número é a ordem do que rende mais.</li>
          </ul>
        </div>
        <div className="bloco" ref={ficha}>
          {slot === "joias" && joia ? <FichaDasJoias joia={joia} quantas={dados.engastes} feita={feitos.includes("joias")} marcar={marcar} />
            : <FichaDaMelhoria key={slot} slot={slot} rotulo={painel.slots.find((s) => s.slot === slot)?.rotulo ?? slot} alvo={alvos[slot]} modo={modo} feita={feitos.includes(slot)}
                emMoeda={emMoeda} marcar={marcar} trocar={trocar} verTroca={verTroca} />}
        </div>
      </section>
      {linhas.length > 0 && (
        <section className={"bloco" + (medindo ? " medindo" : "")}>
          <h2>O que fazer primeiro</h2>
          <div className="rolagem" style={{ marginTop: 10 }}>
            <table className="troca-de-peca ordem">
              <thead><tr><th scope="col" className="pos">Nº</th><th scope="col">Melhoria</th><th scope="col">Dano</th><th scope="col">Vida efetiva</th><th scope="col">Custo</th></tr></thead>
              <tbody>
                {linhas.map((l, i) => (
                  <tr key={l.slot} className={[slot === l.slot && "ativa", feitos.includes(l.slot) && "ja"].filter(Boolean).join(" ")} onClick={() => abrir(l.slot)}>
                    <td className="pos">{feitos.includes(l.slot) ? "✓" : i + 1}</td>
                    <th scope="row"><button>{l.titulo}</button><small>{feitos.includes(l.slot) ? "já está no jogo" : l.onde}</small></th>
                    <td className={corDoGanho(l.dano)}>{mudou(l.dano)}</td><td className={corDoGanho(l.vida)}>{mudou(l.vida)}</td>
                    <td>{l.slot === "joias" ? "no trade" : emMoeda(l.exalted)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot><tr><td className="pos" /><th scope="row">Tudo junto</th><td className={corDoGanho(dano)}>{medindo ? "…" : mudou(dano)}</td><td className={corDoGanho(vida)}>{medindo ? "…" : mudou(vida)}</td><td>{emMoeda(gasto)}</td></tr></tfoot>
            </table>
          </div>
          <p className="regra" style={{ marginTop: 12 }}>
            Cada linha é medida sozinha no PoB2{b.skill_principal && `, pela skill ${b.skill_principal}`}. "Tudo junto" é a build recalculada com todas, por isso não bate com a soma.
            {joia && " O custo não inclui as joias."}{linhas.some((l) => l.exalted === null) && " Também não inclui o que está sem preço."} Entre as que chegam a 85% do melhor ganho, vale a mais barata.
            Preços de referência: poe.ninja. Receitas do amuleto e imagens: poe2db.tw.
          </p>
        </section>
      )}
    </>
  );
}

function Numeros({ dano, vida, custo }: { dano: number; vida: number; custo: string }) {
  return (
    <dl className="numeros">
      <div><dt>Dano</dt><dd className={corDoGanho(dano)}>{mudou(dano)}</dd></div>
      <div><dt>Vida efetiva</dt><dd className={corDoGanho(vida)}>{mudou(vida)}</dd></div>
      <div><dt>Custo</dt><dd>{custo}</dd></div>
    </dl>
  );
}

const Contra = ({ lista }: { lista: string[] }) => (
  <div className="larga"><h3>O que pesa contra</h3>{lista.length ? <ul className="mods">{lista.map((c) => <li key={c}><span>{c}</span></li>)}</ul> : <p className="regra">Nada que eu tenha achado.</p>}</div>
);

const Feita = ({ slot, feita, marcar }: { slot: string; feita: boolean; marcar: (s: string, f: boolean) => void }) =>
  feita ? <button className="botao" onClick={() => marcar(slot, false)}>Desfazer</button> : <button className="botao solido" onClick={() => marcar(slot, true)}>Já pus no jogo</button>;

function FichaDasJoias({ joia, quantas, feita, marcar }: { joia: Joia; quantas: number; feita: boolean; marcar: (s: string, f: boolean) => void }) {
  return (
    <>
      <div className="melhoria-foco">
        <span className="figura"><Arte src={imagemDe(joia.base)} /></span>
        <div>
          <p className="rotulo">{quantas === 1 ? "No engaste vazio da sua árvore" : `Nos ${quantas} engastes vazios da sua árvore`}</p>
          <h2 className={"placa" + (feita ? " neutra" : "")}>{feita ? "Feito: joias" : "Joias"} de {joia.base_pt}</h2>
          <Numeros dano={joia.dano} vida={joia.vida} custo="no trade" />
        </div>
      </div>
      <div className="par">
        <div className="larga"><h3>Os mods que valem</h3>
          <ul className="mods">{joia.mods.map((m) => { const v = Math.abs(m.dano) >= Math.abs(m.vida) ? m.dano : m.vida; return <li key={m.texto}><span>{m.texto}</span><span className={corDoGanho(v)}>{pctComSinal(v)} {v === m.dano ? "de dano" : "de vida efetiva"}</span></li>; })}</ul>
          <p className="regra">Ganho de cada mod numa joia só, com o valor médio dele. O número de cima é com {quantas === 1 ? "ela cheia" : "todas cheias"}. Joia com dois destes já ajuda.</p>
        </div>
        <Contra lista={[...joia.contra, "Joia tem preço de item raro: o valor só aparece no trade.", "Confira no jogo se o engaste está mesmo vazio: a build salva pode ter vindo sem as joias."]} />
      </div>
      <div className="acoes"><Feita slot="joias" feita={feita} marcar={marcar} /><LinkTrade className="botao" href={joia.url}>Procurar no trade ↗</LinkTrade></div>
    </>
  );
}

function FichaDaMelhoria({ slot, rotulo, alvo, modo, feita, emMoeda, marcar, trocar, verTroca }: {
  slot: string; rotulo: string; alvo: Alvo | undefined; modo: Modo; feita: boolean; emMoeda: (v: number | null) => string;
  marcar: (s: string, f: boolean) => void; trocar: (s: string, id: string) => void; verTroca: (s: string) => void;
}) {
  const verOutra = <div className="acoes"><button className="botao" onClick={() => verTroca(slot)}>Ver o que procurar no lugar</button></div>;
  if (!alvo) return <><h2 className="titulo">{rotulo}</h2><p className="porque">Nada para pôr aqui: esta peça não leva runa nem passiva de emoção líquida, ou está corrompida. Para render mais, troque a peça.</p>{verOutra}</>;
  const x = alvo.opcoes.find((o) => o.id === alvo.escolhida), amuleto = slot === "Amulet";
  const imagem = (o: Opcao) => (amuleto ? o.imagem : imagemDe(o.nome));
  const outras = alvo.opcoes.length > 0 && (
    <div className="outras">
      <h3 className="secao-titulo">{x ? "Trocar esta escolha" : "O que existe, mesmo acima do teto"}</h3>
      <ul>{alvo.opcoes.map((o) => (
        <li key={o.id}><button aria-pressed={o === x} disabled={feita} onClick={() => trocar(slot, o.id)}>
          <span className={"mini" + (amuleto ? " redonda" : "")}>{imagem(o) && <Arte src={imagem(o)!} />}</span>
          <span><b>{o.pt}{o.n > 1 && `, ${o.n} unidades`}</b><small>{o.linhas.join(". ")}</small></span>
          <span className="lado-direito">
            {Math.abs(o.dano) >= 0.05 && <span className={corDoGanho(o.dano)}>{pctComSinal(o.dano)} dano</span>}
            {Math.abs(o.vida) >= 0.05 && <span className={corDoGanho(o.vida)}>{pctComSinal(o.vida)} vida</span>}
            <small>{emMoeda(o.exalted)}</small>
          </span>
        </button></li>
      ))}</ul>
    </div>
  );
  if (!x) return (
    <>
      <h2 className="titulo">{rotulo}</h2>
      <p className="porque">Nada que compense aqui{modo === "dano" ? " para dar mais dano" : modo === "vida" ? " para aguentar mais" : ""} com esse teto. {alvo.abre ? "A peça nem tem encaixe: não gaste o orbe por enquanto." : `Deixe ${comArtigo(slot)} como está.`}</p>
      {outras}{verOutra}
    </>
  );
  return (
    <>
      <div className="melhoria-foco">
        <span className={"figura" + (amuleto ? " redonda" : "")}>{imagem(x) && <Arte key={x.id} src={imagem(x)!} />}</span>
        <div>
          <p className="rotulo">{amuleto ? "A passiva que o amuleto vai te dar" : alvo.abre ? `${rotulo}, num encaixe novo` : `${rotulo}, em ${x.n} de ${alvo.vagas} ${alvo.vagas > 1 ? "encaixes" : "encaixe"}`}</p>
          <h2 className={"placa" + (feita ? " neutra" : "")}>{feita ? "Feito: " : ""}{x.pt}</h2>
          <Numeros dano={x.dano} vida={x.vida} custo={emMoeda(x.exalted)} />
        </div>
      </div>
      <div className="par">
        <div><h3>O que comprar</h3>
          <ul className="compras">{x.compras.map((c, i) => (
            <li key={c.nome + i}><span className="mini"><Arte src={imagemDe(c.nome)} /></span>
              <span><LinkTrade className="sublinhado" href={c.url}>{c.pt} ↗</LinkTrade><small>{[c.n > 1 && `${c.n} unidades`, c.nome === "Artificer's Orb" && "abre o encaixe", c.nome !== c.pt && c.nome].filter(Boolean).join(" · ")}</small></span>
              <span className="mono">{emMoeda(c.exalted)}</span></li>
          ))}</ul>
          {amuleto && <p className="regra">Ponha as três nesta ordem, no amuleto.</p>}
        </div>
        <div><h3>O que ela faz</h3><ul className="mods">{x.linhas.map((l) => <li key={l}><span>{l}</span></li>)}</ul></div>
        <Contra lista={x.contra} />
      </div>
      <div className="acoes"><Feita slot={slot} feita={feita} marcar={marcar} /></div>
      {outras}
    </>
  );
}
