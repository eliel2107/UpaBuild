import { useEffect, useState } from "react";
import type { Painel } from "./tipos";
import { num } from "./formato";
import { ATRIBUTOS, Encaixe, GOLPES, buscar, enviar, pct, type Motor } from "./base";
import { BonusDaCampanha } from "./Campanha";
import { Faixa } from "./Faixa";
import { tr } from "./idioma";

export function TelaPersonagem({ painel, motor, versao, aoMudar, verEquipamento }: {
  painel: Painel; motor: Motor | null; versao: string; aoMudar: () => void; verEquipamento: () => void;
}) {
  const b = painel.build!;
  return (
    <>
      <Faixa painel={painel} motor={motor} verEquipamento={verEquipamento} />
      <section className="grade personagem">
        <Skills painel={painel} versao={versao} aoMudar={aoMudar} />
        <div className="coluna">
          <GolpeMaximo stats={b.stats} />
          <Atributos stats={b.stats} />
        </div>
      </section>
      <BonusDaCampanha key={b.modificado} painel={painel} aoSalvar={aoMudar} />
    </>
  );
}

function GolpeMaximo({ stats }: { stats: Record<string, number> }) {
  const linhas = GOLPES.filter((g) => g.stat in stats).map((g) => ({ ...g, v: stats[g.stat] }));
  const maior = Math.max(1, ...linhas.map((l) => l.v));
  const fraco = linhas.reduce<typeof linhas[number] | null>((a, l) => (!a || l.v < a.v ? l : a), null);
  return (
    <section className="bloco">
      <h2>{tr("Maior golpe que você aguenta")}</h2>
      {!fraco ? <p className="sub">{tr("Sem dado na build do PoB2.")}</p> : <>
        <p className="sub">{tr("Dano de uma pancada só, com a vida cheia. O ponto fraco é")} {fraco.nome.toLowerCase()}.</p>
        <div style={{ marginTop: 12 }}>
          {linhas.map((l) => (
            <div className="golpe" key={l.stat}>
              <span>{l.nome}</span>
              <span className="trilho" style={{ "--cor": l.cor } as React.CSSProperties}><i style={{ width: `${(l.v / maior) * 100}%` }} /></span>
              <span className={"mono" + (l === fraco ? " sit-erro" : "")}>{num(l.v)}</span>
            </div>
          ))}
        </div>
      </>}
    </section>
  );
}

function Atributos({ stats }: { stats: Record<string, number> }) {
  return (
    <section className="bloco">
      <h2>{tr("Atributos")}</h2>
      <dl className="placar">
        {ATRIBUTOS.map((a) => {
          const tem = stats[a.stat] ?? 0, pede = stats["Req" + a.stat] ?? 0, falta = tem < pede;
          return <div key={a.stat}><dt>{a.nome}</dt><dd className={falta ? "sit-erro" : undefined}>{num(tem)}<small className={falta ? "sit-erro" : undefined}>{falta ? tr("✕ faltam {0}", num(pede - tem)) : pede ? tr("pedem {0}", num(pede)) : tr("nada pede")}</small></dd></div>;
        })}
      </dl>
      <p className="regra" style={{ marginTop: 12 }}>{tr("\"Pedem\" é o maior requisito entre as suas gemas e peças.")}</p>
    </section>
  );
}

interface SkillMedida {
  grupo: number; nome: string; nivel: number; principal: boolean; tem_dano: boolean; maximo: boolean; dano?: number; icone?: string | null;
  pt?: string; descricao?: string | null; pede_nivel?: number; pode: boolean; dano_principal?: number; dano_proprio?: number; vida?: number; spirit?: number; ganho: number;
}

interface SkillsDados { disponivel: boolean; motivo?: string; nivel: number; skills: SkillMedida[] }

interface SuporteMedido { nome: string; pt?: string; icone?: string | null; descricao?: string | null; ganho: number; pede_nivel: number; pode: boolean; linhagem?: boolean }

interface SuportesDados { disponivel: boolean; motivo?: string; dano: number; suportes: SuporteMedido[]; testados: number; melhoram: number }

function ganhoDaSkill(s: SkillMedida): string {
  const partes = [];
  if ((s.dano_principal ?? 0) > 0.05) partes.push((s.principal ? tr("+{0} dano", pct(s.dano_principal!)) : tr("+{0} no dano da principal", pct(s.dano_principal!))));
  if ((s.dano_proprio ?? 0) > 0.05) partes.push(tr("+{0} no dano dela", pct(s.dano_proprio!)));
  if ((s.vida ?? 0) > 0.05) partes.push(tr("+{0} vida efetiva", pct(s.vida!)));
  if ((s.vida ?? 0) < -0.05) partes.push(tr("−{0} vida efetiva", pct(-s.vida!)));
  if ((s.spirit ?? 0) < -0.5) partes.push(tr("{0} de espírito", num(s.spirit!)));
  return partes.join(", ") || tr("o PoB2 não mede ganho de dano nem de vida");
}

export function SuportesRecomendados({ build, grupo }: { build: string; grupo: number }) {
  const [dados, setDados] = useState<SuportesDados | null>(null);
  useEffect(() => {
    let vivo = true;
    setDados(null);
    buscar<SuportesDados>(`/api/skills/suportes?build=${encodeURIComponent(build)}&grupo=${grupo}`)
      .then((d) => vivo && setDados(d))
      .catch(() => vivo && setDados({ disponivel: false, motivo: tr("o motor não respondeu"), dano: 0, suportes: [], testados: 0, melhoram: 0 }));
    return () => { vivo = false; };
  }, [build, grupo]);
  if (!dados) return <div className="esqueleto" style={{ height: 120 }} aria-busy="true" aria-label={tr("Testando cada suporte no PoB2; leva alguns segundos")} />;
  if (!dados.disponivel) return <p className="vazio">{tr("Motor do PoB2 desligado:")} {dados.motivo}.</p>;
  if (dados.suportes.length === 0) {
    return <p className="vazio">{dados.dano > 0 ? tr("Nenhum dos {0} suportes que servem nesta skill aumentou o dano dela no cálculo do PoB2.", dados.testados) : tr("O PoB2 não calcula dano para esta skill, então não há como ordenar suportes por ganho.")}</p>;
  }
  return (
    <>
      <ul className="suportes-rec">
        {dados.suportes.map((s) => (
          <li key={s.nome} className={s.pode ? undefined : "bloqueado"}>
            <Encaixe nome={s.pt ?? s.nome} icone={s.icone} suporte />
            <span className="quem">
              <b>{s.pt ?? s.nome}{s.linhagem && <span className="rotulo"> {tr("linhagem")}</span>}</b>
              {s.pt && s.pt !== s.nome && <small>{tr("no jogo:")} {s.nome}</small>}
              {s.descricao && <small>{s.descricao}</small>}
              {!s.pode && <small className="sit-neutra">{tr("Pede nível")} {s.pede_nivel}</small>}
            </span>
            <span className="mono sit-ok">+{pct(s.ganho)}</span>
          </li>
        ))}
      </ul>
      <p className="regra">
        {dados.testados} {tr("suportes servem nesta skill;")} {dados.melhoram} {tr("aumentam o dano dela. Cada um foi testado sozinho, num encaixe a mais, com a build como está. Suporte de linhagem é raro e caro. O ganho de sangramento e veneno depende do inimigo aguentar o tempo todo do efeito.")}
      </p>
    </>
  );
}

function Skills({ painel, versao, aoMudar }: { painel: Painel; versao: string; aoMudar: () => void }) {
  const b = painel.build!;
  const [dados, setDados] = useState<SkillsDados | null>(null);
  const [aberta, setAberta] = useState<number | null>(null);
  const [trocando, setTrocando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => {
    let vivo = true;
    setDados(null); setAberta(null);
    buscar<SkillsDados>(`/api/skills?build=${encodeURIComponent(b.arquivo)}`)
      .then((d) => vivo && setDados(d))
      .catch(() => vivo && setDados({ disponivel: false, motivo: tr("o motor não respondeu"), nivel: 0, skills: [] }));
    return () => { vivo = false; };
  }, [b.arquivo, versao]);
  const medirPor = async (grupo: number) => {
    setTrocando(true); setErro(null);
    try { await enviar("/api/skills/principal", { build: b.arquivo, grupo }); aoMudar(); }
    catch (e) { setErro(e instanceof Error ? e.message : tr("Não deu para trocar.")); }
    setTrocando(false);
  };
  const suportes = (grupo: number) => (b.skills[grupo - 1]?.gemas ?? []).filter((x) => x.suporte && x.nome.trim());
  const melhor = dados?.skills?.find((s) => s.pode && (s.ganho > 0.05 || (s.dano_proprio ?? 0) > 0.05));
  const principal = dados?.skills?.find((s) => s.principal);
  const maisForte = dados?.skills?.reduce<SkillMedida | null>((a, s) => ((s.dano ?? 0) > (a?.dano ?? 0) ? s : a), null);
  return (
    <section className="bloco">
      <h2>{tr("Skills e suportes")}</h2>
      {!dados ? <div className="esqueleto" style={{ height: 260, marginTop: 14 }} aria-busy="true" aria-label={tr("Medindo cada gema no PoB2")} />
        : !dados.disponivel ? <p className="sub">{tr("Motor do PoB2 desligado:")} {dados.motivo}.</p>
        : dados.skills.length === 0 ? <p className="sub">{tr("Nenhuma gema de skill ativa nesta build.")}</p>
        : <>
          <p className="sub">{tr("A marcada mede o dano em todas as telas. Toque numa skill para ver suportes, quanto rende subir um nível ou medir por ela.")}</p>
          {maisForte && principal && maisForte !== principal && (principal.dano ?? 0) < (maisForte.dano ?? 0) * 0.5 && (
            <div className="cuidado">
              <p>{tr("Hoje o painel mede por")} <b>{principal.pt ?? principal.nome}</b>{tr(", que veio marcada na build.")} <b>{maisForte.pt ?? maisForte.nome}</b> {tr("dá")} {num(maisForte.dano!)} {tr("por segundo. Se é com ela que você mata, meça por ela.")}</p>
              <div className="acoes" style={{ marginTop: 10 }}><button className="botao" disabled={trocando} onClick={() => medirPor(maisForte.grupo)}>{trocando ? tr("Refazendo os números…") : tr("Medir por {0}", maisForte.pt ?? maisForte.nome)}</button></div>
            </div>
          )}
          {melhor && <p className="cuidado">{tr("Suba primeiro")} <b>{melhor.pt ?? melhor.nome}</b>{tr(", do nível")} {melhor.nivel} {tr("para o")} {melhor.nivel + 1}: <span className="sit-ok">{ganhoDaSkill(melhor)}</span>.</p>}
          {erro && <p className="cuidado sit-erro" role="alert">{erro}</p>}
          <ul className="skills" style={{ marginTop: 14 }}>
            {dados.skills.map((s) => {
              const sup = suportes(s.grupo), abre = aberta === s.grupo, comDano = s.tem_dano && (s.dano ?? 0) > 0;
              return (
                <li key={s.grupo + s.nome} className={(s.principal ? "principal" : "") + (abre ? " aberta" : "")}>
                  <button className="skill-linha" aria-expanded={abre} onClick={() => setAberta(abre ? null : s.grupo)}>
                    <Encaixe nome={s.pt ?? s.nome} icone={s.icone} grande />
                    <span className="skill-nome">
                      <b>{s.pt ?? s.nome}</b>
                      <small>{tr("nível")} {s.nivel}{s.principal && tr(", mede o dano do painel")}</small>
                      {sup.length > 0 && <span className="encaixes" aria-label={tr("Suportes: {0}", sup.map((x) => x.pt ?? x.nome).join(", "))}>{sup.map((x, i) => <Encaixe key={i} nome={x.pt ?? x.nome} icone={x.icone} suporte />)}</span>}
                    </span>
                    <span className="skill-dano">{comDano ? <>{num(s.dano!)}<small>{tr("por segundo")}</small></> : <small>{tr("sem dano medido")}</small>}</span>
                    <span className="skill-abre" aria-hidden="true">{abre ? "−" : "+"}</span>
                  </button>
                  {abre && (
                    <div className="skill-detalhe">
                      {s.descricao && <p>{s.descricao}</p>}
                      <dl>
                        <div>
                          <dt>{tr("Subir um nível")}</dt>
                          <dd>{s.maximo ? tr("já está no nível máximo") : <><span className="sit-ok">{ganhoDaSkill(s)}</span>{s.pode ? tr(", pode subir agora") : tr(", pede nível {0}", s.pede_nivel)}</>}</dd>
                        </div>
                        {sup.length > 0 && <div><dt>{tr("Suportes equipados")}</dt><dd>{sup.map((x) => x.pt ?? x.nome).join(", ")}</dd></div>}
                        {s.pt && s.pt !== s.nome && <div><dt>{tr("No jogo em inglês")}</dt><dd>{s.nome}</dd></div>}
                      </dl>
                      {comDano && !s.principal && <button className="botao" disabled={trocando} onClick={() => medirPor(s.grupo)}>{trocando ? tr("Refazendo os números…") : tr("Medir o painel por esta skill")}</button>}
                      <div><h3 className="secao-titulo">{tr("Suportes que mais aumentam o dano dela")}</h3><SuportesRecomendados build={b.arquivo} grupo={s.grupo} /></div>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          <p className="regra" style={{ marginTop: 12 }}>{tr("O dano de cada skill é medido como se ela fosse a principal. Quantos encaixes livres a gema tem, o painel não sabe.")}</p>
        </>}
    </section>
  );
}
