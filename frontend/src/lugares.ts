import { tr } from "./idioma";
/** Posição de cada slot no boneco, como na tela de inventário do jogo. */
export const LUGARES: { slot: string; area: string; curto: string }[] = [
  { slot: "Weapon 1", area: "arma", curto: tr("Arma") },
  { slot: "Helmet", area: "elmo", curto: tr("Elmo") },
  { slot: "Amulet", area: "amuleto", curto: tr("Amuleto") },
  { slot: "Weapon 2", area: "secundaria", curto: tr("Mão 2") },
  { slot: "Ring 1", area: "anel1", curto: tr("Anel") },
  { slot: "Body Armour", area: "peitoral", curto: tr("Peitoral") },
  { slot: "Ring 2", area: "anel2", curto: tr("Anel") },
  { slot: "Gloves", area: "luvas", curto: tr("Luvas") },
  { slot: "Belt", area: "cinto", curto: tr("Cinto") },
  { slot: "Boots", area: "botas", curto: tr("Botas") },
];
