"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { sitePath } from "../../lib/paths";
import { formatSignedPoints } from "../../lib/radar/pointSignalTypes";

export type PointRow = {
  id: string;
  title: string;
  tag: string;
  shortDate: string;
  pollDay: number;
  subgroup: string;
  points: number;
  low: number;
  high: number;
};

const TOP = 5;

function List({ rows: all, direction }: { rows: PointRow[]; direction: "up" | "down" }) {
  const [expanded, setExpanded] = useState(false);
  const rows = expanded ? all : all.slice(0, TOP);
  if (!rows.length) return <p className="candidate-impact-empty">Aucun effet notable dans cette direction.</p>;
  return (
    <>
      <div className="candidate-impact-list">
        {rows.map((row) => (
          <a className="candidate-impact-row" href={sitePath(`/events/${row.id}`)} key={row.id} title={row.title}>
            <time>{row.shortDate}</time>
            <span>
              {row.tag ? <small>{row.tag}</small> : null}
              <strong>{row.title}</strong>
              <small>{row.subgroup}</small>
            </span>
            <b className={direction === "up" ? "candidate-up" : "candidate-down"} title={`Intervalle de confiance à 95 % : ${formatSignedPoints(row.low)} à ${formatSignedPoints(row.high)}`}>
              {formatSignedPoints(row.points)}
            </b>
          </a>
        ))}
      </div>
      {all.length > TOP ? (
        <button type="button" className="article-more" onClick={() => setExpanded(!expanded)} aria-expanded={expanded} aria-label={expanded ? "Réduire la liste" : `Voir les ${all.length - TOP} autres événements`} title={expanded ? "Réduire" : `${all.length - TOP} autres`}>
          {expanded ? <ChevronUp size={20} /> : <><ChevronDown size={20} /><small>+{all.length - TOP}</small></>}
        </button>
      ) : null}
    </>
  );
}

export function CandidateImpacts({ rows }: { rows: PointRow[] }) {
  const [order, setOrder] = useState<"movement" | "date">("movement");
  const sort = (list: PointRow[]) => [...list].sort((a, b) =>
    order === "date" ? b.pollDay - a.pollDay : Math.abs(b.points) - Math.abs(a.points),
  );
  return (
    <>
      <div className="candidate-section-heading">
        <h2>Effets simulés des événements</h2>
        <div className="candidate-sort" role="group" aria-label="Trier les événements">
          <span>Trier par</span>
          {(["movement", "date"] as const).map((value) => (
            <button type="button" key={value} aria-pressed={order === value} onClick={() => setOrder(value)}>
              {value === "movement" ? "Mouvement" : "Date"}
            </button>
          ))}
        </div>
      </div>
      <div className="candidate-impact-columns">
        <section><h3>Gagne des intentions</h3><List rows={sort(rows.filter((row) => row.points > 0))} direction="up" /></section>
        <section><h3>Perd des intentions</h3><List rows={sort(rows.filter((row) => row.points < 0))} direction="down" /></section>
      </div>
    </>
  );
}
