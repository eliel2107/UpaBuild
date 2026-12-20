import en from "./idiomas/en.json";
import es from "./idiomas/es.json";

/** Idiomas do painel. O texto de origem é o português: ele é a chave das traduções. */
export type Idioma = "pt" | "en" | "es";
export const IDIOMAS: { id: Idioma; nome: string }[] = [
  { id: "pt", nome: "Português" },
  { id: "en", nome: "English" },
  { id: "es", nome: "Español" },
];
const TRADUCOES: Record<Exclude<Idioma, "pt">, Record<string, string>> = { en, es };
const LOCAIS: Record<Idioma, string> = { pt: "pt-BR", en: "en-US", es: "es-ES" };

function inicial(): Idioma {
  const guardado = localStorage.getItem("idioma");
  if (guardado === "pt" || guardado === "en" || guardado === "es") return guardado;
  const sistema = (navigator.language || "").toLowerCase();
  return sistema.startsWith("pt") ? "pt" : sistema.startsWith("es") ? "es" : "en";
}

const atual = inicial();
// o servidor lê o cookie para responder no mesmo idioma, inclusive nas conexões de aviso (EventSource)
document.cookie = `idioma=${atual}; path=/; SameSite=Strict; max-age=31536000`;
document.documentElement.lang = LOCAIS[atual];

export const idioma = (): Idioma => atual;
/** Para formatar número e data no jeito do idioma escolhido. */
export const LOCAL = LOCAIS[atual];

/** Guarda o idioma e recarrega: as telas e o servidor passam a responder nele. */
export function mudarIdioma(novo: Idioma): void {
  localStorage.setItem("idioma", novo);
  location.reload();
}

/** O texto no idioma escolhido. `{0}`, `{1}`... são trocados pelos valores, na ordem. */
export function tr(texto: string, ...valores: (string | number | null | undefined)[]): string {
  const modelo = atual === "pt" ? texto : TRADUCOES[atual][texto] || texto;
  return valores.length ? modelo.replace(/\{(\d+)\}/g, (_m, i: string) => String(valores[Number(i)] ?? "")) : modelo;
}
