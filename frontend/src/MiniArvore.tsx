import { useEffect, useMemo, useRef, useState } from "react";
import { carregarArte, type ArteCarregada, type ArvoreDados, type NoArvore } from "./Arvore";

const guardadas = new Map<string, Promise<ArteCarregada | null>>();

/** A arte da árvore (ícones e molduras do jogo), carregada uma vez por build. Nula enquanto carrega ou se faltar. */
export function useArte(build: string | undefined): ArteCarregada | null {
  const [arte, setArte] = useState<ArteCarregada | null>(null);
  useEffect(() => {
    if (!build) return;
    let vivo = true;
    if (!guardadas.has(build)) guardadas.set(build, carregarArte(build).catch(() => null));
    guardadas.get(build)!.then((a) => vivo && setArte(a));
    return () => { vivo = false; };
  }, [build]);
  return arte;
}

type Estado = "alloc" | "path" | "unalloc";

/** Carimba o ícone e a moldura de uma passiva, como a tela Árvore faz. Devolve falso se a arte não tiver o ícone. */
function carimbarNo(g: CanvasRenderingContext2D, arte: ArteCarregada, n: NoArvore, px: number, py: number, escala: number, estado: Estado): boolean {
  const A = arte.dados, t = n.ts ?? A.tam[n.t] ?? [37, 54];
  const folha = (nome: string | undefined) => {
    const sp = nome ? A.sprites[nome] : undefined, img = sp ? arte.imgs[sp[0]] : undefined;
    return sp && img ? { sp, img } : null;
  };
  const por = (nome: string | undefined, meia: number) => {
    const f = folha(nome);
    if (f) g.drawImage(f.img, f.sp[1], f.sp[2], f.sp[3], f.sp[4], px - meia, py - meia, meia * 2, meia * 2);
    return !!f;
  };
  const moldura = (n.mo ?? A.molduras[n.t])?.[estado];
  if (n.t === "Socket") return por(moldura, t[0] * escala);
  g.globalAlpha = estado === "alloc" ? 1 : estado === "path" ? 0.9 : 0.45;  // o jogo escurece o que não está alocado
  const tem = por(n.i, t[0] * escala);
  g.globalAlpha = 1;
  por(moldura, t[1] * escala);
  return tem;
}

/** O desenho de uma passiva, sozinho: para a lista de passos e o título do passo aberto. */
export function IconeDoNo({ arte, no, tamanho = 40 }: { arte: ArteCarregada | null; no: NoArvore | undefined; tamanho?: number }) {
  const tela = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = tela.current, g = c?.getContext("2d");
    if (!c || !g) return;
    const dpr = window.devicePixelRatio || 1;
    c.width = c.height = Math.round(tamanho * dpr);
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, tamanho, tamanho);
    const t = no ? no.ts ?? arte?.dados.tam[no.t] ?? [37, 54] : [37, 54];
    if (!no || !arte || !carimbarNo(g, arte, no, tamanho / 2, tamanho / 2, tamanho / 2 / t[1], no.a ? "alloc" : "path")) {
      // sem arte: um ponto simples, para a lista não ficar com um buraco
      g.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--linha").trim();
      g.beginPath(); g.arc(tamanho / 2, tamanho / 2, tamanho / 4, 0, Math.PI * 2); g.fill();
    }
  }, [arte, no, tamanho]);
  return <canvas ref={tela} className="icone-do-no" style={{ width: tamanho, height: tamanho }} aria-hidden="true" />;
}

/** Um recorte da árvore com o caminho de um passo aceso: o que já está alocado, o que falta e onde ele chega. */
export function MiniArvore({ dados, arte, caminho, alvo, rotulo }: { dados: ArvoreDados; arte: ArteCarregada | null; caminho: number[]; alvo: number; rotulo: string }) {
  const tela = useRef<HTMLCanvasElement>(null), caixa = useRef<HTMLDivElement>(null);
  const [largura, setLargura] = useState(0);
  const indice = useMemo(() => new Map(dados.nos.map((n) => [n.id, n])), [dados]);
  useEffect(() => {
    const cx = caixa.current;
    if (!cx) return;
    const ver = new ResizeObserver(() => setLargura(cx.clientWidth));
    ver.observe(cx);
    return () => ver.disconnect();
  }, []);
  useEffect(() => {
    const c = tela.current, cx = caixa.current, g = c?.getContext("2d");
    if (!c || !cx || !g || !largura) return;
    const w = largura, h = cx.clientHeight, dpr = window.devicePixelRatio || 1;
    c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    const css = getComputedStyle(document.documentElement), cor = (v: string) => css.getPropertyValue(v).trim();
    const LINHA = cor("--linha"), TEXTO2 = cor("--texto-2"), BRASA = cor("--brasa");
    const doCaminho = new Set(caminho), pontos = caminho.map((id) => indice.get(id)).filter((n): n is NoArvore => !!n);
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, c.width, c.height);
    if (!pontos.length) return;
    // enquadra o caminho com folga, para aparecer de onde ele sai
    const xs = pontos.map((n) => n.x), ys = pontos.map((n) => n.y), folga = 420;
    const x0 = Math.min(...xs) - folga, x1 = Math.max(...xs) + folga, y0 = Math.min(...ys) - folga, y1 = Math.max(...ys) + folga;
    const k = Math.min(w / (x1 - x0), h / (y1 - y0), 0.42), cxm = (x0 + x1) / 2, cym = (y0 + y1) / 2;
    g.setTransform(dpr * k, 0, 0, dpr * k, dpr * (w / 2 - cxm * k), dpr * (h / 2 - cym * k));
    const mx = w / 2 / k + 120, my = h / 2 / k + 120;
    const fora = (n: NoArvore) => Math.abs(n.x - cxm) > mx || Math.abs(n.y - cym) > my;
    const grupos: [NoArvore, NoArvore][][] = [[], [], []];
    for (const e of dados.elos) {
      const a = indice.get(e[0]), b = indice.get(e[1]);
      if (!a || !b || (fora(a) && fora(b))) continue;
      const aceso = (doCaminho.has(a.id) && (doCaminho.has(b.id) || b.a)) || (doCaminho.has(b.id) && a.a);
      grupos[aceso ? 2 : a.a && b.a ? 1 : 0].push([a, b]);
    }
    ([[LINHA, 5], [TEXTO2, 8], [BRASA, 12]] as const).forEach(([tinta, grossura], i) => {
      g.strokeStyle = tinta; g.lineWidth = grossura; g.lineCap = "round";
      g.beginPath();
      for (const [a, b] of grupos[i]) { g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); }
      g.stroke();
    });
    for (const n of dados.nos) {
      if (fora(n) || n.t === "ClassStart" || n.t === "AscendClassStart") continue;
      const estado: Estado = n.a ? "alloc" : doCaminho.has(n.id) ? "path" : "unalloc";
      if (!arte || !carimbarNo(g, arte, n, n.x, n.y, 1, estado)) {
        g.fillStyle = estado === "path" ? BRASA : estado === "alloc" ? TEXTO2 : LINHA;
        g.beginPath(); g.arc(n.x, n.y, n.id === alvo ? 46 : 26, 0, Math.PI * 2); g.fill();
      }
    }
    // um anel em volta de onde o passo chega
    const fim = indice.get(alvo);
    if (fim) {
      const t = fim.ts ?? arte?.dados.tam[fim.t] ?? [37, 54];
      g.strokeStyle = BRASA; g.lineWidth = 7; g.setLineDash([18, 12]);
      g.beginPath(); g.arc(fim.x, fim.y, t[1] + 26, 0, Math.PI * 2); g.stroke();
      g.setLineDash([]);
    }
  }, [dados, arte, caminho, alvo, indice, largura]);
  return <div className="mini-arvore" ref={caixa}><canvas ref={tela} role="img" aria-label={rotulo} /></div>;
}
