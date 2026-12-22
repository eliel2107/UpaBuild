import { useEffect, useMemo, useState } from "react";
import { Arte, Encaixe, RARIDADE, buscar } from "./base";
import { LOCAL, tr } from "./idioma";

/** De quem é a evolução: de um personagem (arquivo de build) ou de uma build em criação. */
export type Origem = { build: string } | { criar: string };
type Numeros = Record<string, number>;
interface Skill { id: string; titulo: string; nome: string; pt: string; icone: string | null }
interface Foto { id: string; ato: number; nivel: number; numeros: Numeros }
interface Resumo {
  skills: Skill[]; fotos: Foto[]; atual: number; plano: boolean; atos: { ato: number; nome: string; nivel: number }[];
  guia: { titulo: string; etapas: { id: string; nome: string; nivel: number | null }[] } | null;
}
interface Peca { nome: string; nome_pt?: string; base: string; base_pt?: string; raridade: string; mods: string[]; implicitos: string[]; imagem: string }
interface Gema { nome: string; pt: string; icone: string | null }
interface Passo {
  tipo: "nivel" | "peca" | "suporte" | "skill" | "passiva" | "ascendencia" | "devolvida" | "resto"; nome: string; de: Numeros; para: Numeros;
  slot?: string; pontos?: number; efeitos?: string[]; skill?: Gema; entrou?: Gema[]; saiu?: Gema[];
}
interface Lado { nivel: number; numeros: Numeros; itens: Record<string, Peca> }
interface Comparacao { de: Lado; ate: Lado; passos: Passo[]; desde: Record<string, number> }

const SLOTS: Record<string, string> = {
  "Weapon 1": tr("Arma"), "Weapon 2": tr("Mão 2"), Helmet: tr("Elmo"), "Body Armour": tr("Peitoral"), Gloves: tr("Luvas"), Boots: tr("Botas"), Belt: tr("Cinto"),
  Amulet: tr("Amuleto"), "Ring 1": tr("Anel 1"), "Ring 2": tr("Anel 2"),
};
const RES = [["fogo", tr("Fogo")], ["gelo", tr("Gelo")], ["raio", tr("Raio")], ["caos", tr("Caos")]] as const;
const num = (v: number, casas = 0) => v.toLocaleString(LOCAL, { maximumFractionDigits: casas }).replace("-", "−");
const sinal = (f: number) => { const p = Math.abs(f - 1) * 100; return (f >= 1 ? "+" : "−") + num(p, p < 10 ? 1 : 0) + "%"; };
const vezes = (f: number) => (f >= 2 ? num(f, 1) + "x" : sinal(f));
const cor = (f: number) => (f >= 1 ? "sit-ok" : "sit-erro");
/** "a, b e c" */
const listar = (x: string[]) => (x.length > 1 ? x.slice(0, -1).join(", ") + tr(" e ") + x[x.length - 1] : x.join(""));
const nomeDaPeca = (p?: Peca) => (p ? p.nome_pt ?? p.base_pt ?? p.nome : tr("Vazio"));
/** "Outras passivas" é o único nome de passiva que é do painel; os demais são do jogo. */
const nomeDaPassiva = (p: Passo) => (p.nome === "Outras passivas" ? tr("Outras passivas") : p.nome);
const url = (o: Origem) => ("build" in o ? `build=${encodeURIComponent(o.build)}` : `criar=${encodeURIComponent(o.criar)}`);
/** Razão entre depois e antes; nulo quando não havia nada para comparar (a skill ainda não existia). */
const razao = (p: { de: Numeros; para: Numeros }, k: string) => (p.de[k] > 0 && p.para[k] > 0 ? p.para[k] / p.de[k] : null);
const mudou = (f: number | null): f is number => f !== null && Math.abs(f - 1) > 0.004;

/** Com `etapaDoGuia`, compara com essa etapa do guia e mostra o resultado em abas, para caber dentro de um painel. */
export function Evolucao({ origem, versao, livres, lado, etapaDoGuia }: { origem: Origem; versao: string; livres?: number; lado?: React.ReactNode; etapaDoGuia?: number }) {
  const chave = url(origem);
  const [r, setR] = useState<Resumo | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [par, setPar] = useState<[string, string] | null>(null);
  const [c, setC] = useState<Comparacao | null>(null);
  const [k, setK] = useState("");
  const abas = etapaDoGuia !== undefined;
  const contraEtapa = (d: Resumo): [string, string] | null => {
    const e = etapaDoGuia === undefined ? undefined : d.guia?.etapas[etapaDoGuia], n = d.fotos.length;
    return e && n ? [d.fotos[n - 1].id, e.id] : null;
  };
  useEffect(() => {
    let vivo = true;
    setErro(null); setC(null); setR(null); setPar(null);
    buscar<Resumo>(`/api/evolucao?${chave}`).then((d) => {
      if (!vivo) return;
      const n = d.fotos.length;
      setR(d);
      setK((antes) => (antes === "vida" || d.skills.some((s) => s.id === antes) ? antes : d.skills[0]?.id ?? "vida"));
      setPar(contraEtapa(d) ?? (n > 1 ? [d.fotos[n - 2].id, d.fotos[n - 1].id] : null));
    }).catch(() => vivo && setErro(tr("O PoB2 não conseguiu medir as fotos desta build.")));
    return () => { vivo = false; };
  }, [chave, versao]);
  useEffect(() => { const p = r && contraEtapa(r); if (p) setPar(p); }, [etapaDoGuia]);
  useEffect(() => {
    if (!par) return;
    let vivo = true;
    setC(null); setErro(null);
    buscar<Comparacao>(`/api/evolucao/comparar?${chave}&de=${par[0]}&ate=${par[1]}`).then((d) => vivo && setC(d))
      .catch(() => vivo && setErro(tr("Não deu para comparar estes dois momentos.")));
    return () => { vivo = false; };
  }, [par?.[0], par?.[1], chave, versao]);

  if (erro && !r) return <p className="aviso" role="alert"><b>{tr("Sem comparação.")}</b> {erro}</p>;
  if (!r) return <div className="esqueleto" style={{ height: 300 }} aria-busy="true" aria-label={tr("Medindo as fotos da build")} />;
  const medidas = [...r.skills.map((s) => ({ id: s.id, titulo: s.titulo, frase: s.titulo.toLowerCase(), pe: tr("por segundo, {0}", s.pt) })),
    { id: "vida", titulo: tr("Vida efetiva"), frase: tr("vida efetiva"), pe: tr("quanto golpe você aguenta") }];
  const ultima = r.fotos[r.fotos.length - 1];
  const nomeDe = (id: string) => (id === "0" ? tr("começo") : id.startsWith("guia") ? `${tr("guia")}${r.guia && r.guia.etapas.length > 1 ? ` (${r.guia.etapas.find((e) => e.id === id)?.nome})` : ""}`
    : (r.atos[+id - 1]?.nome ?? tr("Ato {0}", id)).toLowerCase());
  const contraGuia = !!par && par[1].startsWith("guia");
  const irAte = (id: string) => { const i = r.fotos.findIndex((f) => f.id === id); if (i > 0) setPar([r.fotos[i - 1].id, id]); };

  // em abas, os atos e a escolha da etapa vão para a aba "Por ato": o painel já diz contra qual etapa compara
  const cabeca = (
    <>
      <div className="ev-trilha" role="group" aria-label={tr("Atos")}>
        {r.atos.map((a) => {
          const i = r.fotos.findIndex((f) => f.ato === a.ato), foto = r.fotos[i], aqui = a.ato === r.atual;
          return (
            <button key={a.ato} disabled={i < 1} aria-pressed={par?.[1] === String(a.ato)} onClick={() => irAte(String(a.ato))}
              className={par?.[1] === String(a.ato) ? "ate" : par?.[0] === String(a.ato) ? "de" : undefined}>
              <b>{a.nome}</b><small>{foto ? (aqui ? tr("agora, nível {0}", foto.nivel) : tr("✓, nível {0}", foto.nivel)) : a.ato < r.atual ? tr("sem foto") : tr("ainda não")}</small>
            </button>
          );
        })}
      </div>
      {r.guia && r.guia.etapas.length > 0 && (
        <div className="bloco ev-guia">
          <p><b>{tr("Quanto falta para o guia?")}</b> <span className="rotulo">{tr("A sua build de agora contra a mesma build com tudo o que ele pede.")}</span></p>
          <div className="campo"><select aria-label={tr("Etapa do guia para comparar")} value={contraGuia ? par![1] : ""}
            onChange={(e) => { if (e.target.value) setPar([ultima.id, e.target.value]); else if (r.fotos.length > 1) irAte(ultima.id); else setPar(null); }}>
            <option value="">{contraGuia ? tr("Voltar aos meus atos") : tr("Escolha a etapa")}</option>
            {r.guia.etapas.map((e) => <option key={e.id} value={e.id}>{e.nivel ? tr("{0}, nível {1}", e.nome, e.nivel) : e.nome}</option>)}
          </select></div>
        </div>
      )}
    </>
  );
  return (
    <div className={abas ? "ev ev-abas" : "ev"}>
      {!(abas && par && c) && cabeca}
      {!par && <PrimeiraFoto r={r} foto={ultima} medidas={medidas} />}
      {par && !c && !erro && (
        <section className="bloco" aria-busy="true"><p className="rotulo">{tr("Do {0} para o {1}", nomeDe(par[0]), nomeDe(par[1]))}</p>
          <div className="esqueleto" style={{ height: 130, marginTop: 12 }} /><p className="regra" style={{ marginTop: 12 }}>{tr("Pondo uma mudança por vez no PoB2. Pode levar até meio minuto na primeira vez.")}</p></section>
      )}
      {erro && <p className="aviso" role="alert"><b>{tr("Sem comparação.")}</b> {erro}</p>}
      {par && c && <Comparado key={par.join()} {...{ r, c, par, medidas, k, setK, setPar, irAte, nomeDe, contraGuia, livres, lado, abas }} cabeca={abas ? cabeca : null} />}
    </div>
  );
}

type Medida = { id: string; titulo: string; frase: string; pe: string };

function PrimeiraFoto({ r, foto, medidas }: { r: Resumo; foto?: Foto; medidas: Medida[] }) {
  const fim = r.atos.find((a) => a.ato === r.atual);
  if (!foto) return <p className="vazio">{tr("Ainda não há foto desta build.")}</p>;
  return (
    <section className="bloco ev-primeira">
      <h2>{tr("A primeira foto é esta")}</h2>
      <p className="sub">{fim && r.atual < 7 ? tr("Ela acompanha o personagem até o nível {0}, quando o {1} termina. No próximo ato aparece aqui o que mudou e quanto cada troca rendeu.", fim.nivel, fim.nome.toLowerCase())
        : tr("A comparação por ato começa no próximo personagem, desde o ato 1.")}</p>
      <dl>{medidas.map((m) => <div key={m.id}><dt>{m.titulo}</dt><dd>{num(foto.numeros[m.id] ?? 0)}</dd><small>{m.pe}</small></div>)}</dl>
    </section>
  );
}

function Comparado({ r, c, par, medidas, k, setK, setPar, irAte, nomeDe, contraGuia, livres, lado, abas, cabeca }: {
  r: Resumo; c: Comparacao; par: [string, string]; medidas: Medida[]; k: string; setK: (k: string) => void; setPar: (p: [string, string]) => void;
  irAte: (id: string) => void; nomeDe: (id: string) => string; contraGuia: boolean; livres?: number; lado?: React.ReactNode; abas: boolean; cabeca: React.ReactNode;
}) {
  const [aba, setAba] = useState("forca");
  const A = c.de.numeros, B = c.ate.numeros, m = medidas.find((x) => x.id === k) ?? medidas[0];
  const total = razao({ de: A, para: B }, k);
  const nomeDo = (p: Passo) => (p.tipo === "peca" ? c.ate.itens[p.slot!] ? nomeDaPeca(c.ate.itens[p.slot!]) : tr("Sem {0}", SLOTS[p.slot!].toLowerCase())
    : p.tipo === "suporte" ? p.entrou!.map((g) => g.pt).join(tr(" e ")) || tr("Menos suportes em {0}", p.skill!.pt) : nomeDaPassiva(p));
  const detalhe = (p: Passo) => (p.tipo === "peca" ? SLOTS[p.slot!] : p.tipo === "suporte" ? tr("Suporte em {0}", p.skill!.pt) : p.tipo === "skill" ? tr("Skill nova") : p.tipo === "nivel" ? tr("Com as gemas que sobem junto")
    : p.tipo === "resto" ? tr("O que não deu para separar") : p.tipo === "devolvida" ? tr("Pontos que saíram") : p.pontos === 1 ? tr("{0}, 1 ponto com o caminho", p.tipo === "ascendencia" ? tr("Ascendência") : tr("Passiva"))
    : tr("{0}, {1} pontos com o caminho", p.tipo === "ascendencia" ? tr("Ascendência") : tr("Passiva"), p.pontos));
  const forca = useMemo(() => c.passos.map((p) => ({ p, f: razao(p, k) })).filter((x): x is { p: Passo; f: number } => mudou(x.f)).sort((a, b) => b.f - a.f), [c, k]);
  const subiram = forca.filter((x) => x.f > 1), maior = Math.max(...forca.map((x) => Math.abs(Math.log(x.f))), 0.01);
  const pecas = c.passos.filter((p) => p.tipo === "peca"), virada = forca.find((x) => x.p.tipo === "peca" && x.f > 1.01);
  const suportes = c.passos.filter((p) => p.tipo === "suporte" || (p.tipo === "skill" && (contraGuia || r.skills.some((s) => s.nome === p.skill!.nome))));
  const passivas = c.passos.filter((p) => p.tipo === "passiva" || p.tipo === "ascendencia" || p.tipo === "devolvida");
  const iguais = Object.keys(SLOTS).filter((s) => c.ate.itens[s] && !pecas.some((p) => p.slot === s));
  const fortes = passivas.filter((p) => p.tipo === "passiva" && p.nome !== "Outras passivas").length;
  const quantos = ([[pecas.length, tr("1 peça"), tr("{0} peças", pecas.length)], [suportes.reduce((n, p) => n + p.entrou!.length, 0), tr("1 suporte novo"), tr("{0} suportes novos", suportes.reduce((n, p) => n + p.entrou!.length, 0))],
    [fortes, tr("1 passiva forte"), tr("{0} passivas fortes", fortes)]] as [number, string, string][]).filter(([n]) => n).map(([n, um, varios]) => (n === 1 ? um : varios));
  const ganhos = (p: Passo) => {
    const g = medidas.map((x) => [x, razao(p, x.id)] as const).filter((x): x is [Medida, number] => mudou(x[1]));
    return g.length ? g.map(([x, f]) => <span key={x.id}><b className={cor(f)}>{sinal(f)}</b> {x.frase}</span>) : <span>{tr("Não muda dano nem vida efetiva")}</span>;
  };
  const fotosAntes = r.fotos.filter((f) => contraGuia || f.ato < +par[1]);

  const veredito = (
      <section className="bloco ev-veredito">
        <div>
          <p className="rotulo">{tr("Do {0} para o {1}", nomeDe(par[0]), nomeDe(par[1]))}</p>
          <div><span className={"placa entra" + (total !== null && total < 1 ? " neutra" : "")}>{total === null ? (B[k] > 0 ? num(B[k]) : "0") : vezes(total)}</span></div>
          <p className="porque">
            {total === null ? (B[k] > 0 ? tr("de {0}. Antes esta skill ainda não estava na build.", m.frase) : tr("de {0}. A skill ainda não está na build.", m.frase))
              : contraGuia ? (total >= 2 ? tr("mais {0}, se você tivesse tudo o que o guia pede.", m.frase) : tr("de {0}, se você tivesse tudo o que o guia pede.", m.frase))
              : total >= 2 ? tr("mais {0}.", m.frase) : tr("de {0}.", m.frase)}
            {quantos.length > 0 && <> {contraGuia ? tr("Falta trocar ou pôr: {0}.", listar(quantos)) : tr("O que mudou: {0}.", listar(quantos))}</>}
            {subiram[0] && <> {contraGuia ? tr("O que mais pesa é") : tr("O que mais pesou foi")} <b>{nomeDo(subiram[0].p)}</b>{tr(", com {0}", sinal(subiram[0].f))}{subiram[1] && <>{tr("; depois,")} <b>{nomeDo(subiram[1].p)}</b>{tr(", com {0}", sinal(subiram[1].f))}</>}.</>}
          </p>
        </div>
        <div className="ev-ao-lado">
          {!contraGuia && fotosAntes.length > 1 && (
            <label className="campo"><span className="rotulo">{tr("Comparar com")}</span>
              <select value={par[0]} onChange={(e) => setPar([e.target.value, par[1]])}>
                {[...fotosAntes].reverse().map((f) => <option key={f.id} value={f.id}>{f.ato === 0 ? tr("O começo") : r.atos[f.ato - 1].nome}</option>)}
              </select></label>
          )}
          {virada && (
            <div className="ev-virada">
              <Figura p={c.de.itens[virada.p.slot!]} antes />
              <div className="seta"><b className="sit-ok">{sinal(virada.f)}</b>
                <svg viewBox="0 0 60 16" width="60" height="16" aria-hidden="true"><path d="M0 8h54M47 2l7 6-7 6" fill="none" stroke="currentColor" strokeWidth="2" /></svg>
                <small>{tr("a peça da virada")}</small></div>
              <Figura p={c.ate.itens[virada.p.slot!]} />
            </div>
          )}
        </div>
      </section>
  );
  const medidasEl = (
      <div className="ev-medidas">
        {medidas.map((x) => {
          const teto = Math.max(...r.fotos.map((f) => f.numeros[x.id] ?? 0), contraGuia ? B[x.id] : 0, 1), f = razao({ de: A, para: B }, x.id);
          const colunas = [...r.fotos.map((y) => ({ id: y.id, rotulo: y.ato === 7 ? tr("Fim") : String(y.ato), nome: y.ato === 0 ? tr("Começo") : r.atos[y.ato - 1].nome, v: y.numeros[x.id] ?? 0 })),
            ...(contraGuia ? [{ id: par[1], rotulo: tr("Guia"), nome: tr("Com tudo do guia"), v: B[x.id] }] : [])];
          return (
            <section key={x.id} className={"bloco ev-medida" + (x.id === k ? " ativa" : "")}>
              <button className="ev-numero" aria-pressed={x.id === k} onClick={() => setK(x.id)}>
                <h2>{x.titulo}</h2><span className="valor">{num(B[x.id] ?? 0)}</span>
                <span className={f === null ? "rotulo" : cor(f)}>{f === null ? tr("sem comparação") : contraGuia ? tr("{0} com o guia", vezes(f)) : tr("{0} desde o {1}", vezes(f), nomeDe(par[0]))}</span><small>{x.pe}</small>
              </button>
              <div className="ev-colunas" role="group" aria-label={tr("{0} por ato", x.titulo)}>
                {colunas.map((y, i) => (
                  <button key={y.id} className={y.id === par[1] ? "ate" : y.id === par[0] ? "de" : undefined} disabled={i === 0 || y.id.startsWith("guia")} onClick={() => irAte(y.id)}
                    title={`${y.nome}: ${num(y.v, y.v < 100 ? 1 : 0)}`} aria-label={`${y.nome}: ${num(y.v)}`}>
                    <b>{num(y.v)}</b><i style={{ height: Math.max(2, (y.v / teto) * 84) }} /><small>{y.rotulo}</small>
                  </button>
                ))}
              </div>
            </section>
          );
        })}
      </div>
  );
  const forcaEl = (
        <section className="bloco">
          {abas && medidas.length > 1 && <div className="segmentos" role="group" aria-label={tr("Medida")}>{medidas.map((x) => <button key={x.id} aria-pressed={x.id === k} onClick={() => setK(x.id)}>{x.titulo}</button>)}</div>}
          <h2>{contraGuia ? (k === "vida" ? tr("De onde viria a {0}", m.frase) : tr("De onde viria o {0}", m.frase)) : k === "vida" ? tr("De onde veio a {0}", m.frase) : tr("De onde veio o {0}", m.frase)}</h2>
          {forca.length === 0 ? <p className="vazio">{tr("Nada do que mudou mexeu nesta medida.")}</p> : (
            <ul className="ev-forca">
              {forca.map((x, i) => (
                <li key={i}><span>{nomeDo(x.p)}<small>{detalhe(x.p)}</small></span><b className={cor(x.f)}>{sinal(x.f)}</b>
                  <span className="trilho"><i style={{ width: `${Math.max(1.5, (Math.abs(Math.log(x.f)) / maior) * 100)}%` }} /></span></li>
              ))}
            </ul>
          )}
          <p className="regra">{tr("Cada ganho vale em cima do anterior, na ordem em que o painel fez a conta: nível, peças, suportes e passivas. Eles se multiplicam, não se somam.")}</p>
        </section>
  );
  const resEl = (
          <section className="bloco">
            <h2>{tr("Resistências")}</h2>
            <ul className="ev-res">
              {RES.map(([id, nome]) => (
                <li key={id}><span>{nome}</span>
                  <span className="barra-res"><i style={{ width: `${Math.max(0, Math.min(100, (B[id] / 75) * 100))}%`, background: `var(--${id})` }} />{A[id] > 0 && <u style={{ left: `${Math.min(100, (A[id] / 75) * 100)}%` }} />}</span>
                  <b>{num(B[id])}%</b><small>{B[id] !== A[id] ? tr("era {0}%", num(A[id])) : tr("igual")}</small></li>
              ))}
            </ul>
            <p className="regra">{tr("O fim da barra é o limite de 75%. O risco marca onde estava.")}{!contraGuia && tr(" O jogo tira 10% de fogo, gelo e raio a cada ato.")}</p>
          </section>
  );
  const atras = !contraGuia && !r.plano && <ParaTras r={r} c={c} ate={+par[1]} livres={livres} />;
  const pecasEl = (pecas.length > 0 || iguais.length > 0) && (
        <section className="bloco">
          <h2>{contraGuia ? tr("O que você usa e o que o guia usa") : tr("O que você usava e o que usa agora")}</h2>
          {pecas.length > 0 && <div className="ev-cabeca" aria-hidden="true"><span /><span>{contraGuia ? tr("Você") : tr("No {0}", nomeDe(par[0]))}</span><span>{contraGuia ? tr("O guia") : tr("No {0}", nomeDe(par[1]))}</span><span>{contraGuia ? tr("O que a troca daria") : tr("O que a troca deu")}</span></div>}
          {pecas.map((p) => (
            <article key={p.slot} className="ev-troca"><h3>{SLOTS[p.slot!]}</h3><DetalheDaPeca p={c.de.itens[p.slot!]} antes /><DetalheDaPeca p={c.ate.itens[p.slot!]} /><div className="ev-deu">{ganhos(p)}</div></article>
          ))}
          {iguais.length > 0 && (
            <><h3 className="ev-iguais-titulo">{tr("Ficou igual")}</h3>
              <ul className="ev-iguais">{iguais.map((s) => {
                const p = c.ate.itens[s], n = c.desde[s], velha = n !== undefined && +par[1] - n >= 2;
                return <li key={s}><Imagem p={p} /><span><b>{nomeDaPeca(p)}</b><small>{SLOTS[s]}{n ? tr(", do ato {0}", n) : ""}{velha && <em>. {tr("▲ {0} atos sem trocar", +par[1] - n)}</em>}</small></span></li>;
              })}</ul></>
          )}
        </section>
  );
  const passivasEl = (
        <section className="bloco">
          <h2>{contraGuia ? tr("Passivas que faltam") : tr("Passivas novas")}</h2>
          {passivas.length === 0 ? <p className="vazio">{tr("Nenhuma passiva mudou.")}</p> : (
            <ul className="ev-passivas">{passivas.map((p, i) => (
              <li key={i}><div><b>{nomeDaPassiva(p)}</b><small>{p.efeitos?.length ? p.efeitos.join(". ") + "." : Math.abs(p.pontos ?? 0) === 1 ? tr("1 ponto") : tr("{0} pontos", Math.abs(p.pontos ?? 0))}</small></div><span>{ganhos(p)}</span></li>
            ))}</ul>
          )}
        </section>
  );
  const skillsEl = (
        <section className="bloco">
          <h2>{tr("Skills e suportes")}</h2>
          {suportes.length === 0 ? <p className="vazio">{tr("Os suportes são os mesmos.")}</p> : suportes.map((p) => (
            <div key={p.skill!.nome} className="ev-skill">
              <Encaixe nome={p.skill!.pt} icone={p.skill!.icone} />
              <div><b>{p.skill!.pt}</b><small>{p.tipo === "skill" ? tr("Skill nova na build") : tr("Suportes trocados")}</small></div>
              <ul>{p.entrou!.map((g) => <li key={g.nome}><span className="sit-ok">+ {contraGuia ? tr("falta") : tr("entrou")}</span> {g.pt}</li>)}{p.saiu!.map((g) => <li key={g.nome}><span className="sit-erro">− {contraGuia ? tr("sobra") : tr("saiu")}</span> {g.pt}</li>)}</ul>
            </div>
          ))}
        </section>
  );
  if (abas) {
    const todas: [string, string, React.ReactNode][] = [
      ["forca", contraGuia ? tr("De onde viria") : tr("De onde veio"), forcaEl], ["pecas", tr("Peças"), pecasEl || <p className="atr-vazio">{tr("Nenhuma peça mudou.")}</p>],
      ["passivas", tr("Passivas"), passivasEl], ["skills", tr("Skills e suportes"), skillsEl], ["ato", tr("Por ato"), <>{cabeca}{medidasEl}{resEl}{lado}{atras}</>],
    ];
    const escolhida = todas.find((x) => x[0] === aba) ?? todas[0];
    return (
      <>
        {veredito}
        <div className="atr-abas" role="tablist">{todas.map(([id, nome]) => <button key={id} role="tab" aria-selected={id === escolhida[0]} onClick={() => setAba(id)}>{nome}</button>)}</div>
        <div className="ev-rola" key={escolhida[0]}>{escolhida[2]}</div>
      </>
    );
  }
  return (
    <>
      {veredito}
      {medidasEl}
      <div className="ev-duas">{forcaEl}<div className="coluna">{resEl}{lado}{atras}</div></div>
      {pecasEl}
      <div className="ev-duas">{passivasEl}{skillsEl}</div>
    </>
  );
}

function ParaTras({ r, c, ate, livres }: { r: Resumo; c: Comparacao; ate: number; livres?: number }) {
  const velhas = Object.entries(c.desde).filter(([, n]) => n > 0 && ate - n >= 2), vazios = Object.keys(SLOTS).filter((s) => s !== "Weapon 2" && !c.ate.itens[s]);
  const baixas = RES.slice(0, 3).filter(([id]) => c.ate.numeros[id] < 40), B = c.ate.numeros, agora = ate === r.atual;
  const itens = [
    velhas.length > 0 && [velhas.length > 1 ? tr("{0} peças de 2 atos atrás ou mais", velhas.length) : tr("Uma peça de 2 atos atrás ou mais"), velhas.map(([s]) => `${nomeDaPeca(c.ate.itens[s])} (${SLOTS[s].toLowerCase()})`).join(", ") + "."],
    vazios.length > 0 && [vazios.length > 1 ? tr("Lugares vazios") : tr("Um lugar vazio"), vazios.map((s) => SLOTS[s]).join(", ") + "."],
    baixas.length > 0 && [tr("Resistência baixa"), baixas.map(([id, nome]) => `${nome.toLowerCase()} ${num(B[id])}%`).join(", ") + (ate < 7 ? tr(". O próximo ato tira mais 10%.") : ".")],
    agora && livres && livres > 0 && [livres === 1 ? tr("1 ponto de passiva sem usar") : tr("{0} pontos de passiva sem usar", livres), tr("Dá para gastar antes do próximo ato.")],
  ].filter(Boolean) as [string, string][];
  if (!itens.length) return null;
  return (
    <section className="bloco ev-atras">
      <h2>{agora ? (ate < 7 ? tr("Antes de entrar no {0}", r.atos[ate].nome.toLowerCase()) : tr("O que ainda dá para melhorar")) : tr("O que ficou para trás no ato {0}", ate)}</h2>
      <ul>{itens.map(([t, d]) => <li key={t}><b>{t}</b><span>{d}</span></li>)}</ul>
    </section>
  );
}

const Imagem = ({ p }: { p?: Peca }) => (p ? <Arte src={`/api/icone/item?base=${encodeURIComponent(p.imagem)}&nome=${encodeURIComponent(p.raridade === "UNIQUE" ? p.nome : "")}&raridade=${p.raridade === "UNIQUE" ? "UNIQUE" : "RARE"}`} /> : null);

const Figura = ({ p, antes }: { p?: Peca; antes?: boolean }) => (
  <figure className={antes ? "era" : "e"}><span><Imagem p={p} /></span><figcaption>{nomeDaPeca(p)}</figcaption></figure>
);

function DetalheDaPeca({ p, antes }: { p?: Peca; antes?: boolean }) {
  if (!p) return <div className={"ev-peca nada" + (antes ? " antes" : "")}><span className="im" /><small>{tr("Vazio")}</small></div>;
  const mods = [...p.implicitos, ...p.mods];
  return (
    <div className={"ev-peca" + (antes ? " antes" : "")}>
      <span className="im"><Imagem p={p} /></span>
      <div><b className={antes ? undefined : `ev-${RARIDADE[p.raridade] ?? "normal"}`}>{nomeDaPeca(p)}</b>{mods.length ? <ul>{mods.map((m, i) => <li key={i}>{m}</li>)}</ul> : <small>{p.raridade === "UNIQUE" ? tr("O guia não diz os mods") : tr("Comum, sem mods")}</small>}</div>
    </div>
  );
}
