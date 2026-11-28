import { SignalRadar } from "../../components/radar/SignalRadar";
import { publishedEvents } from "../../lib/radar/publishedEvents";
import { pointSignalsForEvent } from "../../lib/radar/pointSignals";
import { pageMetadata } from "../../lib/metadata";

export const metadata = pageMetadata("Le radar", "Sondages de la présidentielle et effets simulés des événements.");

export default function RadarPage() {
  const effects = Object.fromEntries(publishedEvents.flatMap((event) => {
    const signal = pointSignalsForEvent(event.id)[0];
    return signal ? [[event.id, signal]] : [];
  }));
  const eventIds = Object.keys(effects);
  return <SignalRadar linkableIds={eventIds} effects={effects} />;
}
