import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Arvore, type ArvoreDados } from "./Arvore";
import { Encaixe, LinkTrade, buscar, enviar, pctComSinal } from "./base";
import type { BuildListada } from "./tipos";
import { Evolucao } from "./Evolucao";
import { LOCAL, tr } from "./idioma";

type Papel = "mapa" | "chefe";
interface Classe { nome: string; pt: string; armas: string[]; asc: { id: number; nome: string; pt: string }[] }
interface Ato { ato: number; nome: string; de: number; nivel: number; missoes: number; penalidade: number; escolhas?: number }
interface Listada { id: string; nome: string; classe: string; ato: string; nivel: number; skills: string[]; escolhas: number }
interface Inicio { classes: Classe[]; armas: Record<string, string>; atos: Ato[]; nivel_da_lista: number; builds: Listada[] }
interface Skill { id: string; nome: string; pt: string; icone: string | null; desde: number; varios: boolean; dano: number; tags: string[]; descricao?: string | null }
interface Escolha {
  tipo: "no" | "suporte" | "arma" | "tirou" | "skill" | "peca" | "sem_peca"; em?: string; lugar?: string; sua?: boolean; nome: string; ato: number; efeitos: string[]; dano: number; vida: number; por: Partial<Record<Papel, number>>;
  pontos?: number; papel?: Papel; no_lugar?: string | null; icone?: string | null; motivo?: string | null; nota: string;
}
interface Build {
  id: string; nome: string; classe: string; classe_pt: string; arma: string; arma_pt: string; base_pt: string | null; asc: string | null; asc_pt: string | null; ascs: Classe["asc"];
  ideia: string; ato: number; comecou_no: number; nivel: number; skills: Record<Papel, Skill>; papeis: Papel[]; vestidas: Vestida[]; ligados: Partial<Record<Papel, { gema: string; pt: string; icone: string | null }[]>>; escolhas: Escolha[]; arquivo: string; personagem?: string | null;
  comeco: Medida; agora: Medida; pontos: { usados: number; total: number; livres: number; asc: number }; atos: Ato[]; mudou: number;
}
interface Vestida { slot: string; lugar: string; nome: string; efeitos: string[]; sua: boolean; ato: number; nao_lidas: string[] | null }
interface Sugestao { slot: string; lugar: string; base_pt: string; desde: number; linhas: string[]; dano: number; vida: number; por: Partial<Record<Papel, number>>; trade: string | null }
interface Medida { danos: Partial<Record<Papel, number>>; vida: number; pura?: number; res: number; gelo?: number; raio?: number; caos: number }
interface No { id: number; nome: string; efeitos: string[]; pontos: number; caminho: number[]; dano: number; vida: number; por: Partial<Record<Papel, number>>; rotulo?: string; so?: number; passa: { nome: string; efeitos: string[] }[] }
interface Suporte { no_lugar: string | null; nome: string; pt: string; icone: string | null; dano: number; novo: boolean; descricao: string | null }
interface Passos {
  arma: { pt: string; desde: number; dano: number; vida: number; por: Partial<Record<Papel, number>> } | null; opcoes: No[]; asc: No[];
  liberam: (Skill & { papel: Papel })[]; esperam: (Skill & { papel: Papel })[]; pegar: { area: string; nivel: number; como: string; da: string[] }[];
}
interface VistaDoAto { numeros: Medida | null; depois: number; pontos: number; liberam: Passos["liberam"]; pegar: Passos["pegar"] }
interface Aula { placa: string; porque: string; partes: [string, number][]; cresce: [string, number][]; engana: [string, string][]; cego: string[]; pecas: string[] }
interface Asc { id: number; nome: string; pt: string; medidos: number; nos: No[] }

const FASES = [tr("Sua ideia"), tr("A aula"), tr("Roteiro"), tr("Evolução")];
const PAPEL: Record<Papel, string> = { mapa: tr("mapa"), chefe: tr("chefe") };
const num = (v: number) => v.toLocaleString(LOCAL, { maximumFractionDigits: v < 100 ? 1 : 0 });
const pontos = (n: number) => (n === 1 ? tr("1 ponto") : tr("{0} pontos", n));
const igualNosDois = (b: Build) => b.skills.mapa.id === b.skills.chefe.id;
const recado = (e: unknown) => (e instanceof Error ? e.message : tr("Não deu certo."));

export function TelaCriar({ cheio }: { cheio: (sim: boolean) => void }) {
  const [inicio, setInicio] = useState<Inicio | null>(null);
  const [b, setB] = useState<Build | null>(null);
  const [fase, setFase] = useState(0);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [arvore, setArvore] = useState<number[] | "livre" | null>(null);
  const reler = useCallback(() => buscar<Inicio>("/api/criar/inicio").then(setInicio).catch(() => setErro(tr("O motor do PoB2 não respondeu. A tela Criar build precisa dele."))), []);
  useEffect(() => { reler(); }, [reler]);
  useEffect(() => {
    const id = localStorage.getItem("criar-aberta");
    if (id) buscar<Build>(`/api/criar/${id}`).then((x) => { setB(x); setFase(2); }).catch(() => localStorage.removeItem("criar-aberta"));
  }, []);
  useEffect(() => { cheio(arvore !== null); return () => cheio(false); }, [arvore !== null]);
  useEffect(() => { if (!aviso) return; const t = setTimeout(() => setAviso(null), 4200); return () => clearTimeout(t); }, [aviso]);
  const abrir = (x: Build | null, f = 2) => {
    setB(x); setFase(x ? f : 0);
    if (x) localStorage.setItem("criar-aberta", x.id); else { localStorage.removeItem("criar-aberta"); reler(); }
    document.querySelector(".conteudo")?.scrollTo(0, 0);
  };
  const ir = (f: number) => { setFase(f); document.querySelector(".conteudo")?.scrollTo(0, 0); };

  if (b && arvore !== null) {
    return <NaArvore b={b} foco={arvore === "livre" ? null : arvore} voltar={() => setArvore(null)}
      escolheu={(x, nome) => { setB(x); setArvore(null); setAviso(tr("{0} entrou na build. Tudo foi medido de novo.", nome)); }} />;
  }
  return (
    <main className="tela entra cr">
      {erro && <p className="aviso" role="alert"><b>{tr("Não deu.")}</b> {erro}</p>}
      {b && (
        <div className="cr-fases" role="group" aria-label={tr("Etapas")}>
          {FASES.map((f, i) => <button key={f} aria-pressed={i === fase} onClick={() => ir(i)}>{f}</button>)}
          <button className="cr-minhas" onClick={() => abrir(null)}>{tr("Minhas criações")}</button>
        </div>
      )}
      {!inicio ? !erro && <div className="esqueleto" style={{ height: 360 }} aria-busy="true" aria-label={tr("Carregando o PoB2")} />
        : !b ? <Comeco inicio={inicio} abrir={abrir} reler={reler} />
        : fase === 0 ? <Ideia b={b} mudar={setB} />
        : fase === 1 ? <Aulas b={b} mudar={setB} proximo={() => ir(2)} />
        : fase === 2 ? <Roteiro b={b} mudar={setB} avisar={setAviso} verArvore={setArvore} aula={() => ir(1)} evolucao={() => ir(3)} ideia={() => ir(0)} />
        : <NaEvolucao b={b} mudar={setB} />}
      {aviso && <p className="cr-recado" role="status">{aviso}</p>}
    </main>
  );
}

// ---- começar -----------------------------------------------------------------
function Comeco({ inicio, abrir, reler }: { inicio: Inicio; abrir: (b: Build, fase?: number) => void; reler: () => void }) {
  const [classe, setClasse] = useState(() => inicio.classes.find((c) => c.nome === "Shadow")?.nome ?? inicio.classes[0].nome);
  const da = inicio.classes.find((c) => c.nome === classe)!;
  const [arma, setArma] = useState(da.armas[0]);
  const [skills, setSkills] = useState<Skill[] | null>(null);
  const [papel, setPapel] = useState<Partial<Record<Papel, string>>>({});
  const [ideia, setIdeia] = useState("");
  const [ato, setAto] = useState(1);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => {
    let vivo = true;
    setSkills(null); setPapel({}); setErro(null);
    buscar<Skill[]>(`/api/criar/skills?classe=${classe}&arma=${encodeURIComponent(arma)}`).then((s) => vivo && setSkills(s)).catch(() => vivo && setErro(tr("O PoB2 não conseguiu listar as skills.")));
    return () => { vivo = false; };
  }, [classe, arma]);
  const a = inicio.atos[ato - 1], achar = (p: Papel) => skills?.find((s) => s.id === papel[p]);
  const prontas = achar("mapa") && achar("chefe"), cedo = prontas && Math.min(achar("mapa")!.desde, achar("chefe")!.desde) > a.nivel;
  const criar = async () => {
    setOcupado(true); setErro(null);
    try { abrir(await enviar<Build>("/api/criar", { classe, arma, ...papel, ato, ideia }), 1); } catch (e) { setErro(recado(e)); }
    setOcupado(false);
  };
  return (
    <>
      <header className="cr-entrada"><h1 className="titulo">{tr("O que você quer jogar?")}</h1>
        <p className="porque">{tr("Escolha uma skill para limpar mapa e outra para matar chefe. O app explica o que faz cada uma crescer e monta o roteiro com você, ato por ato.")}</p></header>
      {inicio.builds.length > 0 && (
        <section className="bloco"><h2>{tr("Minhas criações")}</h2>
          <ul className="cr-lista">{inicio.builds.map((x) => (
            <li key={x.id}><div><b>{x.nome}</b><small>{x.escolhas === 1 ? tr("{0}, nível {1}. 1 escolha", x.ato, x.nivel) : tr("{0}, nível {1}. {2} escolhas", x.ato, x.nivel, x.escolhas)}</small></div>
              <button className="botao solido" onClick={() => buscar<Build>(`/api/criar/${x.id}`).then((y) => abrir(y))}>{tr("Continuar")}</button>
              <button className="botao" onClick={() => { if (confirm(tr("Apagar \"{0}\"? As escolhas e anotações dela somem e não voltam.", x.nome))) fetch(`/api/criar/${x.id}`, { method: "DELETE" }).then(reler); }}>{tr("Apagar")}</button></li>
          ))}</ul>
        </section>
      )}
      <section className="bloco cr-ideia">
        <div className="campos">
          <label className="campo"><span className="rotulo">{tr("Classe")}</span><select value={classe} onChange={(e) => { const c = inicio.classes.find((x) => x.nome === e.target.value)!; setClasse(c.nome); setArma(c.armas[0]); }}>
            {inicio.classes.map((c) => <option key={c.nome} value={c.nome}>{c.pt}</option>)}</select></label>
          <label className="campo"><span className="rotulo">{tr("Arma")}</span><select value={arma} onChange={(e) => setArma(e.target.value)}>
            <optgroup label={tr("Da classe")}>{da.armas.map((x) => <option key={x} value={x}>{inicio.armas[x]}</option>)}</optgroup>
            <optgroup label={tr("Outras")}>{Object.keys(inicio.armas).filter((x) => !da.armas.includes(x)).map((x) => <option key={x} value={x}>{inicio.armas[x]}</option>)}</optgroup></select></label>
          <label className="campo"><span className="rotulo">{tr("Começar em")}</span><select value={ato} onChange={(e) => setAto(+e.target.value)}>
            {inicio.atos.map((x) => <option key={x.ato} value={x.ato}>{tr("{0}, até o nível {1}", x.nome, x.nivel)}</option>)}</select></label>
          <label className="campo"><span className="rotulo">{tr("Sua ideia, nas suas palavras (opcional)")}</span><textarea value={ideia} maxLength={600} onChange={(e) => setIdeia(e.target.value)} placeholder={tr("Ex.: envenenar o chefe e sumir")} /></label>
        </div>
        <div>
          <h2>{tr("As duas skills")}</h2>
          <div className="cr-papeis">{(["mapa", "chefe"] as const).map((p) => { const s = achar(p); return (
            <div key={p} className={s ? "tem" : undefined}>{s ? <Encaixe nome={s.pt} icone={s.icone} /> : <span />}<div><small>{p === "mapa" ? tr("Para limpar mapa") : tr("Para matar chefe")}</small><b>{s?.pt ?? tr("Escolha abaixo")}</b></div>{s && <button className="botao" aria-label={tr("Tirar {0}", s.pt)} onClick={() => setPapel((x) => ({ ...x, [p]: undefined }))}>{tr("Tirar")}</button>}</div>); })}</div>
          {!skills ? !erro && <><div className="esqueleto" style={{ height: 240 }} aria-busy="true" /><p className="regra">{tr("Medindo cada skill no PoB2. Na primeira vez de cada arma leva alguns segundos.")}</p></> : (
            <ul className="cr-skills" tabIndex={0} aria-label={tr("Skills desta arma")}>{skills.map((s) => (
              <li key={s.id}><Encaixe nome={s.pt} icone={s.icone} />
                <div><b>{s.pt}</b><small>{s.desde > 1 ? tr("A partir do nível {0}", s.desde) : tr("Desde o começo")}. {tr("{0} de dano num alvo só.", num(s.dano))}{s.varios ? "" : tr(" Pega um inimigo de cada vez.")}</small><OQueFaz nome={s.nome} /></div>
                {(["mapa", "chefe"] as const).map((p) => <button key={p} className="botao" aria-pressed={papel[p] === s.id} onClick={() => setPapel((x) => ({ ...x, [p]: x[p] === s.id ? undefined : s.id }))}>{p === "mapa" ? tr("Mapa") : tr("Chefe")}</button>)}</li>
            ))}</ul>
          )}
          <p className="regra">{tr("Dano no nível {0}, com arma comum e sem passiva, só para comparar. O PoB2 mede um alvo de cada vez. Pode ser a mesma skill nas duas.", inicio.nivel_da_lista)}</p>
          {erro && <p className="aviso" role="alert"><b>{tr("Não deu.")}</b> {erro}</p>}
          {cedo && <p className="aviso"><b>{tr("Ainda não.")}</b> {tr("Nenhuma das duas libera até o nível {0}. Troque uma delas ou comece mais adiante.", a.nivel)}</p>}
          <div className="acoes"><button className="acao" disabled={!prontas || !!cedo || ocupado} style={!prontas || cedo ? { opacity: 0.45 } : undefined} onClick={criar}>{ocupado ? tr("Montando…") : tr("Começar")}</button></div>
        </div>
      </section>
    </>
  );
}

/** A descrição do jogo, buscada só quando a pessoa abre. */
function OQueFaz({ nome }: { nome: string }) {
  const [texto, setTexto] = useState<string | null>(null);
  const abrir = () => { if (!texto) buscar<{ descricao: string | null }>(`/api/criar/descricao?nome=${encodeURIComponent(nome)}`).then((d) => setTexto(d.descricao ?? tr("Sem descrição em português."))).catch(() => setTexto(tr("Não deu para buscar a descrição agora."))); };
  return <details onToggle={(e) => e.currentTarget.open && abrir()}><summary>{tr("O que faz")}</summary><p>{texto ?? tr("Buscando…")}</p></details>;
}

/** A build em palavras: qual skill usar em cada hora e o que cada uma faz. */
function OQueEh({ b, mudar }: { b: Build; mudar: (b: Build) => void }) {
  const uma = igualNosDois(b);
  const [trocando, setTrocando] = useState<Papel | null>(null);
  if (trocando) return <TrocarSkill b={b} papel={trocando} fechar={(x) => { if (x) mudar(x); setTrocando(null); }} />;
  const botao = (p: Papel, texto: string) => <button className="botao" onClick={() => setTrocando(p)}>{texto}</button>;
  return (
    <ul className="cr-oque">{(uma ? (["mapa"] as const) : (["mapa", "chefe"] as const)).map((p) => { const s = b.skills[p]; return (
      <li key={p}><Encaixe nome={s.pt} icone={s.icone} /><div><small>{uma ? tr("Para tudo") : p === "mapa" ? tr("Para limpar mapa") : tr("Para matar chefe")}{s.desde > 1 ? tr(", a partir do nível {0}", s.desde) : tr(", desde o começo")}</small><b>{s.pt}</b>{s.descricao && <p>{s.descricao}</p>}<div className="acoes">{uma ? <>{botao("mapa", tr("Outra para mapa"))}{botao("chefe", tr("Outra para chefe"))}</> : botao(p, tr("Trocar esta skill"))}</div></div></li>); })}</ul>
  );
}

/** A lista de skills da arma, para pôr outra no lugar. */
function TrocarSkill({ b, papel, fechar }: { b: Build; papel: Papel; fechar: (b?: Build) => void }) {
  const [lista, setLista] = useState<Skill[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  useEffect(() => { buscar<Skill[]>(`/api/criar/skills?classe=${b.classe}&arma=${encodeURIComponent(b.arma)}`).then(setLista).catch(() => setErro(tr("O PoB2 não conseguiu listar as skills."))); }, [b.classe, b.arma]);
  const atual = b.skills[papel], n = b.ligados[papel]?.length ?? 0;
  const trocar = async (s: Skill) => { setOcupado(true); setErro(null); try { fechar(await enviar<Build>(`/api/criar/${b.id}/skill`, { papel, skill: s.id })); } catch (e) { setErro(recado(e)); setOcupado(false); } };
  return (
    <div style={{ marginTop: 20 }}>
      <h2>{tr("Qual skill entra no lugar de {0}?", atual.pt)}</h2>
      <p className="sub">{tr("Arma e passivas ficam.")}{n > 0 && !igualNosDois(b) ? (n === 1 ? tr(" O suporte dela sai, e o app mede quais servem na nova.") : tr(" Os {0} suportes dela saem, e o app mede quais servem na nova.", n)) : ""}{tr(" Dá para desfazer no roteiro.")}</p>
      {erro && <p className="aviso" role="alert"><b>{tr("Não deu.")}</b> {erro}</p>}
      {!lista ? !erro && <div className="esqueleto" style={{ height: 240 }} aria-busy="true" /> : <ul className="cr-skills" tabIndex={0} aria-label={tr("Skills desta arma")}>{lista.filter((s) => s.id !== atual.id).map((s) => (
        <li key={s.id}><Encaixe nome={s.pt} icone={s.icone} /><div><b>{s.pt}</b><small>{s.desde > 1 ? tr("A partir do nível {0}", s.desde) : tr("Desde o começo")}. {tr("{0} de dano num alvo só.", num(s.dano))}</small><OQueFaz nome={s.nome} /></div>
          <button className="botao" disabled={ocupado} onClick={() => trocar(s)}>{tr("Usar esta")}</button></li>))}</ul>}
      <div className="acoes"><button className="botao" onClick={() => fechar()}>{tr("Deixar como está")}</button></div>
    </div>
  );
}

function Ideia({ b, mudar }: { b: Build; mudar: (b: Build) => void }) {
  const [nome, setNome] = useState(b.nome), [ideia, setIdeia] = useState(b.ideia), [estado, setEstado] = useState("");
  const guardar = () => enviar<Build>(`/api/criar/${b.id}`, { nome, ideia }).then((x) => { mudar(x); setNome(x.nome); setEstado(tr("✓ Guardado.")); }).catch((e) => setEstado(recado(e)));
  return (
    <section className="bloco">
      <h1 className="titulo">{b.nome}</h1>
      <p className="sub">{b.classe_pt}{b.asc_pt ? `, ${b.asc_pt}` : ""}. {b.arma_pt}.</p>
      <OQueEh b={b} mudar={mudar} />
      <div className="coluna" style={{ maxWidth: 560, marginTop: 22 }}>
        <label className="campo"><span className="rotulo">{tr("Nome da build")}</span><input className="entrada" value={nome} maxLength={80} onChange={(e) => setNome(e.target.value)} /></label>
        <label className="campo"><span className="rotulo">{tr("Sua anotação sobre a ideia (opcional)")}</span><textarea value={ideia} maxLength={600} onChange={(e) => setIdeia(e.target.value)} placeholder={tr("O que você quer sentir jogando com ela?")} /></label>
      </div>
      <div className="acoes"><button className="botao solido" onClick={guardar}>{tr("Guardar")}</button><span role="status">{estado}</span></div>
      <p className="regra" style={{ marginTop: 14 }}>{tr("A anotação é só para você lembrar: ela não muda as contas nem o roteiro. Para trocar de classe ou de arma, comece outra build.")}</p>
    </section>
  );
}

// ---- a aula --------------------------------------------------------------------
function Aulas({ b, mudar, proximo }: { b: Build; mudar: (b: Build) => void; proximo: () => void }) {
  const [papel, setPapel] = useState<Papel>("mapa");
  const [a, setA] = useState<Aula | null>(null);
  const [ascs, setAscs] = useState<Asc[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => { let vivo = true; setA(null); buscar<Aula>(`/api/criar/${b.id}/aula?papel=${papel}`).then((x) => vivo && setA(x)).catch(() => vivo && setErro(tr("O PoB2 não conseguiu medir a skill."))); return () => { vivo = false; }; }, [b.id, b.ato, papel]);
  useEffect(() => { let vivo = true; buscar<Asc[]>(`/api/criar/${b.id}/ascendencias`).then((x) => vivo && setAscs(x)).catch(() => {}); return () => { vivo = false; }; }, [b.id, b.mudou]);
  const s = b.skills[papel], maior = a?.cresce[0]?.[1] ?? 1;
  const ligar = (nome: string) => enviar<Build>(`/api/criar/${b.id}`, { asc: nome }).then(mudar).catch((e) => setErro(recado(e)));
  return (
    <>
      {!igualNosDois(b) && <div className="cr-fases" role="group" aria-label={tr("Qual skill")}>{(["mapa", "chefe"] as const).map((p) => <button key={p} aria-pressed={p === papel} onClick={() => setPapel(p)}>{b.skills[p].pt}: {PAPEL[p]}</button>)}</div>}
      {erro && <p className="aviso" role="alert"><b>{tr("Não deu.")}</b> {erro}</p>}
      {!a ? <div className="esqueleto" style={{ height: 320 }} aria-busy="true" aria-label={tr("Testando a skill no PoB2")} /> : <>
        <section className="bloco">
          <p className="rotulo">{tr("{0}, nível {1}", s.pt, Math.max(b.nivel, s.desde))}</p>
          <div style={{ marginTop: 8 }}><span className="placa media entra" key={papel}>{a.placa}</span></div>
          {s.descricao && <p className="sub" style={{ marginTop: 14 }}>{s.descricao}</p>}
          <p className="porque">{a.porque}</p>
          {a.partes.length > 1 && <><div className="cr-partes">{a.partes.map(([n, v]) => <span key={n} style={{ flex: `${v} 1 0` }}>{n} {Math.round(v)}%</span>)}</div><p className="regra">{tr("Parte de cada um no dano por segundo, com a skill batendo sem parar num alvo.")}</p></>}
        </section>
        <div className="ev-duas">
          <section className="bloco"><h2>{tr("O que faz ela crescer")}</h2>
            <ul className="ev-forca">{a.cresce.map(([n, v]) => <li key={n}><span>{n}</span><b className="sit-ok">{pctComSinal(v)}</b><span className="trilho"><i style={{ width: `${(v / maior) * 100}%` }} /></span></li>)}</ul>
            <p className="regra">{tr("Cada linha foi testada sozinha num anel. Sem arma boa, dano fixo pesa muito; com arma boa, pesa menos.")}</p></section>
          <section className="bloco"><h2>{tr("Parece bom, mas não rende")}</h2>
            <ul className="cr-linhas">{a.engana.map(([t, d]) => <li key={t}><b>{t}</b><span>{d}</span></li>)}</ul>
            {a.cego.length > 0 && <><h2>{tr("O que o PoB2 ainda não sabe")}</h2><p className="sub">{tr("{0}: deu zero, mas a skill é desse tipo. A falha é do PoB2, que ainda não marca isso nela. Compare no jogo antes de descartar.", a.cego.join(", "))}</p></>}
          </section>
        </div>
      </>}
      <section className="bloco"><h2>{tr("Qual ascendência combina")}</h2>
        {!ascs ? <div className="esqueleto" style={{ height: 120 }} aria-busy="true" /> : <>
          <div className="cr-asc">{ascs.map((x) => (
            <div key={x.id}><h3>{x.pt}</h3>
              {x.nos.length === 0 ? <p className="vazio">{tr("Nenhuma das {0} passivas fortes dela muda o dano ou a vida efetiva que o PoB2 mede agora.", x.medidos)}</p>
                : <ul className="cr-linhas">{x.nos.map((n) => <li key={n.id}><b>{n.nome} <span className="ganho">{n.dano > 0.5 ? tr("{0} dano", pctComSinal(n.dano)) : tr("{0} vida", pctComSinal(n.vida))}</span></b><span>{n.efeitos.join(". ")}</span></li>)}</ul>}
              <div className="acoes"><button className="botao" aria-pressed={b.asc === x.nome} disabled={b.asc === x.nome} onClick={() => ligar(x.nome)}>{b.asc === x.nome ? tr("✓ É a sua") : tr("Escolher")}</button></div></div>
          ))}</div>
          <p className="regra" style={{ marginTop: 16 }}>{tr("Cada passiva medida sozinha, na sua build de agora. Muita coisa boa de ascendência não vira número no PoB2: leia os efeitos na árvore antes de decidir.")}</p></>}
      </section>
      <div className="acoes" style={{ marginTop: 0 }}><button className="acao" onClick={proximo}>{tr("Ir para o roteiro")}</button></div>
    </>
  );
}

// ---- o roteiro do ato ---------------------------------------------------------------
function Roteiro({ b, mudar, avisar, verArvore, aula, evolucao, ideia }: {
  b: Build; mudar: (b: Build) => void; avisar: (t: string) => void; verArvore: (c: number[] | "livre") => void; aula: () => void; evolucao: () => void; ideia: () => void;
}) {
  const [p, setP] = useState<Passos | null>(null);
  const [sup, setSup] = useState<Partial<Record<Papel, Suporte[]>> | null>(null);
  const [linhas, setLinhas] = useState<string[]>([]);
  const [pecas, setPecas] = useState<Sugestao[] | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => {
    let vivo = true;
    setP(null); setSup(null); setPecas(null);
    // um pedido depois do outro: o motor atende um por vez, e as passivas são as que você espera primeiro
    buscar<Passos>(`/api/criar/${b.id}/passos`).then((x) => { if (!vivo) return; setP(x); return buscar<{ sugestoes: Sugestao[] }>(`/api/criar/${b.id}/pecas`).then((y) => { if (vivo) setPecas(y.sugestoes); }).then(() => { if (vivo) return buscar<Partial<Record<Papel, Suporte[]>>>(`/api/criar/${b.id}/suportes`).then((y) => vivo && setSup(y)); }); })
      .catch(() => vivo && setErro(tr("O PoB2 não conseguiu medir os passos deste ato.")));
    return () => { vivo = false; };
  }, [b.id, b.mudou]);
  useEffect(() => { let vivo = true; Promise.all(b.papeis.map((x) => buscar<Aula>(`/api/criar/${b.id}/aula?papel=${x}`))).then((l) => vivo && setLinhas([...new Set(l.flatMap((x) => x.pecas))].slice(0, 6))).catch(() => {}); return () => { vivo = false; }; }, [b.id, b.ato]);
  const agir = async (rota: string, corpo: object, dizer: string) => {
    setOcupado(true); setErro(null);
    try { mudar(await enviar<Build>(`/api/criar/${b.id}${rota}`, corpo)); avisar(dizer); } catch (e) { setErro(recado(e)); }
    setOcupado(false);
  };
  const [olhando, setOlhando] = useState(b.ato);
  useEffect(() => setOlhando(b.ato), [b.id, b.ato]);
  const trilha = (
    <div className="ev-trilha" role="group" aria-label={tr("Atos do roteiro")}>
      {b.atos.map((a) => {
        const aqui = a.ato === b.ato, n = a.escolhas ?? 0;
        return (
          <button key={a.ato} aria-pressed={olhando === a.ato} disabled={a.ato < b.comecou_no} onClick={() => setOlhando(a.ato)} className={olhando === a.ato ? "ate" : aqui ? "de" : undefined}>
            <b>{a.nome}</b><small>{aqui ? tr("você está aqui") : a.ato < b.comecou_no ? tr("antes do plano") : a.ato < b.ato ? (n === 1 ? tr("✓ 1 escolha") : tr("✓ {0} escolhas", n)) : a.ato === 7 ? tr("nível 65 em diante") : tr("nível {0} a {1}", a.de, a.nivel)}</small>
          </button>
        );
      })}
    </div>
  );
  const ato = b.atos[b.ato - 1], fim = b.ato === 7, deste = b.escolhas.map((e, i) => ({ e, i })).filter((x) => x.e.ato === b.ato);
  const numero = useRef(0); numero.current = 0;
  const passo = (titulo: string, feito: boolean, corpo: React.ReactNode, porque?: string) => (
    <section className="bloco cr-passo"><span className={"n" + (feito ? " feito" : "")} aria-hidden="true">{feito ? "✓" : ++numero.current}</span><div><h2>{titulo}</h2>{porque && <p className="sub" style={{ margin: "-4px 0 12px" }}>{porque}</p>}{corpo}</div></section>
  );
  const tem = (tipo: Escolha["tipo"]) => deste.some((x) => x.e.tipo === tipo);
  const por = (o: { por: Partial<Record<Papel, number>> }) => b.papeis.map((x) => <span key={x} className={(o.por[x] ?? 0) > 0.05 ? "sit-ok" : "sit-neutra"}>{pctComSinal(o.por[x] ?? 0)}<small>{b.papeis.length > 1 ? tr("no {0}", PAPEL[x]) : tr("de dano")}</small></span>);

  if (olhando !== b.ato) {
    return <>{trilha}{erro && <p className="aviso" role="alert"><b>{tr("Não deu.")}</b> {erro}</p>}<OutroAto key={olhando} b={b} n={olhando} ocupado={ocupado} aqui={() => setOlhando(b.ato)}
      voltar={() => agir("/voltar", { ato: olhando }, tr("De volta ao {0}.", b.atos[olhando - 1].nome.toLowerCase()))} /></>;
  }
  return (
    <>
      {trilha}
      <section className="bloco cr-ato">
        <div><div><span className="placa media entra" key={b.ato}>{ato.nome}</span></div>
          <p className="porque">{fim ? tr("A campanha acabou. Agora é aprimorar: peça melhor, suporte melhor e os pontos que faltam.") : `${tr("Do nível {0} ao {1}.", ato.de, ato.nivel)} ${b.ato === b.comecou_no ? tr("O primeiro passo é pôr a skill para funcionar.") : tr("Veja o que dá para melhorar em relação ao ato anterior.")}`}</p>
          <p className="sub" style={{ marginTop: 8 }}>{tr("Faça cada passo no jogo e marque aqui. O app refaz as contas e diz qual é o melhor passo seguinte.")}</p>
          {fim && <label className="campo" style={{ maxWidth: 200, marginTop: 14 }}><span className="rotulo">{tr("Seu nível")}</span><input className="entrada" type="number" min={65} max={100} defaultValue={b.nivel} key={b.nivel} onBlur={(e) => +e.target.value !== b.nivel && agir("", { nivel: Math.max(65, Math.min(100, +e.target.value || 65)) }, tr("Nível atualizado."))} /></label>}
        </div>
        <dl className="cr-placar">{b.papeis.map((x) => <div key={x}><dt>{b.papeis.length > 1 ? tr("Dano no {0}", PAPEL[x]) : tr("Dano")}</dt><dd>{num(b.agora.danos[x] ?? 0)}</dd></div>)}
          <div><dt>{tr("Vida efetiva")}</dt><dd>{num(b.agora.vida)}</dd></div><Resistencias m={b.agora} /><div><dt>{tr("Pontos livres")}</dt><dd>{b.pontos.livres}</dd></div></dl>
      </section>
      {erro && <p className="aviso" role="alert"><b>{tr("Não deu.")}</b> {erro}</p>}
      {p && p.liberam.length > 0 && passo(tr("Pegue a skill nova"), false, <ul className="cr-suportes">{p.liberam.map((s) => <li key={s.papel}><Encaixe nome={s.pt} icone={s.icone} /><div><b>{s.pt}</b><small>{s.desde > 1 ? tr("Libera no nível {0}", s.desde) : tr("Já pode usar")}. {tr("É a sua skill de {0}.", PAPEL[s.papel])}</small></div><span /><button className="botao" onClick={aula}>{tr("Ver a aula")}</button></li>)}</ul>)}
      {p && p.esperam.length > 0 && <p className="aviso">{p.esperam.map((s) => tr("{0} ({1}) só libera no nível {2}.", s.pt, PAPEL[s.papel], s.desde)).join(" ")} {tr("Até lá a outra skill faz os dois papéis.")}</p>}
      {p?.arma && passo(tr("Troque a arma"), false, <div className="cr-opcao"><div><h3>{p.arma.pt}</h3><p>{p.arma.desde > 1 ? tr("Use a partir do nível {0}. ", p.arma.desde) : ""}{b.base_pt && tr("No lugar de {0}. ", b.base_pt)}{tr("A conta é da base comum, sem mods: uma azul ou rara desta base rende ainda mais.")}</p></div><div className="cr-num">{por(p.arma)}</div>
        <div className="fim"><button className="botao solido" disabled={ocupado} onClick={() => agir("/escolher", { tipo: "arma" }, tr("{0} é a sua arma agora.", p.arma!.pt))}>{tr("Troquei")}</button></div></div>, tr("A skill de ataque usa o dano da arma. É a troca que mais pesa na campanha."))}
      {passo(tr("Encaixe suportes nas skills"), tem("suporte"), b.papeis.map((x) => (
        <div key={x} className="cr-encaixe"><div className="cr-dela"><h3>{b.skills[x].pt}{b.papeis.length > 1 && <small>{tr("para o {0}", PAPEL[x])}</small>}</h3><button className="botao" onClick={ideia}>{tr("Trocar a skill")}</button></div>
          {!!b.ligados[x]?.length && <><p className="rotulo">{tr("Encaixados agora")}</p><ul className="cr-ligados">{b.ligados[x]!.map((g) => (
            <li key={g.gema}><Encaixe nome={g.pt} icone={g.icone} suporte /><b>{g.pt}</b><button className="botao" aria-label={tr("Tirar {0}", g.pt)} disabled={ocupado} onClick={() => agir("/tirar", { papel: x, gema: g.gema }, tr("{0} saiu de {1}.", g.pt, b.skills[x].pt))}>{tr("Tirar")}</button></li>))}</ul></>}
          <p className="rotulo">{b.ligados[x]?.length ? tr("O que ainda dá para pôr") : tr("O que encaixar primeiro")}</p>
          {!sup ? <><div className="esqueleto" style={{ height: 120 }} aria-busy="true" /><p className="regra">{tr("Testando no PoB2 cada suporte que já libera até o nível {0}.", b.nivel)}</p></> : !sup[x]?.length ? <p className="vazio">{tr("Nenhum outro suporte deste nível aumenta o dano dela.")}</p> : <ul className="cr-suportes">{sup[x]!.map((s) => (
            <li key={s.nome}><Encaixe nome={s.pt} icone={s.icone} suporte /><div><b>{s.pt}</b>{s.novo && <span className="cr-novo">{tr("libera neste ato")}</span>}{s.no_lugar && <small>{tr("No lugar de {0}.", s.no_lugar)}</small>}<small>{s.descricao}</small></div><b className="sit-ok">{pctComSinal(s.dano)}</b>
              <button className="botao" disabled={ocupado} onClick={() => agir("/escolher", { tipo: "suporte", suporte: s.nome, papel: x }, tr("{0} entrou em {1}. Tudo foi medido de novo.", s.pt, b.skills[x].pt))}>{s.no_lugar ? tr("Já troquei") : tr("Já encaixei")}</button></li>))}</ul>}</div>
      )), tr("Suporte é uma gema que você encaixa dentro da gema da skill, no painel de habilidades do jogo, para ela ficar mais forte. O número é quanto o dano dela sobe. A conta vai até 5 por skill: o app não sabe quantos encaixes a sua gema já tem."))}
      {passo(b.pontos.livres > 0 ? tr("Gaste {0} de passiva", pontos(b.pontos.livres)) : tr("Passivas do ato completas"), b.pontos.livres <= 0, !p ? <div className="esqueleto" style={{ height: 220 }} aria-busy="true" aria-label={tr("Medindo as passivas")} /> : <>
        {p.opcoes.length === 0 && b.pontos.livres > 0 && <p className="vazio">{tr("Nenhuma passiva forte ao alcance dos pontos deste ato melhora o dano ou a vida efetiva. Procure um caminho na árvore.")}</p>}
        <div className="cr-opcoes">{p.opcoes.map((o, i) => <Opcao key={o.id} o={o} b={b} primeira={i === 0} por={por(o)} ocupado={ocupado} ver={() => verArvore(o.caminho)} escolher={() => agir("/escolher", { tipo: "no", no: o.id, motivo: o.rotulo }, tr("{0} entrou na build. Tudo foi medido de novo.", o.nome))} />)}</div>
        <div className="acoes"><button className="botao" onClick={() => verArvore("livre")}>{tr("Escolher outra na árvore")}</button></div></>,
        b.pontos.livres > 0 ? tr("São caminhos diferentes na árvore, medidos na sua build como ela está. Coloque os pontos no jogo e marque aqui o que você escolheu.") : tr("Você usou {0} de {1}. Os próximos vêm com o nível.", b.pontos.usados, b.pontos.total))}
      {p && b.asc && p.asc.length > 0 && passo(tr("Ascendência"), false, <><ul className="cr-suportes">{p.asc.map((o) => (
        <li key={o.id} style={{ gridTemplateColumns: "minmax(0,1fr) auto auto" }}><div><b>{o.nome}</b><small>{o.efeitos.join(". ")}</small></div><b className="sit-ok">{o.dano > 0.05 || o.vida > 0.05 ? pctComSinal(Math.max(o.dano, o.vida)) : ""}</b><button className="botao" disabled={ocupado} onClick={() => agir("/escolher", { tipo: "no", no: o.id, motivo: null }, tr("{0} entrou na build.", o.nome))}>{tr("Pegar")}</button></li>))}</ul></>,
        tr("{0}. Cada provação dá 2 pontos, e você já usou {1}. O app não sabe quantas provações você fez.", b.asc_pt, b.pontos.asc))}
      <Pecas b={b} pecas={pecas} linhas={linhas} esperaArma={!!p?.arma} ocupado={ocupado} agir={agir} por={por} passo={passo} penalidade={ato.penalidade} />
      {p && p.pegar.length > 0 && passo(fim ? tr("Bônus que ficam para sempre") : tr("Não saia do ato sem pegar"), false, <ul className="cr-linhas">{p.pegar.map((x) => <li key={x.area + x.nivel}><b>{x.da.join(tr(" ou "))}</b><span>{tr("{0}, nível {1}.", x.area, x.nivel)} {x.como}</span></li>)}</ul>)}
      <section className="bloco">
        <h2>{fim ? tr("O que você já aprimorou") : tr("O que você decidiu no {0}", ato.nome.toLowerCase())}</h2>
        {b.ideia && <p className="cr-sua">{b.ideia}</p>}
        {deste.length === 0 ? <p className="vazio">{tr("Nada ainda.")}</p> : <ol className="cr-diario">{deste.map(({ e, i }) => (
          <li key={i}><div><b>{e.nome}</b><small>{oQueFoi(e, b)}</small></div><b className="sit-ok">{e.dano > 0.05 ? tr("{0} dano", pctComSinal(e.dano)) : e.vida > 0.05 ? tr("{0} vida", pctComSinal(e.vida)) : ""}</b>
            <input className="entrada" aria-label={tr("Sua anotação sobre {0}", e.nome)} defaultValue={e.nota} maxLength={600} placeholder={tr("Sua anotação: por que escolheu, como ficou no jogo")} onBlur={(x) => x.target.value !== e.nota && enviar<Build>(`/api/criar/${b.id}`, { nota: [i, x.target.value] }).then((n) => { e.nota = n.escolhas[i].nota; }).catch((er) => setErro(recado(er)))} /></li>
        ))}</ol>}
        <div className="acoes">{deste.length > 0 && <button className="botao" disabled={ocupado} onClick={() => agir("/desfazer", {}, tr("{0} saiu da build.", deste[deste.length - 1].e.nome))}>{tr("Desfazer a última")}</button>}
          <button className="botao" onClick={() => enviar<{ arquivo: string }>(`/api/criar/${b.id}/pob`).then((r) => avisar(tr("Salvo na pasta do PoB2 como {0}.", r.arquivo))).catch((e) => setErro(recado(e)))}>{tr("Salvar para o PoB2")}</button>
          <LinkTrade className="botao" href="https://poe.ninja/poe2/builds">{tr("Comparar no poe.ninja ↗")}</LinkTrade></div>
        <p className="regra" style={{ marginTop: 12 }}>{tr("Salvar cria um arquivo novo. Nenhuma build sua é alterada.")}</p>
      </section>
      <section className="bloco cr-fechar">
        <div><h2 style={{ margin: 0 }}>{fim ? tr("Continue aprimorando") : tr("Terminou o {0}?", ato.nome.toLowerCase())}</h2><p className="sub">{fim ? tr("Suba o nível, gaste os pontos novos e veja o quanto a build cresceu desde o começo.") : tr("O app guarda a foto da build como está e mostra o que ela ganhou no ato.")}</p></div>
        <div className="acoes" style={{ margin: 0 }}>
          {fim ? <button className="acao" onClick={evolucao}>{tr("Ver a evolução")}</button>
            : <button className="acao" disabled={ocupado} onClick={() => agir("/ato", { passo: 1 }, tr("{0} fechado.", ato.nome)).then(() => document.querySelector(".conteudo")?.scrollTo(0, 0))}>{tr("Ir para o {0}", b.atos[b.ato].nome.toLowerCase())}</button>}</div>
      </section>
    </>
  );
}

function Resistencias({ m }: { m: Medida }) {
  return <div><dt>{tr("Fogo, gelo e raio")}</dt><dd>{[m.res, m.gelo ?? m.res, m.raio ?? m.res].map((v) => Math.round(v).toString().replace("-", "−")).join(" / ")}<span className="cr-pct">%</span></dd></div>;
}

/** As peças: o que o plano veste, o que procurar e a peça de verdade, colada do jogo. */
function Pecas({ b, pecas, linhas, esperaArma, ocupado, agir, por, passo, penalidade }: {
  b: Build; pecas: Sugestao[] | null; linhas: string[]; esperaArma: boolean; ocupado: boolean; agir: (rota: string, corpo: object, dizer: string) => Promise<void>;
  por: (o: { por: Partial<Record<Papel, number>> }) => React.ReactNode; passo: (titulo: string, feito: boolean, corpo: React.ReactNode, porque?: string) => React.ReactNode; penalidade: number;
}) {
  const [texto, setTexto] = useState("");
  const [tudo, setTudo] = useState(false);
  const lista = pecas?.filter((x) => !(esperaArma && x.slot === "Weapon 1")), vistas = tudo ? lista : lista?.slice(0, 4);
  const colar = async (t: string) => { await agir("/peca", { texto: t }, tr("A sua peça entrou no plano. Tudo foi medido de novo.")); setTexto(""); };
  const perdidas = b.vestidas.filter((x) => x.nao_lidas?.length);
  return <>{passo(tr("Troque as peças"), !!lista && lista.length === 0, <>
    {b.vestidas.length > 0 && <><p className="rotulo">{tr("No plano agora")}</p><ul className="cr-ligados">{b.vestidas.map((x) => (
      <li key={x.slot} title={x.efeitos.join("\n")}><div><b>{x.nome}</b><small>{tr(x.lugar)}{x.sua ? tr(", a sua") : tr(", sugerida")}</small></div><button className="botao" aria-label={tr("Tirar {0}", tr(x.lugar))} disabled={ocupado} onClick={() => agir("/sem-peca", { slot: x.slot }, tr("{0}: a peça saiu do plano.", tr(x.lugar)))}>{tr("Tirar")}</button></li>))}</ul></>}
    {perdidas.map((x) => <p key={x.slot} className="aviso"><b>{tr("Ficou fora da conta em {0}:", tr(x.lugar).toLowerCase())}</b> {x.nao_lidas!.join("; ")}</p>)}
    <form className="cr-colar" onSubmit={(e) => { e.preventDefault(); if (texto.trim()) colar(texto); }}>
      <label className="campo"><span className="rotulo">{tr("Tem uma peça no jogo? Copie com Ctrl+C e cole aqui")}</span>
        <textarea className="entrada" rows={2} value={texto} maxLength={6000} placeholder={tr("O app acha o lugar dela e mede na sua build")} onChange={(e) => setTexto(e.target.value)} /></label>
      <button className="botao solido" disabled={ocupado || !texto.trim()}>{tr("Usar a minha")}</button></form>
    <p className="rotulo">{tr("O que procurar, da troca que mais rende para a que menos rende")}</p>
    {!lista ? <><div className="esqueleto" style={{ height: 180 }} aria-busy="true" /><p className="regra">{tr("Testando no PoB2 as peças que costumam cair até o nível {0}.", b.nivel)}</p></>
      : lista.length === 0 ? <p className="vazio">{tr("Nenhuma peça comum deste nível melhora o que você veste. Guarde o dinheiro para o próximo ato.")}</p>
      : <div className="cr-opcoes">{vistas!.map((x) => (
        <article className="cr-opcao" key={x.slot}><div><h3>{tr(x.lugar)}</h3><ul className="cr-mods">{x.linhas.map((l) => <li key={l}>{l}</li>)}</ul><p className="sub">{x.desde > 1 ? tr("Medido em {0}, nível {1}.", x.base_pt, x.desde) : tr("Medido em {0}.", x.base_pt)} {tr("Uma base parecida serve.")}</p></div>
          <div className="cr-num">{x.dano > 0.5 && por(x)}{x.vida > 0.5 && <span className="sit-ok">{pctComSinal(x.vida)}<small>{tr("de vida efetiva")}</small></span>}</div>
          <div className="fim"><button className="botao" disabled={ocupado} onClick={() => agir("/peca", { slot: x.slot }, tr("{0} entrou no plano. Tudo foi medido de novo.", tr(x.lugar)))}>{tr("Tenho uma assim")}</button>{x.trade && <LinkTrade className="botao" href={x.trade}>{tr("Procurar no trade ↗")}</LinkTrade>}</div></article>))}</div>}
    {lista && lista.length > 4 && <div className="acoes"><button className="botao" onClick={() => setTudo(!tudo)}>{tudo ? tr("Mostrar só as 4 primeiras") : tr("Ver as outras {0}", lista.length - 4)}</button></div>}
    <p className="regra" style={{ marginTop: 14 }}>{penalidade ? tr("Neste ponto o jogo já tirou {0}% de fogo, gelo e raio. ", -penalidade) : tr("O jogo tira 10% de fogo, gelo e raio a cada ato. ")}{tr("O limite de cada uma é 75%.")}{linhas.length > 0 && tr(" O que a sua skill aproveita em qualquer peça: {0}.", linhas.map((x) => x.replace(/^De \d+ a \d+ de /, "mais ").replace(/ aumentad[oa] em 20%$/, "").replace(/^\+100 de /, "mais ")).join(", ").toLowerCase())}</p>
  </>, tr("São peças comuns de achar neste nível, com poucas linhas boas. Não precisa ter todas as linhas: a conta diz por onde começar."))}</>;
}

/** Um ato que não é o atual: o que foi feito nele ou o que ele vai trazer. */
function OutroAto({ b, n, ocupado, aqui, voltar }: { b: Build; n: number; ocupado: boolean; aqui: () => void; voltar: () => void }) {
  const [d, setD] = useState<VistaDoAto | null>(null);
  const [erro, setErro] = useState(false);
  useEffect(() => { let vivo = true; buscar<VistaDoAto>(`/api/criar/${b.id}/ato/${n}`).then((x) => vivo && setD(x)).catch(() => vivo && setErro(true)); return () => { vivo = false; }; }, [b.id, n]);
  const a = b.atos[n - 1], passou = n < b.ato, dele = b.escolhas.filter((e) => e.ato === n), agora = b.atos[b.ato - 1].nome.toLowerCase();
  const papeis = (["mapa", "chefe"] as const).filter((p) => d?.numeros?.danos[p] !== undefined);
  const refazer = () => { if (!d?.depois || confirm(d.depois === 1 ? tr("Voltar ao {0}? A escolha feita depois dele sai da build e não volta.", a.nome.toLowerCase()) : tr("Voltar ao {0}? As {1} escolhas feitas depois dele saem da build e não voltam.", a.nome.toLowerCase(), d.depois))) voltar(); };
  return (
    <>
      <section className="bloco cr-ato">
        <div><h1 className="titulo">{a.nome}</h1>
          <p className="porque">{passou ? tr("Como a sua build terminou este ato.") : tr("O que este ato traz. Os passos são medidos quando você chegar nele, com o que estiver usando.")}</p>
          <div className="acoes"><button className="botao solido" onClick={aqui}>{tr("Voltar para o {0}", agora)}</button>{passou && <button className="botao" disabled={ocupado || !d} onClick={refazer}>{tr("Refazer a partir daqui")}</button>}</div>
        </div>
        {d?.numeros && <dl className="cr-placar">{papeis.map((p) => <div key={p}><dt>{papeis.length > 1 ? tr("Dano no {0}", PAPEL[p]) : tr("Dano")}</dt><dd>{num(d.numeros!.danos[p]!)}</dd></div>)}<div><dt>{tr("Vida efetiva")}</dt><dd>{num(d.numeros.vida)}</dd></div><Resistencias m={d.numeros} /></dl>}
      </section>
      {erro && <p className="aviso" role="alert"><b>{tr("Não deu.")}</b> {tr("O PoB2 não abriu este ato.")}</p>}
      {passou && <section className="bloco"><h2>{tr("O que você escolheu")}</h2>
        {dele.length === 0 ? <p className="vazio">{tr("Você passou por este ato sem marcar nada.")}</p> : <ul className="cr-diario">{dele.map((e, i) => (
          <li key={i}><div><b>{e.nome}</b><small>{oQueFoi(e, b)}</small>{e.nota && <p className="cr-sua" style={{ marginTop: 8 }}>{e.nota}</p>}</div><b className="sit-ok">{e.dano > 0.05 ? tr("{0} dano", pctComSinal(e.dano)) : e.vida > 0.05 ? tr("{0} vida", pctComSinal(e.vida)) : ""}</b></li>))}</ul>}</section>}
      {!d ? !erro && <div className="esqueleto" style={{ height: 160 }} aria-busy="true" /> : <>
        {!passou && <section className="bloco"><h2>{tr("O que muda")}</h2><ul className="cr-linhas">
          {d.liberam.map((s) => <li key={s.papel}><b>{s.pt}</b><span>{tr("Libera no nível {0}", s.desde)}. {tr("É a sua skill de {0}.", PAPEL[s.papel])}</span></li>)}
          <li><b>{tr("{0} de passiva", pontos(d.pontos))}</b><span>{tr("Pelos níveis e pelas missões deste trecho.")}</span></li>
          {n > 1 && <li><b>{tr("Menos 10% de fogo, gelo e raio")}</b><span>{tr("Ao chegar aqui o jogo já tirou {0}% de cada uma.", -a.penalidade)}</span></li>}</ul></section>}
        {d.pegar.length > 0 && <section className="bloco"><h2>{passou ? tr("Conferir se você pegou") : tr("O que pegar nele")}</h2><ul className="cr-linhas">{d.pegar.map((x) => <li key={x.area + x.nivel}><b>{x.da.join(tr(" ou "))}</b><span>{tr("{0}, nível {1}.", x.area, x.nivel)} {x.como}</span></li>)}</ul></section>}
      </>}
    </>
  );
}

const oQueFoi = (e: Escolha, b: Build) => (e.tipo === "arma" ? tr("Arma") : e.tipo === "peca" ? `${tr(e.lugar!)}${e.sua ? tr(", a sua peça de verdade") : ""}. ${e.efeitos.join(", ")}` : e.tipo === "sem_peca" ? tr("Saiu: {0}", tr(e.lugar!).toLowerCase()) : e.tipo === "skill" ? tr("Skill de {0}, no lugar de {1}", PAPEL[e.papel!], e.no_lugar) : e.tipo === "tirou" ? tr("Suporte que saiu de {0}", e.em) : e.tipo === "suporte" ? (e.no_lugar ? tr("Suporte em {0}, no lugar de {1}", e.em ?? b.skills[e.papel!].pt, e.no_lugar) : tr("Suporte em {0}", e.em ?? b.skills[e.papel!].pt)) : `${tr("Passiva, {0}", pontos(e.pontos!))}${e.motivo ? `. ${tr(e.motivo)}` : ""}`);

function Opcao({ o, b, primeira, por, ocupado, ver, escolher }: { o: No; b: Build; primeira: boolean; por: React.ReactNode; ocupado: boolean; ver: () => void; escolher: () => void }) {
  const so = o.so ?? 0, porque = o.dano <= 0.05 ? tr("Não mexe no seu dano.") : o.pontos === 1 ? "" : so < 1 ? tr("O ganho vem todo do caminho até ela.") : o.dano - so > so ? tr("Sozinha ela dá {0}. A maior parte vem do caminho.", pctComSinal(so)) : tr("Sozinha ela já dá {0}.", pctComSinal(so));
  const m = o.por.mapa ?? 0, c = o.por.chefe ?? 0;
  const lado = b.papeis.length > 1 && Math.max(m, c) > 2 && Math.min(m, c) < Math.max(m, c) / 3 ? (m > c ? tr(" Ajuda no mapa e quase nada no chefe.") : tr(" Ajuda no chefe e quase nada no mapa.")) : "";
  return (
    <article className="cr-opcao">
      <div><span className="rotulo">{o.rotulo}, {pontos(o.pontos)}</span><h3>{o.nome}</h3><p>{o.efeitos.join(". ")}.</p><p className="sub">{porque}{lado}</p></div>
      <div className="cr-num">{por}{o.vida > 0.05 && <span className="sit-ok">{pctComSinal(o.vida)}<small>{tr("de vida efetiva")}</small></span>}</div>
      <details><summary>{tr("Ver o caminho")}</summary><ul>{o.passa.map((x, i) => <li key={i}><b>{x.nome}</b>{x.efeitos.length > 0 && `: ${x.efeitos.join(", ")}`}</li>)}</ul></details>
      <div className="fim"><button className={primeira ? "botao solido" : "botao"} disabled={ocupado} onClick={escolher}>{tr("Escolher esta")}</button><button className="botao" onClick={ver}>{tr("Ver na árvore")}</button></div>
    </article>
  );
}

// ---- a mesma árvore do app -----------------------------------------------------------
function NaArvore({ b, foco, voltar, escolheu }: { b: Build; foco: number[] | null; voltar: () => void; escolheu: (b: Build, nome: string) => void }) {
  const [d, setD] = useState<ArvoreDados | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  useEffect(() => { buscar<ArvoreDados>(`/api/arvore?build=${b.arquivo}`).then(setD).catch(() => setErro(tr("O PoB2 não montou a árvore."))); }, [b.arquivo]);
  const fazer = useCallback(async (no: number) => {
    setOcupado(true); setErro(null);
    try { const x = await enviar<Build>(`/api/criar/${b.id}/escolher`, { tipo: "no", no, motivo: "Você escolheu na árvore" }); escolheu(x, x.escolhas[x.escolhas.length - 1].nome); } catch (e) { setErro(recado(e)); }
    setOcupado(false);
  }, [b.id, escolheu]);
  const nos = useMemo(() => (d ? [...d.nos.filter((n) => n.a).map((n) => n.id), ...(foco ?? [])] : []), [d, foco]);
  const alvo = foco?.[foco.length - 1], nome = d?.nos.find((n) => n.id === alvo)?.n;
  if (!d) return erro ? <main className="tela"><p className="aviso" role="alert"><b>{tr("Sem árvore.")}</b> {erro}</p><button className="botao" onClick={voltar}>{tr("Voltar")}</button></main> : <div className="esqueleto" style={{ flex: 1, margin: 24 }} aria-busy="true" aria-label={tr("Montando a árvore no PoB2")} />;
  return <Arvore dados={d} aoMudar={setD} guia={{
    nos, sets: {}, etapa: 0, ocupado, foco: alvo && foco ? { id: alvo, nos: foco } : null, marcar: () => {}, largar: () => {},
    textos: { igual: tr("já na build"), falta: tr("caminho escolhido"), sobra: "" }, escolher: { rotulo: tr("Pôr na build"), fazer },
    lateral: <div className="coluna">
      <button className="botao" onClick={voltar}>{tr("← Voltar ao roteiro")}</button>
      <div><h1 className="titulo" style={{ fontSize: 30 }}>{b.pontos.livres === 1 ? tr("1 ponto livre") : tr("{0} pontos livres", Math.max(0, b.pontos.livres))}</h1><p className="regra">{b.atos[b.ato - 1].nome}. {tr("Toque numa passiva para ver o que ela dá na sua build, com o caminho até ela.")}</p></div>
      {alvo && nome && <button className="botao solido" disabled={ocupado} onClick={() => fazer(alvo)}>{tr("Escolher {0}", nome)}</button>}
      {erro && <p className="aviso" role="alert"><b>{tr("Não deu.")}</b> {erro}</p>}</div>,
  }} />;
}

// ---- evolução do plano ou do personagem ----------------------------------------------------
function NaEvolucao({ b, mudar }: { b: Build; mudar: (b: Build) => void }) {
  const [minhas, setMinhas] = useState<BuildListada[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => { buscar<BuildListada[]>("/api/builds").then(setMinhas).catch(() => {}); }, []);
  const ligar = (personagem: string) => enviar<Build>(`/api/criar/${b.id}`, { personagem }).then(mudar).catch((e) => setErro(recado(e)));
  return (
    <>
      <div className="bloco ev-guia"><p><b>{b.personagem ? tr("Evolução do seu personagem") : tr("Evolução do plano")}</b> <span className="rotulo">{b.personagem ? tr("As peças são as que você usa no jogo.") : tr("Só com a arma comum do roteiro. Ligue o personagem para comparar também as peças e os mods.")}</span></p>
        <label className="campo"><span className="rotulo">{tr("De quem")}</span><select value={b.personagem ?? ""} onChange={(e) => ligar(e.target.value)}><option value="">{tr("Do plano")}</option>{minhas.map((x) => <option key={x.arquivo} value={x.arquivo}>{x.arquivo.replace(/\.xml$/i, "")}</option>)}</select></label></div>
      {erro && <p className="aviso" role="alert"><b>{tr("Não deu.")}</b> {erro}</p>}
      <Evolucao key={b.personagem ?? "plano"} origem={{ criar: b.id }} versao={String(b.mudou)} livres={b.pontos.livres} />
    </>
  );
}
