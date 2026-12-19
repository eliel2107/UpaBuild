import { Fragment, useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import type { BuildListada, Economia, Log, Painel, Problema, Recompensa, Slot } from "./tipos";
import { classe, dataHora, duracao, hora, num, preco } from "./formato";
import { Fundo, VIAGEM } from "./Fundo";
import { Arvore, ganhoTexto, pontosTexto, type ArvoreDados } from "./Arvore";

type Tela = "agora" | "arvore" | "equipamento" | "personagem" | "sessao";
const TELAS: { id: Tela; nome: string; marca: string }[] = [
  { id: "agora", nome: "Agora", marca: "◆" },
  { id: "arvore", nome: "Árvore", marca: "✳" },
  { id: "equipamento", nome: "Equipamento", marca: "▣" },
  { id: "personagem", nome: "Personagem", marca: "◉" },
  { id: "sessao", nome: "Sessão", marca: "◷" },
];
const telaDoEndereco = (): Tela => {
  const h = location.hash.slice(1) as Tela;
  return TELAS.some((t) => t.id === h) ? h : "agora";
};

const GRAVIDADE: Record<Problema["gravidade"], { rotulo: string; cor: string }> = {
  critico: { rotulo: "✕ Crítico", cor: "sit-erro" },
  atencao: { rotulo: "▲ Atenção", cor: "sit-atencao" },
  info: { rotulo: "● Para depois", cor: "sit-neutra" },
};

const RESISTENCIAS = [
  { stat: "FireResist", nome: "Fogo", cor: "var(--fogo)" },
  { stat: "ColdResist", nome: "Gelo", cor: "var(--gelo)" },
  { stat: "LightningResist", nome: "Raio", cor: "var(--raio)" },
  { stat: "ChaosResist", nome: "Caos", cor: "var(--caos)" },
];

const GOLPES = [
  { stat: "PhysicalMaximumHitTaken", nome: "Físico", cor: "var(--texto-2)" },
  { stat: "FireMaximumHitTaken", nome: "Fogo", cor: "var(--fogo)" },
  { stat: "ColdMaximumHitTaken", nome: "Gelo", cor: "var(--gelo)" },
  { stat: "LightningMaximumHitTaken", nome: "Raio", cor: "var(--raio)" },
  { stat: "ChaosMaximumHitTaken", nome: "Caos", cor: "var(--caos)" },
];

// Medidas do motor do PoB2 mostradas no painel; em todas, maior é melhor.
const MEDIDAS: { chave: string; nome: string; tipo?: "pct" | "vel" | "dec" }[] = [
  { chave: "CombinedDPS", nome: "Dano por segundo", tipo: "dec" },
  { chave: "Life", nome: "Vida" },
  { chave: "EnergyShield", nome: "Escudo de energia" },
  { chave: "FireResist", nome: "Res. fogo", tipo: "pct" },
  { chave: "ColdResist", nome: "Res. gelo", tipo: "pct" },
  { chave: "LightningResist", nome: "Res. raio", tipo: "pct" },
  { chave: "ChaosResist", nome: "Res. caos", tipo: "pct" },
  { chave: "Str", nome: "Força" },
  { chave: "Dex", nome: "Destreza" },
  { chave: "Int", nome: "Inteligência" },
  { chave: "Spirit", nome: "Spirit" },
  { chave: "Mana", nome: "Mana" },
  { chave: "Armour", nome: "Armadura" },
  { chave: "Evasion", nome: "Evasão" },
  { chave: "EffectiveMovementSpeedMod", nome: "Velocidade de movimento", tipo: "vel" },
  { chave: "TotalEHP", nome: "Vida efetiva" },
];

function medida(v: number, tipo?: "pct" | "vel" | "dec", sinal = false): string {
  const n = tipo === "vel" ? v * 100 : v;
  const texto = tipo === "dec" && Math.abs(n) < 100
    ? n.toLocaleString("pt-BR", { maximumFractionDigits: 1 }).replace("-", "−")
    : num(n);
  return (sinal && n > 0 ? "+" : "") + texto + (tipo === "pct" || tipo === "vel" ? "%" : "");
}

interface Motor {
  disponivel: boolean;
  motivo?: string;
  build?: string;
  valor?: Record<string, Record<string, number>>;
}

const ATRIBUTOS = [
  { stat: "Str", nome: "Força" },
  { stat: "Dex", nome: "Destreza" },
  { stat: "Int", nome: "Inteligência" },
];

async function buscar<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

export function App() {
  const [painel, setPainel] = useState<Painel | null>(null);
  const [builds, setBuilds] = useState<BuildListada[]>([]);
  const [escolha, setEscolha] = useState("");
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
  const marcas = arvore?.marcados.length ?? 0;

  // Troca de tela: o menu responde na hora, a galeria do fundo vem para a frente e só então a tela muda por baixo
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
  const irPara = (t: Tela) => { mudar(t); history.replaceState(null, "", "#" + t); };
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
      .catch(() => vivo && setArvore({ disponivel: false, motivo: "o motor não respondeu" } as ArvoreDados));
    return () => { vivo = false; };
  }, [arquivo, salvoEm, nivelNoJogo]);
  useEffect(() => { setArvore(null); }, [arquivo]);
  // build nova ou refeita (pelo PoB2 ou pela atualização automática): o seletor acompanha
  useEffect(() => { buscar<BuildListada[]>("/api/builds").then(setBuilds).catch(() => {}); }, [arquivo, salvoEm]);
  // build salva de novo ou ponto marcado: as medições de item guardadas no navegador deixam de valer
  // (layout: limpa antes de as telas, remontadas pela key, pedirem de novo)
  useLayoutEffect(() => { buscasPedidas.clear(); }, [arquivo, salvoEm, marcas]);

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
      .catch(() => vivo && setMotor({ disponivel: false, motivo: "o motor não respondeu" }));
    return () => { vivo = false; };
  }, [arquivo, salvoEm, marcas]);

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
        .catch(() => vivo && setErro("O servidor do painel não respondeu."));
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
    return () => { clearInterval(t); fluxo.close(); };
  }, []);

  const b = painel?.build ?? null;
  const livres = arvore?.disponivel ? arvore.pontos.livres : 0;
  const daBuild = !!b && !!subiu && b.arquivo.replace(/( \(automática\))?\.xml$/i, "").toLowerCase() === subiu.nome.toLowerCase();

  return (
    <div className="app">
      <Fundo build={arquivo} telas={TELAS} tela={destino} />
      <Lado painel={painel} builds={builds} escolha={escolha} setEscolha={setEscolha} log={registro}
        tela={destino} irPara={irPara} livres={livres} />
      <div ref={conteudo} className={"conteudo" + (tela === "arvore" && b ? " cheio" : "") + (saindo ? " saindo" : "")}>
        {erro && <div className="avisos"><p className="aviso" role="alert"><b>Sem conexão.</b> {erro}</p></div>}
        {subiu && (
          <div className="subiu" role="status">
            <p>
              <b>{subiu.nome} chegou ao nível {subiu.nivel}.</b>{" "}
              {subiu.ganhos === 1 ? "Um ponto de passiva novo" : `${subiu.ganhos} pontos de passiva novos`} para distribuir
              {daBuild ? "." : "; a build aberta não é a deste personagem, então a sugestão da árvore é de outra build."}
            </p>
            <button className="botao" onClick={() => { irPara("arvore"); setSubiu(null); }}>Ver onde pôr</button>
            <button className="fechar" onClick={() => setSubiu(null)} aria-label="Fechar aviso">✕</button>
          </div>
        )}
        {!painel ? (
          <Esqueleto />
        ) : !b ? (
          <SemBuild pasta={painel.pasta_builds ?? ""} />
        ) : tela === "arvore" ? (
          !arvore ? <div className="esqueleto" style={{ flex: 1, margin: 24 }} aria-busy="true" aria-label="Montando a árvore no PoB2" />
          : !arvore.disponivel ? <main className="tela"><p className="aviso"><b>Sem árvore.</b> O motor do PoB2 está desligado: {arvore.motivo}.</p></main>
          : <Arvore dados={arvore} aoMudar={setArvore} />
        ) : (
          <main className="tela entra" key={b.arquivo + tela}>
            {tela === "agora" && (
              <ComSlotEscolhido painel={painel} motor={motor} versao={`${salvoEm}|${marcas}`}>{(escolha) => <>
                <Veredito painel={painel} escolha={escolha} />
                {painel.avisos.length > 0 && (
                  <div className="avisos">
                    {painel.avisos.map((a) => <p className="aviso" key={a}><b>Confira:</b> {a}</p>)}
                  </div>
                )}
                <AvisoDaCampanha painel={painel} abrir={() => irPara("personagem")} />
                <Faixa painel={painel} motor={motor} verEquipamento={() => irPara("equipamento")} />
                <div className="passos">
                  <ProximoPonto arvore={arvore} forte={livres > 0} abrir={() => irPara("arvore")} />
                  <Destaque key={`${salvoEm}|${marcas}`} escolha={escolha} build={b.arquivo} motor={motor} forte={arvore !== null && livres <= 0} economia={economia} />
                  <Problemas lista={painel.problemas} />
                </div>
              </>}</ComSlotEscolhido>
            )}
            {tela === "equipamento" && (
              <TelaEquipamento key={`${salvoEm}|${marcas}`} painel={painel} motor={motor} economia={economia} />
            )}
            {tela === "personagem" && (
              <>
                <Faixa painel={painel} motor={motor} verEquipamento={() => irPara("equipamento")} />
                <BonusDaCampanha key={salvoEm} painel={painel} aoSalvar={() => setPedidos((n) => n + 1)} />
                <div className="duas larga" style={{ marginTop: 24 }}>
                  <SkillsParaSubir painel={painel} marcas={marcas} />
                  <div className="pilha">
                    <Atributos stats={b.stats} />
                    <GolpeMaximo stats={b.stats} />
                  </div>
                </div>
              </>
            )}
            {tela === "sessao" && (
              <div className="duas">
                {registro && <Sessao log={registro} />}
                <Moedas economia={economia} />
              </div>
            )}
            <footer className="rodape">
              <p>Este painel não é afiliado à Grinding Gear Games nem endossado por ela. Ele só lê o Client.txt e as builds salvas do Path of Building; não lê a memória do jogo nem aperta teclas.</p>
              <p>Dados de jogo © Grinding Gear Games. Árvore, tiers e cálculos do Path of Building Community (licença MIT). Preços: poe.ninja.</p>
            </footer>
          </main>
        )}
      </div>
    </div>
  );
}

const PAGINA_DO_PROJETO = "https://github.com/eliel2107/UpaBuild";

interface Conta { ligada: boolean; personagem: string | null; minutos: number; ultimo: { quando: number; ok: boolean; texto: string; passo?: "instalar" | "autorizar" } | null }
interface DaConta { nome: string; classe: string; nivel: number; liga: string }

async function enviar<T>(url: string, corpo?: unknown): Promise<T> {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo ?? {}) });
  const d = await r.json();
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Não deu certo.");
  return d;
}

/** O único passo fora do UpaBuild: autorizar a conta no PoB2. Some sozinho quando o login aparece. */
function GuiaDoPob({ passo }: { passo: "instalar" | "autorizar" }) {
  return (
    <div className="guia-pob">
      <p><b>Falta um passo, no Path of Building 2.</b> Você faz uma vez só; o resto o UpaBuild faz sozinho.</p>
      <ol>
        {passo === "instalar" && <li><LinkTrade href={PAGINA_DO_POB}>Baixe e instale o Path of Building 2 ↗</LinkTrade> e abra o programa.</li>}
        {passo === "autorizar" && <li>Abra o Path of Building 2.</li>}
        <li>No canto de cima, à esquerda, clique em <b>Import/Export Build</b>.</li>
        <li>Clique em <b>Authorize with Path of Exile</b>. O navegador abre: entre na sua conta e aprove.</li>
      </ol>
      <svg viewBox="0 0 400 150" role="img" aria-label="Onde ficam os dois botões no Path of Building 2">
        <rect width="400" height="150" fill="#14171c" stroke="#3a4250" />
        <rect width="400" height="18" fill="#262c36" /><text x="8" y="13" fontSize="10" fill="#97a4b6">Path of Building (PoE2)</text>
        <rect x="8" y="26" width="124" height="22" fill="#1d222b" stroke="#ff7a3d" strokeWidth="2" /><text x="16" y="41" fontSize="11" fill="#e9eef5">Import/Export Build</text>
        <circle cx="146" cy="37" r="9" fill="#ff7a3d" /><text x="146" y="41" fontSize="11" fontWeight="700" textAnchor="middle" fill="#0c0e12">1</text>
        {["Tree", "Skills", "Items", "Calcs"].map((t, i) => <g key={t}><rect x="8" y={54 + i * 22} width="124" height="18" fill="#1d222b" stroke="#3a4250" /><text x="16" y={67 + i * 22} fontSize="10" fill="#6b7686">{t}</text></g>)}
        <text x="180" y="72" fontSize="10" fill="#97a4b6">Character Import</text>
        <rect x="180" y="82" width="176" height="22" fill="#1d222b" stroke="#ff7a3d" strokeWidth="2" /><text x="188" y="97" fontSize="11" fill="#e9eef5">Authorize with Path of Exile</text>
        <circle cx="370" cy="93" r="9" fill="#ff7a3d" /><text x="370" y="97" fontSize="11" fontWeight="700" textAnchor="middle" fill="#0c0e12">2</text>
      </svg>
      <p className="regra" role="status">Esperando você autorizar… Pode deixar esta janela aberta: o UpaBuild percebe sozinho e traz os seus personagens. Depois pode fechar o PoB2.</p>
    </div>
  );
}

/** Opção de manter a build atualizada pela conta. Vem desligada e só liga depois do aviso. */
function AtualizacaoAutomatica() {
  const caixa = useRef<HTMLDialogElement>(null);
  const [conta, setConta] = useState<Conta | null>(null);
  const [aberta, setAberta] = useState(false);
  const [aceito, setAceito] = useState(false);
  const [lista, setLista] = useState<DaConta[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const ler = () => buscar<Conta>("/api/conta").then(setConta).catch(() => {});
  useEffect(() => { ler(); }, []);
  const ligada = conta?.ligada ?? false;
  useEffect(() => {
    if (!aberta) return;
    ler();
    const t = setInterval(ler, 3000);  // mostra o resultado da verificação que acabou de rodar
    return () => clearInterval(t);
  }, [aberta]);
  useEffect(() => {
    if (!aberta || !ligada) { setLista(null); return; }
    let vivo = true;
    fetch("/api/conta/personagens").then(async (r) => {
      const d = await r.json();
      if (!vivo) return;
      if (r.ok) { setLista(d); setErro(null); } else setErro(d.detail);
    }).catch(() => vivo && setErro("O servidor do painel não respondeu."));
    return () => { vivo = false; };
  }, [aberta, ligada]);
  const fazer = async (url: string, corpo?: unknown) => {
    setOcupado(true); setErro(null);
    try { setConta(await enviar<Conta>(url, corpo)); } catch (e) { setErro(e instanceof Error ? e.message : "Não deu certo."); }
    setOcupado(false);
  };
  const ultimo = conta?.ultimo;
  return (
    <>
      <button className="sobre-botao" onClick={() => { setAberta(true); caixa.current?.showModal(); }}>
        Atualização automática: {ligada ? <b className={ultimo && !ultimo.ok ? "sit-atencao" : "sit-ok"}>{ultimo && !ultimo.ok ? "com problema" : "ligada"}</b> : "desligada"}
      </button>
      <dialog ref={caixa} className="dialogo" aria-labelledby="titulo-auto" onClose={() => { setAberta(false); setAceito(false); }}>
        <header>
          <h2 id="titulo-auto">Atualização automática</h2>
          <button className="fechar" aria-label="Fechar" onClick={() => caixa.current?.close()}>✕</button>
        </header>
        {!ligada ? (
          <>
            <p>O UpaBuild busca o seu personagem no site do Path of Exile a cada {conta?.minutos ?? 30} minutos e refaz a build sozinho, sem você importar de novo no PoB2.</p>
            <ul className="avisos-legais" style={{ marginTop: 16 }}>
              <li><b>Usa o login do Path of Building 2.</b> Você entra na sua conta só no PoB2 (Import/Export Build, Authorize). O UpaBuild usa esse login, que fica guardado neste computador, para ler os seus personagens.</li>
              <li><b>A GGG não autorizou esse uso.</b> A permissão foi dada ao PoB2, não ao UpaBuild. A GGG pode bloquear o acesso ou agir sobre a conta. O risco é seu.</li>
              <li><b>O login não sai daqui.</b> Só vai para o próprio site do Path of Exile. O autor do UpaBuild não recebe nada.</li>
              <li><b>Traz os seus personagens sozinho.</b> Na primeira vez, o da vez e os outros da mesma liga; depois, só o que você acompanha.</li>
              <li><b>As suas builds do PoB2 não são tocadas.</b> A build automática fica num arquivo à parte. Quando ela muda, as passivas marcadas à mão na árvore são apagadas, porque os pontos novos já vêm do jogo.</li>
            </ul>
            <label className="aceite">
              <input type="checkbox" checked={aceito} onChange={(e) => setAceito(e.target.checked)} />
              <span>Li o aviso e quero ligar por minha conta e risco.</span>
            </label>
            <button className="botao solido" disabled={!aceito || ocupado} onClick={() => fazer("/api/conta/ligar", { aceito: true })}>Ligar</button>
          </>
        ) : (
          <>
            {ultimo?.passo && <GuiaDoPob passo={ultimo.passo} />}
            <label className="campo" hidden={!!ultimo?.passo}>
              <span className="rotulo">Personagem a acompanhar</span>
              <select value={conta?.personagem ?? ""} disabled={ocupado} onChange={(e) => fazer("/api/conta/acompanhar", { nome: e.target.value || null })}>
                <option value="">O último visto no log do jogo</option>
                {conta?.personagem && !lista?.some((p) => p.nome === conta.personagem) && <option value={conta.personagem}>{conta.personagem}</option>}
                {lista?.map((p) => <option key={p.nome} value={p.nome}>{p.nome} · {classe(p.classe)} {p.nivel} · {p.liga || "sem liga"}</option>)}
              </select>
            </label>
            {!ultimo?.passo && <p className={"ultima-vez " + (!ultimo ? "" : ultimo.ok ? "sit-ok" : "sit-atencao")} role="status">
              {!ultimo ? "Verificando pela primeira vez…" : `${ultimo.ok ? "✓" : "▲"} ${dataHora(new Date(ultimo.quando * 1000).toISOString())}: ${ultimo.texto}`}
            </p>}
            <p className="regra" hidden={!!ultimo?.passo}>
              Verifica ao abrir o programa e a cada {conta?.minutos} minutos, se você jogou nesse tempo. O jogo só manda os dados novos ao
              site quando você sai para a tela de seleção de personagem.
            </p>
            <div className="rec-acoes">
              <button className="botao solido" hidden={!!ultimo?.passo} disabled={ocupado} onClick={() => fazer("/api/conta/atualizar")}>{ocupado ? "Um momento…" : "Atualizar agora"}</button>
              <button className="botao contorno" disabled={ocupado} onClick={() => { setAceito(false); fazer("/api/conta/desligar"); }}>Desligar</button>
            </div>
          </>
        )}
        {erro && <p className="ultima-vez sit-erro" role="alert">✕ {erro}</p>}
      </dialog>
    </>
  );
}

/** Avisos legais. Abre sozinho na primeira vez; depois, pelo botão no menu. */
function Sobre() {
  const caixa = useRef<HTMLDialogElement>(null);
  const [versao, setVersao] = useState("");
  const [primeira, setPrimeira] = useState(() => localStorage.getItem("avisos-lidos") !== "1");
  useEffect(() => {
    buscar<{ versao: string }>("/api/saude").then((s) => setVersao(s.versao)).catch(() => {});
    if (primeira) caixa.current?.showModal();
  }, []);
  const fechar = () => { localStorage.setItem("avisos-lidos", "1"); setPrimeira(false); caixa.current?.close(); };
  return (
    <>
      <button className="sobre-botao" onClick={() => caixa.current?.showModal()}>Sobre e privacidade</button>
      <dialog ref={caixa} className="dialogo" aria-labelledby="titulo-sobre" onCancel={fechar}>
        <header>
          <h2 id="titulo-sobre">{primeira ? "Antes de usar" : "Sobre o UpaBuild"}</h2>
          {!primeira && <button className="fechar" aria-label="Fechar" onClick={fechar}>✕</button>}
        </header>
        <ul className="avisos-legais">
          <li><b>Projeto de fã.</b> Sem afiliação com a Grinding Gear Games nem aprovação dela.</li>
          <li><b>Por sua conta e risco.</b> O programa vem sem garantia. As recomendações são estimativas do Path of Building 2 e podem estar erradas: confira antes de gastar pontos ou moedas.</li>
          <li><b>Só lê arquivos.</b> As builds do PoB2 e o Client.txt do jogo. Não lê a memória do jogo, não aperta teclas.</li>
          <li><b>Sua conta só se você quiser.</b> O UpaBuild não usa o login da sua conta, a menos que você ligue a atualização automática no menu, que vem desligada.</li>
          <li><b>Seus dados ficam com você.</b> Nada é enviado ao autor. Para cotações, imagens e traduções, o programa consulta poe.ninja e poe2db.tw com o nome da liga, dos itens e das gemas.</li>
        </ul>
        <p className="regra">
          Os textos completos (termos de uso, privacidade, licença MIT e avisos de terceiros) estão na pasta do programa e
          na <LinkTrade href={PAGINA_DO_PROJETO}>página do projeto</LinkTrade>.{versao && ` Versão ${versao}.`}
        </p>
        <button className="botao solido" onClick={fechar}>{primeira ? "Li e entendi" : "Fechar"}</button>
      </dialog>
    </>
  );
}

function Lado({ painel, builds, escolha, setEscolha, log, tela, irPara, livres }: {
  painel: Painel | null; builds: BuildListada[]; escolha: string; setEscolha: (v: string) => void; log: Log | null;
  tela: Tela; irPara: (t: Tela) => void; livres: number;
}) {
  const recente = log?.escrito_em ? Date.now() - new Date(log.escrito_em).getTime() < 180_000 : false;
  const jogando = recente && !log?.sessao.encerrada;
  return (
    <header className="lado">
      <div className="marca">
        <b><img src="/icone.svg" alt="" width={44} height={44} />Upa<i>Build</i></b>
        <span className="rotulo">{painel?.liga ?? "…"}</span>
      </div>
      <nav aria-label="Telas">
        {TELAS.map((t) => (
          <button key={t.id} className={tela === t.id ? "ativa" : undefined} aria-current={tela === t.id ? "page" : undefined} onClick={() => irPara(t.id)}>
            <span className="marca-tela" aria-hidden="true">{t.marca}</span>
            <span>{t.nome}</span>
            {t.id === "arvore" && livres > 0 && <span className="conta mono" aria-label={`${pontosTexto(livres)} para distribuir`}>{livres}</span>}
          </button>
        ))}
      </nav>
      <div className="pe-lado">
        <label className="campo">
          <span className="rotulo">Build do PoB2</span>
          <select value={escolha} onChange={(e) => setEscolha(e.target.value)}>
            <option value="">A do personagem do jogo</option>
            {builds.map((b) => (
              <option key={b.arquivo} value={b.arquivo}>
                {b.arquivo.replace(/\.xml$/i, "")} · {classe(b.classe)} {b.nivel}
              </option>
            ))}
          </select>
        </label>
        <AtualizacaoAutomatica />
        <Sobre />
        <span className={"estado" + (jogando ? " vivo" : "")}>
          {!log ? "Lendo o log…" : !log.encontrado ? "Client.txt não encontrado"
            : jogando ? "Jogo aberto, log ao vivo" : `Jogo fechado · último registro ${dataHora(log.sessao.ultima_linha)}`}
        </span>
      </div>
    </header>
  );
}

function ProximoPonto({ arvore, forte, abrir }: { arvore: ArvoreDados | null; forte: boolean; abrir: () => void }) {
  if (!arvore) return <div className="esqueleto" style={{ minHeight: 260 }} aria-busy="true" aria-label="Calculando os próximos pontos" />;
  if (!arvore.disponivel) {
    return (
      <section className="bloco">
        <header><h2>Próximo ponto de passiva</h2></header>
        <p className="vazio">Motor do PoB2 desligado: {arvore.motivo}.</p>
      </section>
    );
  }
  const p = arvore.pontos, alvo = arvore.proximos[0];
  const primeiro = alvo ? arvore.nos.find((n) => n.id === alvo.caminho[0]) : undefined;
  return (
    <section className={forte ? "destaque" : "bloco calmo"} aria-labelledby="t-ponto">
      <p className="rotulo">
        {p.livres > 0 ? `${pontosTexto(p.livres)} de passiva para distribuir` : "Próximo ponto de passiva"}
      </p>
      {!alvo ? (
        <>
          <h2 id="t-ponto">Sem sugestão</h2>
          <p className="item">Nenhum notável a até 5 pontos melhora dano ou vida efetiva no cálculo do PoB2.</p>
        </>
      ) : (
        <>
          <h2 id="t-ponto">{primeiro?.n ?? alvo.nome}</h2>
          <p className="item">
            {alvo.pontos > 1 ? `Primeiro passo até ${alvo.nome}` : "Notável ao lado do que você já tem"}
          </p>
          <div className="linha-nota">
            <span className="mono">{alvo.pontos}</span>
            <span>{alvo.pontos === 1 ? "ponto" : "pontos"} para {ganhoTexto(alvo.dano, alvo.defesa)}. É o melhor ganho por ponto entre os notáveis a até 5 pontos de você.</span>
          </div>
          <ul className="efeitos">{alvo.efeitos.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </>
      )}
      <button className={"botao" + (forte ? "" : " solido")} onClick={abrir}>Ver na árvore</button>
      <p className="nota-busca">
        {p.livres > 0
          ? `Conta: ${p.total} pontos no nível ${p.nivel}, ${p.usados} usados.`
          : `Nenhum ponto livre agora (${p.usados} de ${p.total} usados); é aqui que vai o próximo.`}
      </p>
    </section>
  );
}

function Veredito({ painel, escolha }: { painel: Painel; escolha: Escolha }) {
  const b = painel.build!;
  const criticos = painel.problemas.filter((p) => p.gravidade === "critico");
  const atencao = painel.problemas.filter((p) => p.gravidade === "atencao");
  const fraco = escolha.slot;
  const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;
  return (
    <section className="veredito">
      <div>
        <p className="rotulo">
          {b.arquivo.replace(/\.xml$/i, "")} · {classe(b.classe)}{b.ascensao ? ` · ${classe(b.ascensao)}` : ""} · nível {b.nivel}
        </p>
        <h1>
          {criticos.length > 0 ? (
            <>Esta build tem <em>{plural(criticos.length, "problema crítico", "problemas críticos")}</em> para resolver primeiro.</>
          ) : atencao.length > 0 ? (
            <>Nada crítico, mas há <em>{plural(atencao.length, "ponto de atenção", "pontos de atenção")}</em>.</>
          ) : (
            <>Resistências, atributos e Spirit <em>em ordem</em>.</>
          )}
        </h1>
      </div>
      <p className="resumo">
        {escolha.medindo
          ? "Medindo no PoB2 qual slot mais rende na troca…"
          : fraco && escolha.ganho !== null
          ? <>O slot que mais rende na troca é <strong>{fraco.rotulo.toLowerCase()}</strong>{fraco.item ? "" : ", que está vazio"}. O item recomendado e a busca estão abaixo.</>
          : fraco
          ? <>O slot mais fraco é <strong>{fraco.rotulo.toLowerCase()}</strong>{fraco.item ? ` (${fraco.motivo.toLowerCase()})` : ", que está vazio"}. A busca de upgrade já está montada abaixo.</>
          : "Nenhum slot pontuado nesta build."}
        {" "}Números lidos do PoB2, salvos em {dataHora(b.modificado)}.
      </p>
    </section>
  );
}

function Regua({ valor, cap, cor }: { valor: number; cap: number; cor: string }) {
  const MIN = -60, MAX = 90;
  const pos = (v: number) => ((Math.max(MIN, Math.min(MAX, v)) - MIN) / (MAX - MIN)) * 100;
  const a = pos(Math.min(0, valor)), b = pos(Math.max(0, valor));
  return (
    <div className="regua" aria-hidden="true">
      <span className={"enchimento" + (valor < 0 ? " negativo" : "")} style={{ left: `${a}%`, width: `${b - a}%`, background: cor }} />
      <span className="zero" style={{ left: `${pos(0)}%` }} />
      <span className="limite" data-rotulo={cap} style={{ left: `${pos(cap)}%` }} />
    </div>
  );
}

interface MedidaDaFaixa {
  id: string; rotulo: string; valor: string; chave: string; tipo?: "pct" | "vel" | "dec"; cor: string; marca: string;
  regua?: { valor: number; cor: string }; nota: string; situacao: string;
}

/** Faixa de medidas. Cada cartão é um botão: abre as peças do equipamento e quanto cada uma dá daquela medida. */
function Faixa({ painel, motor, verEquipamento }: { painel: Painel; motor: Motor | null; verEquipamento: () => void }) {
  const b = painel.build!;
  const s = b.stats;
  const cap = painel.cap_resistencia;
  const spirit = s.SpiritUnreserved ?? 0;
  const [aberta, setAberta] = useState<string | null>(null);
  const [semArte, setSemArte] = useState<Record<string, boolean>>({});
  useEffect(() => { setAberta(null); setSemArte({}); }, [b.arquivo]);

  const medidas: MedidaDaFaixa[] = [
    ...RESISTENCIAS.map((r) => {
      const v = s[r.stat] ?? 0, caos = r.stat === "ChaosResist", ok = v >= cap;
      return {
        id: r.stat, rotulo: `Res. ${r.nome}`, valor: `${num(v)}%`, chave: r.stat, tipo: "pct" as const, cor: r.cor, marca: "◈",
        regua: { valor: v, cor: r.cor },
        nota: ok ? "✓ No limite" : caos ? `● Faltam ${num(cap - v)} (opcional)` : `✕ Faltam ${num(cap - v)}`,
        situacao: ok ? "sit-ok" : caos ? "sit-neutra" : cap - v >= 30 ? "sit-erro" : "sit-atencao",
      };
    }),
    { id: "Life", rotulo: "Vida", valor: "Life" in s ? num(s.Life) : "sem dado", chave: "Life", cor: "var(--erro)", marca: "♥",
      nota: `${num(s.LifeRegenRecovery ?? 0)} de regeneração por segundo`, situacao: "sit-neutra" },
    { id: "EnergyShield", rotulo: "Escudo de energia", valor: num(s.EnergyShield ?? 0), chave: "EnergyShield", cor: "var(--gelo)", marca: "⬡",
      nota: `Armadura ${num(s.Armour ?? 0)} · Evasão ${num(s.Evasion ?? 0)}`, situacao: "sit-neutra" },
    { id: "Spirit", rotulo: "Spirit livre", valor: num(spirit), chave: "Spirit", cor: "var(--caos)", marca: "✦",
      nota: spirit < 0 ? `✕ Estourado; total ${num(s.Spirit ?? 0)}` : `✓ De ${num(s.Spirit ?? 0)} no total`, situacao: spirit < 0 ? "sit-erro" : "sit-ok" },
    { id: "CombinedDPS", rotulo: "Dano por segundo", valor: num(s.CombinedDPS ?? s.TotalDPS ?? 0), chave: "CombinedDPS", tipo: "dec", cor: "var(--brasa)", marca: "⚔",
      nota: "Skill principal, calculado pelo PoB2", situacao: "sit-neutra" },
  ];
  const m = medidas.find((x) => x.id === aberta);
  // Quanto cada peça dá da medida aberta: a build calculada pelo PoB2 com e sem a peça
  const pecas = m ? painel.slots.filter((p) => p.item).map((p) => ({ p, v: motor?.valor?.[p.slot]?.[m.chave] ?? 0 })).sort((x, y) => y.v - x.v) : [];
  const maior = Math.max(1, ...pecas.map((x) => Math.abs(x.v)));
  const soma = pecas.reduce((n, x) => n + x.v, 0);

  return (
    <div className="faixa-e-pecas">
      <section className="faixa" aria-label="Medidas da build">
        {medidas.map((x) => (
          <button key={x.id} className={"medida" + (aberta === x.id ? " aberta" : "")} style={{ "--cor-medida": x.cor } as React.CSSProperties}
            aria-expanded={aberta === x.id} aria-controls="pecas-da-medida" onClick={() => setAberta(aberta === x.id ? null : x.id)}>
            <span className="rotulo"><i aria-hidden="true">{x.marca}</i>{x.rotulo}</span>
            <span className="valor">{x.valor}</span>
            {x.regua && <Regua valor={x.regua.valor} cap={cap} cor={x.regua.cor} />}
            <span className={"nota-situacao " + x.situacao}>{x.nota}</span>
            <span className="ver-pecas" aria-hidden="true">{aberta === x.id ? "fechar ▴" : "ver peças ▾"}</span>
          </button>
        ))}
      </section>
      {m && (
        <section className="pecas-da-medida" id="pecas-da-medida" style={{ "--cor-medida": m.cor } as React.CSSProperties} aria-label={`Peças que dão ${m.rotulo}`}>
          <header>
            <h2>De onde vem: {m.rotulo.toLowerCase()}</h2>
            <span className="rotulo">
              {!motor ? "medindo com o PoB2…" : !motor.disponivel ? "motor do PoB2 desligado"
                : `${medida(soma, m.tipo, true)} do equipamento · total ${m.valor}`}
            </span>
          </header>
          {motor?.disponivel === false ? (
            <p className="vazio">Sem o motor do PoB2 não dá para medir peça por peça: {motor.motivo}.</p>
          ) : (
            <ul>
              {pecas.map(({ p, v }) => (
                <li key={p.slot} className={(RARIDADE[p.item!.raridade] ?? "normal") + (Math.abs(v) < 0.005 ? " nada" : "")}>
                  <span className="arte">
                    {!semArte[p.slot]
                      ? <img src={`/api/icone?build=${encodeURIComponent(b.arquivo)}&slot=${encodeURIComponent(p.slot)}&v=${b.modificado}`} alt="" loading="lazy"
                          onError={() => setSemArte((a) => ({ ...a, [p.slot]: true }))} />
                      : <span aria-hidden="true">—</span>}
                  </span>
                  <span className="quem">
                    <b>{p.rotulo}</b>
                    <small>{p.item!.nome_pt ?? p.item!.nome}</small>
                  </span>
                  <span className="quanto mono">{!motor ? "…" : Math.abs(v) < 0.005 ? "não dá" : medida(v, m.tipo, true)}</span>
                  <span className="barra-peca" aria-hidden="true"><i style={{ width: `${(Math.abs(v) / maior) * 100}%` }} /></span>
                </li>
              ))}
            </ul>
          )}
          <footer>
            <p className="regra">
              Cada número é a build calculada pelo PoB2 com e sem a peça. O que falta para o total vem da árvore, dos atributos e da base do personagem.
              Peça apagada não dá nada desta medida: é onde cabe trocar.
            </p>
            <button className="botao contorno" onClick={verEquipamento}>Ver o equipamento</button>
          </footer>
        </section>
      )}
    </div>
  );
}

function Problemas({ lista }: { lista: Problema[] }) {
  return (
    <section className="bloco">
      <header>
        <h2>O que corrigir, em ordem</h2>
        <span className="rotulo">{lista.length} {lista.length === 1 ? "item" : "itens"}</span>
      </header>
      {lista.length === 0 ? (
        <p className="vazio">Nenhuma regra do diagnóstico disparou para esta build.</p>
      ) : (
        <ol className="problemas">
          {lista.map((p) => (
            <li key={p.id}>
              <span className={"gravidade " + GRAVIDADE[p.gravidade].cor}>{GRAVIDADE[p.gravidade].rotulo}</span>
              <div>
                <h3>{p.titulo}</h3>
                <p>{p.detalhe}</p>
                <p className="regra">Regra: {p.regra}</p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

interface ModMedido { texto: string; ganho_dano: number; ganho_defesa: number; id_trade: string; tier?: number; valor: number; menor: number; atual: number | null }
interface Recomendado {
  prefixos: ModMedido[]; sufixos: ModMedido[]; antes: Record<string, number>; depois: Record<string, number>;
  skills: { grupo: number; nome: string; pt?: string; principal: boolean; antes: number; depois: number }[]; url: string | null;
}
interface BuscaPesada {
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

const pct = (v: number) => v.toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + "%";

/** Busca com pesos medidos pelo PoB2. Pede ao backend só quando aparece na tela. */
/** Link de busca do trade (ou da página do PoB2): abre no navegador padrão do computador (o painel roda em janela de app, sem abas). */
function LinkTrade({ href, className, children }: { href: string; className?: string; children: React.ReactNode }) {
  const abrir = async (e: React.MouseEvent) => {
    e.preventDefault();
    try {
      const r = await fetch("/api/abrir", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: href }) });
      if (!r.ok || !(await r.json()).aberto) throw new Error();
    } catch { window.open(href, "_blank", "noopener"); }  // se o painel não conseguir, abre por aqui mesmo
  };
  return <a className={className} href={href} target="_blank" rel="noopener noreferrer" onClick={abrir}>{children}</a>;
}

/** Moeda e teto de preço por peça, guardados no navegador; valem para todas as buscas do trade.
 *  No site, escolher a moeda mostra só os anúncios nela; com "qualquer", o teto vale em Exalted, convertido. */
type Moeda = "qualquer" | "exalted" | "chaos" | "divine";
interface Orcamento { preco: number; moeda: Moeda }  // preco 0 = sem teto
const MOEDA_NOME: Record<Moeda, string> = { qualquer: "Qualquer moeda", exalted: "Exalted", chaos: "Chaos", divine: "Divine" };
const lerOrcamento = (): Orcamento | null => {
  try {
    const o = JSON.parse(localStorage.getItem("orcamento") ?? "null");
    return o && o.moeda in MOEDA_NOME && (o.preco > 0 || o.moeda !== "qualquer") ? o : null;
  } catch { return null; }
};
function useOrcamento(): [Orcamento | null, (o: Orcamento | null) => void] {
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
const comOrcamento = (o: Orcamento | null) => (o ? `&moeda=${o.moeda}${o.preco > 0 ? `&preco=${o.preco}` : ""}` : "");

/** Os campos de teto e moeda. Aparecem em mais de um lugar e mudam juntos. */
function CamposDePreco() {
  const [o, gravar] = useOrcamento();
  const [texto, setTexto] = useState(o?.preco ? String(o.preco) : "");
  const valor = (t: string) => Math.max(0, Number(t.replace(",", ".")) || 0);
  useEffect(() => { if (valor(texto) !== (o?.preco ?? 0)) setTexto(o?.preco ? String(o.preco) : ""); }, [o?.preco]);
  const moeda = o?.moeda ?? "qualquer";
  const aplicar = (preco: number, m: Moeda) => gravar(preco > 0 || m !== "qualquer" ? { preco, moeda: m } : null);
  return (
    <span className="orcamento-campos">
      <input inputMode="decimal" placeholder="máximo" value={texto} aria-label="Preço máximo por peça"
        onChange={(e) => { setTexto(e.target.value); aplicar(valor(e.target.value), moeda); }} />
      <select value={moeda} aria-label="Moeda" onChange={(e) => aplicar(valor(texto), e.target.value as Moeda)}>
        {(Object.keys(MOEDA_NOME) as Moeda[]).map((m) => <option key={m} value={m}>{MOEDA_NOME[m]}</option>)}
      </select>
    </span>
  );
}

/** O que a escolha de moeda e teto faz na busca, em uma frase. */
const frasePreco = (o: Orcamento | null) =>
  !o ? "Anúncios em qualquer moeda e de qualquer preço."
    : o.moeda === "qualquer" ? `Anúncios em qualquer moeda, até o equivalente a ${num(o.preco)} Exalted.`
    : o.preco > 0 ? `Só anúncios em ${MOEDA_NOME[o.moeda]}, até ${num(o.preco)}. O que está em outra moeda não aparece.`
    : `Só anúncios em ${MOEDA_NOME[o.moeda]}, de qualquer preço.`;

function CampoDeOrcamento({ economia }: { economia: Economia | null }) {
  const [o] = useOrcamento();
  const emExalted = (m: Moeda) => (m === "exalted" || m === "qualquer" ? 1 : economia?.moedas.find((x) => x.id === m)?.em_exalted ?? null);
  const taxa = o ? emExalted(o.moeda) : null;
  const divine = emExalted("divine");
  return (
    <div className="orcamento">
      <div className="orcamento-linha"><span className="rotulo">Orçamento por peça</span><CamposDePreco /></div>
      <p className="regra">
        {frasePreco(o)}
        {o && o.preco > 0 && taxa && divine ? ` São ≈ ${num(o.preco * taxa)} Exalted ou ${(o.preco * taxa / divine).toLocaleString("pt-BR", { maximumFractionDigits: 2 })} Divine pelo poe.ninja.` : ""}
      </p>
    </div>
  );
}

/** Uma medição por slot e orçamento: o resumo da linha e o detalhe aberto dividem a mesma resposta. */
const buscasPedidas = new Map<string, Promise<BuscaPesada>>();
function pedirBusca(build: string, slot: string, o: Orcamento | null): Promise<BuscaPesada> {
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
function ganhoRecomendado(r: Recomendado): { dano: number; vida: number } {
  const g = (chave: string) => (r.antes[chave] ? (100 * ((r.depois[chave] ?? 0) - r.antes[chave])) / r.antes[chave] : 0);
  return { dano: g("CombinedDPS"), vida: g("TotalEHP") };
}

/** Ganho do item recomendado de cada slot (% dano + % vida efetiva); null até todos estarem medidos.
 *  Slot sem medida fica com -Infinity. `versao` muda quando a build é salva de novo ou um ponto é marcado. */
function useGanhos(build: string, slots: Slot[], motor: Motor | null, versao = ""): Record<string, number> | null {
  const [orcamento] = useOrcamento();
  const [ganhos, setGanhos] = useState<Record<string, number> | null>(null);
  const comMotor = motor?.disponivel === true;
  const nomes = slots.map((s) => s.slot).join("|");
  useEffect(() => {
    if (!comMotor) return;
    let vivo = true;
    Promise.all(nomes.split("|").map(async (slot): Promise<[string, number]> => {
      try {
        const r = (await pedirBusca(build, slot, orcamento)).recomendado;
        if (!r) return [slot, -Infinity];
        const { dano, vida } = ganhoRecomendado(r);
        return [slot, dano + vida];
      } catch { return [slot, -Infinity]; }
    })).then((pares) => vivo && setGanhos(Object.fromEntries(pares)));
    return () => { vivo = false; };
  }, [build, nomes, comMotor, versao, orcamento?.preco, orcamento?.moeda]);
  return ganhos;
}

/** Slot em destaque na tela Agora: o que mais rende na troca. Sem motor (ou sem ganho medido), o de pior nota. */
interface Escolha { slot: Slot | undefined; ganho: number | null; medindo: boolean }
function ComSlotEscolhido({ painel, motor, versao, children }: {
  painel: Painel; motor: Motor | null; versao: string; children: (e: Escolha) => React.ReactNode;
}) {
  return <>{children(useSlotEscolhido(painel, motor, versao))}</>;
}
function useSlotEscolhido(painel: Painel, motor: Motor | null, versao = ""): Escolha {
  const ganhos = useGanhos(painel.build!.arquivo, painel.slots, motor, versao);
  const medindo = motor === null || (motor.disponivel && ganhos === null);
  let slot = painel.slots.find((s) => s.mais_fraco), ganho: number | null = null;
  if (motor?.disponivel && ganhos) {
    for (const s of painel.slots) {
      const g = ganhos[s.slot] ?? -Infinity;
      if (g > (ganho ?? 0)) { slot = s; ganho = g; }
    }
  }
  return { slot, ganho, medindo };
}

/** Linha curta para a tabela: quanto o item recomendado daquele slot renderia. */
function ResumoRecomendado({ build, slot }: { build: string; slot: string }) {
  const [busca, setBusca] = useState<BuscaPesada | null | "falhou">(null);
  const [orcamento] = useOrcamento();
  useEffect(() => {
    let vivo = true;
    setBusca(null);
    pedirBusca(build, slot, orcamento).then((b) => vivo && setBusca(b)).catch(() => vivo && setBusca("falhou"));
    return () => { vivo = false; };
  }, [build, slot, orcamento?.preco, orcamento?.moeda]);
  if (busca === "falhou") return null;
  if (!busca) return <span className="rec-resumo medindo">item recomendado: medindo…</span>;
  const r = busca.recomendado;
  if (!r) return <span className="rec-resumo medindo">sem item recomendado</span>;
  const { dano, vida } = ganhoRecomendado(r);
  const danoDepois = r.depois.CombinedDPS ?? 0;
  const partes = [!r.antes.CombinedDPS && danoDepois > 0 ? `0 → ${num(danoDepois)} de dano por segundo` : "", Math.abs(dano) > 0.05 ? `${dano > 0 ? "+" : "−"}${pct(Math.abs(dano))} dano` : "", Math.abs(vida) > 0.05 ? `${vida > 0 ? "+" : "−"}${pct(Math.abs(vida))} vida efetiva` : ""].filter(Boolean);
  return <span className="rec-resumo">▲ item recomendado: {partes.join(" · ") || "não muda dano nem vida efetiva"}</span>;
}

const ganhoDoMod = (m: ModMedido) =>
  [m.ganho_dano > 0.05 ? `+${pct(m.ganho_dano)} dano` : "", m.ganho_defesa > 0.05 ? `+${pct(m.ganho_defesa)} vida efetiva` : ""].filter(Boolean).join(" · ");

/** Busca do jogador: ele marca os mods que o item precisa ter, e o link do trade sai só com eles, todos obrigatórios. */
function MontarBusca({ build, slot, busca }: { build: string; slot: string; busca: BuscaPesada }) {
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
                <span>{semValor ? nome : m.texto}<small className="mono">
                  {ganho ? <span className="sit-ok">{ganho}{semValor && ` com ${num(m.valor)}`}</span> : "não muda dano nem vida efetiva"}
                  {m.atual !== null && ` · na sua peça: ${num(m.atual)}`}
                </small></span>
              </label>
              {ligado && (
                <label className="minimo" title="Valor mínimo na busca"><span className="mono" aria-hidden="true">≥</span>
                  <input inputMode="decimal" value={marcados[m.id_trade]} aria-label={`Valor mínimo de ${nome}`}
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
      <legend className="rotulo">Monte a sua busca</legend>
      <p className="regra">Os mods recomendados para a sua build. Marque os que o item precisa ter: o trade abre com o campo "Stat Filters" preenchido só com eles, do mais barato ao mais caro.</p>
      <div className="orcamento"><div className="orcamento-linha"><span className="rotulo">Pagar com</span><CamposDePreco /></div>
        <p className="regra">{frasePreco(orcamento)}</p></div>
      {n > 0 && url
        ? <LinkTrade className="botao solido" href={url}>Buscar com {n === 1 ? "este mod" : `estes ${n} mods`} <span aria-hidden="true">↗</span></LinkTrade>
        : <button type="button" className="botao solido" disabled>{n === 0 ? "Marque pelo menos um mod" : "Montando a busca…"}</button>}
      {grupo("Recomendados, do que mais rende ao que menos rende", listaRec)}
      {grupo("Outros mods", outrosAVista, true)}
      {outros.length > 0 && (
        <button type="button" className="botao contorno" aria-expanded={todos} onClick={() => setTodos(!todos)}>
          {todos ? "Recolher os outros mods ▴" : `Escolher outro mod (${outros.length}) ▾`}
        </button>
      )}
      {busca.atributos && Object.keys(busca.atributos).length > 0 && <label className="so-equipavel">
        <input type="checkbox" checked={soEquipavel} onChange={(e) => setSoEquipavel(e.target.checked)} />
        <span>Só o que consigo equipar<small className="mono">até {num(exige.Str ?? 0)} de Força, {num(exige.Dex ?? 0)} de Destreza e {num(exige.Int ?? 0)} de Inteligência (o que você tem sem esta peça)</small></span>
      </label>}
      <p className="regra">Poucos resultados? Baixe os mínimos ou desmarque um mod. Um item com todos os recomendados é raríssimo: comece por 2 ou 3.</p>
    </fieldset>
  );
}

/** O item que mais melhoraria o slot, pelo PoB2: 3 prefixos + 3 sufixos, com os números de antes e depois. */
function ItemRecomendado({ build, slot, rotulo }: { build: string; slot: string; rotulo: string }) {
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
  if (falhou) return <p className="regra">Não consegui medir este slot agora.</p>;
  if (!busca) return <div className="esqueleto" style={{ height: 180, marginTop: 12 }} aria-busy="true" aria-label="Testando cada mod no PoB2" />;
  const r = busca.recomendado;
  if (!r) return <p className="regra" style={{ marginTop: 12 }}>{busca.observacao ?? "Nenhum mod deste slot melhorou a build no cálculo do PoB2."}</p>;
  const troca = (chave: string, sufixo = "") => {
    const a = r.antes[chave] ?? 0, d = r.depois[chave] ?? 0;
    if (Math.abs(d - a) < 0.5) return null;
    const pc = a > 0 && !sufixo ? ` (${d >= a ? "+" : "−"}${pct(Math.abs((100 * (d - a)) / a))})` : "";
    return <><span className="mono">{num(a)}{sufixo}</span> <span aria-hidden="true">→</span> <b className={"mono " + (d >= a ? "sit-ok" : "sit-erro")}>{num(d)}{sufixo}</b><span className="mono">{pc}</span></>;
  };
  const linhas: [string, ReturnType<typeof troca>][] = [
    ["Dano por segundo", troca("CombinedDPS")], ["Vida efetiva", troca("TotalEHP")], ["Vida", troca("Life")],
    ["Res. fogo", troca("FireResist", "%")], ["Res. gelo", troca("ColdResist", "%")], ["Res. raio", troca("LightningResist", "%")], ["Res. caos", troca("ChaosResist", "%")],
  ];
  const skills = r.skills.filter((s) => Math.abs(s.depois - s.antes) / Math.max(1, s.antes) > 0.005)
    .filter((s, i, todas) => todas.findIndex((x) => x.nome === s.nome) === i)
    .filter((s) => s.depois > s.antes)
    .sort((a, b) => b.depois / Math.max(1, b.antes) - a.depois / Math.max(1, a.antes));
  return (
    <div className="item-rec">
      <p className="rotulo titulo-rec">Item recomendado pelo PoB2 para {rotulo.toLowerCase()}</p>
      <MontarBusca key={`${build}|${slot}`} build={build} slot={slot} busca={busca} />
      {(busca.conjunto ?? 1) > 1 && (
        <p className="regra" style={{ marginTop: 14 }}>
          Calculado com o set {["", "I", "II", "III"][busca.conjunto!]} na mão e os pontos de passiva dele. Dano medido em {busca.skill}.
          {busca.base_do_set1 && ` O set está vazio, então testei o mesmo tipo de arma do set I (${busca.base_testada}).`}
        </p>
      )}
      <p className="rotulo" style={{ marginTop: 14 }}>{busca.base_do_set1 ? "Com um item assim neste set" : "Com um item assim no lugar do seu"}</p>
      <dl className="rec-numeros">
        {linhas.filter(([, v]) => v).map(([nome, v]) => <div key={nome}><dt>{nome}</dt><dd>{v}</dd></div>)}
      </dl>
      {skills.length > 0 && (
        <>
          <p className="rotulo" style={{ marginTop: 14 }}>Skills que ganham com ele</p>
          <ul className="rec-skills">
            {skills.slice(0, 6).map((s) => (
              <li key={s.grupo}>
                <span>{s.pt ?? s.nome}{s.principal && <span className="tag-principal"> ● principal</span>}</span>
                <span className="mono">{num(s.antes)} → <b className="sit-ok">{num(s.depois)}</b> {s.antes > 0 && ` (${s.depois >= s.antes ? "+" : "−"}${pct(Math.abs(100 * (s.depois - s.antes)) / s.antes)})`}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      <div className="rec-acoes">
        {r.url && <LinkTrade className="botao contorno" href={r.url}>Buscar itens assim <span aria-hidden="true">↗</span></LinkTrade>}
        {busca.url && <LinkTrade className="botao contorno" href={busca.url}>Busca ampla por ganho <span aria-hidden="true">↗</span></LinkTrade>}
      </div>
      <p className="regra">
        Os três melhores prefixos e os três melhores sufixos que cabem neste slot, no melhor tier do seu nível, testados juntos numa {busca.base_testada}{busca.base_do_set1 ? "" : " no lugar do item de hoje"}.
        É um alvo, não um item à venda: "Buscar itens assim" abre o trade oficial pedindo dois terços desses mods, do mais barato ao mais caro. Na "Busca ampla por ganho", clique em "Sum" num item para ver do maior ganho ao menor.
      </p>
    </div>
  );
}

function Destaque({ escolha, build, motor, forte, economia }: { escolha: Escolha; build: string; motor: Motor | null; forte: boolean; economia: Economia | null }) {
  const { slot, ganho, medindo } = escolha;
  if (medindo) {
    return (
      <section className="bloco calmo" aria-busy="true">
        <p className="rotulo">Slot que mais rende</p>
        <p className="regra" style={{ margin: "8px 0 16px" }}>Testando o item recomendado de cada slot no PoB2. Na primeira vez leva uns segundos.</p>
        <div className="esqueleto" style={{ height: 260 }} />
      </section>
    );
  }
  if (!slot) return null;
  const comMotor = motor?.disponivel === true;
  return (
    <section className={forte ? "destaque" : "bloco calmo"} aria-labelledby="t-fraco">
      <p className="rotulo">{ganho !== null ? "Slot que mais rende na troca" : "Slot mais fraco"}</p>
      <h2 id="t-fraco">{slot.rotulo}</h2>
      <p className="item">{slot.item ? (slot.item.nome !== slot.item.base ? `${slot.item.nome_pt ?? slot.item.nome} · ${slot.item.base_pt ?? slot.item.base}` : slot.item.base_pt ?? slot.item.nome) : "Nada equipado neste slot"}</p>
      {ganho !== null ? (
        <div className="linha-nota">
          <span className="mono">+{pct(ganho)}</span>
          <span>de dano e vida efetiva somados, com o item recomendado abaixo. É o maior ganho entre os slots.{slot.nota !== null ? ` Nota dos mods de hoje: ${num(slot.nota)} de 100.` : ""}</span>
        </div>
      ) : <div className="linha-nota">
        <span className="mono">{num(slot.nota ?? 0)}</span>
        <span>de 100 · {slot.motivo}. Nota = quão perto cada mod está do melhor tier que cabe no seu nível, somada nos 6 espaços de mod.</span>
      </div>}
      {comMotor ? (
        <>
          <ItemRecomendado build={build} slot={slot.slot} rotulo={slot.rotulo} />
          <div className="orcamento-agora"><CampoDeOrcamento economia={economia} /></div>
        </>
      ) : slot.busca.url ? (
        <>
          <ul className="filtros" aria-label="Filtros da busca">
            {slot.busca.filtros.map((f) => (
              <li key={f.id_trade}>
                <span className="mono">≥ {f.minimo}</span>
                <span>{f.rotulo} <small>({f.motivo})</small></span>
              </li>
            ))}
            <li><span className="mono">≤ {slot.busca.nivel_maximo}</span><span>Nível exigido <small>(para você conseguir equipar)</small></span></li>
          </ul>
          <LinkTrade className={"botao" + (forte ? "" : " solido")} href={slot.busca.url}>
            Abrir busca no trade <span aria-hidden="true">↗</span>
          </LinkTrade>
        </>
      ) : (
        <p style={{ marginTop: 16 }}>{slot.busca.observacao}</p>
      )}
    </section>
  );
}

function valorDoItem(valor: Record<string, number> | undefined) {
  if (!valor) return [];
  return MEDIDAS.filter((m) => m.chave !== "TotalEHP" && valor[m.chave]).map((m) => ({
    ...m, texto: `${medida(valor[m.chave], m.tipo, true)} ${m.nome.toLowerCase()}`,
  }));
}

// Posição de cada slot no boneco, como na tela de inventário do jogo
const LUGARES: { slot: string; area: string; curto: string }[] = [
  { slot: "Weapon 1", area: "arma", curto: "Arma" },
  { slot: "Helmet", area: "elmo", curto: "Elmo" },
  { slot: "Amulet", area: "amuleto", curto: "Amuleto" },
  { slot: "Weapon 2", area: "secundaria", curto: "Mão 2" },
  { slot: "Ring 1", area: "anel1", curto: "Anel" },
  { slot: "Body Armour", area: "peitoral", curto: "Peitoral" },
  { slot: "Ring 2", area: "anel2", curto: "Anel" },
  { slot: "Gloves", area: "luvas", curto: "Luvas" },
  { slot: "Belt", area: "cinto", curto: "Cinto" },
  { slot: "Boots", area: "botas", curto: "Botas" },
];
const RARIDADE: Record<string, string> = { NORMAL: "normal", MAGIC: "magico", RARE: "raro", UNIQUE: "unico" };
const RARIDADE_NOME: Record<string, string> = { NORMAL: "Normal", MAGIC: "Mágico", RARE: "Raro", UNIQUE: "Único" };

function Boneco({ painel, porGanho, aberto, abrir }: { painel: Painel; porGanho: boolean; aberto: string | null; abrir: (slot: string) => void }) {
  const b = painel.build!;
  const [semArte, setSemArte] = useState<Record<string, boolean>>({});
  useEffect(() => setSemArte({}), [b.arquivo, b.modificado]);
  const [setArmas, setSetArmas] = useState(1);
  const extras = painel.sets_de_armas ?? [];
  useEffect(() => setSetArmas(1), [b.arquivo]);
  // Nos sets 2 e 3 as duas casas de arma mostram as peças daquele set (sem nota: as medidas do painel são do set 1)
  const pecaDe = (slot: string) => {
    const troca = setArmas > 1 && (slot === "Weapon 1" || slot === "Weapon 2")
      ? extras.find((e) => e.set === setArmas)?.pecas[slot === "Weapon 1" ? 0 : 1] : undefined;
    if (troca) return { slot: troca.slot, rotulo: troca.rotulo, item: troca.item, nota: null as number | null, mais_fraco: false, motivo: "A nota e as medidas do painel são do set I; esta peça fica fora delas." };
    if (setArmas > 1 && (slot === "Weapon 1" || slot === "Weapon 2")) return { slot: slot + " set", rotulo: "", item: null, nota: null, mais_fraco: false, motivo: "" };
    return painel.slots.find((x) => x.slot === slot);
  };
  // Ao escolher o set II ou III já abre a arma dele, na ficha e na tabela
  const trocarSet = (n: number) => {
    setSetArmas(n);
    const arma = n === 1 ? null : extras.find((e) => e.set === n)?.pecas[0].slot;
    if (arma && arma !== aberto) abrir(arma);
  };
  const sel = LUGARES.map((l) => pecaDe(l.slot)).find((s) => s?.slot === aberto);
  return (
    <section className="bloco">
      <header>
        <h2>{b.arquivo.replace(/\.xml$/i, "")}</h2>
        <span className="rotulo">{classe(b.classe)} · nível {b.nivel}</span>
      </header>
      {extras.length > 0 && (
        <div className="sets-armas" role="group" aria-label="Set de armas">
          <span className="rotulo">Set de armas</span>
          {[1, ...extras.map((e) => e.set)].map((n) => (
            <button key={n} className={setArmas === n ? "ativo" : undefined} aria-pressed={setArmas === n} onClick={() => trocarSet(n)}>
              {["", "I", "II", "III"][n]}
            </button>
          ))}
        </div>
      )}
      <div className="boneco">
        {LUGARES.map((l) => {
          const s = pecaDe(l.slot);
          const item = s?.item ?? null;
          const classe = ["casa", /anel|amuleto/.test(l.area) ? "pequena" : "", item ? RARIDADE[item.raridade] ?? "normal" : "vazia", s?.mais_fraco ? "fraca" : "", aberto === (s?.slot ?? l.slot) ? "aberta" : ""].join(" ");
          return (
            <button key={l.slot} className={classe} style={{ gridArea: l.area }} aria-pressed={aberto === (s?.slot ?? l.slot)} onClick={() => abrir(s?.slot ?? l.slot)}
              aria-label={`${s?.rotulo ?? l.curto}: ${item ? `${item.nome}, nota ${s?.nota ?? "sem nota"}` : "vazio"}`}>
              {item && !semArte[s!.slot] ? (
                <img key={s!.slot} src={`/api/icone?build=${encodeURIComponent(b.arquivo)}&slot=${encodeURIComponent(s!.slot)}&v=${b.modificado}`} alt="" loading="lazy"
                  onError={() => setSemArte((m) => ({ ...m, [s!.slot]: true }))} />
              ) : (
                <span className="sem-arte">{item ? item.base_pt ?? item.base.split(" of ")[0] : "vazio"}</span>
              )}
              <span className="casa-nome">{l.curto}</span>
              {s?.nota != null && <span className="casa-nota mono">{num(s.nota)}</span>}
              {s?.mais_fraco && <span className="casa-fraca">{porGanho ? "trocar" : "fraco"}</span>}
            </button>
          );
        })}
      </div>
      {sel?.item ? (
        <div className={"ficha-item " + (RARIDADE[sel.item.raridade] ?? "normal")}>
          <p className="rotulo">{sel.rotulo} · {RARIDADE_NOME[sel.item.raridade] ?? sel.item.raridade}</p>
          <h3>{sel.item.nome_pt ?? sel.item.nome}</h3>
          {(sel.item.base_pt || sel.item.nome !== sel.item.base) && <p className="regra">{sel.item.base_pt ?? sel.item.base}</p>}
          {(sel.item.nome_pt || sel.item.base_pt) && (
            <p className="sub-linha no-jogo">no jogo: {sel.item.nome}{sel.item.nome !== sel.item.base ? ` · ${sel.item.base}` : ""}</p>
          )}
          <ul>
            {sel.item.implicitos.map((m, i) => <li key={"i" + i} className="implicito">{m}</li>)}
            {sel.item.mods.map((m, i) => <li key={i}>{m}</li>)}
          </ul>
          <p className="regra">{sel.motivo}</p>
        </div>
      ) : (
        <p className="regra" style={{ marginTop: 16 }}>
          {sel ? `${sel.rotulo}: vazio.` : "Toque numa peça para ver os mods. A nota (0 a 100) mede a qualidade dos mods; " + (porGanho ? "a peça marcada é a que mais rende na troca." : "a peça marcada é a mais fraca.")}
        </p>
      )}
      <p className="regra" style={{ marginTop: 8 }}>Mods, bases e nomes de únicos traduzidos com os textos do jogo. Nome de item raro é sorteado pelo jogo e fica em inglês. Imagens: poe2db.tw.</p>
    </section>
  );
}

function TelaEquipamento({ painel: original, motor, economia }: { painel: Painel; motor: Motor | null; economia: Economia | null }) {
  // A peça marcada (boneco e tabela) é a que mais rende na troca; durante a medição, nenhuma
  const escolha = useSlotEscolhido(original, motor);
  const porGanho = escolha.ganho !== null;
  const painel = { ...original, slots: original.slots.map((s) => ({ ...s, mais_fraco: !escolha.medindo && s.slot === escolha.slot?.slot })) };
  const b = painel.build!;
  const [aberto, setAberto] = useState<string | null>(null);
  // Armas dos sets II e III, no formato das linhas da tabela. Mão secundária vazia não entra.
  const dosSets: Slot[] = (original.sets_de_armas ?? []).flatMap((st) => st.pecas)
    .filter((pc) => pc.item || pc.slot.startsWith("Weapon 1"))
    .map((pc) => ({
      slot: pc.slot, rotulo: pc.rotulo, item: pc.item, nota: null, motivo: pc.item ? "Fora da nota, que é do set I" : "Slot vazio",
      mods: (pc.item?.mods ?? []).map((texto) => ({ texto, tier: null, total_tiers: null, tipo: null, qualidade: null })),
      afixos_livres: null, mais_fraco: false,
      busca: { url: null, filtros: [], nivel_maximo: 0, observacao: "A busca para os sets II e III precisa do motor do PoB2." },
    }));
  return (
    <div className="tela-equip">
      <div className="pilha">
        <section className="bloco"><CampoDeOrcamento economia={economia} /></section>
        <Boneco painel={painel} porGanho={porGanho} aberto={aberto} abrir={(s) => setAberto(aberto === s ? null : s)} />
        <Simulador build={b.arquivo} slots={painel.slots} motor={motor} />
      </div>
      <Equipamento slots={painel.slots} dosSets={dosSets} motor={motor} build={b.arquivo} aberto={aberto} setAberto={setAberto} />
    </div>
  );
}

function Equipamento({ slots, dosSets, motor, build, aberto, setAberto }: {
  slots: Slot[]; dosSets: Slot[]; motor: Motor | null; build: string; aberto: string | null; setAberto: (s: string | null) => void;
}) {
  const linhas = useRef<Record<string, HTMLTableRowElement | null>>({});
  useEffect(() => {
    if (aberto) linhas.current[aberto]?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [aberto]);

  // Só reordena quando todos os slots estão medidos, para as linhas não pularem; até lá vale a ordem da nota.
  const ganhos = useGanhos(build, slots, motor);
  const comMotor = motor?.disponivel === true;
  const ordenado = comMotor && ganhos !== null;
  const g = (s: Slot) => ganhos?.[s.slot] ?? -Infinity;
  const emOrdem = ordenado ? [...slots].sort((a, b) => (g(a) === g(b) ? 0 : g(b) - g(a))) : slots;

  return (
    <section className="bloco">
      <header>
        <h2>{ordenado ? "Equipamento, por ganho na troca" : "Equipamento, do pior ao melhor"}</h2>
        <span className="rotulo">toque para ver os mods</span>
      </header>
      <div className="rolagem">
        <table>
          <thead>
            <tr><th scope="col">Slot e item</th><th scope="col">Situação</th><th scope="col" className="num">Nota</th></tr>
          </thead>
          <tbody>
            {[...emOrdem, ...dosSets].map((s) => {
              const doSet = /Swap$|Set 3$/.test(s.slot);
              return <Fragment key={s.slot}>
                {s === dosSets[0] && <tr className="divisa"><th colSpan={3} scope="colgroup">Outros sets de armas <span>cada um calculado com o próprio set na mão</span></th></tr>}
                <tr ref={(el) => { linhas.current[s.slot] = el; }} className={s.mais_fraco ? "fraco" : undefined}>
                  <td>
                    <button className="abre" aria-expanded={aberto === s.slot} onClick={() => setAberto(aberto === s.slot ? null : s.slot)}>
                      <b>{s.rotulo}</b>
                      <span>{s.item ? `${s.item.nome_pt ?? s.item.nome}${s.item.nome !== s.item.base ? ` · ${s.item.base_pt ?? s.item.base}` : s.item.base_pt ? ` · ${s.item.base_pt}` : ""}` : "vazio"}</span>
                    </button>
                  </td>
                  <td>
                    {s.item?.raridade === "UNIQUE" ? <span className="tag-unico">Único</span> : s.motivo}
                    {s.item && !doSet && (
                      <span className="vale">
                        {!motor ? "medindo com o PoB2…"
                          : !motor.disponivel ? null
                          : valorDoItem(motor.valor?.[s.slot]).slice(0, 3).map((v) => v.texto).join(" · ") || "não muda nenhuma medida"}
                      </span>
                    )}
                    {motor?.disponivel && <ResumoRecomendado build={build} slot={s.slot} />}
                  </td>
                  <td className="num">
                    {s.nota === null ? "—" : (
                      <><span className="barra-nota" aria-hidden="true"><i style={{ width: `${s.nota}%` }} /></span>{num(s.nota)}</>
                    )}
                  </td>
                </tr>
                {aberto === s.slot && (
                  <tr className="detalhe">
                    <td colSpan={3}>
                      {doSet && s.mods.length > 0 ? (
                        <ul className="mods sem-tier">{s.mods.map((m, i) => <li key={i}><span>{m.texto}</span></li>)}</ul>
                      ) : s.mods.length > 0 ? (
                        <ul className="mods">
                          {s.mods.map((m, i) => (
                            <li key={i}>
                              <span className="tier">
                                {m.tier ? `T${m.tier} de ${m.total_tiers}` : "sem tier"}
                              </span>
                              <span>{m.texto}{m.tipo ? <span className="regra"> · {m.tipo === "Prefix" ? "prefixo" : "sufixo"}</span> : null}</span>
                            </li>
                          ))}
                        </ul>
                      ) : s.item && <p className="vazio" style={{ marginBottom: 16 }}>Sem mods explícitos.</p>}
                      {s.item && !doSet && motor?.disponivel && (
                        <>
                          <p className="rotulo" style={{ marginBottom: 8 }}>O que este item te dá hoje</p>
                          <ul className="fichas">
                            {valorDoItem(motor.valor?.[s.slot]).map((v) => <li key={v.chave} className="mono">{v.texto}</li>)}
                            {valorDoItem(motor.valor?.[s.slot]).length === 0 && <li>nenhuma medida muda sem ele</li>}
                          </ul>
                        </>
                      )}
                      {motor?.disponivel
                        ? <ItemRecomendado build={build} slot={s.slot} rotulo={s.rotulo} />
                        : s.busca.url
                        ? <LinkTrade className="botao contorno" href={s.busca.url}>Buscar upgrade para {s.rotulo.toLowerCase()} <span aria-hidden="true">↗</span></LinkTrade>
                        : <p className="regra">{s.busca.observacao}</p>}
                    </td>
                  </tr>
                )}
              </Fragment>;
            })}
          </tbody>
        </table>
      </div>
      <p className="regra" style={{ marginTop: 12 }}>
        {ordenado && "No topo, o slot em que o item recomendado mais rende (% de dano + % de vida efetiva). "}
        T1 é o melhor tier. A nota mede a qualidade dos mods.
        {motor?.disponivel
          ? " A linha abaixo da situação é o que o item vale de verdade: a build calculada pelo PoB2 com e sem ele."
          : motor ? ` Motor do PoB2 desligado: ${motor.motivo}.` : ""}
      </p>
    </section>
  );
}

interface ModDaPeca { mod: string; marca: string; dano: number | null; vida: number | null }
interface Resultado {
  nome: string; slot: string; antes: Record<string, number>; depois: Record<string, number>; mudou: Record<string, number>;
  por_mod: ModDaPeca[]; nao_lidas: string[]; base_emprestada: string | null; base_deduzida: string | null;
  falta: { atributo: string; pede: number; tem: number }[];
}
const NOME_DO_REQUISITO: Record<string, string> = { Level: "nível", Str: "Força", Dex: "Destreza", Int: "Inteligência" };
const MARCAS: Record<string, string> = { rune: "runa", implicit: "implícito", enchant: "encantamento", crafted: "criado", fractured: "rompido", desecrated: "profanado" };
const ganhoNaSimulacao = (m: ModDaPeca) =>
  ([["dano", m.dano], ["vida efetiva", m.vida]] as const).filter(([, v]) => v && Math.abs(v) >= 0.1)
    .map(([nome, v]) => `${v! > 0 ? "+" : "−"}${Math.abs(v!).toLocaleString("pt-BR")}% ${nome}`).join(" · ");

function Simulador({ build, slots, motor }: { build: string; slots: Slot[]; motor: Motor | null }) {
  const fraco = slots.find((s) => s.mais_fraco)?.slot ?? slots[0]?.slot ?? "";
  const [slot, setSlot] = useState(fraco);
  const [texto, setTexto] = useState("");
  const [resultado, setResultado] = useState<Resultado | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  useEffect(() => { setSlot(fraco); setResultado(null); setErro(null); }, [build, fraco]);
  if (motor && !motor.disponivel) return null;

  async function simular(e: FormEvent) {
    e.preventDefault();
    setOcupado(true); setErro(null);
    try {
      const r = await fetch("/api/motor/simular", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ build, slot, texto }),
      });
      const corpo = await r.json();
      if (!r.ok) { setResultado(null); setErro(typeof corpo.detail === "string" ? corpo.detail : "Confira o texto do item."); }
      else { setResultado(corpo); setSlot(corpo.slot); }
    } catch { setErro("O servidor do painel não respondeu."); }
    setOcupado(false);
  }

  const linhas = resultado ? MEDIDAS.filter((m) => resultado.mudou[m.chave]) : [];
  const rotulo = slots.find((s) => s.slot === slot)?.rotulo.toLowerCase() ?? "";
  return (
    <section className="bloco">
      <header>
        <h2>E se eu trocar por este item?</h2>
        <span className="rotulo">calculado pelo PoB2</span>
      </header>
      <form className="simulador" onSubmit={simular}>
        <label>
          <span className="rotulo">Slot</span>
          <select value={slot} onChange={(e) => { setSlot(e.target.value); setResultado(null); }}>
            {slots.map((s) => <option key={s.slot} value={s.slot}>{s.rotulo}</option>)}
          </select>
        </label>
        <label>
          <span className="rotulo">Texto do item</span>
          <textarea rows={7} value={texto} onChange={(e) => setTexto(e.target.value)} spellCheck={false}
            placeholder={"Raridade: Raro\nNome do item\nSandálias Amarradas\n--------\nNível do Item: 60\n--------\n+35% à resistência a dano de fogo\n+80 de vida máxima"} />
          <span className="regra">No jogo, passe o mouse na peça, aperte Ctrl+C e cole aqui. Serve em português ou inglês, inclusive item à venda. O slot é escolhido pela peça; em anel, arma ou texto só com os mods, vale o slot marcado acima.</span>
        </label>
        <button className="botao solido" disabled={ocupado || !texto.trim()}>{ocupado ? "Calculando…" : "Simular a troca"}</button>
      </form>
      {erro && <p className="aviso" role="alert" style={{ marginTop: 16 }}><b>Não deu:</b> {erro}</p>}
      {resultado && (
        <div className="rolagem" style={{ marginTop: 16 }} aria-live="polite">
          {resultado.falta.length > 0 && (
            <p className="aviso" role="alert"><b>Você ainda não consegue equipar:</b> {resultado.falta.map((f) => `pede ${f.pede} de ${NOME_DO_REQUISITO[f.atributo]} e você teria ${f.tem}`).join("; ")}. Os números abaixo são de como ficaria se pudesse.</p>
          )}
          <table>
            <caption>{resultado.nome} no lugar do item atual ({rotulo})</caption>
            <thead><tr><th scope="col">Medida</th><th scope="col" className="num">Hoje</th><th scope="col" className="num">Com ele</th><th scope="col" className="num">Diferença</th></tr></thead>
            <tbody>
              {linhas.length === 0 && <tr><td colSpan={4} className="vazio">Nenhuma medida muda com esta troca.</td></tr>}
              {linhas.map((m) => {
                const d = resultado.mudou[m.chave];
                return (
                  <tr key={m.chave}>
                    <th scope="row" className="linha">{m.nome}</th>
                    <td className="num">{medida(resultado.antes[m.chave] ?? 0, m.tipo)}</td>
                    <td className="num">{medida(resultado.depois[m.chave] ?? 0, m.tipo)}</td>
                    <td className={"num " + (d > 0 ? "sit-ok" : "sit-erro")}>{d > 0 ? "▲" : "▼"} {medida(Math.abs(d), m.tipo)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {resultado.por_mod.length > 0 && (
            <table className="por-mod">
              <caption>Quanto cada mod rende na sua build</caption>
              <thead><tr><th scope="col">Mod</th><th scope="col" className="num">Ganho</th></tr></thead>
              <tbody>
                {resultado.por_mod.map((m, i) => (
                  <tr key={i}>
                    <th scope="row" className="linha">{m.mod}{MARCAS[m.marca] && <span className="rotulo"> {MARCAS[m.marca]}</span>}</th>
                    <td className={"num " + (!ganhoNaSimulacao(m) ? "apagado" : (m.dano ?? 0) + (m.vida ?? 0) < 0 ? "sit-erro" : "sit-ok")}>{ganhoNaSimulacao(m) || "não muda dano nem vida"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {resultado.por_mod.length > 0 && (
            <p className="regra">Ganho: o item inteiro contra o mesmo item sem aquele mod, em % do que você tem hoje; a soma não fecha com o total, porque os mods se multiplicam. Mod que depende de situação (cercado, ao matar) só conta se estiver ligado na configuração da build no PoB2.</p>
          )}
          {resultado.base_deduzida && (
            <p className="regra">O texto não trazia o nome da base. Pelo tipo e pelos requisitos, usei {resultado.base_deduzida}.</p>
          )}
          {resultado.base_emprestada && (
            <p className="aviso" role="status"><b>Só vieram os mods:</b> usei a base e o implícito da sua peça atual ({resultado.base_emprestada}). Confira se o slot está certo.</p>
          )}
          {resultado.nao_lidas.length > 0 && (
            <p className="aviso" role="status"><b>Ficou fora da conta:</b> não reconheci {resultado.nao_lidas.map((l) => `“${l}”`).join(", ")}.</p>
          )}
        </div>
      )}
    </section>
  );
}

function Sessao({ log }: { log: Log }) {
  const s = log.sessao;
  if (!log.encontrado) {
    return (
      <section className="bloco">
        <header><h2>Sessão</h2></header>
        <p className="vazio">Não achei o Client.txt em <span className="mono">{log.caminho}</span>.</p>
      </section>
    );
  }
  const p = log.personagem;
  const visitas = [...s.visitas].reverse();
  return (
    <section className="bloco">
      <header>
        <h2>{s.encerrada ? "Última sessão" : "Sessão"}</h2>
        <span className="rotulo">desde {dataHora(s.inicio)}</span>
      </header>
      <p className="rotulo">{s.encerrada ? "Última área" : "Área atual"}</p>
      <p className="area-atual">{s.area_atual ? s.area_atual.nome : "sem dado"}</p>
      <p className="regra">
        {s.area_atual ? `Monstros nível ${s.area_atual.nivel_area}` : ""}
        {p ? ` · ${p.nome}, ${p.classe}, nível ${p.nivel}` : ""}
        {s.area_atual && !s.area_atual.nome_conhecido ? ` · nome da área ainda não mapeado (${s.area_atual.area_id})` : ""}
      </p>
      <div className="trio">
        <div><span className="mono">{duracao(s.segundos)}</span><span className="rotulo">duração</span></div>
        <div><span className="mono">{s.mortes}</span><span className="rotulo">{s.mortes === 1 ? "morte" : "mortes"}</span></div>
        <div><span className="mono">+{s.niveis_ganhos}</span><span className="rotulo">{s.niveis_ganhos === 1 ? "nível" : "níveis"}</span></div>
      </div>
      <p className="rotulo" style={{ marginBottom: 8 }}>Últimas áreas ({visitas.length} de {s.total_visitas})</p>
      <ol className="linha-tempo">
        {visitas.map((v, i) => (
          <li key={v.inicio + i} className={v.cidade ? "cidade" : undefined}>
            <span className="mono">{hora(v.inicio)}</span>
            <span>{v.nome}</span>
            <span className="mono">{duracao(v.segundos)}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function Moedas({ economia }: { economia: Economia | null }) {
  return (
    <section className="bloco">
      <header>
        <h2>Moedas</h2>
        <span className="rotulo">em Exalted</span>
      </header>
      {!economia ? (
        <div className="esqueleto" style={{ height: 180 }} />
      ) : economia.moedas.length === 0 ? (
        <p className="vazio">Sem dado: {economia.erro ?? "o poe.ninja não devolveu preços"}.</p>
      ) : (
        <>
          <div className="rolagem">
            <table>
              <thead><tr><th scope="col">Moeda</th><th scope="col" className="num">Valor</th><th scope="col" className="num">7 dias</th></tr></thead>
              <tbody>
                {economia.moedas.map((m) => (
                  <tr key={m.id}>
                    <td>{m.nome}</td>
                    <td className="num">{preco(m.em_exalted)}</td>
                    <td className={"num " + (m.variacao_7d == null ? "" : m.variacao_7d >= 0 ? "sit-ok" : "sit-atencao")}>
                      {m.variacao_7d == null ? "—" : `${m.variacao_7d >= 0 ? "▲" : "▼"} ${num(Math.abs(m.variacao_7d))}%`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="regra" style={{ marginTop: 12 }}>
            As {economia.moedas.length} mais negociadas na liga. Fonte: poe.ninja, lido em {dataHora(economia.atualizado_em)}.
            {economia.erro ? ` ${economia.erro}; mostrando o último valor guardado.` : ""}
          </p>
        </>
      )}
    </section>
  );
}

function GolpeMaximo({ stats }: { stats: Record<string, number> }) {
  const linhas = GOLPES.filter((g) => g.stat in stats).map((g) => ({ ...g, v: stats[g.stat] })).sort((a, b) => a.v - b.v);
  const maior = Math.max(1, ...linhas.map((l) => l.v));
  return (
    <section className="bloco">
      <header><h2>Qual golpe te mata</h2></header>
      {linhas.length === 0 ? <p className="vazio">Sem dado no XML do PoB2.</p> : (
        <div className="barras">
          {linhas.map((l, i) => (
            <div className="barra" key={l.stat}>
              <span>{l.nome}{i === 0 ? <span className="sit-erro"> ▼</span> : null}</span>
              <span className="trilho"><i style={{ width: `${(l.v / maior) * 100}%`, background: l.cor }} /></span>
              <span className="mono">{num(l.v)}</span>
            </div>
          ))}
        </div>
      )}
      <p className="regra" style={{ marginTop: 16 }}>Maior golpe único que você aguenta, por tipo de dano. ▼ marca o ponto mais frágil.</p>
    </section>
  );
}

const NOME_DO_ATO = (ato: number) => (ato === 7 ? "Depois da campanha" : `Ato ${ato}`);
/** Quanto o bônus ainda soma nas resistências até o limite. 0 = não é de resistência; -1 = só daria resistência que já está no limite. */
function rendeDeRes(o: Recompensa["opcoes"][number], stats: Record<string, number>, cap: number): number {
  const res = Object.entries(o.res);
  if (res.length === 0) return 0;
  return res.reduce((soma, [stat, v]) => soma + Math.max(0, Math.min(v, cap - (stats[stat] ?? 0))), 0) || -1;
}

/** O que falta pegar e já dá, com a melhor opção de cada um: primeiro as resistências que faltam, por último as que já estão no limite. */
function faltamPegar(painel: Painel): { r: Recompensa; texto: string; rende: number }[] {
  return painel.campanha.recompensas.filter((r) => r.marcada === null && r.ao_alcance && r.ato !== 7)
    .map((r) => {
      const [melhor] = r.opcoes.map((o) => ({ texto: o.texto, rende: rendeDeRes(o, painel.build!.stats, painel.cap_resistencia) }))
        .sort((a, b) => b.rende - a.rende);
      return { r, ...melhor };
    })
    .sort((a, b) => b.rende - a.rende);
}

/** Tela Agora: avisa dos bônus permanentes que o jogador ainda não marcou como pegos. */
function AvisoDaCampanha({ painel, abrir }: { painel: Painel; abrir: () => void }) {
  const c = painel.campanha;
  const faltam = faltamPegar(painel);
  if (!c.editavel || faltam.length === 0) return null;
  const conferida = c.recompensas.some((r) => r.marcada !== null);
  const { r: primeira, texto, rende } = faltam[0];
  return (
    <div className="avisos">
      <div className="aviso aviso-campanha">
        {conferida ? (
          <p><b>{faltam.length === 1 ? "Falta 1 bônus permanente" : `Faltam ${faltam.length} bônus permanentes`} da campanha.</b>{" "}
            {rende < 0 ? "Sem pressa, porque essa resistência já está no limite: " : "Comece por "}{texto}, em {primeira.area} ({NOME_DO_ATO(primeira.ato)}). {primeira.como}</p>
        ) : (
          <p><b>Resistências, vida e espírito podem estar mais baixos que no jogo.</b>{" "}
            O site do jogo não informa os bônus permanentes da campanha. Marque os que você já pegou e veja onde estão os outros.</p>
        )}
        <button className="botao" onClick={abrir}>{conferida ? "Ver o que falta" : "Conferir bônus"}</button>
      </div>
    </div>
  );
}

/** Tela Personagem: marcar os bônus já pegos e ver onde e como pegar os outros. */
function BonusDaCampanha({ painel, aoSalvar }: { painel: Painel; aoSalvar: () => void }) {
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
    catch (e) { setErro(e instanceof Error ? e.message : "Não deu para salvar."); }
    finally { setSalvando(false); }
  }
  return (
    <section className="bloco campanha" style={{ marginTop: 24 }}>
      <header>
        <h2>Bônus permanentes da campanha</h2>
        {editavel && <span className="rotulo">{pegas} de {recompensas.length} marcados</span>}
      </header>
      {editavel ? (
        <div className="campanha-topo">
          <p>O site do jogo não informa estes bônus. Marque os que você já pegou até as resistências abaixo baterem com as da tela do personagem no jogo.</p>
          <p className="mono campanha-res" aria-live="polite">
            {RESISTENCIAS_DA_CAMPANHA.map(([stat, nome]) => <span key={stat}>{nome} <b>{num(Math.min(painel.cap_resistencia, resistencia(stat)))}%</b></span>)}
          </p>
          <button className="botao solido" disabled={!mudou || salvando} onClick={salvar}>
            {salvando ? "Refazendo os números…" : "Salvar e refazer os números"}
          </button>
          {erro && <p className="aviso" role="alert"><b>Não salvou.</b> {erro}</p>}
        </div>
      ) : (
        <p className="regra">Esta build é um arquivo do PoB2, que o UpaBuild não altera. Marque lá, em Configuration, Quest Rewards, e salve. Abaixo, onde fica cada bônus.</p>
      )}
      {[...new Set(visiveis.map((r) => r.ato))].map((ato) => (
        <Fragment key={ato}>
          <p className="rotulo">{NOME_DO_ATO(ato)}</p>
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
                        <option value="">Ainda não peguei</option>
                        {r.opcoes.map((o, i) => <option key={i} value={i}>Peguei: {o.texto}</option>)}
                      </select>
                    )}
                    {pega ? <small>✓ Já pego · {r.area}</small>
                      : <small><b>{r.area}</b>{r.ao_alcance ? "" : ` · mais adiante, área de nível ${r.nivel}`}. {r.como}</small>}
                  </div>
                </li>
              );
            })}
          </ul>
        </Fragment>
      ))}
      {jaSalvas > 0 && (
        <button className="botao" aria-expanded={tudo} onClick={() => setTudo(!tudo)}>
          {tudo ? "Recolher os já pegos" : `Mostrar os já pegos (${jaSalvas})`}
        </button>
      )}
    </section>
  );
}
const RESISTENCIAS_DA_CAMPANHA = [["FireResist", "Fogo"], ["ColdResist", "Gelo"], ["LightningResist", "Raio"]] as const;

function Atributos({ stats }: { stats: Record<string, number> }) {
  return (
    <section className="bloco">
      <header><h2>Atributos contra o exigido</h2></header>
      <div className="barras">
        {ATRIBUTOS.map((a) => {
          const tem = stats[a.stat] ?? 0, req = stats["Req" + a.stat] ?? 0;
          const escala = Math.max(tem, req, 1) * 1.1;
          const falta = tem < req;
          return (
            <div className="barra" key={a.stat}>
              <span>{a.nome}</span>
              <span className="trilho">
                <i style={{ width: `${(tem / escala) * 100}%`, background: falta ? "var(--erro)" : "var(--ok)" }} />
                <u style={{ left: `${(req / escala) * 100}%` }} />
              </span>
              <span className={"mono " + (falta ? "sit-erro" : "")}>{num(tem)} / {num(req)}</span>
            </div>
          );
        })}
      </div>
      <p className="regra" style={{ marginTop: 16 }}>Você tem / o maior requisito entre gemas e itens. O traço branco marca o exigido.</p>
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
  if ((s.dano_principal ?? 0) > 0.05) partes.push(`+${pct(s.dano_principal!)} ${s.principal ? "dano" : "no dano da principal"}`);
  if ((s.dano_proprio ?? 0) > 0.05) partes.push(`+${pct(s.dano_proprio!)} no dano dela`);
  if ((s.vida ?? 0) > 0.05) partes.push(`+${pct(s.vida!)} vida efetiva`);
  if ((s.vida ?? 0) < -0.05) partes.push(`−${pct(-s.vida!)} vida efetiva`);
  if ((s.spirit ?? 0) < -0.5) partes.push(`${num(s.spirit!)} Spirit`);
  return partes.join(" · ") || "o PoB2 não mede ganho de dano nem de vida";
}

/** Gema desenhada como encaixe do jogo: imagem redonda; sem imagem, as iniciais. */
function Encaixe({ nome, icone, grande, suporte }: { nome: string; icone?: string | null; grande?: boolean; suporte?: boolean }) {
  const [falhou, setFalhou] = useState(false);
  return (
    <span className={"encaixe" + (grande ? " grande" : "") + (suporte ? " suporte" : "")} title={nome}>
      {icone && !falhou
        ? <img src={icone} alt="" loading="lazy" onError={() => setFalhou(true)} />
        : <span aria-hidden="true">{nome.split(/\s+/).slice(0, 2).map((p) => p[0]).join("").toUpperCase()}</span>}
    </span>
  );
}

function SuportesRecomendados({ build, grupo }: { build: string; grupo: number }) {
  const [dados, setDados] = useState<SuportesDados | null>(null);
  useEffect(() => {
    let vivo = true;
    setDados(null);
    buscar<SuportesDados>(`/api/skills/suportes?build=${encodeURIComponent(build)}&grupo=${grupo}`)
      .then((d) => vivo && setDados(d))
      .catch(() => vivo && setDados({ disponivel: false, motivo: "o motor não respondeu", dano: 0, suportes: [], testados: 0, melhoram: 0 }));
    return () => { vivo = false; };
  }, [build, grupo]);
  if (!dados) return <div className="esqueleto" style={{ height: 120 }} aria-busy="true" aria-label="Testando cada suporte no PoB2; leva alguns segundos" />;
  if (!dados.disponivel) return <p className="vazio">Motor do PoB2 desligado: {dados.motivo}.</p>;
  if (dados.suportes.length === 0) {
    return <p className="vazio">{dados.dano > 0 ? `Nenhum dos ${dados.testados} suportes que servem nesta skill aumentou o dano dela no cálculo do PoB2.` : "O PoB2 não calcula dano para esta skill, então não há como ordenar suportes por ganho."}</p>;
  }
  return (
    <>
      <ul className="suportes-rec">
        {dados.suportes.map((s) => (
          <li key={s.nome} className={s.pode ? undefined : "bloqueado"}>
            <Encaixe nome={s.pt ?? s.nome} icone={s.icone} suporte />
            <span className="quem">
              <b>{s.pt ?? s.nome}{s.linhagem && <span className="tag-linhagem"> linhagem</span>}</b>
              {s.pt && s.pt !== s.nome && <small className="mono">no jogo: {s.nome}</small>}
              {s.descricao && <small>{s.descricao}</small>}
              {!s.pode && <small className="sit-neutra">○ Pede nível {s.pede_nivel}</small>}
            </span>
            <span className="mono sit-ok">+{pct(s.ganho)}</span>
          </li>
        ))}
      </ul>
      <p className="regra">
        {dados.testados} suportes servem nesta skill; {dados.melhoram} aumentam o dano dela. Cada um foi testado sozinho, num encaixe a mais,
        com a build como está. Suporte de linhagem é raro e caro. O ganho de sangramento e veneno depende do inimigo aguentar o tempo todo do efeito.
      </p>
    </>
  );
}

function SkillsParaSubir({ painel, marcas }: { painel: Painel; marcas: number }) {
  const b = painel.build!;
  const [dados, setDados] = useState<SkillsDados | null>(null);
  const [aberta, setAberta] = useState<number | null>(null);
  useEffect(() => {
    let vivo = true;
    setDados(null); setAberta(null);
    buscar<SkillsDados>(`/api/skills?build=${encodeURIComponent(b.arquivo)}`)
      .then((d) => vivo && setDados(d))
      .catch(() => vivo && setDados({ disponivel: false, motivo: "o motor não respondeu", nivel: 0, skills: [] }));
    return () => { vivo = false; };
  }, [b.arquivo, b.modificado, marcas]);

  const suportes = (grupo: number) => (b.skills[grupo - 1]?.gemas ?? []).filter((x) => x.suporte && x.nome.trim());
  const melhor = dados?.skills.find((s) => s.pode && (s.ganho > 0.05 || (s.dano_proprio ?? 0) > 0.05));
  return (
    <section className="bloco">
      <header>
        <h2>Skills e suportes</h2>
        <span className="rotulo">medido pelo PoB2</span>
      </header>
      {!dados ? (
        <div className="esqueleto" style={{ height: 260 }} aria-busy="true" aria-label="Medindo cada gema no PoB2" />
      ) : !dados.disponivel ? (
        <p className="vazio">Motor do PoB2 desligado: {dados.motivo}.</p>
      ) : dados.skills.length === 0 ? (
        <p className="vazio">Nenhuma gema de skill ativa nesta build.</p>
      ) : (
        <>
          {melhor && (
            <p className="suba">
              <span className="rotulo">Suba primeiro</span>
              <b>{melhor.pt ?? melhor.nome}</b> <span className="mono">{melhor.nivel} → {melhor.nivel + 1}</span>
              <span className="sit-ok mono">{ganhoDaSkill(melhor)}</span>
            </p>
          )}
          <ul className="skills">
            {dados.skills.map((s) => {
              const sup = suportes(s.grupo);
              const abre = aberta === s.grupo;
              return (
                <li key={s.grupo + s.nome} className={(s.principal ? "principal" : "") + (abre ? " aberta" : "")}>
                  <button className="skill-linha" aria-expanded={abre} onClick={() => setAberta(abre ? null : s.grupo)}>
                    <Encaixe nome={s.pt ?? s.nome} icone={s.icone} grande />
                    <span className="skill-nome">
                      <b>{s.pt ?? s.nome}</b> <span className="mono">nv {s.nivel}</span>
                      {s.principal && <span className="tag-principal"> ● principal</span>}
                      {s.pt && s.pt !== s.nome && <small className="mono">no jogo: {s.nome}</small>}
                    </span>
                    <span className="encaixes" aria-label={sup.length ? `Suportes: ${sup.map((x) => x.pt ?? x.nome).join(", ")}` : "Sem suportes"}>
                      {sup.map((x, i) => <Encaixe key={i} nome={x.pt ?? x.nome} icone={x.icone} suporte />)}
                      {sup.length === 0 && <small className="sit-neutra">sem suportes</small>}
                    </span>
                    <span className="skill-dano mono">
                      {s.tem_dano && (s.dano ?? 0) > 0 ? <>{num(s.dano!)}<small>dano/s</small></> : <small>sem dano medido</small>}
                    </span>
                    <span className="skill-abre" aria-hidden="true">{abre ? "▴" : "▾"}</span>
                  </button>
                  {abre && (
                    <div className="skill-detalhe">
                      {s.descricao && <p>{s.descricao}</p>}
                      <dl>
                        <div><dt>Dano hoje</dt><dd className="mono">{s.tem_dano && (s.dano ?? 0) > 0 ? `${num(s.dano!)} por segundo` : "o PoB2 não calcula dano para ela"}</dd></div>
                        <div>
                          <dt>Subir um nível</dt>
                          <dd>
                            <span className={s.maximo ? "sit-neutra" : "mono sit-ok"}>{s.maximo ? "já está no nível máximo" : ganhoDaSkill(s)}</span>{" "}
                            <span className={s.pode ? "sit-ok" : "sit-neutra"}>{s.maximo ? "" : s.pode ? "· ✓ pode subir agora" : `· ○ pede nível ${s.pede_nivel}`}</span>
                          </dd>
                        </div>
                        {sup.length > 0 && <div><dt>Suportes equipados</dt><dd>{sup.map((x) => x.pt ?? x.nome).join(", ")}</dd></div>}
                      </dl>
                      <p className="rotulo" style={{ margin: "14px 0 8px" }}>Suportes que mais aumentam o dano dela</p>
                      <SuportesRecomendados build={b.arquivo} grupo={s.grupo} />
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          <p className="regra" style={{ marginTop: 12 }}>
            Toque numa skill para ver o que ela faz, quanto rende subir um nível e quais suportes mais aumentam o dano.
            O dano de cada skill é medido como se ela fosse a principal. O painel mostra os suportes equipados; quantos encaixes livres a gema tem ele não sabe.
          </p>
        </>
      )}
    </section>
  );
}

const PAGINA_DO_POB = "https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest";

function SemBuild({ pasta }: { pasta: string }) {
  return (
    <main className="tela veredito" style={{ gridTemplateColumns: "1fr" }}>
      <div>
        <p className="rotulo">Nenhuma build encontrada</p>
        <h1>Salve uma build no <em>Path of Building 2</em> para começar.</h1>
        <p className="resumo" style={{ marginTop: 16 }}>O painel lê os arquivos .xml de <span className="mono">{pasta}</span>. No PoB2, importe o seu personagem em Import/Export Build e salve.</p>
        <p style={{ marginTop: 20 }}><LinkTrade className="botao solido" href={PAGINA_DO_POB}>Baixar o Path of Building 2 <span aria-hidden="true">↗</span></LinkTrade></p>
      </div>
    </main>
  );
}

function Esqueleto() {
  return (
    <div className="tela" aria-busy="true" aria-label="Carregando a build" style={{ display: "grid", gap: 24 }}>
      <div className="esqueleto" style={{ height: 120, maxWidth: 900 }} />
      <div className="esqueleto" style={{ height: 130 }} />
      <div className="esqueleto" style={{ height: 420 }} />
    </div>
  );
}
