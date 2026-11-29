import { radarEvents } from "../../data/radarData";
import { loadAnalysis } from "./loadAnalysis";
import { pointSignalsForEvent } from "./pointSignals";

/** Events that get a page (/events/[id]): a valid published analysis and at least one simulated effect retained under
 * docs/rank-signal-rules.md v3. Link to these, never to radarEvents. */
export const publishedEvents = radarEvents.filter((event) => loadAnalysis(event.id) && pointSignalsForEvent(event.id).length > 0);
