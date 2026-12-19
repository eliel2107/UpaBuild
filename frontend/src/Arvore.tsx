import { useCallback, useEffect, useMemo, useRef, useState } from "react";

export interface NoArvore { id: number; x: number; y: number; n: string; t: string; a: 0 | 1; asc: 0 | 1; d: number; i?: string; w?: number; mo?: { alloc: string; unalloc: string; path: string }; ts?: [number, number] }

/** Cores dos pontos de set de armas, as mesmas do PoB2: I vermelho, II verde, III azul. */
const COR_SET = ["", "#ff5a4d", "#4be08a", "#4da6ff"];
const NOME_SET = ["", "I", "II", "III"];

/** Arte do jogo que vem com o PoB2: folhas de imagem e onde cada ícone e moldura fica nelas. */
interface Arte {
  base: string;
  sprites: Record<string, [string, number, number, number, number]>;
  molduras: Record<string, { alloc: string; unalloc: string; path: string }>;
  tam: Record<string, [number, number]>;
  enfeites: [number, number, string, number][];
  classe: { img: string; x: number; y: number; w: number; h: number; centro: number; angulo: number } | null;
  ascensao?: { img: string; x: number; y: number; w: number; h: number } | null;
}
interface ArteCarregada { dados: Arte; imgs: Record<string, HTMLImageElement> }

async function carregarArte(build: string): Promise<ArteCarregada> {
  const r = await fetch(`/api/arvore/arte?build=${encodeURIComponent(build)}`);
  if (!r.ok) throw new Error(String(r.status));
  const dados: Arte = await r.json();
  // só as folhas que a árvore desenha: a arte das classes e os enfeites são grandes e não aparecem aqui
  const enfeites = new Set(dados.enfeites.map((e) => e[2]));
  const usados = Object.entries(dados.sprites).filter(([nome]) => !/^class|^Background2$/.test(nome) && !enfeites.has(nome));
  const arquivos = [...new Set(usados.map(([, s]) => s[0]))];
  const imgs: Record<string, HTMLImageElement> = {};
  await Promise.all(arquivos.map(async (a) => {
    const img = new Image();
    img.src = dados.base + a;
    try { await img.decode(); imgs[a] = img; } catch { /* folha que faltar só deixa de ser desenhada */ }
  }));
  return { dados, imgs };
}

export interface Proximo {
  id: number; nome: string; tipo: string; efeitos: string[];
  pontos: number; caminho: number[]; dano: number; defesa: number; alocado?: boolean;
}

export interface ArvoreDados {
  disponivel: boolean;
  motivo?: string;
  build: string;
  nos: NoArvore[];
  elos: number[][];
  classe: string;
  ascensao: string | null;
  pontos: {
    usados: number; asc_usados: number; asc_total: number; nivel_build: number; nivel_no_jogo: number | null; nivel: number;
    por_nivel: number; missoes: number; ajuste: number; total: number; livres: number;
  };
  marcados: number[];
  ascendencia: Proximo[];
  proximos: Proximo[];
}

const TIPO: Record<string, string> = {
  Normal: "Passiva", Notable: "Notável", Keystone: "Pedra angular", Socket: "Encaixe de joia", ClassStart: "Início da classe",
};
const RAIO: Record<string, number> = { Normal: 50, Notable: 76, Keystone: 112, Socket: 72, ClassStart: 70 };

const pct = (v: number) => v.toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + "%";

export function ganhoTexto(dano: number, defesa: number): string {
  const partes = [];
  if (dano > 0.05) partes.push(`+${pct(dano)} dano`);
  if (defesa > 0.05) partes.push(`+${pct(defesa)} vida efetiva`);
  if (dano < -0.05) partes.push(`−${pct(-dano)} dano`);
  if (defesa < -0.05) partes.push(`−${pct(-defesa)} vida efetiva`);
  return partes.join(" · ") || "não muda dano nem vida efetiva";
}

export const pontosTexto = (n: number) => `${n} ${n === 1 ? "ponto" : "pontos"}`;

async function enviar(rota: string, corpo: object): Promise<ArvoreDados> {
  const r = await fetch(rota, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}

interface Vista { x: number; y: number; k: number }

export function Arvore({ dados, aoMudar }: { dados: ArvoreDados; aoMudar: (d: ArvoreDados) => void }) {
  const tela = useRef<HTMLCanvasElement>(null);
  const caixa = useRef<HTMLDivElement>(null);
  const vista = useRef<Vista>({ x: 0, y: 0, k: 0.1 });
  const pedido = useRef(0);
  const [, redesenhar] = useState(0);
  const [sel, setSel] = useState<Proximo | null>(null);
  const [setArma, setSetArma] = useState(0);  // 0 = todos; 1 a 3 = só os pontos daquele set de armas
  const porSet = useMemo(() => {
    const c = [0, 0, 0, 0];
    for (const n of dados.nos) if (n.w) c[n.w]++;
    return c;
  }, [dados]);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [arte, setArte] = useState<ArteCarregada | null>(null);
  useEffect(() => {
    let vivo = true;
    carregarArte(dados.build).then((a) => vivo && setArte(a)).catch(() => {});
    return () => { vivo = false; };
  }, [dados.build]);

  const indice = useMemo(() => new Map(dados.nos.map((n) => [n.id, n])), [dados.nos]);
  const marcados = useMemo(() => new Set(dados.marcados), [dados.marcados]);
  const sugerido = dados.proximos[0] ?? null;
  const foco = sel && !sel.alocado ? sel : sugerido;
  const caminho = useMemo(() => new Set(foco?.caminho ?? []), [foco]);
  const primeiro = foco?.caminho[0] !== undefined ? indice.get(foco.caminho[0]) : undefined;

  const desenhar = useCallback(() => {
    const c = tela.current, cx = caixa.current;
    if (!c || !cx) return;
    const w = cx.clientWidth, h = cx.clientHeight, dpr = window.devicePixelRatio || 1;
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
      c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    }
    const g = c.getContext("2d");
    if (!g) return;
    const css = getComputedStyle(document.documentElement);
    const cor = (v: string) => css.getPropertyValue(v).trim();
    const LINHA = cor("--linha"), TEXTO = cor("--texto"), TEXTO2 = cor("--texto-2"), BRASA = cor("--brasa"), SUP = cor("--superficie-2");
    const { x, y, k } = vista.current;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, c.width, c.height);
    g.setTransform(dpr * k, 0, 0, dpr * k, dpr * (w / 2 - x * k), dpr * (h / 2 - y * k));
    const mx = w / 2 / k + 300, my = h / 2 / k + 300;
    const fora = (n: NoArvore) => Math.abs(n.x - x) > mx || Math.abs(n.y - y) > my;

    // Fundo: o padrão escuro, a arte da classe e a roseta do centro
    const A = arte?.dados;
    const folha = (nome: string | undefined) => {
      const sp = nome && A ? A.sprites[nome] : undefined;
      const img = sp ? arte!.imgs[sp[0]] : undefined;
      return sp && img ? { sp, img } : null;
    };
    const carimbar = (nome: string | undefined, px: number, py: number, meia: number) => {
      const f = folha(nome);
      if (f) g.drawImage(f.img, f.sp[1], f.sp[2], f.sp[3], f.sp[4], px - meia, py - meia, meia * 2, meia * 2);
      return !!f;
    };
    // Sem fundo próprio: nada de preenchimento, arte da classe no centro, arte da ascendência
    // nem brilhos de grupo. Sobre a figura da galeria ficam só a moldura do centro, as ligações e as passivas.
    if (A?.classe) {
      const c = A.classe;
      g.save(); g.translate(c.x, c.y); g.rotate(c.angulo);
      carimbar("BGTreeActive", 0, 0, c.centro);
      g.restore();
      carimbar("BGTree", c.x, c.y, c.centro);
    }

    // Ligações, em três grupos: livres, alocadas e o caminho sugerido
    const grupos: [number[][], number[][], number[][]] = [[], [], []];
    for (const e of dados.elos) {
      const a = indice.get(e[0]), b = indice.get(e[1]);
      if (!a || !b || (fora(a) && fora(b))) continue;
      const noCaminho = (caminho.has(a.id) && (caminho.has(b.id) || b.a)) || (caminho.has(b.id) && a.a);
      grupos[noCaminho ? 2 : a.a && b.a ? 1 : 0].push(e);
    }
    const tracar = (lista: number[][]) => {
      g.beginPath();
      for (const e of lista) {
        const a = indice.get(e[0])!, b = indice.get(e[1])!;
        g.moveTo(a.x, a.y);
        if (e.length > 2) {
          const r = Math.hypot(a.x - e[2], a.y - e[3]);
          const a1 = Math.atan2(a.y - e[3], a.x - e[2]), a2 = Math.atan2(b.y - e[3], b.x - e[2]);
          let d = a2 - a1;
          while (d > Math.PI) d -= 2 * Math.PI;
          while (d <= -Math.PI) d += 2 * Math.PI;
          g.arc(e[2], e[3], r, a1, a2, d < 0);
        } else g.lineTo(b.x, b.y);
      }
      g.stroke();
    };
    g.lineCap = "round";
    if (A) {
      // Cores das ligações do jogo: bronze apagado nas livres, dourado com brilho nas alocadas
      g.strokeStyle = "rgba(20, 17, 12, 0.9)"; g.lineWidth = Math.max(2.4 / k, 16); tracar(grupos[0]);
      g.strokeStyle = "#6f664f"; g.lineWidth = Math.max(1 / k, 7); tracar(grupos[0]);
      g.strokeStyle = "rgba(226, 178, 92, 0.3)"; g.lineWidth = Math.max(6 / k, 34); tracar(grupos[1]);
      g.strokeStyle = "#f6e7b4"; g.lineWidth = Math.max(2 / k, 12); tracar(grupos[1]);
    } else {
      g.strokeStyle = LINHA; g.lineWidth = Math.max(1.2 / k, 5); tracar(grupos[0]);
      g.strokeStyle = TEXTO; g.lineWidth = Math.max(2.5 / k, 11); tracar(grupos[1]);
    }
    // Pontos de set de armas: a ligação ganha a cor do set
    for (let w = 1; w <= 3; w++) {
      const doSet = grupos[1].filter((e) => { const a = indice.get(e[0])!, b = indice.get(e[1])!; return (a.w === w && (b.w === w || !b.w)) || (b.w === w && !a.w); });
      if (!doSet.length) continue;
      g.globalAlpha = setArma && setArma !== w ? 0.25 : 1;
      g.strokeStyle = COR_SET[w]; g.lineWidth = Math.max(2 / k, 12); tracar(doSet);
      g.globalAlpha = 1;
    }
    g.strokeStyle = BRASA; g.lineWidth = Math.max(3 / k, 14); g.setLineDash([10 / k, 7 / k]); tracar(grupos[2]); g.setLineDash([]);

    // Nós
    const visiveis = dados.nos.filter((n) => !fora(n));
    const anel = (n: NoArvore, r: number, largura: number) => {
      g.beginPath(); g.arc(n.x, n.y, r, 0, Math.PI * 2);
      g.strokeStyle = BRASA; g.lineWidth = largura / k; g.stroke();
    };
    if (A) {
      const miudos: NoArvore[] = [];
      for (const n of visiveis) {
        if (n.t === "ClassStart" || n.t === "AscendClassStart") continue;
        const t = n.ts ?? A.tam[n.t] ?? [37, 54];
        if (t[1] * 2 * k < 5 && !n.a) { miudos.push(n); continue; }  // longe demais para ver o ícone
        const estado = n.a ? "alloc" : n.d === 1 || caminho.has(n.id) ? "path" : "unalloc";
        const moldura = (n.mo ?? A.molduras[n.t])?.[estado];
        // disco escuro com borda esfumada atrás de cada passiva: destaca o ícone sem escurecer a arte do fundo
        const halo = g.createRadialGradient(n.x, n.y, t[1] * 0.75, n.x, n.y, t[1] * 1.3);
        halo.addColorStop(0, "rgba(5, 7, 10, 0.88)"); halo.addColorStop(1, "rgba(5, 7, 10, 0)");
        g.fillStyle = halo; g.beginPath(); g.arc(n.x, n.y, t[1] * 1.3, 0, Math.PI * 2); g.fill();
        if (n.t === "Socket") carimbar(moldura, n.x, n.y, t[0]);
        else {
          if (!n.a) g.globalAlpha = caminho.has(n.id) ? 0.85 : 0.5;  // o jogo escurece o que não está alocado
          carimbar(n.i, n.x, n.y, t[0]);
          g.globalAlpha = 1;
          carimbar(moldura, n.x, n.y, t[1]);
        }
        if (n.w) {
          g.globalAlpha = setArma && setArma !== n.w ? 0.25 : 1;
          g.beginPath(); g.arc(n.x, n.y, t[1] + 2 / k, 0, Math.PI * 2);
          g.strokeStyle = COR_SET[n.w]; g.lineWidth = Math.max(3 / k, 9); g.stroke();
          g.globalAlpha = 1;
        }
        if (marcados.has(n.id)) anel(n, t[1] + 5 / k, 2.5);
        else if (caminho.has(n.id)) anel(n, t[1] + 3 / k, 2.5);
      }
      if (miudos.length) {
        g.beginPath();
        for (const n of miudos) { const r = Math.max((A.tam[n.t]?.[1] ?? 54) * 0.8, 1 / k); g.moveTo(n.x + r, n.y); g.arc(n.x, n.y, r, 0, Math.PI * 2); }
        g.fillStyle = "#8a7f62"; g.fill();
        g.strokeStyle = "rgba(5, 7, 10, 0.85)"; g.lineWidth = 1.5 / k; g.stroke();
      }
    } else {
      const pintar = (lista: NoArvore[], fundo: string, borda: string, largura: number) => {
        if (!lista.length) return;
        g.beginPath();
        for (const n of lista) {
          const r = Math.max((RAIO[n.t] ?? 50) * 0.55, 2.2 / k);
          g.moveTo(n.x + r, n.y);
          g.arc(n.x, n.y, r, 0, Math.PI * 2);
        }
        g.fillStyle = fundo; g.fill();
        g.strokeStyle = borda; g.lineWidth = Math.max(largura / k, largura * 3); g.stroke();
      };
      const livre = (n: NoArvore) => !n.a && !caminho.has(n.id);
      pintar(visiveis.filter((n) => livre(n) && n.t === "Normal"), SUP, LINHA, 1);
      pintar(visiveis.filter((n) => livre(n) && n.t !== "Normal"), SUP, TEXTO2, 1.4);
      pintar(visiveis.filter((n) => n.a && !marcados.has(n.id)), TEXTO, TEXTO, 1);
      pintar(visiveis.filter((n) => n.a && marcados.has(n.id)), TEXTO, BRASA, 2.5);
      pintar(visiveis.filter((n) => caminho.has(n.id) && !n.a), cor("--fundo"), BRASA, 2.5);
    }
    if (sel) {
      const n = indice.get(sel.id);
      if (n) anel(n, (RAIO[n.t] ?? 50) + 18 / k, 2);
    }

    // Nomes dos notáveis, só quando há espaço
    if (k > 0.3) {
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.font = `500 12px ${cor("--f-corpo")}`; g.textAlign = "center";
      for (const n of visiveis) {
        if ((n.t !== "Notable" && n.t !== "Keystone") || n.id === foco?.id) continue;
        g.fillStyle = n.a || caminho.has(n.id) ? TEXTO : TEXTO2;
        g.fillStyle = "rgba(10, 9, 8, 0.75)";
        const tx = w / 2 + (n.x - x) * k, ty = h / 2 + (n.y - y) * k + (RAIO[n.t] ?? 76) * k + 17;
        g.fillRect(tx - g.measureText(n.n).width / 2 - 4, ty - 12, g.measureText(n.n).width + 8, 16);
        g.fillStyle = n.a || caminho.has(n.id) ? TEXTO : TEXTO2;
        g.fillText(n.n, tx, ty);
      }
    }
  }, [dados, indice, caminho, marcados, sel, foco, arte, setArma]);

  const pedir = useCallback(() => {
    cancelAnimationFrame(pedido.current);
    pedido.current = requestAnimationFrame(() => { desenhar(); redesenhar((v) => v + 1); });
  }, [desenhar]);

  const enquadrar = useCallback((ids?: number[]) => {
    const cx = caixa.current;
    if (!cx) return;
    const alvo = ids
      ? ids.map((i) => indice.get(i)).filter((n): n is NoArvore => !!n)
      : dados.nos.filter((n) => n.a || caminho.has(n.id));
    const base = alvo.length ? alvo : dados.nos;
    const xs = base.map((n) => n.x), ys = base.map((n) => n.y);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const margem = ids ? 900 : 500;
    const k = Math.min(cx.clientWidth / (x1 - x0 + margem * 2), cx.clientHeight / (y1 - y0 + margem * 2));
    vista.current = { x: (x0 + x1) / 2, y: (y0 + y1) / 2, k: Math.max(0.02, Math.min(0.7, k)) };
    pedir();
  }, [dados.nos, indice, caminho, pedir]);

  // Enquadra ao abrir e quando a build muda; redesenha quando os dados mudam
  const build = dados.build;
  useEffect(() => { setSel(null); setErro(null); }, [build]);
  useEffect(() => { enquadrar(); /* eslint-disable-next-line */ }, [build]);
  useEffect(() => { pedir(); }, [pedir]);
  useEffect(() => {
    const cx = caixa.current;
    if (!cx) return;
    const ro = new ResizeObserver(() => pedir());
    ro.observe(cx);
    return () => ro.disconnect();
  }, [pedir]);

  const ampliar = useCallback((fator: number, px?: number, py?: number) => {
    const cx = caixa.current;
    if (!cx) return;
    const v = vista.current;
    const k = Math.max(0.02, Math.min(1.4, v.k * fator));
    const dx = (px ?? cx.clientWidth / 2) - cx.clientWidth / 2, dy = (py ?? cx.clientHeight / 2) - cx.clientHeight / 2;
    vista.current = { x: v.x + dx / v.k - dx / k, y: v.y + dy / v.k - dy / k, k };
    pedir();
  }, [pedir]);

  const escolher = useCallback(async (id: number) => {
    setErro(null);
    try {
      const r = await fetch(`/api/arvore/no?build=${encodeURIComponent(build)}&id=${id}`);
      if (!r.ok) throw new Error();
      setSel(await r.json());
    } catch { setErro("Não consegui medir este nó agora."); }
  }, [build]);

  // Passar o mouse: mostra o que o nó faz, e o ganho assim que o PoB2 responde
  const [dica, setDica] = useState<{ no: NoArvore; medida: Proximo | null } | null>(null);
  const espera = useRef(0);
  const noEm = (clientX: number, clientY: number): NoArvore | null => {
    const ret = caixa.current!.getBoundingClientRect();
    const v = vista.current;
    const wx = v.x + (clientX - ret.left - ret.width / 2) / v.k, wy = v.y + (clientY - ret.top - ret.height / 2) / v.k;
    let melhor: NoArvore | null = null, menor = Infinity;
    for (const n of dados.nos) {
      const d = Math.hypot(n.x - wx, n.y - wy);
      if (d < menor) { menor = d; melhor = n; }
    }
    return melhor && melhor.t !== "ClassStart" && menor <= Math.max(RAIO[melhor.t] ?? 50, 22 / v.k) ? melhor : null;
  };
  const apontar = (e: React.PointerEvent) => {
    if (e.pointerType !== "mouse") return;
    const n = noEm(e.clientX, e.clientY);
    if (n?.id === dica?.no.id) return;
    clearTimeout(espera.current);
    setDica(n ? { no: n, medida: null } : null);
    if (!n) return;
    espera.current = window.setTimeout(async () => {
      try {
        const r = await fetch(`/api/arvore/no?build=${encodeURIComponent(build)}&id=${n.id}`);
        if (r.ok) { const m: Proximo = await r.json(); setDica((d) => (d?.no.id === n.id ? { no: n, medida: m } : d)); }
      } catch { /* a dica fica só com o nome */ }
    }, 120);
  };

  // Arrastar, pinça e toque
  const dedos = useRef(new Map<number, { x: number; y: number }>());
  const gesto = useRef({ andou: 0, dist: 0 });
  const aoBaixar = (e: React.PointerEvent) => {
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    dedos.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (dedos.current.size === 1) gesto.current.andou = 0;
    gesto.current.dist = 0;
  };
  const aoMover = (e: React.PointerEvent) => {
    const antes = dedos.current.get(e.pointerId);
    if (!antes) { apontar(e); return; }
    if (dica) setDica(null);
    dedos.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const v = vista.current;
    if (dedos.current.size === 1) {
      const dx = e.clientX - antes.x, dy = e.clientY - antes.y;
      gesto.current.andou += Math.abs(dx) + Math.abs(dy);
      vista.current = { ...v, x: v.x - dx / v.k, y: v.y - dy / v.k };
      pedir();
    } else if (dedos.current.size === 2) {
      const [a, b] = [...dedos.current.values()];
      const dist = Math.hypot(a.x - b.x, a.y - b.y);
      const ret = caixa.current!.getBoundingClientRect();
      if (gesto.current.dist) ampliar(dist / gesto.current.dist, (a.x + b.x) / 2 - ret.left, (a.y + b.y) / 2 - ret.top);
      gesto.current.dist = dist;
      gesto.current.andou = 99;
    }
  };
  const aoSoltar = (e: React.PointerEvent) => {
    const toque = dedos.current.size === 1 && gesto.current.andou < 8;
    dedos.current.delete(e.pointerId);
    gesto.current.dist = 0;
    if (!toque) return;
    const tocado = noEm(e.clientX, e.clientY);
    if (tocado) escolher(tocado.id);
    else setSel(null);
  };
  useEffect(() => {
    const cx = caixa.current;
    if (!cx) return;
    const roda = (e: WheelEvent) => {
      e.preventDefault();
      const ret = cx.getBoundingClientRect();
      ampliar(e.deltaY < 0 ? 1.18 : 1 / 1.18, e.clientX - ret.left, e.clientY - ret.top);
    };
    cx.addEventListener("wheel", roda, { passive: false });
    return () => cx.removeEventListener("wheel", roda);
  }, [ampliar]);
  const aoTeclar = (e: React.KeyboardEvent) => {
    const v = vista.current, passo = 80 / v.k;
    const mov: Record<string, [number, number]> = { ArrowLeft: [-passo, 0], ArrowRight: [passo, 0], ArrowUp: [0, -passo], ArrowDown: [0, passo] };
    if (mov[e.key]) { vista.current = { ...v, x: v.x + mov[e.key][0], y: v.y + mov[e.key][1] }; pedir(); e.preventDefault(); }
    else if (e.key === "+" || e.key === "=") ampliar(1.25);
    else if (e.key === "-") ampliar(0.8);
    else if (e.key === "Escape") setSel(null);
  };

  async function agir(rota: string, corpo: object) {
    setOcupado(true); setErro(null);
    try { aoMudar(await enviar(rota, { build, ...corpo })); setSel(null); }
    catch { setErro("O painel não conseguiu gravar. Tente de novo."); }
    setOcupado(false);
  }

  const p = dados.pontos;
  const v = vista.current, cx = caixa.current;
  const naTela = (n: NoArvore | undefined) => n && cx
    ? { left: cx.clientWidth / 2 + (n.x - v.x) * v.k, top: cx.clientHeight / 2 + (n.y - v.y) * v.k }
    : null;
  const pulso = naTela(primeiro);
  const alvo = foco ? indice.get(foco.id) : undefined;
  const etiqueta = naTela(alvo);
  const passaPor = (pr: Proximo) => {
    const n = pr.pontos > 1 ? indice.get(pr.caminho[0]) : undefined;
    return n ? ` · começa em ${n.n}` : "";
  };

  return (
    <div className="tela-arvore">
      <div className="mapa" ref={caixa}>
        <canvas ref={tela} tabIndex={0} role="img"
          aria-label={`Árvore de passivas: ${p.usados} pontos alocados. Use a lista ao lado para ver os próximos pontos. Setas movem, mais e menos aproximam.`}
          onPointerDown={aoBaixar} onPointerMove={aoMover} onPointerUp={aoSoltar} onPointerCancel={aoSoltar}
          onPointerLeave={() => { clearTimeout(espera.current); setDica(null); }} onKeyDown={aoTeclar} />
        {pulso && <span className="pulso" style={pulso} aria-hidden="true" />}
        {etiqueta && foco && (
          <span className="etiqueta-no" style={etiqueta} aria-hidden="true">{foco.nome}</span>
        )}
        {dica && naTela(dica.no) && (() => {
          const pos = naTela(dica.no)!;
          const m = dica.medida;
          const aDireita = pos.left < (cx?.clientWidth ?? 0) - 380;
          const desvio = (RAIO[dica.no.t] ?? 50) * v.k + 14;
          return (
            <div className="dica-no" role="tooltip"
              style={{ left: pos.left + (aDireita ? desvio : -desvio), top: pos.top, transform: `translate(${aDireita ? "0" : "-100%"}, -50%)` }}>
              <p className="rotulo">{TIPO[dica.no.t] ?? dica.no.t}{dica.no.a ? " · alocado" : ""}{dica.no.w ? ` · set ${NOME_SET[dica.no.w]} de armas` : ""}</p>
              <h3>{dica.no.n}</h3>
              {m && m.efeitos.length > 0 && <ul>{m.efeitos.map((e, i) => <li key={i}>{e}</li>)}</ul>}
              {m && !m.alocado && m.pontos > 0 && (
                <p className="ganho-no mono">{pontosTexto(m.pontos)} · {ganhoTexto(m.dano, m.defesa)}</p>
              )}
              {!m && <p className="regra">medindo no PoB2…</p>}
            </div>
          );
        })()}
        <div className="zoom">
          <button onClick={() => ampliar(1.3)} aria-label="Aproximar">+</button>
          <button onClick={() => ampliar(1 / 1.3)} aria-label="Afastar">−</button>
          <button onClick={() => enquadrar()} className="texto">Centralizar</button>
          {dados.ascensao && <button onClick={() => enquadrar(dados.nos.filter((n) => n.asc).map((n) => n.id))} className="texto">Ascendência</button>}
        </div>
        {porSet[1] + porSet[2] + porSet[3] > 0 && (
          <div className="sets-arvore" role="group" aria-label="Pontos por set de armas">
            <span className="rotulo">Set de armas</span>
            <button className={setArma === 0 ? "ativo" : undefined} aria-pressed={setArma === 0} onClick={() => setSetArma(0)}>Todos</button>
            {[1, 2, 3].filter((w) => porSet[w] > 0).map((w) => (
              <button key={w} className={setArma === w ? "ativo" : undefined} aria-pressed={setArma === w} onClick={() => setSetArma(setArma === w ? 0 : w)}>
                <i style={{ background: COR_SET[w] }} />Set {NOME_SET[w]} <span className="mono">{porSet[w]}</span>
              </button>
            ))}
          </div>
        )}
        <ul className="legenda" aria-label="Legenda">
          <li><i className="l-alocado" />alocado</li>
          <li><i className="l-marcado" />marcado aqui</li>
          <li><i className="l-caminho" />caminho sugerido</li>
        </ul>
      </div>

      <aside className="lateral-arvore" aria-label="Pontos de passiva">
        <header>
          <h2>Árvore de passivas</h2>
          <span className="rotulo">{p.usados} usados</span>
        </header>

        <div className={"pontos-livres" + (p.livres > 0 ? " tem" : "")}>
          <div>
            <span className="mono">{p.livres}</span>
            <span className="rotulo">{p.livres === 1 ? "ponto livre" : "pontos livres"}</span>
          </div>
          <div className="passo">
            <button onClick={() => agir("/api/arvore/ajuste", { delta: -1 })} disabled={ocupado} aria-label="Tenho um ponto a menos">−</button>
            <button onClick={() => agir("/api/arvore/ajuste", { delta: 1 })} disabled={ocupado} aria-label="Tenho um ponto a mais">+</button>
          </div>
        </div>
        <p className="regra">
          {p.total} no total: nível {p.nivel} dá {p.por_nivel}, missões até aqui dão {p.missoes} (estimativa do PoB2)
          {p.ajuste ? `, ajuste seu de ${p.ajuste > 0 ? "+" : "−"}${Math.abs(p.ajuste)}` : ""}.
          {p.nivel_no_jogo && p.nivel_no_jogo > p.nivel_build ? ` O log do jogo mostra nível ${p.nivel_no_jogo}; a build salva está no ${p.nivel_build}.` : ""}
          {p.livres < 0 ? " Há mais pontos alocados do que essa conta dá: some os que faltam com +." : " Se não bater com o jogo, acerte com − e +."}
        </p>

        {sel && (
          <div className="no-detalhe" aria-live="polite">
            <p className="rotulo">{TIPO[sel.tipo] ?? sel.tipo}</p>
            <h3>{sel.nome}</h3>
            {sel.efeitos.length > 0 && <ul>{sel.efeitos.map((e, i) => <li key={i}>{e}</li>)}</ul>}
            {sel.alocado ? (
              <p className="regra">✓ Já está alocado.</p>
            ) : sel.pontos === 0 ? (
              <p className="regra">Não dá para chegar neste nó a partir dos seus pontos.</p>
            ) : (
              <>
                <p className="ganho-no mono">{ganhoTexto(sel.dano, sel.defesa)}</p>
                <p className="regra">{pontosTexto(sel.pontos)} até aqui, contando o caminho.</p>
                <div className="acoes">
                  <button className="botao solido" disabled={ocupado} onClick={() => agir("/api/arvore/marcar", { id: sel.id })}>
                    Já aloquei no jogo
                  </button>
                  <button className="botao contorno" onClick={() => setSel(null)}>Fechar</button>
                </div>
              </>
            )}
          </div>
        )}

        <h3 className="sub">{p.livres > 0 ? "Onde pôr agora" : "Próximos pontos"}</h3>
        {dados.proximos.length === 0 ? (
          <p className="vazio">Nenhum notável a até 5 pontos melhora dano ou vida efetiva no cálculo do PoB2.</p>
        ) : (
          <ol className="proximos">
            {dados.proximos.map((pr, i) => (
              <li key={pr.id}>
                <button className={sel?.id === pr.id || (!sel && i === 0) ? "ativo" : undefined}
                  onClick={() => { setSel(pr); enquadrar(pr.caminho); }}>
                  <span className="mono ordem">{i + 1}</span>
                  <span className="nome">
                    <b>{pr.nome}</b>
                    <small>{pontosTexto(pr.pontos)}{passaPor(pr)}</small>
                  </span>
                  <span className="mono ganho-lista">{ganhoTexto(pr.dano, pr.defesa)}</span>
                </button>
              </li>
            ))}
          </ol>
        )}
        {erro && <p className="aviso" role="alert"><b>Não deu:</b> {erro}</p>}

        {dados.ascensao && (
          <>
            <h3 className="sub">Ascendência <span className="rotulo">{p.asc_usados} pontos usados</span></h3>
            {dados.ascendencia.length === 0 ? (
              <p className="vazio">
                Não há ponto de ascendência livre a até 2 pontos.
              </p>
            ) : (
              <ol className="proximos">
                {dados.ascendencia.map((pr, i) => (
                  <li key={pr.id}>
                    <button className={sel?.id === pr.id ? "ativo" : undefined} onClick={() => { setSel(pr); enquadrar(pr.caminho); }}>
                      <span className="mono ordem">{i + 1}</span>
                      <span className="nome"><b>{pr.nome}</b><small>{pontosTexto(pr.pontos)} de ascendência</small></span>
                      <span className="mono ganho-lista">{pr.dano + pr.defesa > 0.05 ? ganhoTexto(pr.dano, pr.defesa) : "sem ganho medido"}</span>
                    </button>
                  </li>
                ))}
              </ol>
            )}
            <button className="botao contorno" onClick={() => enquadrar(dados.nos.filter((n) => n.asc).map((n) => n.id))}>Ver a ascendência na árvore</button>
            <p className="regra">Cada provação dá 2 pontos de ascendência. O painel não sabe quantas você já fez: a lista mostra o que dá para pegar com até 2 pontos, do maior ganho por ponto para o menor.</p>
          </>
        )}

        {dados.marcados.length > 0 && (
          <button className="botao contorno" disabled={ocupado} onClick={() => agir("/api/arvore/desfazer", {})}>
            Desfazer a última marca
          </button>
        )}
        <p className="regra">
          Ordem pelo ganho por ponto: % de dano mais % de vida efetiva, com o caminho inteiro, calculado pelo PoB2. Toque num nó para ver o que ele dá.
          O painel não mexe no jogo: você aloca lá e marca aqui. As marcas valem até a build ser salva de novo no PoB2.
        </p>
      </aside>
    </div>
  );
}
