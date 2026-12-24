import { CLUSTERS } from "./ontology";

type Filter = { all: string[]; any: string[]; none: string[] };

const WORDS: Record<string, string> = {
  "sex.female": "femmes", "sex.male": "hommes",
  "education.no_diploma": "sans diplôme", "education.brevet": "brevet", "education.cap_bep": "CAP ou BEP", "education.baccalaureate": "bac",
  "education.bac_plus_2": "bac+2", "education.bac_plus_3_4": "bac+3 ou 4", "education.bac_plus_5_plus": "bac+5 ou plus",
  "occupation.farmer": "agriculteurs", "occupation.artisan_merchant_owner": "artisans, commerçants et chefs d’entreprise",
  "occupation.executive_professional": "cadres", "occupation.intermediate": "professions intermédiaires", "occupation.employee": "employés",
  "occupation.worker": "ouvriers", "occupation.retired": "retraités", "occupation.other_inactive": "sans activité professionnelle",
  "household.single": "vivant seuls", "household.couple_no_children": "en couple sans enfant au foyer",
  "household.couple_with_children": "en couple avec enfants", "household.single_parent": "famille monoparentale",
  "marital.single": "célibataires", "marital.married": "mariés",
  "geo.dense": "commune dense", "geo.intermediate": "commune intermédiaire", "geo.rural": "commune rurale",
  "commune_size.1000_plus": "commune de 1 000 habitants ou plus", "municipal_system.paris_lyon_marseille": "Paris, Lyon ou Marseille",
};
const AGES = ["age.18_24", "age.25_34", "age.35_49", "age.50_64", "age.65_74", "age.75_plus"];
const BOUNDS = [[18, 24], [25, 34], [35, 49], [50, 64], [65, 74], [75, 0]];
const ORDER = ["sex", "occupation", "age", "education", "household", "marital", "geo", "commune_size", "municipal_system"];

/** One condition: tags of which a profile needs at least one. Neighbouring age bands are merged. */
function either(tags: string[]) {
  const ages = AGES.map((tag, i) => tags.includes(tag) ? i : -1).filter(i => i >= 0);
  const spans: number[][] = [];
  for (const i of ages) {
    const last = spans.at(-1);
    if (last && last[1] === i - 1) last[1] = i; else spans.push([i, i]);
  }
  const words = spans.map(([a, b]) => !BOUNDS[b][1] ? `${BOUNDS[a][0]} ans et plus` : `${BOUNDS[a][0]} à ${BOUNDS[b][1]} ans`);
  return [...tags.filter(tag => !AGES.includes(tag)).map(tag => WORDS[tag] ?? tag), ...words].join(" ou ");
}

/** A public described only by what its filter requires: a model's own name for it may claim more. */
export function segmentLabel({ all, any, none }: Filter): string {
  const cluster = (id: string) => CLUSTERS.find(item => item.id === id);
  const conditions = [
    ...all.flatMap(tag => cluster(tag) ? [...cluster(tag)!.all.map(t => [t]), ...cluster(tag)!.anyGroups] : [[tag]]),
    ...(any.length ? [any.flatMap(tag => cluster(tag)?.label ?? tag)] : []),
  ];
  const rank = (tags: string[]) => { const i = ORDER.indexOf(tags[0].split(".")[0]); return i < 0 ? ORDER.length : i; };
  const parts = [...new Set(conditions.sort((a, b) => rank(a) - rank(b)).map(either))];
  if (none.length) parts.push(`hors ${none.map(tag => cluster(tag)?.label ?? either([tag])).join(", ")}`);
  const text = parts.join(" · ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}
