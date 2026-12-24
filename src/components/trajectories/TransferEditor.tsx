import { useRef, useState } from "react";
import { candidateName, candidateShort, type Ensemble } from "./ensemble-data";
import { noEdits, type Draws, type Edits } from "./recompute";

const pct = (n: number) => `${n.toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`;

/** An icon that opens the dropout transfers, editable one candidate at a time. `shown` is the ensemble after the edits, `base` before. */
export function TransferEditor({ base, shown, draws, edits, onOpen, onChange }: {
  base: Ensemble; shown: Ensemble; draws: Draws | null; edits: Edits; onOpen: () => void; onChange: (edits: Edits) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const candidates = Object.keys(base.transfer.rows);
  const [from, setFrom] = useState(candidates[0]);
  const total = base.provenance.paths;
  const active = edits.out.length > 0 || Object.keys(edits.rows).length > 0;
  const name = (id: string) => id === "abstention" ? "Aucun choix" : candidateName(base, id);
  const percent = (to: string) => Math.round((base.transfer.rows[from][to] ?? 0) * 100);
  // Ordered by the original shares, so rows do not move while a value is being typed.
  const receivers = [...candidates.filter(id => id !== from).sort((a, b) => percent(b) - percent(a)), "abstention"];
  const value = (to: string) => edits.rows[from]?.[to] ?? percent(to);
  const sum = receivers.reduce((all, to) => all + value(to), 0);
  const set = (to: string, next: number) => onChange({ ...edits, rows: { ...edits.rows,
    [from]: { ...(edits.rows[from] ?? Object.fromEntries(receivers.map(id => [id, percent(id)]))), [to]: Math.max(0, next) } } });
  const out = edits.out.includes(from);
  const drawn = draws?.draws.filter(draw => draw[4].some(exit => exit[0] === from)).length;
  const compare = (title: string, before: [string, number][], after: [string, number][], label: (key: string) => string) => {
    const keys = [...new Set([...after.slice(0, 4), ...before.slice(0, 4)].map(([key]) => key))];
    const share = (list: [string, number][], key: string) => pct((list.find(item => item[0] === key)?.[1] ?? 0) / total * 100);
    return <table className="compare"><thead><tr><th scope="col">{title}</th><th scope="col">Avant</th><th scope="col">Après</th></tr></thead>
      <tbody>{keys.map(key => <tr key={key}><th scope="row">{label(key)}</th><td>{share(before, key)}</td><td className={share(before, key) === share(after, key) ? "" : "is-changed"}>{share(after, key)}</td></tr>)}</tbody></table>;
  };
  const winners = (e: Ensemble): [string, number][] => e.winners.map(w => [w.candidate, w.count]);
  const duels = (e: Ensemble): [string, number][] => e.duels.map(d => [d.key, d.count]);
  const label = `Reports en cas de retrait : voir et modifier${active ? " (modifiés)" : ""}`;

  return <>
    <button type="button" className="transfer-open" aria-haspopup="dialog" aria-label={label} title={label} onClick={() => { onOpen(); dialog.current?.showModal(); }}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h9M19 7h1M4 17h1M11 17h9" /><circle cx="16" cy="7" r="3" /><circle cx="8" cy="17" r="3" /></svg>
      {active && <i />}
    </button>
    {/* A click on the dialog element itself is a click on the backdrop: its content fills it. */}
    <dialog ref={dialog} className="transfer-dialog" aria-labelledby="transfer-title" onClick={event => { if (event.target === event.currentTarget) event.currentTarget.close(); }}>
      <div className="transfer-body">
        <header><h2 id="transfer-title">Si un candidat se retire</h2><button type="button" className="transfer-close" aria-label="Fermer" onClick={() => dialog.current?.close()}>×</button></header>
        <div className="transfer-who" role="group" aria-label="Qui se retire ?">{candidates.map(id => <button type="button" key={id} aria-pressed={from === id} className={edits.out.includes(id) ? "is-out" : edits.rows[id] ? "is-edited" : ""} onClick={() => setFrom(id)}>{candidateShort(base, id)}</button>)}</div>
        <label className="transfer-toggle"><input type="checkbox" checked={out} disabled={!draws} onChange={event => onChange({ ...edits, out: event.target.checked ? [...edits.out, from] : edits.out.filter(id => id !== from) })} />
          <span>Retirer {name(from)} dès le départ<small>{!draws ? "Chargement…" : out ? "Retiré de tous les tirages." : `Sinon, ces parts ne servent que dans les ${drawn} tirages sur ${total.toLocaleString("fr-FR")} où l’abandon est tiré au sort.`}</small></span></label>
        <div className="transfer-columns">
          <section aria-label="Où vont ses voix">
            <h3>Ses voix vont à</h3>
            <ul>{receivers.map(to => <li key={to}><span>{name(to)}<i style={{ width: `${Math.min(100, value(to))}%` }} /></span>
              <input type="number" min={0} max={100} inputMode="numeric" disabled={!draws} value={value(to)} aria-label={`Part des voix de ${name(from)} vers ${to === "abstention" ? "aucun choix" : name(to)}`} onChange={event => set(to, event.target.valueAsNumber || 0)} />%</li>)}</ul>
            {sum !== 100 && edits.rows[from] && <p className="sheet-note">Total : {sum} %, ramené à 100 %.</p>}
          </section>
          <section aria-label="Résultat avant et après" aria-live="polite">
            <h3>Résultat</h3>
            {compare("Vainqueur", winners(base), winners(shown), id => candidateShort(base, id))}
            {compare("Duel", duels(base), duels(shown), key => key.split("|").map(id => candidateShort(base, id)).join(" – "))}
            <button type="button" className="transfer-reset" disabled={!active} onClick={() => onChange(noEdits)}>Revenir à l’origine</button>
            <p className="sheet-note">Les deux tours et les lignes du graphe sont recalculés ; les événements déjà tirés ne sont pas rejoués.</p>
          </section>
        </div>
      </div>
    </dialog>
  </>;
}
