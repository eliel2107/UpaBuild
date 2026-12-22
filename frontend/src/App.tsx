import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { BuildListada, Economia, Log, Painel, Venda } from "./tipos";
import { Fundo, VIAGEM } from "./Fundo";
import { Arvore, type ArvoreDados } from "./Arvore";
import { LinkTrade, PAGINA_DO_POB, buscar, enviar, type Motor } from "./base";
import { buscasPedidas } from "./busca";
import { TelaAtributos, type NoPedido } from "./Atributos";
import { BarraDaVenda, TelaAvaliar, useAvaliacao } from "./Avaliar";
import { Lado } from "./Menu";
import { TELAS, telaDoEndereco, type Tela } from "./telas";
import { TelaAgora } from "./Agora";
import { TelaEquipamento } from "./Equipamento";
import { TelaPersonagem } from "./Personagem";
import { TelaSessao } from "./Sessao";
import { TelaSeguir, useArvoreDoGuia, useGuia } from "./Seguir";
import { NoSeguir, TELAS_EXTRAS } from "./extras";
import { tr } from "./idioma";

export function App() {
  const [painel, setPainel] = useState<Painel | null>(null);
  const [builds, setBuilds] = useState<BuildListada[]>([]);
  const [escolha, setEscolha] = useState(() => localStorage.getItem("build-aberta") ?? "");
  const [log, setLog] = useState<Log | null>(null);
  const [economia, setEconomia] = useState<Economia | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [pedidos, setPedidos] = useState(0);  // soma 1 para reler o painel na hora
  const [motor, setMotor] = useState<Motor | null>(null);
  const [tela, setTela] = useState<Tela>(telaDoEndereco);
  const [arvore, setArvore] = useState<ArvoreDados | null>(null);
  const [subiu, setSubiu] = useState<{ nome: string; nivel: number; ganhos: number } | null>(null);
  const nivelVisto = useRef<{ nome: string; nivel: number } | null>(null);
  const arquivo = painel?.build?.arquivo;
  const salvoEm = painel?.build?.modificado;
  const registro = log ?? painel?.log ?? null;
  const nivelNoJogo = registro?.personagem?.nivel;
  const marcas = arvore?.marcados?.length ?? 0;
  const principal = painel?.build?.skill_principal ?? "";
  const versao = `${salvoEm}|${marcas}|${principal}`;  // muda quando as medições deixam de valer
  const avaliacao = useAvaliacao(arquivo, versao);
  // Duas árvores: a da build que você segue e a sua, por conta própria
  const [arvoreDe, setArvoreDe] = useState<"guia" | "minha">("guia");
  const EvolucaoNoSeguir = NoSeguir;
  const seguida = useGuia(arquivo, versao, tela === "seguir" || (tela === "arvore" && arvoreDe === "guia"), setArvore);
  const daGuia = useArvoreDoGuia(seguida, marcas > 0 ? () => { enviar<ArvoreDados>("/api/arvore/desfazer", { build: arquivo }).then(setArvore).catch(() => {}); } : null,
    () => irPara("seguir"));
  const extra = TELAS_EXTRAS.find((t) => t.id === tela);
  const [extraCheio, setExtraCheio] = useState(false);
  const [venda, setVenda] = useState<Venda | null>(null);
  const [pecaPedida, setPecaPedida] = useState<string | null>(null);
  const [noPedido, setNoPedido] = useState<NoPedido | null>(null);
  const [fracos, setFracos] = useState(0);

  // Troca de tela: o menu responde na hora, o fundo desliza por trás e a tela troca logo em seguida
  const [destino, setDestino] = useState<Tela>(tela);
  const espera = useRef(0);
  const [saindo, setSaindo] = useState(false);
  const mudar = (t: Tela) => {
    clearTimeout(espera.current);
    setDestino(t);
    if (t === tela && t === destino) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { setTela(t); return; }
    setSaindo(true);  // a tela atual apaga rápido enquanto o fundo começa a deslizar
    espera.current = window.setTimeout(() => { setTela(t); setSaindo(false); }, VIAGEM.troca);
  };
  // As telas dividem a mesma área de rolagem: cada uma abre no topo, e não onde a anterior parou
  const conteudo = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => { conteudo.current?.scrollTo(0, 0); }, [tela]);
  // Sem foco (você está no jogo) as animações contínuas param: o painel fica aberto sem gastar processador
  useEffect(() => {
    const ver = () => document.documentElement.classList.toggle("parado", !document.hasFocus() || document.hidden);
    ver();
    window.addEventListener("focus", ver); window.addEventListener("blur", ver); document.addEventListener("visibilitychange", ver);
    return () => { window.removeEventListener("focus", ver); window.removeEventListener("blur", ver); document.removeEventListener("visibilitychange", ver); };
  }, []);
  // A build aberta fica lembrada, e a atualização automática (se ligada) passa a seguir o personagem dela
  const abrirBuild = (nome: string, avisarConta = true) => {
    setEscolha(nome);
    if (nome) localStorage.setItem("build-aberta", nome); else localStorage.removeItem("build-aberta");
    if (avisarConta) enviar("/api/conta/build", { build: nome || null }).catch(() => {});
  };
  // Voltou do jogo: confere na hora se o personagem mudou, sem esperar a próxima verificação
  useEffect(() => {
    const voltou = () => { enviar("/api/conta/voltou").catch(() => {}); setPedidos((n) => n + 1); };
    window.addEventListener("focus", voltou);
    return () => window.removeEventListener("focus", voltou);
  }, []);
  const doJogo = useRef<(texto: string | null) => void>(() => {});
  doJogo.current = (texto) => { avaliacao.doJogo(texto); irPara("avaliar"); };
  const irPara = (t: Tela) => { mudar(t); history.replaceState(null, "", "#" + t); if (t !== "equipamento") setPecaPedida(null); if (t !== "arvore") setNoPedido(null); };
  useEffect(() => {
    const trocar = () => mudar(telaDoEndereco());
    window.addEventListener("hashchange", trocar);
    return () => window.removeEventListener("hashchange", trocar);
  }, []);

  // Árvore de passivas: refaz quando a build muda ou o personagem sobe de nível no jogo
  useEffect(() => {
    if (!arquivo) return;
    let vivo = true;
    buscar<ArvoreDados>(`/api/arvore?build=${encodeURIComponent(arquivo)}`)
      .then((a) => vivo && setArvore(a))
      .catch(() => vivo && setArvore({ disponivel: false, motivo: tr("o motor não respondeu") } as ArvoreDados));
    return () => { vivo = false; };
  }, [arquivo, salvoEm, principal, nivelNoJogo]);
  useEffect(() => { setArvore(null); }, [arquivo]);
  // build nova ou refeita (pelo PoB2 ou pela atualização automática): o seletor acompanha
  useEffect(() => { buscar<BuildListada[]>("/api/builds").then(setBuilds).catch(() => {}); }, [arquivo, salvoEm]);
  // build salva de novo, ponto marcado ou outra skill principal: as medições de item guardadas no navegador deixam de valer
  // (layout: limpa antes de as telas, remontadas pela key, pedirem de novo)
  useLayoutEffect(() => { buscasPedidas.clear(); }, [arquivo, versao]);

  // Subiu de nível com o painel aberto: avisa que há ponto para distribuir
  useEffect(() => {
    const p = registro?.personagem;
    if (!p) return;
    const antes = nivelVisto.current;
    if (antes && antes.nome === p.nome && p.nivel > antes.nivel) {
      setSubiu((s) => ({ nome: p.nome, nivel: p.nivel, ganhos: (s?.nome === p.nome ? s.ganhos : 0) + p.nivel - antes.nivel }));
    }
    nivelVisto.current = { nome: p.nome, nivel: p.nivel };
  }, [registro?.personagem?.nome, registro?.personagem?.nivel]);

  useEffect(() => {
    if (!arquivo) return;
    let vivo = true;
    setMotor(null);
    buscar<Motor>(`/api/motor?build=${encodeURIComponent(arquivo)}`)
      .then((m) => vivo && setMotor(m))
      .catch(() => vivo && setMotor({ disponivel: false, motivo: tr("o motor não respondeu") }));
    return () => { vivo = false; };
  }, [arquivo, versao]);

  useEffect(() => {
    let vivo = true, antes = "";
    const carregar = () =>
      buscar<Painel>("/api/painel" + (escolha ? `?build=${encodeURIComponent(escolha)}` : ""))
        .then((p) => {
          if (!vivo) return;
          setErro(null);
          // o log chega pelo fluxo próprio; sem mudança no resto, a tela não é refeita
          const texto = JSON.stringify({ ...p, log: null });
          if (texto !== antes) { antes = texto; setPainel(p); }
        })
        .catch((e) => {
          if (!vivo) return;
          if (escolha && e instanceof Error && e.message.includes("404")) abrirBuild("", false);  // a build lembrada foi apagada
          else setErro(tr("O servidor do painel não respondeu."));
        });
    carregar();
    const t = setInterval(carregar, 30_000); // pega o XML novo quando você salva no PoB2
    return () => { vivo = false; clearInterval(t); };
  }, [escolha, pedidos]);

  useEffect(() => {
    const carregar = () => buscar<Economia>("/api/economia").then(setEconomia).catch(() => {});
    carregar();
    const t = setInterval(carregar, 300_000);
    const fluxo = new EventSource("/api/log/fluxo");
    fluxo.onmessage = (e) => setLog(JSON.parse(e.data));
    // o atalho foi apertado no jogo: avalia o que estava copiado
    fluxo.addEventListener("item", (e) => doJogo.current(JSON.parse((e as MessageEvent).data).texto));
    buscar<Venda>("/api/venda").then(setVenda).catch(() => {});
    return () => { clearInterval(t); fluxo.close(); };
  }, []);

  // Os números do motor valem sobre os salvos na build: são os mesmos que as simulações usam
  const medido = useMemo(() => (painel?.build && motor?.base && motor.build === painel.build.arquivo
    ? { ...painel, build: { ...painel.build, stats: { ...painel.build.stats, ...motor.base } } } : painel), [painel, motor]);
  const b = medido?.build ?? null;
  const livres = arvore?.disponivel ? arvore.pontos.livres : 0;
  useEffect(() => {
    if (!arquivo) { setFracos(0); return; }
    let vivo = true;
    buscar<{ urgentes: number }>(`/api/atributos/resumo?build=${encodeURIComponent(arquivo)}`).then((r) => { if (vivo) setFracos(r.urgentes); }).catch(() => { if (vivo) setFracos(0); });
    return () => { vivo = false; };
  }, [arquivo, versao]);
  const daBuild = !!b && !!subiu && b.arquivo.replace(/( \(automática\))?\.xml$/i, "").toLowerCase() === subiu.nome.toLowerCase();
  const reler = () => setPedidos((n) => n + 1);
  const avaliarOutro = () => {
    irPara("avaliar");
    window.setTimeout(() => document.getElementById("campo-cola")?.focus(), VIAGEM.troca + 60);
  };

  return (
    <div className="app">
      <Fundo build={arquivo} telas={TELAS} tela={destino} />
      <Lado painel={painel} builds={builds} escolha={escolha} abrirBuild={abrirBuild} log={registro}
        tela={destino} irPara={irPara} livres={livres} aVender={venda?.itens.length ?? 0} fracos={fracos} />
      <div ref={conteudo} className={"conteudo" + ((tela === "arvore" && b) || (extra && extraCheio) ? " cheio" : "") + (saindo ? " saindo" : "")}>
        {erro && <div className="avisos"><p className="aviso" role="alert"><b>{tr("Sem conexão.")}</b> {erro}</p></div>}
        {subiu && (
          <div className="subiu" role="status">
            <p>
              <b>{subiu.nome} {tr("chegou ao nível")} {subiu.nivel}.</b>{" "}
              {subiu.ganhos === 1 ? tr("Um ponto de passiva novo") : tr("{0} pontos de passiva novos", subiu.ganhos)} {tr("para distribuir")}
              {daBuild ? "." : tr("; a build aberta não é a deste personagem, então a sugestão da árvore é de outra build.")}
            </p>
            <button className="botao" onClick={() => { irPara("arvore"); setSubiu(null); }}>{tr("Ver onde pôr")}</button>
            <button className="fechar" onClick={() => setSubiu(null)} aria-label={tr("Fechar aviso")}>✕</button>
          </div>
        )}
        {!medido ? <Esqueleto /> : extra ? <extra.Tela cheio={setExtraCheio} /> : !b ? <SemBuild pasta={medido.pasta_builds ?? ""} /> : tela === "arvore" ? (
          !arvore ? <div className="esqueleto" style={{ flex: 1, margin: 24 }} aria-busy="true" aria-label={tr("Montando a árvore no PoB2")} />
          : !arvore.disponivel ? <main className="tela"><p className="aviso"><b>{tr("Sem árvore.")}</b> {tr("O motor do PoB2 está desligado:")} {arvore.motivo}.</p></main>
          : <Arvore key={arvoreDe} dados={arvore} aoMudar={setArvore} guia={arvoreDe === "guia" ? daGuia : null} pedida={noPedido}
              troca={daGuia && (
                <div className="troca-de-arvore" role="group" aria-label={tr("Qual árvore")}>
                  <button aria-pressed={arvoreDe === "guia"} onClick={() => setArvoreDe("guia")}>{tr("Do guia")}<small>{tr("a que você segue")}</small></button>
                  <button aria-pressed={arvoreDe === "minha"} onClick={() => setArvoreDe("minha")}>{tr("A minha")}<small>{tr("por conta própria")}</small></button>
                </div>
              )} />
        ) : (
          <main className="tela entra" key={b.arquivo + tela}>
            {tela === "agora" && (
              <TelaAgora key={versao} painel={medido} motor={motor} arvore={arvore} economia={economia} versao={versao} irPara={irPara}
                verPeca={(slot) => { setPecaPedida(slot); irPara("equipamento"); }} />
            )}
            {tela === "seguir" && <TelaSeguir vez={seguida} abrir={abrirBuild} painel={medido} versao={versao} arvore={arvore} verArvore={(comPasso) => { if (!comPasso) seguida.setPasso(null); setArvoreDe("guia"); irPara("arvore"); }}
              evolucao={EvolucaoNoSeguir && ((etapa) => <EvolucaoNoSeguir build={b.arquivo} versao={versao} etapa={etapa} />)} />}
            {tela === "avaliar" && <TelaAvaliar vez={avaliacao} venda={venda} setVenda={setVenda} />}
            {tela === "atributos" && <TelaAtributos build={b.arquivo} versao={versao} verNo={(n) => { setArvoreDe("minha"); irPara("arvore"); setNoPedido(n); }} />}
            {tela === "equipamento" && <TelaEquipamento key={versao} painel={medido} motor={motor} economia={economia} versao={versao} pedida={pecaPedida} />}
            {tela === "personagem" && <TelaPersonagem painel={medido} motor={motor} versao={versao} aoMudar={reler} verEquipamento={() => irPara("equipamento")} verAtributos={() => irPara("atributos")} />}
            {tela === "sessao" && (registro ? <TelaSessao log={registro} economia={economia} /> : <Esqueleto />)}
            <footer className="rodape">
              {tr("UpaBuild não é afiliado à Grinding Gear Games nem endossado por ela. Dados de jogo © Grinding Gear Games. Cálculos, mods e nomes de área: Path of Building Community (PoE2), licença MIT. Preços: poe.ninja.")}
            </footer>
          </main>
        )}
      </div>
      <BarraDaVenda venda={venda} abrir={avaliarOutro} />
    </div>
  );
}

function SemBuild({ pasta }: { pasta: string }) {
  return (
    <main className="tela">
      <section className="bloco">
        <h1 className="titulo">{tr("Salve uma build no Path of Building 2 para começar")}</h1>
        <p className="porque">{tr("O painel lê os arquivos .xml de")} <span className="mono">{pasta}</span>{tr(". No PoB2, importe o seu personagem em Import/Export Build e salve.")}</p>
        <div className="acoes"><LinkTrade className="botao solido" href={PAGINA_DO_POB}>{tr("Baixar o Path of Building 2 ↗")}</LinkTrade></div>
      </section>
    </main>
  );
}

function Esqueleto() {
  return (
    <div className="tela" aria-busy="true" aria-label={tr("Carregando a build")}>
      <div className="esqueleto" style={{ height: 320 }} />
      <div className="esqueleto" style={{ height: 130 }} />
      <div className="esqueleto" style={{ height: 260 }} />
    </div>
  );
}
