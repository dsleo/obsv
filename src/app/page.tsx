import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { RadarHeader } from "../components/radar/RadarHeader";
import { ImpactHome } from "../components/radar/ImpactHome";
import { publishedEvents } from "../lib/radar/publishedEvents";
import { pointSignalsForEvent } from "../lib/radar/pointSignals";
import "../components/radar/radar.css";

export default function Page() {
  const events = publishedEvents.flatMap((event) => {
    const signals = pointSignalsForEvent(event.id);
    if (!signals.length) return [];
    return [{
      id: event.id,
      title: event.title,
      shortDate: event.shortDate,
      isoDate: event.isoDate,
      pollDay: event.pollDay,
      signals,
    }];
  }).sort((a, b) => a.pollDay - b.pollDay || a.id.localeCompare(b.id));
  return (
    <main className="radar-page" id="contenu">
      <RadarHeader active="home" />
      <ImpactHome events={events} />
      <section className="impact impact-go" aria-label="Explorer le radar des sondages">
        <Link className="impact-cta" href="/radar">
          Suivre la campagne <ArrowRight size={20} aria-hidden="true" />
        </Link>
      </section>
    </main>
  );
}
