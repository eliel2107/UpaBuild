import { useState } from "react";
import { GOLPES, Ganho, MEDIDAS, corDoGanho, enviar, medida, pctComSinal } from "./base";
import { LOCAL, tr } from "./idioma";

export interface ModDaPeca { mod: string; marca: string; dano: number | null; vida: number | null }
export interface VereditoDaTroca { id: "usa" | "arruma" | "igual" | "deixa"; dano: number; vida: number; soma: number; caem: string[] }
export interface Resultado {
  nome: string; slot: string; antes: Record<string, number>; depois: Record<string, number>; mudou: Record<string, number>;
  veredito: VereditoDaTroca; por_mod: ModDaPeca[]; nao_lidas: string[]; base_emprestada: string | null; base_deduzida: string | null;
  falta: { atributo: string; pede: number; tem: number }[];
}

const NOME_DO_REQUISITO: Record<string, string> = { Level: tr("nível"), Str: tr("Força"), Dex: tr("Destreza"), Int: tr("Inteligência") };
const MARCAS: Record<string, string> = { rune: tr("runa"), implicit: tr("implícito"), enchant: tr("encantamento"), crafted: tr("criado"), fractured: tr("rompido"), desecrated: tr("profanado") };
const ELEMENTO: Record<string, string> = { FireResist: tr("fogo"), ColdResist: tr("gelo"), LightningResist: tr("raio") };
const lista = new Intl.ListFormat(LOCAL);

/** "fogo de 75% para 60% e gelo de 75% para 71%". */
const quedas = (r: Resultado) => lista.format(r.veredito.caem.map((k) =>
  tr("{0} de {1} para {2}", ELEMENTO[k], medida(r.antes[k] ?? 0, "pct"), medida(r.depois[k] ?? 0, "pct"))));
const oQueFalta = (r: Resultado) => lista.format(r.falta.map((f) => tr("{0} de {1} (você teria {2})", f.pede, NOME_DO_REQUISITO[f.atributo], f.tem)));

/** Por que a troca compensa ou não, em uma ou duas frases. */
export function porqueDaTroca(r: Resultado): string {
  const { id, caem } = r.veredito;
  const falta = r.falta.length > 0 ? tr("Para equipar, ele pede {0}.", oQueFalta(r)) : "";
  const cai = caem.length > 0 ? tr("Derruba a resistência a {0}{1}", quedas(r), id === "arruma" ? tr(": recupere em outra peça.") : ".") : "";
  const abre = {
    usa: tr("Sua build fica melhor com ele, sem perder resistência elemental que faça falta."),
    arruma: tr("Compensa, mas não é só trocar."),
    igual: tr("A diferença é pequena demais para valer a troca."),
    deixa: tr("Sua build piora com ele no lugar do que você usa."),
  }[id];
  return [abre, falta, cai].filter(Boolean).join(" ");
}

/** Hoje contra com o item. Sem `todas`, só o que muda (dano e vida efetiva sempre aparecem). */
export function TabelaDaTroca({ r, golpes }: { r: Resultado; golpes?: boolean }) {
  const linhas = golpes
    ? GOLPES.filter((g) => g.stat in r.antes).map((g) => ({ chave: g.stat, nome: g.nome, tipo: undefined }))
    : MEDIDAS.filter((m) => m.chave === "CombinedDPS" || m.chave === "TotalEHP" || r.mudou[m.chave]);
  return (
    <div className="rolagem">
      <table className="muda">
        <thead><tr><th scope="col"><span className="rotulo">{golpes ? tr("Tipo de dano") : tr("Medida")}</span></th><th scope="col">{tr("Hoje")}</th><th scope="col">{tr("Com ele")}</th><th scope="col">{tr("Muda")}</th></tr></thead>
        <tbody>
          {linhas.map((m) => {
            const antes = r.antes[m.chave] ?? 0, depois = r.depois[m.chave] ?? 0, d = depois - antes;
            const texto = medida(d, m.tipo, true), igual = /^[+−]?0%?$/.test(texto);
            return (
              <tr key={m.chave}>
                <th scope="row">{m.nome}</th>
                <td>{medida(antes, m.tipo)}</td>
                <td>{medida(depois, m.tipo)}</td>
                <td className={igual ? "sit-neutra" : corDoGanho(d)}>{igual ? "igual" : texto}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function QuantoCadaModRende({ r }: { r: Resultado }) {
  if (r.por_mod.length === 0) return null;
  return (
    <div>
      <h3 className="secao-titulo">{tr("Quanto cada mod do item rende")}</h3>
      <ul className="mods">
        {r.por_mod.map((m, i) => {
          const partes = ([["dano", m.dano], [tr("vida efetiva"), m.vida]] as const).filter(([, v]) => v && Math.abs(v) >= 0.1);
          return (
            <li key={i}>
              <span>{m.mod}{MARCAS[m.marca] && <span className="rotulo"> {MARCAS[m.marca]}</span>}</span>
              <span>{partes.length === 0 ? tr("não muda dano nem vida") : partes.map(([nome, v], j) => <span key={nome} className={corDoGanho(v!)}>{j > 0 && ", "}{pctComSinal(v!)} {nome}</span>)}</span>
            </li>
          );
        })}
      </ul>
      <p className="regra">
        {tr("O item inteiro contra ele sem aquele mod. A soma não fecha com o total, porque os mods se multiplicam. Mod que depende de situação (cercado, ao matar) só conta se estiver ligado na configuração da build no PoB2.")}
      </p>
    </div>
  );
}

/** O que o painel precisou supor para ler o item. */
export function AvisosDaLeitura({ r }: { r: Resultado }) {
  return <>
    {r.base_deduzida && <p className="cuidado">{tr("O texto não trazia o nome da base. Pelo tipo e pelos requisitos, usei")} {r.base_deduzida}.</p>}
    {r.base_emprestada && <p className="cuidado" role="status"><b>{tr("Só vieram os mods.")}</b> {tr("Usei a base e o implícito da sua peça atual (")}{r.base_emprestada}).</p>}
    {r.nao_lidas.length > 0 && <p className="cuidado" role="status"><b>{tr("Ficou fora da conta:")}</b> {tr("não reconheci")} {r.nao_lidas.map((l) => `“${l}”`).join(", ")}.</p>}
  </>;
}

/** Caixa de colar um item: ao colar, a conta começa sozinha. */
export function Colar({ rotulo, acao, regra, ocupado, erro, enviar: mandar }: {
  rotulo: string; acao: string; regra: string; ocupado: boolean; erro: string | null; enviar: (texto: string) => void;
}) {
  const [texto, setTexto] = useState("");
  return (
    <form className="cola" onSubmit={(e) => { e.preventDefault(); if (texto.trim()) mandar(texto); }}>
      <label htmlFor="campo-cola">{rotulo}</label>
      <div className="campo-cola">
        <textarea id="campo-cola" value={texto} spellCheck={false} placeholder={tr("Copie o item no trade, ou com Ctrl+C no jogo, e cole aqui.")}
          onChange={(e) => setTexto(e.target.value)}
          onPaste={(e) => { const t = e.clipboardData.getData("text"); if (!texto.trim() && t.trim()) { e.preventDefault(); setTexto(t); mandar(t); } }} />
        <button className="botao solido" disabled={ocupado || !texto.trim()}>{ocupado ? tr("Calculando…") : acao}</button>
      </div>
      {erro ? <p className="cuidado" role="alert">{erro}</p> : <p className="regra">{regra}</p>}
    </form>
  );
}

const PLACA = { usa: tr("Usa"), arruma: tr("Usa, mas arruma antes"), igual: tr("Fica na mesma"), deixa: tr("Deixa") };

/** Simula, na própria peça, um item colado no lugar dela. `vazia` é o que aparece enquanto nada foi simulado. */
export function SimularNaPeca({ build, slot, outra, vazia }: { build: string; slot: string; outra: (slot: string) => string | null; vazia: React.ReactNode }) {
  const [r, setR] = useState<Resultado | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [vez, setVez] = useState(0);  // muda para esvaziar a caixa
  async function simular(texto: string) {
    setOcupado(true); setErro(null);
    try { setR(await enviar<Resultado>("/api/motor/simular", { build, slot, texto })); }
    catch (e) { setR(null); setErro(e instanceof Error ? e.message : tr("O servidor do painel não respondeu.")); }
    setOcupado(false);
  }
  const noutra = r && r.slot !== slot ? outra(r.slot) : null;
  return (
    <>
      <Colar key={vez} rotulo={tr("Achou um no trade? Cole aqui")} acao={tr("Simular")} ocupado={ocupado} erro={erro} enviar={simular}
        regra={tr("O cálculo começa ao colar, com a sua build no PoB2. Serve em português, espanhol ou inglês.")} />
      {!r ? vazia : (
        <div aria-live="polite">
          <div className="resposta">
            <span className={"placa entra" + (r.veredito.id === "usa" || r.veredito.id === "arruma" ? "" : " neutra")} key={r.nome + r.veredito.soma}>{PLACA[r.veredito.id]}</span>
            <div><Ganho dano={r.veredito.dano} vida={r.veredito.vida} /><p>{porqueDaTroca(r)}</p></div>
          </div>
          {noutra && <p className="cuidado">{tr("Este item não é dessa peça. A conta foi feita com ele no lugar de")} {noutra}.</p>}
          <AvisosDaLeitura r={r} />
          <div className="par">
            <div><h3>{tr("Como a sua build fica")}</h3><TabelaDaTroca r={r} /></div>
            <div>
              <h3>{tr("Maior golpe que você aguenta")}</h3><TabelaDaTroca r={r} golpes />
              <p className="regra">{tr("O maior dano de uma pancada só que você recebe sem morrer, com a vida cheia.")}</p>
            </div>
          </div>
          <div className="par unica"><QuantoCadaModRende r={r} /></div>
          <div className="acoes"><button className="botao" onClick={() => { setR(null); setErro(null); setVez((n) => n + 1); }}>{tr("Limpar e ver o que procurar")}</button></div>
        </div>
      )}
    </>
  );
}
