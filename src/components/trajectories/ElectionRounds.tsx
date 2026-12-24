import { useState } from "react";
import late from "../../data/scenario-late.json";
import results from "../../data/scenario-election-results.json";
import { candidateName, frDate, type Ensemble, type EnsembleDuel, type Year } from "./ensemble-data";

export const percent = (share: number) => `${(100 * share).toLocaleString("fr-FR", { maximumFractionDigits: share < 0.095 ? 1 : 0 })} %`;
const SHOWN = 5;

type View = { start: string; weeks: number; paths: number; winners: Ensemble["winners"]; duels: EnsembleDuel[] };

/** The two questions the page answers: who wins, and which second round.
 *  Past elections are shown from two starting dates, so one early favourite does not read as the verdict. */
export function ElectionRounds({ year, ensemble }: { year: Year; ensemble: Ensemble }) {
  const [shown, setShown] = useState(0);
  const name = (id: string) => candidateName(ensemble, id);
  const early: View = { start: ensemble.provenance.start, weeks: 0, paths: ensemble.provenance.paths, winners: ensemble.winners, duels: ensemble.duels };
  const observed = year === 2027 ? null : results[String(year) as "2017" | "2022"].results;
  const elected = observed && Object.entries(observed.second_tour).sort((a, b) => b[1] - a[1]);
  const views: View[] = year === 2027 ? [early] : [early, (late as unknown as Record<string, View>)[String(year)]];
  const view = views[shown];
  const date = (item: View) => frDate(item.start, "long");

  const tally = (item: Pick<View, "winners" | "paths">, id: string) => (item.winners.find(winner => winner.candidate === id)?.count ?? 0) / item.paths;
  const ranked = [...new Set(views.flatMap(item => item.winners.map(winner => winner.candidate)))];
  const first = [...new Set(views.flatMap(item => item.winners.slice(0, SHOWN).map(winner => winner.candidate)))];
  const winners = (ids: string[], label: string) => <table className="home-winners" aria-label={label}>
    <thead className={views.length > 1 ? undefined : "is-hidden"}><tr><th scope="col">Candidat</th>{views.map(item => <th scope="col" key={item.start}>Vu du {date(item)}</th>)}</tr></thead>
    <tbody>{ids.map(id => <tr key={id}>
      <th scope="row">{name(id)}</th>
      {views.map(item => <td key={item.start}><strong>{percent(tally(item, id))}</strong><i aria-hidden="true"><b style={{ width: `${100 * tally(item, id)}%` }} /></i></td>)}
    </tr>)}</tbody>
  </table>;

  const duel = (item: EnsembleDuel) => {
    const [a, b] = [...item.candidates].sort((x, y) => item.wins[y] - item.wins[x]);
    return <li key={item.key}>
      <p><strong>{name(a)} – {name(b)}</strong><span>dans {percent(item.count / view.paths)} des campagnes</span></p>
      <i aria-hidden="true"><b style={{ width: `${100 * item.wins[a] / item.count}%` }} /></i>
      <p><span>{name(a)} gagne {percent(item.wins[a] / item.count)}</span><span>{name(b)} {percent(item.wins[b] / item.count)}</span></p>
    </li>;
  };
  const { sensitivity } = ensemble;
  const leaders = ensemble.winners.slice(0, 2).map(winner => winner.candidate);
  const range = (id: string) => {
    const shares = [early, ...sensitivity!.halfLives].map(item => tally(item, id));
    return `entre ${percent(Math.min(...shares))} et ${percent(Math.max(...shares))} des campagnes`;
  };
  const rest = ranked.filter(id => !first.includes(id));

  return <>
    {elected && <p className="home-real">En réalité, <strong>{elected[0][0]}</strong> a gagné avec {percent(elected[0][1] / 100)} face à {elected[1][0]}. La même simulation est lancée à deux dates{year === 2017 && ", avant et après l’affaire Fillon, révélée le 25 janvier"}. Elle part des seuls sondages connus ce jour-là. Mais les candidats, leurs positions et la taille des effets ont été fixés en connaissant la suite.</p>}
    <section aria-labelledby="winners-title">
      <h2 id="winners-title">Qui l’emporte ?</h2>
      <p className="home-hint">Part des {early.paths.toLocaleString("fr-FR")} campagnes simulées gagnées par chacun.{year === 2027 && ` Derniers sondages pris en compte : ${frDate(ensemble.provenance.pollsAsOf, "long", true)}.`}</p>
      {winners(first, "Vainqueurs les plus fréquents")}
      {rest.length > 0 && <details><summary>Les {rest.length} autres vainqueurs</summary>{winners(rest, "Autres vainqueurs")}</details>}
      {sensitivity && <p className="home-hint home-sensitivity">Ces chiffres dépendent de nos choix. Si l’on donne plus ou moins de poids aux sondages récents, {leaders.map(id => `${name(id)} gagne ${range(id)}`).join(" et ")}. Sans aucun événement simulé, {name(leaders[0])} gagne {percent(tally(sensitivity.withoutEvents, leaders[0]))} des campagnes.</p>}
    </section>
    <section aria-labelledby="duels-title">
      <h2 id="duels-title">Quel second tour ?</h2>
      <p className="home-hint">Les duels les plus fréquents, et leur issue quand ils ont lieu.</p>
      {views.length > 1 && <div className="home-dates" role="group" aria-label="Date de départ des duels">{views.map((item, index) => <button type="button" key={item.start} aria-pressed={shown === index} onClick={() => setShown(index)}>Vu du {date(item)}</button>)}</div>}
      <ol className="home-duels">{view.duels.toSorted((a, b) => b.count - a.count).slice(0, SHOWN).map(duel)}</ol>
      {view.duels.length > SHOWN && <details><summary>Les {view.duels.length - SHOWN} autres duels</summary><ol className="home-duels">{view.duels.toSorted((a, b) => b.count - a.count).slice(SHOWN).map(duel)}</ol></details>}
    </section>
  </>;
}
