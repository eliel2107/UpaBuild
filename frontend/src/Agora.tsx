import type { Economia, Painel, Problema } from "./tipos";
import { num } from "./formato";
import { ArteDaPeca, Ganho, LinkTrade, comArtigo, nomeDoItem, type Motor } from "./base";
import { CampoDeOrcamento, useSlotEscolhido, type Escolha } from "./busca";
import { pontosTexto, type ArvoreDados } from "./Arvore";
import { NOME_DO_ATO, faltamPegar } from "./Campanha";
import { Faixa } from "./Faixa";
import type { Tela } from "./telas";
import { tr } from "./idioma";

const GRAVIDADE: Record<Problema["gravidade"], { rotulo: string; cor: string }> = {
  critico: { rotulo: tr("✕ Crítico"), cor: "sit-erro" },
  atencao: { rotulo: tr("▲ Atenção"), cor: "sit-atencao" },
  info: { rotulo: tr("● Para depois"), cor: "sit-neutra" },
};

/** Tela Início: a próxima coisa a fazer em destaque, a seguinte ao lado, e o que falta resolver. */
export function TelaAgora({ painel, motor, arvore, economia, versao, irPara, verPeca }: {
  painel: Painel; motor: Motor | null; arvore: ArvoreDados | null; economia: Economia | null; versao: string;
  irPara: (t: Tela) => void; verPeca: (slot: string) => void;
}) {
  const escolha = useSlotEscolhido(painel, motor, versao);
  const pontoPrimeiro = !arvore || (arvore.disponivel && arvore.pontos.livres > 0);
  const ponto = <Ponto arvore={arvore} primeiro={pontoPrimeiro} abrir={() => irPara("arvore")} />;
  const troca = <Troca painel={painel} escolha={escolha} primeiro={!pontoPrimeiro} verPeca={verPeca} />;
  return (
    <>
      {painel.avisos.length > 0 && <div className="avisos">{painel.avisos.map((a) => <p className="aviso" key={a}><b>{tr("Confira:")}</b> {a}</p>)}</div>}
      <section className="grade">
        {pontoPrimeiro ? ponto : troca}
        <div className="coluna">
          {pontoPrimeiro ? troca : ponto}
          <section className="bloco"><CampoDeOrcamento economia={economia} /></section>
        </div>
      </section>
      <Faixa painel={painel} motor={motor} verEquipamento={() => irPara("equipamento")} />
      <ParaResolver painel={painel} verBonus={() => irPara("personagem")} />
    </>
  );
}

function Ponto({ arvore, primeiro, abrir }: { arvore: ArvoreDados | null; primeiro: boolean; abrir: () => void }) {
  if (!arvore) return <div className="esqueleto" style={{ minHeight: 300 }} aria-busy="true" aria-label={tr("Calculando os próximos pontos")} />;
  if (!arvore.disponivel) return <section className="bloco"><h2>{tr("Próximo ponto de passiva")}</h2><p className="sub">{tr("Motor do PoB2 desligado:")} {arvore.motivo}.</p></section>;
  const p = arvore.pontos, proximos = arvore.proximos.slice(0, primeiro ? 2 : 1);
  return (
    <section className="bloco">
      {primeiro
        ? <><h1 className="placa media entra">{tr("Use")} {pontosTexto(p.livres)}</h1>
          <p className="porque">{p.livres === 1 ? tr("Você tem um ponto de passiva parado.") : tr("Você tem pontos de passiva parados.")} {proximos.length > 1 ? tr("Estes são os que mais rendem perto de você.") : ""}</p></>
        : <><h2>{tr("Seu próximo ponto")}</h2><p className="sub">{tr("Nenhum livre agora,")} {p.usados} {tr("de")} {p.total} {tr("usados. Quando subir de nível:")}</p></>}
      {proximos.length === 0 ? <p className="sub">{tr("Nenhum notável a até 5 pontos melhora dano ou vida efetiva no cálculo do PoB2.")}</p> : (
        <ul className="linhas">
          {proximos.map((z) => {
            const inicio = z.pontos > 1 ? arvore.nos.find((n) => n.id === z.caminho[0])?.n : null;
            return (
              <li key={z.id}>
                <b>{z.nome}<small>{inicio ? tr("Começa em {0}. ", inicio) : ""}{z.efeitos.slice(0, 2).join(". ")}</small></b>
                <span className="rotulo">{pontosTexto(z.pontos)}</span>
                <span><Ganho dano={z.dano} vida={z.defesa} /></span>
              </li>
            );
          })}
        </ul>
      )}
      <div className="acoes"><button className={"botao" + (primeiro ? " solido" : "")} onClick={abrir}>{tr("Ver na árvore")}</button></div>
    </section>
  );
}

function Troca({ painel, escolha, primeiro, verPeca }: { painel: Painel; escolha: Escolha; primeiro: boolean; verPeca: (slot: string) => void }) {
  const { slot, ganho, medindo } = escolha, b = painel.build!;
  if (medindo) {
    return (
      <section className="bloco" aria-busy="true">
        <h2>{tr("Qual peça trocar")}</h2>
        <p className="sub">{tr("Testando no PoB2 o item recomendado de cada peça. Na primeira vez leva uns segundos.")}</p>
        <div className="esqueleto" style={{ height: 110, marginTop: 16 }} />
      </section>
    );
  }
  if (!slot) return <section className="bloco"><h2>{tr("Equipamento")}</h2><p className="sub">{tr("Nenhuma peça pontuada nesta build.")}</p></section>;
  const alvo = comArtigo(slot.slot);
  return (
    <section className="bloco">
      {primeiro ? <h1 className="placa media entra">{tr("Troque")} {alvo}</h1> : <h2>{tr("Depois, troque")} {alvo}</h2>}
      <div className="peca-curta">
        {slot.item && <ArteDaPeca build={b.arquivo} versao={b.modificado} slot={slot.slot} />}
        <div><b>{slot.item ? nomeDoItem(slot.item) : tr("Nada equipado aqui")}</b>{slot.item && <p className="sub">{slot.item.base_pt ?? slot.item.base}</p>}</div>
      </div>
      <p style={{ marginTop: 14 }}>
        {ganho ? <>{tr("Uma peça com os mods certos dá")} <Ganho dano={ganho.dano} vida={ganho.vida} />.</>
          : slot.nota !== null ? tr("É a mais fraca: nota {0} de 100 nos mods.", num(slot.nota)) : slot.motivo}
      </p>
      <div className="acoes">
        <button className={"botao" + (primeiro ? " solido" : "")} onClick={() => verPeca(slot.slot)}>{tr("Ver o que procurar")}</button>
        {!ganho && slot.busca.url && <LinkTrade className="botao" href={slot.busca.url}>{tr("Buscar no trade ↗")}</LinkTrade>}
      </div>
    </section>
  );
}

function ParaResolver({ painel, verBonus }: { painel: Painel; verBonus: () => void }) {
  const faltam = painel.campanha.editavel ? faltamPegar(painel) : [];
  const conferida = painel.campanha.recompensas.some((r) => r.marcada !== null);
  return (
    <section className="bloco">
      <h2>{tr("Para resolver")}</h2>
      {painel.problemas.length === 0 && faltam.length === 0 && <p className="sub">{tr("Nada pendente: resistências, atributos e espírito em ordem.")}</p>}
      <ul className="linhas" style={{ marginTop: 10 }}>
        {faltam.length > 0 && (
          <li>
            {conferida ? (
              <b>{faltam.length === 1 ? tr("Falta 1 bônus da campanha") : tr("Faltam {0} bônus da campanha", faltam.length)}
                <small>{faltam[0].rende < 0 ? tr("Sem pressa, porque essa resistência já está no limite: ") : tr("Comece por ")}{faltam[0].texto}{tr(", em")} {faltam[0].r.area} ({NOME_DO_ATO(faltam[0].r.ato)}). {faltam[0].r.como}</small></b>
            ) : (
              <b>{tr("Confira os bônus da campanha")}<small>{tr("O site do jogo não os informa, então resistências, vida e espírito podem estar mais baixos aqui que no jogo.")}</small></b>
            )}
            <span /><button className="botao" onClick={verBonus}>{conferida ? tr("Ver a lista") : tr("Conferir")}</button>
          </li>
        )}
        {painel.problemas.map((p) => (
          <li key={p.id}>
            <b title={p.regra}><span className={"gravidade " + GRAVIDADE[p.gravidade].cor}>{GRAVIDADE[p.gravidade].rotulo}</span>{p.titulo}<small>{p.detalhe}</small></b>
          </li>
        ))}
      </ul>
    </section>
  );
}
