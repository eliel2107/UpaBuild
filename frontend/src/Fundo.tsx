import { useEffect, useMemo, useRef, useState } from "react";

interface Sala { classe: string; nome: string; img: string; atual?: boolean; nome_pt?: string; classe_pt?: string }
interface Brasa { x: number; y: number; v: number; d: number; t: number }
type Recorte = [string, number, number, number, number];

const LADO = 1500;          // a figura, desenhada uma vez só
const LUZ = 750, QUADROS = 15;  // a camada de luz e brasas por cima, menor e leve de redesenhar
const ROMANO = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"];
/** Quem escolhe figura primeiro. Cada aba fica sempre com a mesma, mesmo que o menu ganhe abas no meio; aba nova entra no fim. */
const VEZ = ["agora", "arvore", "equipamento", "personagem", "sessao", "seguir", "avaliar", "extra-criar"];
interface Arte { base: string; sprites: Record<string, Recorte> }
/** Tempos da viagem (ms). O fundo desliza até a sala nova sem cobrir a tela; a aba nova entra quase junto. */
export const VIAGEM = { troca: 130, fecha: 560, fim: 900 };

/** Fundo do aplicativo, em galeria: uma sala por aba, cada uma com a arte de uma
 *  classe ou ascendência do PoE2 (a primeira é a do personagem aberto). Ao trocar de aba a galeria vem para
 *  a frente, desliza de uma sala para a outra com uma placa no centro, e volta para trás das telas.
 *  A arte vem das folhas do PoB2 (/arte). Na sala em que se está, a figura tem luz e brasas em rodízio. */
export function Fundo({ build, telas, tela }: { build?: string; telas: { id: string; nome: string }[]; tela: string }) {
  const [salas, setSalas] = useState<Sala[]>([]);
  const [arte, setArte] = useState<Arte | null>(null);
  const [fase, setFase] = useState<"" | "viaja" | "fecha">("");
  const quadros = useRef<(HTMLCanvasElement | null)[]>([]);
  const luzes = useRef<(HTMLCanvasElement | null)[]>([]);
  const indice = Math.max(0, telas.findIndex((t) => t.id === tela));
  const ativa = useRef(indice);
  const primeira = useRef(true);

  // Quais figuras entram: a do personagem primeiro, depois as outras da mesma classe, depois as demais classes
  useEffect(() => {
    if (!build) return;
    let vivo = true;
    fetch(`/api/fundo?build=${encodeURIComponent(build)}`, { priority: "high" })
      .then((r) => (r.ok ? r.json() : null))
      .then((a) => {
        if (!vivo || !a?.galeria?.length) return;
        const todas: Sala[] = a.galeria;
        const minha = todas.find((s) => s.atual) ?? todas[0];
        const daClasse = todas.filter((s) => s !== minha && s.classe === minha.classe);
        const outras = todas.filter((s) => s.classe !== minha.classe);
        // das outras classes, uma figura por classe, começando num ponto que depende do personagem
        const porClasse = [...new Map(outras.filter((s) => s.nome !== s.classe).map((s) => [s.classe, s])).values()];
        const giro = porClasse.length ? [...minha.nome].reduce((n, c) => n + c.charCodeAt(0), 0) % porClasse.length : 0;
        const escolhidas = [minha, ...daClasse, ...porClasse.slice(giro), ...porClasse.slice(0, giro)].slice(0, telas.length);
        const vez = telas.map((t) => t.id).sort((x, y) => (VEZ.indexOf(x) + 1 || 99) - (VEZ.indexOf(y) + 1 || 99));
        setArte({ base: a.base, sprites: a.sprites });
        setSalas(telas.map((t) => escolhidas[vez.indexOf(t.id) % escolhidas.length]));
      })
      .catch(() => { /* sem a arte do PoB2 o fundo fica liso */ });
    return () => { vivo = false; };
  }, [build, telas]);

  // Desenha a arte de cada sala uma vez, uma por vez e começando pela que está à vista. Recorta direto da
  // folha e solta a folha em seguida: abertas, as de todas as classes ocupariam centenas de MB.
  // Os arquivos (uns 3 MB somados) são pedidos todos de uma vez: um por um, eles caíam na fila atrás das buscas de
  // peças, que ocupam as conexões do navegador por mais de 10 s, e a tela aberta nesse tempo ficava sem fundo.
  useEffect(() => {
    if (!arte || !salas.length) return;
    let vivo = true;
    const ordem = salas.map((_, i) => i).sort((a, b) => Math.abs(a - ativa.current) - Math.abs(b - ativa.current));
    const folhas = new Map<string, Promise<Blob>>();
    for (const i of ordem) {
      const folha = arte.sprites[salas[i].img]?.[0];
      if (!folha || folhas.has(folha)) continue;
      const pedido = fetch(arte.base + folha, { priority: "high" }).then((r) => r.blob());
      pedido.catch(() => { /* tratado ao desenhar */ });
      folhas.set(folha, pedido);
    }
    (async () => {
      for (const i of ordem) {
        const r = arte.sprites[salas[i].img];
        if (!r) continue;
        try {
          const img = await createImageBitmap(await folhas.get(r[0])!, r[1], r[2], r[3], r[4]);
          const c = quadros.current[i];
          if (!vivo || !c) { img.close(); return; }
          c.width = LADO; c.height = Math.round((LADO * r[4]) / r[3]);
          const g = c.getContext("2d")!;
          g.imageSmoothingQuality = "high";
          g.drawImage(img, 0, 0, c.width, c.height);
          img.close();
        } catch { /* a figura que faltar só não aparece */ }
      }
    })();
    return () => { vivo = false; };
  }, [arte, salas]);

  // Trocou de aba: a galeria viaja até a sala nova
  useEffect(() => {
    ativa.current = indice;
    if (primeira.current) { primeira.current = false; return; }
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    setFase("viaja");
    const a = window.setTimeout(() => setFase("fecha"), VIAGEM.fecha);
    const b = window.setTimeout(() => setFase(""), VIAGEM.fim);
    return () => { clearTimeout(a); clearTimeout(b); };
  }, [indice]);

  // Luz e brasas na figura da sala em que se está
  useEffect(() => {
    if (!salas.length || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let relogio = 0, sala = -1, efeito = 0, inicio = 0, angulo = 0;
    const brasas: Brasa[] = [];
    const corDaBrasa = () => getComputedStyle(document.documentElement).getPropertyValue("--brasa").trim() || "#ff7a3d";
    let brasaCor = corDaBrasa();
    const EFEITOS = ["feixe", "brasas", "onda"] as const;
    const DURACAO = 12000;
    const desenhar = () => {
      relogio = 0;
      if (document.hidden || !document.hasFocus()) return;  // volta a andar quando a janela recebe o foco
      relogio = window.setTimeout(desenhar, 1000 / QUADROS);
      const agora = performance.now();
      const i = ativa.current, c = luzes.current[i], figura = quadros.current[i];
      if (!c || !figura || figura.width !== LADO) return;
      if (i !== sala) {  // sala nova: apaga a luz da anterior e esta começa por um efeito próprio
        const antes = luzes.current[sala];
        antes?.getContext("2d")!.clearRect(0, 0, antes.width, antes.height);
        c.width = LUZ; c.height = Math.round((LUZ * figura.height) / LADO);
        sala = i; efeito = i % EFEITOS.length; inicio = agora; brasaCor = corDaBrasa(); angulo = Math.random() * Math.PI; brasas.length = 0;
      }
      const g = c.getContext("2d")!, W = c.width, H = c.height;
      let t = (agora - inicio) / DURACAO;
      if (t >= 1) { efeito = (efeito + 1) % EFEITOS.length; inicio = agora; brasaCor = corDaBrasa(); angulo = Math.random() * Math.PI; t = 0; }
      g.globalAlpha = 1; g.globalCompositeOperation = "source-over";
      g.clearRect(0, 0, W, H);
      const tipo = EFEITOS[efeito];
      if (tipo === "feixe" || tipo === "onda") {
        const diag = Math.hypot(W, H);
        let luz: CanvasGradient;
        if (tipo === "feixe") {
          const ux = Math.cos(angulo), uy = Math.sin(angulo), frente = (t * 1.5 - 0.25) * diag - diag / 2, meia = diag * 0.12;
          const cx = W / 2 + ux * frente, cy = H / 2 + uy * frente;
          luz = g.createLinearGradient(cx - ux * meia, cy - uy * meia, cx + ux * meia, cy + uy * meia);
        } else {
          const raio = t * diag * 0.6, meia = diag * 0.1;
          luz = g.createRadialGradient(W / 2, H / 2, Math.max(0, raio - meia), W / 2, H / 2, raio + meia);
        }
        const forca = Math.sin(Math.min(1, t) * Math.PI) * 0.45;
        luz.addColorStop(0, "rgba(255, 236, 200, 0)");
        luz.addColorStop(0.5, `rgba(255, 236, 200, ${forca})`);
        luz.addColorStop(1, "rgba(255, 236, 200, 0)");
        g.fillStyle = luz; g.fillRect(0, 0, W, H);
        g.globalCompositeOperation = "destination-in";  // a luz só fica onde há figura
        g.drawImage(figura, 0, 0, W, H);
        g.globalCompositeOperation = "source-over";
        brasas.length = 0;
      } else {
        if (brasas.length < 60 && Math.random() < 0.85) {
          brasas.push({ x: W * (0.15 + Math.random() * 0.7), y: H * (0.55 + Math.random() * 0.45), v: 0.4 + Math.random() * 1.1, d: (Math.random() - 0.5) * 0.5, t: 0 });
        }
        g.fillStyle = brasaCor;
        for (let n = brasas.length - 1; n >= 0; n--) {
          const b = brasas[n];
          b.y -= b.v * 2; b.x += b.d + Math.sin((b.t + n) * 0.15) * 0.6; b.t++;
          const vida = 1 - b.t / 95;
          if (vida <= 0 || b.y < 0) { brasas.splice(n, 1); continue; }
          g.globalAlpha = vida * 0.9;
          g.beginPath(); g.arc(b.x, b.y, 0.7 + vida * 1, 0, Math.PI * 2); g.fill();
        }
        g.globalAlpha = 1;
      }
    };
    const acordar = () => { if (!relogio) desenhar(); };
    acordar();
    window.addEventListener("focus", acordar); document.addEventListener("visibilitychange", acordar);
    return () => { clearTimeout(relogio); window.removeEventListener("focus", acordar); document.removeEventListener("visibilitychange", acordar); };
  }, [salas]);

  const nomes = useMemo(() => salas.map((s) => {
    const nome = s.nome_pt ?? s.nome, classe = s.classe_pt ?? s.classe;
    return nome === classe ? nome : `${nome} · ${classe}`;
  }), [salas]);

  return (
    <div className={"galeria " + fase + (tela === "arvore" ? " na-arvore" : "")} aria-hidden="true">
      <div className="g-trilho g-arcos" style={{ transform: `translateX(${-indice * 60}vw)` }} />
      <div className="g-trilho g-salas" style={{ transform: `translateX(${-indice * 100}vw)` }}>
        {telas.map((t, i) => (
          <div className={"g-sala" + (i === indice ? " on" : "")} key={t.id} style={{ left: `${i * 100}vw` }}>
            <span className="g-num">{ROMANO[i]}</span>
            <canvas className="g-fig" ref={(el) => { quadros.current[i] = el; }} />
            <canvas className="g-fig" ref={(el) => { luzes.current[i] = el; }} width={1} height={1} />
            {nomes[i] && <span className="g-plaq">{nomes[i]}</span>}
          </div>
        ))}
      </div>
      <div className="g-piso" />
    </div>
  );
}
