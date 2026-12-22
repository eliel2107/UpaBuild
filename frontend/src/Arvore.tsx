import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { LOCAL, tr } from "./idioma";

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
export interface ArteCarregada { dados: Arte; imgs: Record<string, HTMLImageElement> }

export async function carregarArte(build: string): Promise<ArteCarregada> {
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
  Normal: tr("Passiva"), Notable: tr("Notável"), Keystone: tr("Pedra angular"), Socket: tr("Encaixe de joia"), ClassStart: tr("Início da classe"),
};
const RAIO: Record<string, number> = { Normal: 50, Notable: 76, Keystone: 112, Socket: 72, ClassStart: 70 };

const pct = (v: number) => v.toLocaleString(LOCAL, { maximumFractionDigits: 1 }) + "%";

export function ganhoTexto(dano: number, defesa: number): string {
  const partes = [];
  if (dano > 0.05) partes.push(tr("+{0} dano", pct(dano)));
  if (defesa > 0.05) partes.push(tr("+{0} vida efetiva", pct(defesa)));
  if (dano < -0.05) partes.push(tr("−{0} dano", pct(-dano)));
  if (defesa < -0.05) partes.push(tr("−{0} vida efetiva", pct(-defesa)));
  return partes.join(", ") || tr("não muda dano nem vida efetiva");
}

export const pontosTexto = (n: number) => (n === 1 ? tr("1 ponto") : tr("{0} pontos", n));

async function enviar(rota: string, corpo: object): Promise<ArvoreDados> {
  const r = await fetch(rota, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}

interface Vista { x: number; y: number; k: number }

/** A build seguida, mostrada por cima da árvore do jogador: o que é igual, o que falta e o que sobra. */
export interface ArvoreDoGuia {
  nos: number[]; sets: Record<string, number>; etapa: number; ocupado: boolean;
  foco: { id: number; nos: number[] } | null;  // passo escolhido na lista, com o caminho do guia até ele
  marcar: (nos: number[]) => void; largar: () => void; lateral: React.ReactNode;
  textos?: { igual: string; falta: string; sobra: string };
  escolher?: { rotulo: string; fazer: (id: number) => void };  // no lugar de marcar o que já está no jogo
  voltar?: (() => void) | null;  // de volta à tela que mandou para cá; fica na barra de cima, que não recolhe
}

export function Arvore({ dados, aoMudar, guia, troca, pedida }: {
  dados: ArvoreDados; aoMudar: (d: ArvoreDados) => void; guia?: ArvoreDoGuia | null; troca?: React.ReactNode;
  pedida?: { id: number; caminho: number[] } | null;  // passiva que outra tela mandou mostrar
}) {
  const tela = useRef<HTMLCanvasElement>(null);
  const caixa = useRef<HTMLDivElement>(null);
  const vista = useRef<Vista>({ x: 0, y: 0, k: 0.1 });
  const pedido = useRef(0);
  const [, redesenhar] = useState(0);
  const [sel, setSel] = useState<Proximo | null>(null);
  const [recolhido, setRecolhido] = useState(() => localStorage.getItem("arvore-painel") === "recolhido");
  const recolher = (sim: boolean) => { localStorage.setItem("arvore-painel", sim ? "recolhido" : "aberto"); setRecolhido(sim); };
  const [setArma, setSetArma] = useState(0);  // 0 = todos; 1 a 3 = só os pontos daquele set de armas
  // O set de um ponto alocado é o que o personagem pôs, como no jogo. Seguindo um guia, o ponto que ainda falta
  // ganha o set que o guia diz
  const setsDoGuia = guia?.sets;
  const [comparando, setComparando] = useState(false);
  // a árvore do guia como ela é, no mesmo desenho da do jogador; com a comparação ligada, as diferenças por cima da dele
  const soGuia = !!guia && !guia.escolher && !comparando;
  const setDe = useCallback((n: NoArvore) => (soGuia ? setsDoGuia![n.id] ?? 0 : n.a || !setsDoGuia ? n.w ?? 0 : setsDoGuia[n.id] ?? 0), [setsDoGuia, soGuia]);
  const porSet = useMemo(() => {
    const c = [0, 0, 0, 0];
    for (const n of dados.nos) { const w = setDe(n); if (w) c[w]++; }
    return c;
  }, [dados, setDe]);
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
  const doGuia = useMemo(() => (guia ? new Set(guia.nos) : null), [guia?.nos]);
  const focoDoGuia = guia?.foco ?? null, idDoFoco = focoDoGuia?.id;
  const passoDoGuia = useMemo(() => (focoDoGuia ? { id: focoDoGuia.id, nome: indice.get(focoDoGuia.id)?.n ?? "", caminho: focoDoGuia.nos } : null), [idDoFoco, focoDoGuia?.nos.length, indice]);
  const foco: Pick<Proximo, "id" | "nome" | "caminho"> | null = sel && !sel.alocado ? sel : guia ? passoDoGuia : sugerido;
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

    // Ícones e molduras do jogo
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
    // Sem fundo nenhum: nem peça no centro, nem disco atrás das passivas, nem caixa atrás dos nomes. Sobre a figura da
    // galeria ficam só as ligações, as passivas e os textos.
    const SOBRA = cor("--erro");
    const tem = (n: NoArvore) => (soGuia ? doGuia!.has(n.id) || n.t === "ClassStart" || n.t === "AscendClassStart" : !!n.a);
    const falta = (n: NoArvore) => !soGuia && !!doGuia && !n.a && doGuia.has(n.id);
    const sobra = (n: NoArvore) => !soGuia && !!doGuia && !!n.a && !n.asc && !doGuia.has(n.id) && n.t !== "ClassStart";
    // Ligações, em três grupos: livres, alocadas e o caminho sugerido
    const grupos: [number[][], number[][], number[][]] = [[], [], []];
    for (const e of dados.elos) {
      const a = indice.get(e[0]), b = indice.get(e[1]);
      if (!a || !b || (fora(a) && fora(b))) continue;
      const noCaminho = (caminho.has(a.id) && (caminho.has(b.id) || tem(b))) || (caminho.has(b.id) && tem(a));
      grupos[noCaminho ? 2 : tem(a) && tem(b) ? 1 : 0].push(e);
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
    // Pontos de set de armas: a ligação ganha a cor do set. Com o guia, valem os sets dele, nos pontos que ele usa,
    // já alocados ou não
    const coresDeSet = true;
    // as ligações já alocadas ganham a cor cheia, como no jogo; as que faltam vêm tracejadas na cor do set, mais abaixo
    const doSetDe = (e: number[], w: number) => { const a = setDe(indice.get(e[0])!), b = setDe(indice.get(e[1])!); return (a === w && (b === w || !b)) || (b === w && !a); };
    const comSet = grupos[1];
    for (let w = 1; coresDeSet && w <= 3; w++) {
      const doSet = comSet.filter((e) => doSetDe(e, w));
      if (!doSet.length) continue;
      g.globalAlpha = setArma && setArma !== w ? 0.25 : 1;
      g.strokeStyle = COR_SET[w]; g.lineWidth = Math.max(2 / k, 12); tracar(doSet);
      g.globalAlpha = 1;
    }
    if (doGuia) {  // o que falta pôr e o que o guia não usa, por cima das ligações de sempre
      const faltam = [...grupos[0], ...grupos[2]].filter((e) => { const a = indice.get(e[0])!, b = indice.get(e[1])!; return (falta(a) && (falta(b) || tem(b))) || (falta(b) && tem(a)); });
      const sobram = grupos[1].filter((e) => sobra(indice.get(e[0])!) || sobra(indice.get(e[1])!));
      g.lineWidth = Math.max(2.2 / k, 13); g.setLineDash([9 / k, 6 / k]);
      g.strokeStyle = BRASA; tracar(faltam.filter((e) => ![1, 2, 3].some((w) => doSetDe(e, w))));
      for (let w = 1; w <= 3; w++) {  // o que falta e é de um set de armas: tracejado, na cor do set
        g.globalAlpha = setArma && setArma !== w ? 0.25 : 1;
        g.strokeStyle = COR_SET[w]; tracar(faltam.filter((e) => doSetDe(e, w)));
      }
      g.globalAlpha = 1;
      g.strokeStyle = SOBRA; g.setLineDash([3 / k, 6 / k]); tracar(sobram); g.setLineDash([]);
      g.strokeStyle = TEXTO; g.lineWidth = Math.max(4 / k, 18); tracar(grupos[2]);
    } else { g.strokeStyle = BRASA; g.lineWidth = Math.max(3 / k, 14); g.setLineDash([10 / k, 7 / k]); tracar(grupos[2]); g.setLineDash([]); }

    // Nós
    const visiveis = dados.nos.filter((n) => !fora(n));
    const anel = (n: NoArvore, r: number, largura: number, tinta = doGuia ? TEXTO : BRASA) => {
      g.beginPath(); g.arc(n.x, n.y, r, 0, Math.PI * 2);
      g.strokeStyle = tinta; g.lineWidth = largura / k; g.stroke();
    };
    // Comparação com o guia: anel laranja no que falta; anel vermelho riscado no que sobra (não depende só da cor)
    const comparar = (n: NoArvore, r: number) => {
      if (falta(n)) anel(n, r, 2.5, BRASA);
      else if (sobra(n)) {
        anel(n, r, 2.5, SOBRA);
        g.beginPath(); g.moveTo(n.x - r * 0.7, n.y + r * 0.7); g.lineTo(n.x + r * 0.7, n.y - r * 0.7); g.stroke();
      }
    };
    if (A) {
      const miudos: NoArvore[] = [];
      for (const n of visiveis) {
        if (n.t === "ClassStart" || n.t === "AscendClassStart") continue;
        const t = n.ts ?? A.tam[n.t] ?? [37, 54];
        if (t[1] * 2 * k < 5 && !tem(n) && !falta(n)) { miudos.push(n); continue; }  // longe demais para ver o ícone
        const estado = tem(n) ? "alloc" : caminho.has(n.id) || (doGuia ? falta(n) : n.d === 1) ? "path" : "unalloc";
        const moldura = (n.mo ?? A.molduras[n.t])?.[estado];
        if (n.t === "Socket") carimbar(moldura, n.x, n.y, t[0]);
        else {
          if (!tem(n)) g.globalAlpha = caminho.has(n.id) || falta(n) ? 0.85 : 0.5;  // o jogo escurece o que não está alocado
          carimbar(n.i, n.x, n.y, t[0]);
          g.globalAlpha = 1;
          carimbar(moldura, n.x, n.y, t[1]);
        }
        const doSetW = setDe(n);
        const comSet = !!doSetW && coresDeSet && (!doGuia || doGuia.has(n.id) || !!tem(n));
        if (comSet) {
          // o mesmo anel do jogo, na cor do set; no guia, tracejado quando o ponto ainda falta
          g.globalAlpha = setArma && setArma !== doSetW ? 0.25 : 1;
          if (falta(n)) g.setLineDash([7 / k, 5 / k]);
          g.beginPath(); g.arc(n.x, n.y, t[1] + 2 / k, 0, Math.PI * 2);
          g.strokeStyle = COR_SET[doSetW]; g.lineWidth = Math.max(3 / k, 9); g.stroke();
          g.setLineDash([]);
          g.globalAlpha = 1;
        }
        if (caminho.has(n.id) || (marcados.has(n.id) && !doGuia)) anel(n, t[1] + (marcados.has(n.id) ? 5 : 3) / k, 2.5);
        else if (comSet && sobra(n)) {  // o guia não usa, mas é de um set seu: fica o anel do set, com o risco por cima
          const r = t[1] + 2 / k;
          g.strokeStyle = SOBRA; g.lineWidth = 2.5 / k;
          g.beginPath(); g.moveTo(n.x - r * 0.7, n.y + r * 0.7); g.lineTo(n.x + r * 0.7, n.y - r * 0.7); g.stroke();
        } else if (!(comSet && falta(n))) comparar(n, t[1] + 2 / k);  // o que falta e é de um set já tem o anel dele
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
      const livre = (n: NoArvore) => !tem(n) && !caminho.has(n.id);
      pintar(visiveis.filter((n) => livre(n) && n.t === "Normal"), SUP, LINHA, 1);
      pintar(visiveis.filter((n) => livre(n) && n.t !== "Normal"), SUP, TEXTO2, 1.4);
      pintar(visiveis.filter((n) => tem(n) && !marcados.has(n.id)), TEXTO, TEXTO, 1);
      pintar(visiveis.filter((n) => tem(n) && marcados.has(n.id)), TEXTO, BRASA, 2.5);
      pintar(visiveis.filter((n) => caminho.has(n.id) && !tem(n)), cor("--fundo"), doGuia ? TEXTO : BRASA, 2.5);
      for (const n of visiveis) if (!caminho.has(n.id)) comparar(n, (RAIO[n.t] ?? 50) * 0.55 + 3 / k);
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
        const tx = w / 2 + (n.x - x) * k, ty = h / 2 + (n.y - y) * k + (RAIO[n.t] ?? 76) * k + 17;
        g.strokeStyle = "rgba(5, 7, 10, 0.85)"; g.lineWidth = 3; g.lineJoin = "round"; g.strokeText(n.n, tx, ty);  // contorno, em vez de caixa
        g.fillStyle = tem(n) || caminho.has(n.id) ? TEXTO : TEXTO2;
        g.fillText(n.n, tx, ty);
      }
    }
  }, [dados, indice, caminho, marcados, sel, foco, arte, setArma, doGuia, setDe, soGuia]);

  const pedir = useCallback(() => {
    cancelAnimationFrame(pedido.current);
    pedido.current = requestAnimationFrame(() => { desenhar(); redesenhar((v) => v + 1); });
  }, [desenhar]);

  const enquadrar = useCallback((ids?: number[]) => {
    const cx = caixa.current;
    if (!cx) return;
    const alvo = ids
      ? ids.map((i) => indice.get(i)).filter((n): n is NoArvore => !!n)
      : dados.nos.filter((n) => n.a || caminho.has(n.id) || doGuia?.has(n.id));
    const base = alvo.length ? alvo : dados.nos;
    const xs = base.map((n) => n.x), ys = base.map((n) => n.y);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const margem = ids ? 900 : 500;
    // a lista fica por cima do mapa, à esquerda: centraliza no que sobra
    const coberto = cx.clientWidth > 700 && !recolhido ? 394 : 0;
    const k = Math.max(0.02, Math.min(0.7, (cx.clientWidth - coberto) / (x1 - x0 + margem * 2), cx.clientHeight / (y1 - y0 + margem * 2)));
    vista.current = { x: (x0 + x1) / 2 - coberto / 2 / k, y: (y0 + y1) / 2, k };
    pedir();
  }, [dados.nos, indice, caminho, doGuia, pedir, recolhido]);

  // Enquadra ao abrir e quando a build muda; redesenha quando os dados mudam
  const build = dados.build;
  useEffect(() => { setSel(null); setErro(null); }, [build]);
  useEffect(() => { enquadrar(); /* eslint-disable-next-line */ }, [build, guia?.etapa]);
  useEffect(() => { setSel(null); }, [guia?.etapa, idDoFoco]);
  useEffect(() => { if (focoDoGuia) enquadrar(focoDoGuia.nos); /* eslint-disable-next-line */ }, [idDoFoco]);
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

  /** Do que o jogador já tem até o nó, pisando só em passivas do guia. */
  const rotaDoGuia = useCallback((id: number): number[] | null => {
    const vizinhos = new Map<number, number[]>();
    for (const [a, b] of dados.elos) { vizinhos.set(a, [...(vizinhos.get(a) ?? []), b]); vizinhos.set(b, [...(vizinhos.get(b) ?? []), a]); }
    const pai = new Map<number, number | null>([[id, null]]), fila = [id];
    for (const atual of fila) {
      for (const v of vizinhos.get(atual) ?? []) {
        if (indice.get(v)?.a) {
          const rota: number[] = [];
          for (let p: number | null = atual; p !== null; p = pai.get(p) ?? null) rota.push(p);
          return rota;
        }
        if (doGuia?.has(v) && !pai.has(v)) { pai.set(v, atual); fila.push(v); }
      }
    }
    return null;
  }, [dados.elos, indice, doGuia]);

  const escolher = useCallback(async (id: number) => {
    setErro(null);
    try {
      const r = await fetch(`/api/arvore/no?build=${encodeURIComponent(build)}&id=${id}`);
      if (!r.ok) throw new Error();
      const m: Proximo = await r.json();
      const pelo = doGuia?.has(id) && !m.alocado && !guia?.escolher ? rotaDoGuia(id) : null;
      // pelo caminho do guia o ganho é outro: só vale o medido se os dois caminhos forem o mesmo
      const mesmo = pelo && pelo.length === m.caminho.length && pelo.every((i) => m.caminho.includes(i));
      setSel(pelo && !mesmo ? { ...m, caminho: pelo, pontos: pelo.length, dano: NaN, defesa: NaN } : m);
      if (guia) guia.largar();
    } catch { setErro(tr("Não consegui medir este nó agora.")); }
  }, [build, doGuia, rotaDoGuia, guia?.largar]);
  // Outra tela pediu uma passiva: escolhe e enquadra o caminho até ela
  const idPedido = pedida?.id;
  useEffect(() => { if (pedida) { escolher(pedida.id); enquadrar(pedida.caminho); } /* eslint-disable-next-line */ }, [idPedido, build]);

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
    catch { setErro(tr("O painel não conseguiu gravar. Tente de novo.")); }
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
    return n ? tr("Começa em {0}", n.n) : "";
  };

  return (
    <div className={recolhido ? "tela-arvore recolhido" : "tela-arvore"}>
      <div className="mapa" ref={caixa}>
        <canvas ref={tela} tabIndex={0} role="img"
          aria-label={tr("Árvore de passivas: {0} pontos alocados. Use a lista ao lado para ver os próximos pontos. Setas movem, mais e menos aproximam.", p.usados)}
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
              <p className="rotulo">{TIPO[dica.no.t] ?? dica.no.t}{guia ? (!dica.no.a && doGuia!.has(dica.no.id) ? ` · ${guia.textos?.falta ?? tr("falta pôr")}` : dica.no.a && !dica.no.asc && !doGuia!.has(dica.no.id) ? tr(" · o guia não usa") : dica.no.a ? ` · ${guia.textos?.igual ?? tr("igual ao guia")}` : "") : dica.no.a ? tr(" · alocado") : ""}{dica.no.w ? tr(" · set {0} de armas", NOME_SET[dica.no.w]) : ""}</p>
              <h3>{dica.no.n}</h3>
              {m && m.efeitos.length > 0 && <ul>{m.efeitos.map((e, i) => <li key={i}>{e}</li>)}</ul>}
              {m && !m.alocado && m.pontos > 0 && (
                <p className="ganho-no">{pontosTexto(m.pontos)} · {ganhoTexto(m.dano, m.defesa)}</p>
              )}
              {!m && <p className="regra">{tr("medindo no PoB2…")}</p>}
            </div>
          );
        })()}
        <div className="zoom">
          <button onClick={() => ampliar(1.3)} aria-label={tr("Aproximar")}>+</button>
          <button onClick={() => ampliar(1 / 1.3)} aria-label={tr("Afastar")}>−</button>
          <button onClick={() => enquadrar()} className="com-texto">{tr("Centralizar")}</button>
          {dados.ascensao && <button onClick={() => enquadrar(dados.nos.filter((n) => n.asc).map((n) => n.id))} className="com-texto">{tr("Ascendência")}</button>}
        </div>
        <div className="topo-arvore">
          {guia?.voltar && <button className="botao solido voltar-ao-guia" onClick={guia.voltar}>{tr("← Voltar ao Seguir build")}</button>}
          {porSet[1] + porSet[2] + porSet[3] > 0 && (
            <div className="sets-arvore" role="group" aria-label={tr("Pontos por set de armas")}>
              <span className="rotulo">{tr("Set de armas")}</span>
              <button className={setArma === 0 ? "ativo" : undefined} aria-pressed={setArma === 0} onClick={() => setSetArma(0)}>{tr("Todos")}</button>
              {[1, 2, 3].filter((w) => porSet[w] > 0).map((w) => (
                <button key={w} className={setArma === w ? "ativo" : undefined} aria-pressed={setArma === w} onClick={() => setSetArma(setArma === w ? 0 : w)}>
                  <i style={{ background: COR_SET[w] }} />{tr("Set")} {NOME_SET[w]} <span className="mono">{porSet[w]}</span>
                </button>
              ))}
            </div>
          )}
          {guia ? (
            <ul className="legenda do-guia" aria-label={tr("Legenda")}>
              {soGuia ? <li><i className="l-alocado" />{tr("a árvore do guia")}</li> : <>
                <li><i className="l-alocado" />{guia.textos?.igual ?? tr("igual ao guia")}</li>
                <li><i className="l-caminho" />{guia.textos?.falta ?? tr("falta pôr")}</li>
                {!guia.escolher && <li><i className="l-sobra" />{tr("o guia não usa")}</li>}
              </>}
              {!guia.escolher && <li><button className="comparar-arvore" aria-pressed={comparando} onClick={() => setComparando(!comparando)}>{comparando ? tr("Ver só a do guia") : tr("Comparar com a minha")}</button></li>}
            </ul>
          ) : <ul className="legenda" aria-label={tr("Legenda")}>
            <li><i className="l-alocado" />{tr("alocado")}</li>
            <li><i className="l-marcado" />{tr("marcado aqui")}</li>
            <li><i className="l-caminho" />{tr("caminho sugerido")}</li>
          </ul>}
        </div>
      </div>

      {recolhido && <button className="botao abrir-lateral" onClick={() => recolher(false)} aria-expanded="false" aria-controls="lateral-arvore">{guia ? tr("Mostrar passos") : tr("Mostrar pontos")} ›</button>}
      <aside className="lateral-arvore" id="lateral-arvore" aria-label={tr("Pontos de passiva")} hidden={recolhido}>
        <button className="recolher-lateral" onClick={() => recolher(true)} aria-expanded="true" aria-controls="lateral-arvore" aria-label={tr("Esconder o painel e ver a árvore inteira")} title={tr("Esconder o painel")}>‹</button>
        {troca}
        {guia?.lateral}
        {!guia && <>
        <div className="pontos-livres">
          <h1 className="titulo">{p.livres} {p.livres === 1 ? tr("ponto livre") : tr("pontos livres")}</h1>
          <div className="passo">
            <button onClick={() => agir("/api/arvore/ajuste", { delta: -1 })} disabled={ocupado} aria-label={tr("Tenho um ponto a menos")}>−</button>
            <button onClick={() => agir("/api/arvore/ajuste", { delta: 1 })} disabled={ocupado} aria-label={tr("Tenho um ponto a mais")}>+</button>
          </div>
        </div>
        <p className="regra">
          {p.usados} {tr("de")} {p.total} {tr("usados: nível")} {p.nivel} {tr("dá")} {p.por_nivel}{tr(", missões até aqui dão")} {p.missoes} {tr("(estimativa do PoB2)")}
          {p.ajuste ? tr(", ajuste seu de {0}{1}", p.ajuste > 0 ? "+" : "−", Math.abs(p.ajuste)) : ""}.
          {p.nivel_no_jogo && p.nivel_no_jogo > p.nivel_build ? tr(" O log do jogo mostra nível {0}; a build salva está no {1}.", p.nivel_no_jogo, p.nivel_build) : ""}
          {p.livres < 0 ? tr(" Há mais pontos alocados do que essa conta dá: some os que faltam com +.") : tr(" Se não bater com o jogo, acerte com − e +.")}
        </p>
        </>}

        {sel && (
          <div className="no-detalhe" aria-live="polite">
            <p className="rotulo">{TIPO[sel.tipo] ?? sel.tipo}</p>
            <h3>{sel.nome}</h3>
            {sel.efeitos.length > 0 && <ul>{sel.efeitos.map((e, i) => <li key={i}>{e}</li>)}</ul>}
            {sel.alocado ? (
              <p className="regra">{tr("✓ Já está alocado.")}</p>
            ) : sel.pontos === 0 ? (
              <p className="regra">{tr("Não dá para chegar neste nó a partir dos seus pontos.")}</p>
            ) : (
              <>
                {!Number.isNaN(sel.dano) && <p className="ganho-no">{ganhoTexto(sel.dano, sel.defesa)}</p>}
                <p className="regra">
                  {pontosTexto(sel.pontos)} {Number.isNaN(sel.dano) && !guia?.escolher ? tr("pelo caminho do guia") : tr("até aqui, contando o caminho")}.
                  {guia && !guia.escolher && !doGuia!.has(sel.id) && tr(" O guia não usa esta passiva.")}
                  {guia?.sets[sel.id] && guia.sets[sel.id] > 1 ? tr(" O guia a põe no set {0} de armas.", NOME_SET[guia.sets[sel.id]]) : ""}
                </p>
                <div className="acoes">
                  <button className="botao solido" disabled={ocupado || guia?.ocupado} onClick={() => {
                    if (guia?.escolher) { guia.escolher.fazer(sel.id); setSel(null); }
                    else if (guia && doGuia!.has(sel.id)) { guia.marcar(sel.caminho); setSel(null); } else agir("/api/arvore/marcar", { id: sel.id });
                  }}>
                    {guia?.escolher?.rotulo ?? tr("Já aloquei no jogo")}
                  </button>
                  <button className="botao" onClick={() => setSel(null)}>{tr("Fechar")}</button>
                </div>
              </>
            )}
          </div>
        )}

        {!guia && <>
        <h3 className="secao">{p.livres > 0 ? tr("Onde pôr agora") : tr("Próximos pontos")}</h3>
        {dados.proximos.length === 0 ? (
          <p className="vazio">{tr("Nenhum notável a até 5 pontos melhora dano ou vida efetiva no cálculo do PoB2.")}</p>
        ) : (
          <ol className="proximos">
            {dados.proximos.map((pr, i) => (
              <li key={pr.id}>
                <button className={sel?.id === pr.id || (!sel && i === 0) ? "ativo" : undefined}
                  onClick={() => { setSel(pr); enquadrar(pr.caminho); }}>
                  <b>{pr.nome}</b><span className="rotulo">{pontosTexto(pr.pontos)}</span>
                  <small className="sit-ok">{ganhoTexto(pr.dano, pr.defesa)}</small>
                  {pr.pontos > 1 && <small>{passaPor(pr)}</small>}
                </button>
              </li>
            ))}
          </ol>
        )}
        </>}
        {erro && <p className="aviso" role="alert"><b>{tr("Não deu:")}</b> {erro}</p>}

        {!guia && <>
        {dados.ascensao && (
          <>
            <h3 className="secao">{tr("Ascendência")} <span className="rotulo">{p.asc_usados} {tr("pontos usados")}</span></h3>
            {dados.ascendencia.length === 0 ? (
              <p className="vazio">
                {tr("Não há ponto de ascendência livre a até 2 pontos.")}
              </p>
            ) : (
              <ol className="proximos">
                {dados.ascendencia.map((pr, i) => (
                  <li key={pr.id}>
                    <button className={sel?.id === pr.id ? "ativo" : undefined} onClick={() => { setSel(pr); enquadrar(pr.caminho); }}>
                      <b>{pr.nome}</b><span className="rotulo">{pontosTexto(pr.pontos)}</span>
                      <small className="sit-ok">{pr.dano + pr.defesa > 0.05 ? ganhoTexto(pr.dano, pr.defesa) : tr("sem ganho medido")}</small>
                    </button>
                  </li>
                ))}
              </ol>
            )}
            <button className="botao" onClick={() => enquadrar(dados.nos.filter((n) => n.asc).map((n) => n.id))}>{tr("Ver a ascendência na árvore")}</button>
            <p className="regra">{tr("Cada provação dá 2 pontos de ascendência. O painel não sabe quantas você já fez: a lista mostra o que dá para pegar com até 2 pontos, do maior ganho por ponto para o menor.")}</p>
          </>
        )}

        {dados.marcados.length > 0 && (
          <button className="botao" disabled={ocupado} onClick={() => agir("/api/arvore/desfazer", {})}>
            {tr("Desfazer a última marca")}
          </button>
        )}
        <p className="regra">
          {tr("Ordem pelo ganho por ponto: % de dano mais % de vida efetiva, com o caminho inteiro, calculado pelo PoB2. Toque num nó para ver o que ele dá. O painel não mexe no jogo: você aloca lá e marca aqui. As marcas valem até a build ser salva de novo no PoB2.")}
        </p>
        </>}
      </aside>
    </div>
  );
}
