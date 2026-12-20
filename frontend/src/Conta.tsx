import { useEffect, useState } from "react";
import { classe, dataHora } from "./formato";
import { LinkTrade, PAGINA_DO_POB, buscar, enviar } from "./base";
import type { AbrirBuild } from "./Menu";
import { tr } from "./idioma";

export interface Conta { ligada: boolean; personagem: string | null; arquivo: string | null; minutos: number; ultimo: { quando: number; ok: boolean; texto: string; passo?: "instalar" | "autorizar" } | null }

export interface DaConta { nome: string; classe: string; nivel: number; liga: string }

/** O único passo fora do UpaBuild: autorizar a conta no PoB2. Some sozinho quando o login aparece. */
export function GuiaDoPob({ passo }: { passo: "instalar" | "autorizar" }) {
  return (
    <div className="guia-pob">
      <p><b>{tr("Falta um passo, no Path of Building 2.")}</b> {tr("Você faz uma vez só; o resto o UpaBuild faz sozinho.")}</p>
      <ol>
        {passo === "instalar" && <li><LinkTrade href={PAGINA_DO_POB}>{tr("Baixe e instale o Path of Building 2 ↗")}</LinkTrade> {tr("e abra o programa.")}</li>}
        {passo === "autorizar" && <li>{tr("Abra o Path of Building 2.")}</li>}
        <li>{tr("No canto de cima, à esquerda, clique em")} <b>{tr("Import/Export Build")}</b>.</li>
        <li>{tr("Clique em")} <b>{tr("Authorize with Path of Exile")}</b>{tr(". O navegador abre: entre na sua conta e aprove.")}</li>
      </ol>
      <svg viewBox="0 0 400 150" role="img" aria-label={tr("Onde ficam os dois botões no Path of Building 2")}>
        <rect width="400" height="150" fill="#14171c" stroke="#3a4250" />
        <rect width="400" height="18" fill="#262c36" /><text x="8" y="13" fontSize="10" fill="#97a4b6">{tr("Path of Building (PoE2)")}</text>
        <rect x="8" y="26" width="124" height="22" fill="#1d222b" stroke="var(--brasa)" strokeWidth="2" /><text x="16" y="41" fontSize="11" fill="#e9eef5">{tr("Import/Export Build")}</text>
        <circle cx="146" cy="37" r="9" fill="var(--brasa)" /><text x="146" y="41" fontSize="11" fontWeight="700" textAnchor="middle" fill="var(--brasa-texto)">1</text>
        {[tr("Tree"), tr("Skills"), tr("Items"), tr("Calcs")].map((t, i) => <g key={t}><rect x="8" y={54 + i * 22} width="124" height="18" fill="#1d222b" stroke="#3a4250" /><text x="16" y={67 + i * 22} fontSize="10" fill="#6b7686">{t}</text></g>)}
        <text x="180" y="72" fontSize="10" fill="#97a4b6">{tr("Character Import")}</text>
        <rect x="180" y="82" width="176" height="22" fill="#1d222b" stroke="var(--brasa)" strokeWidth="2" /><text x="188" y="97" fontSize="11" fill="#e9eef5">{tr("Authorize with Path of Exile")}</text>
        <circle cx="370" cy="93" r="9" fill="var(--brasa)" /><text x="370" y="97" fontSize="11" fontWeight="700" textAnchor="middle" fill="var(--brasa-texto)">2</text>
      </svg>
      <p className="regra" role="status">{tr("Esperando você autorizar… Pode deixar esta janela aberta: o UpaBuild percebe sozinho e traz os seus personagens. Depois pode fechar o PoB2.")}</p>
    </div>
  );
}

/** O estado da atualização automática. `aberta`: os Ajustes estão na tela, então acompanha de perto. */
export function useConta(aberta: boolean) {
  const [conta, setConta] = useState<Conta | null>(null);
  const ler = () => buscar<Conta>("/api/conta").then(setConta).catch(() => {});
  useEffect(() => {
    ler();
    if (!aberta) return;
    const t = setInterval(ler, 3000);  // mostra o resultado da verificação que acabou de rodar
    return () => clearInterval(t);
  }, [aberta]);
  return { conta, setConta, ler };
}

/** Opção de manter a build atualizada pela conta. Vem desligada e só liga depois do aviso. */
export function AtualizacaoAutomatica({ aberta, conta, setConta, ler, escolha, abrirBuild }: ReturnType<typeof useConta> & { aberta: boolean; escolha: string; abrirBuild: AbrirBuild }) {
  const [aceito, setAceito] = useState(false);
  const [lista, setLista] = useState<DaConta[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [lendo, setLendo] = useState(false);  // pediu para ligar: o aviso inteiro vem antes
  const ligada = conta?.ligada ?? false;
  useEffect(() => { if (!aberta) { setLendo(false); setAceito(false); } }, [aberta]);
  useEffect(() => {
    if (!aberta || !ligada) { setLista(null); return; }
    let vivo = true;
    fetch("/api/conta/personagens").then(async (r) => {
      const d = await r.json();
      if (!vivo) return;
      if (r.ok) { setLista(d); setErro(null); } else setErro(d.detail);
    }).catch(() => vivo && setErro(tr("O servidor do painel não respondeu.")));
    return () => { vivo = false; };
  }, [aberta, ligada]);
  const fazer = async (url: string, corpo?: unknown) => {
    setOcupado(true); setErro(null);
    try { setConta(await enviar<Conta>(url, corpo)); } catch (e) { setErro(e instanceof Error ? e.message : tr("Não deu certo.")); }
    setOcupado(false);
  };
  // Escolheu um personagem aqui: o painel abre a build dele assim que ela chega
  const [aguardando, setAguardando] = useState<string | null>(null);
  useEffect(() => {
    if (!aguardando) return;
    if (conta?.personagem === aguardando && conta.arquivo) { abrirBuild(conta.arquivo, false); setAguardando(null); return; }
    const t = setInterval(ler, 3000);
    return () => clearInterval(t);
  }, [aguardando, conta?.personagem, conta?.arquivo]);
  const acompanhar = (nome: string) => {
    if (!nome) abrirBuild("", false);
    setAguardando(nome || null);
    fazer("/api/conta/acompanhar", { nome: nome || null });
  };
  const ultimo = conta?.ultimo;
  return (
    <section aria-labelledby="titulo-auto">
        <h3 id="titulo-auto">{tr("Atualização automática")} <small className={!ligada ? "sit-neutra" : ultimo && !ultimo.ok ? "sit-atencao" : "sit-ok"}>{!ligada ? tr("desligada") : ultimo && !ultimo.ok ? tr("▲ com problema") : tr("✓ ligada")}</small></h3>
        {!ligada ? (
          <>
            <p>{tr("O UpaBuild busca o seu personagem no site do Path of Exile a cada")} {conta?.minutos ?? 15} {tr("minutos e refaz a build sozinho, sem você importar de novo no PoB2.")}</p>
            {!lendo ? <button className="botao" style={{ marginTop: 12 }} onClick={() => setLendo(true)}>{tr("Ler o aviso e ligar")}</button> : <>
            <ul className="avisos-legais">
              <li><b>{tr("Usa o login do Path of Building 2.")}</b> {tr("Você entra na sua conta só no PoB2 (Import/Export Build, Authorize). O UpaBuild usa esse login, que fica guardado neste computador, para ler os seus personagens.")}</li>
              <li><b>{tr("A GGG não autorizou esse uso.")}</b> {tr("A permissão foi dada ao PoB2, não ao UpaBuild. A GGG pode bloquear o acesso ou agir sobre a conta. O risco é seu.")}</li>
              <li><b>{tr("O login não sai daqui.")}</b> {tr("Só vai para o próprio site do Path of Exile. O autor do UpaBuild não recebe nada.")}</li>
              <li><b>{tr("Traz os seus personagens sozinho.")}</b> {tr("Na primeira vez, o da vez e os outros da mesma liga; depois, só o que estiver aberto no painel.")}</li>
              <li><b>{tr("As suas builds do PoB2 não são tocadas.")}</b> {tr("A build automática fica num arquivo à parte. Quando ela muda, as passivas marcadas à mão na árvore são apagadas, porque os pontos novos já vêm do jogo.")}</li>
            </ul>
            <label className="aceite">
              <input type="checkbox" checked={aceito} onChange={(e) => setAceito(e.target.checked)} />
              <span>{tr("Li o aviso e quero ligar por minha conta e risco.")}</span>
            </label>
            <button className="botao solido" disabled={!aceito || ocupado} onClick={() => fazer("/api/conta/ligar", { aceito: true }).then(() => escolha && abrirBuild(escolha))}>{tr("Ligar")}</button>
            </>}
          </>
        ) : (
          <>
            {ultimo?.passo && <GuiaDoPob passo={ultimo.passo} />}
            <label className="campo" hidden={!!ultimo?.passo}>
              <span className="rotulo">{tr("Personagem a acompanhar")}</span>
              <select value={conta?.personagem ?? ""} disabled={ocupado} onChange={(e) => acompanhar(e.target.value)}>
                <option value="">{tr("O último visto no log do jogo")}</option>
                {conta?.personagem && !lista?.some((p) => p.nome === conta.personagem) && <option value={conta.personagem}>{conta.personagem}</option>}
                {lista?.map((p) => <option key={p.nome} value={p.nome}>{p.nome} · {classe(p.classe)} {p.nivel} · {p.liga || tr("sem liga")}</option>)}
              </select>
            </label>
            {!ultimo?.passo && <p className={"ultima-vez " + (!ultimo ? "" : ultimo.ok ? "sit-ok" : "sit-atencao")} role="status">
              {!ultimo ? tr("Verificando pela primeira vez…") : `${ultimo.ok ? "✓" : "▲"} ${dataHora(new Date(ultimo.quando * 1000).toISOString())}: ${ultimo.texto}`}
            </p>}
            <p className="regra" hidden={!!ultimo?.passo}>
              {tr("Segue o personagem que estiver aberto no painel. Verifica ao abrir o programa, quando você volta a ele e a cada")} {conta?.minutos} {tr("minutos, se você jogou nesse tempo. O jogo só manda os dados novos ao site quando você sai para a tela de seleção de personagem.")}
            </p>
            <div className="acoes">
              <button className="botao solido" hidden={!!ultimo?.passo} disabled={ocupado} onClick={() => fazer("/api/conta/atualizar")}>{ocupado ? tr("Um momento…") : tr("Atualizar agora")}</button>
              <button className="botao" disabled={ocupado} onClick={() => { setAceito(false); setLendo(false); fazer("/api/conta/desligar"); }}>{tr("Desligar")}</button>
            </div>
          </>
        )}
        {erro && <p className="ultima-vez sit-erro" role="alert">✕ {erro}</p>}
    </section>
  );
}
