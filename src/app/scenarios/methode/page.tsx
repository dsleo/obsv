import type { Metadata } from "next";
import Link from "next/link";
import katex from "katex";
import { RadarHeader } from "../../../components/radar/RadarHeader";
import { pollCandidates } from "../../../data/radarData";
import { pageMetadata } from "../../../lib/metadata";
import noise from "../../../../configs/trajectories/first-round-noise.json";
import polls from "../../../../configs/trajectories/poll-inputs-2027.json";
import eventTest from "../../../../data/trajectories/historical/event-backtest.json";
import pathTest from "../../../../data/trajectories/historical/ensemble-backtest.json";
import e2017 from "../../../data/scenario-ensemble-2017.json";
import e2022 from "../../../data/scenario-ensemble-2022.json";
import e2027 from "../../../data/scenario-ensemble-2027.json";
import late from "../../../data/scenario-late.json";
import "../../../components/radar/radar.css";
import "../../../components/trajectories/possibility-graph.css";
import "katex/dist/katex.min.css";
import "./methode.css";

export const metadata: Metadata = pageMetadata(
  "Comment la campagne est simulée",
  "Le modèle des scénarios, écrit mathématiquement, et ce que les campagnes de 2017 et 2022 ont appris.",
);

const num = (value: number, digits = 2) => value.toLocaleString("fr-FR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const pct = (share: number) => `${num(100 * share, 0)} %`;

/** A LaTeX number with the French decimal comma. */
const tn = (value: number, digits = 2) => num(value, digits).replace(",", "{,}").replace(/\s/g, "\\,");

// KaTeX runs at build time: the page ships HTML and MathML, no script.
const tex = (source: string, displayMode = false) => ({ __html: katex.renderToString(source, { displayMode }) });
const Eq = ({ children }: { children: string }) => <div className="eq" tabIndex={0} dangerouslySetInnerHTML={tex(children, true)} />;
const M = ({ children }: { children: string }) => <span dangerouslySetInnerHTML={tex(children)} />;

type Tally = { paths: number; winners: { candidate: string; count: number }[] };
/** Fields written by the daily rebuild, typed here because the JSON is replaced each day. */
const weighting = polls as unknown as {
  halfLifeDays: number; firstRound: { meanAgeDays: number };
  unmodelled: { id: string; mean: number; configurations: number }[];
};
const { sensitivity } = e2027 as unknown as { sensitivity: { withoutEvents: Tally; halfLives: (Tally & { days: number })[] } };
const startError = (year: "2017" | "2022") => (pathTest.elections[year] as unknown as { startPollErrorPoints: number }).startPollErrorPoints;

const nameOf = (id: string) => pollCandidates.find((item) => item.id === id)?.name ?? (id === "bardella" ? "Jordan Bardella" : id.split("-").map((part) => part[0].toUpperCase() + part.slice(1)).join(" "));
const frDay = (iso: string) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const frequency = (run: Tally, id: string) => (run.winners.find((item) => item.candidate === id)?.count ?? 0) / run.paths;

/** Sign agreement and average move on the candidate each past event is about, by event type. */
function byType() {
  const found: Record<string, { right: number; total: number; predicted: number; observed: number }> = {};
  for (const event of eventTest.events["2017"].concat(eventTest.events["2022"] as never)) {
    for (const subject of event.subjects) {
      const cell = (event.cells as unknown as Record<string, number[]>)[subject];
      if (!cell) continue;
      const row = (found[event.type] ??= { right: 0, total: 0, predicted: 0, observed: 0 });
      row.total += 1;
      row.right += Number(cell[0] * cell[1] > 0);
      row.predicted += cell[0];
      row.observed += cell[1];
    }
  }
  return Object.entries(found).sort((a, b) => b[1].total - a[1].total);
}

const TYPES: Record<string, string> = {
  campaign_visit: "Déplacement", campaign_interview: "Entretien", endorsement: "Ralliement", proposal: "Proposition",
  statement: "Déclaration", agreement_ratified: "Accord de parti", investigation_opened: "Enquête ouverte",
  decision_issued: "Jugement",
};

export default function SimulationMethodPage() {
  const run = e2027.provenance;
  const { error, transferFit: fit } = polls;
  const tests = pathTest.elections;
  const events = eventTest.pooled;
  const published: Tally = { paths: run.paths, winners: e2027.winners };
  const leaders = e2027.winners.slice(0, 3).map((item) => item.candidate);
  const leader = leaders[0];
  const spread = [published, ...sensitivity.halfLives].map((item) => frequency(item, leader));
  // Weeks of drift already owed on the first day: age of the average, plus the wait until the calendar starts.
  const lateWeeks = (run.pollAgeDays + (Date.parse(run.start) - Date.parse(polls.asOf)) / 864e5) / 7;

  return (
    <>
      <RadarHeader active="scenario" />
      <main className="possibility method-doc" id="contenu">
        <header className="possibility-intro">
          <p className="possibility-kicker">Méthode</p>
          <h1>Comment la campagne est simulée</h1>
          <p>Ce n’est pas une prévision. C’est un générateur de campagnes possibles : {num(run.paths, 0)} tirages indépendants, chacun allant des derniers sondages au vainqueur du second tour. Cette page donne les équations, les paramètres, leur origine et ce que les campagnes passées permettent, ou non, de vérifier.</p>
        </header>

        <section id="bref" aria-labelledby="bref-title">
          <h2 id="bref-title">En bref</h2>
          <ul>
            <li><strong>Ce qui entre.</strong> Les sondages publiés jusqu’au {frDay(polls.asOf)}, les campagnes de 2017 et 2022, et les réactions de 200 profils synthétiques à des événements inventés.</li>
            <li><strong>Ce qui sort.</strong> {num(run.paths, 0)} campagnes fictives, chacune avec un second tour et un vainqueur. {nameOf(leader)} gagne dans {pct(frequency(published, leader))} d’entre elles. Ce chiffre décrit le modèle, pas ses chances réelles.</li>
            <li><strong>Ce qui pèse.</strong> Surtout le niveau des sondages au départ, puis la dérive de l’opinion et l’erreur des sondages. La variance ajoutée par les événements vaut environ {pct(run.eventVarianceShareOfDrift)} de celle de la dérive, mais ils ne s’annulent pas en moyenne (§ 9). Sans eux, {nameOf(leader)} gagne dans {pct(frequency(sensitivity.withoutEvents, leader))} des campagnes.</li>
            <li><strong>Ce qu’on ignore.</strong> Si le modèle prévoit bien : deux élections passées ne suffisent pas à le dire. Le résultat dépend aussi de nos choix. Selon le poids donné aux sondages récents, {nameOf(leader)} gagne dans {pct(Math.min(...spread))} à {pct(Math.max(...spread))} des campagnes.</li>
          </ul>
        </section>

        <nav aria-label="Sommaire">
          <ol>
            {["Vue d’ensemble", "Point de départ", "Calendrier des événements", "Effet d’un événement", "Retraits et remplacements", "Incertitude du premier tour", "Second tour", "Ce que les campagnes passées ont appris", "Limites"].map((title, index) => (
              <li key={title}><a href={`#s${index + 1}`}>{title}</a></li>
            ))}
          </ol>
        </nav>

        <section id="s1">
          <h2>1. Vue d’ensemble</h2>
          <p>L’état de la campagne à la semaine <M>{String.raw`t`}</M> est un vecteur de parts des inscrits sur les candidats, l’abstention et « autres » :</p>
          <Eq>{String.raw`s_t\in\Delta^{K+1},\qquad \sum_{k} s_{t,k}=1`}</Eq>
          <p>Un tirage enchaîne : une composition du bulletin, un calendrier aléatoire d’événements, leurs effets appliqués un par un à cinq tranches d’âge, puis une dérive d’opinion et une erreur de sondage, et enfin un duel. Toute probabilité affichée est une fréquence sur les tirages, par exemple :</p>
          <Eq>{String.raw`\Pr(c \text{ l’emporte})\approx\frac1N\sum_{n=1}^{N}\mathbf 1\{\text{vainqueur}_n=c\},\qquad N=${tn(run.paths, 0)}`}</Eq>
          <p>Aucun modèle de langage n’est appelé pendant la simulation : toutes les réactions sont calculées à l’avance, avec le modèle <code>gpt-6-luna</code>. L’écart d’échantillonnage est au plus d’environ 1,1 point (écart-type d’une fréquence sur {num(run.paths, 0)} tirages) ; une seconde série de 1 000 graines sert de contrôle (écart maximal observé sur un vainqueur : {num(100 * e2027.validation.maxWinnerFrequencyDifference, 1)} points). Cet écart ne mesure que le hasard des tirages, pas les erreurs du modèle.</p>
        </section>

        <section id="s2">
          <h2>2. Point de départ</h2>
          <p><strong>Sondages.</strong> Chaque sondage est ramené à 100 % des intentions exprimées. Un sondage <M>{String.raw`r`}</M> vieux de <M>{String.raw`a_r`}</M> jours pèse deux fois moins tous les <M>{String.raw`h`}</M> jours. La moyenne est faite dans chaque institut <M>{String.raw`i`}</M>, puis entre instituts ; un institut pèse autant que son sondage le plus récent (fenêtre de 45 jours, sondages au {frDay(polls.asOf)}) :</p>
          <Eq>{String.raw`w_r=2^{-a_r/h},\qquad W_i=\max_{r\in i}w_r`}</Eq>
          <Eq>{String.raw`p_c=\frac{1}{\sum_i W_i}\sum_i W_i\,\frac{\sum_{r\in i}w_r\,p_{c,r}}{\sum_{r\in i}w_r}`}</Eq>
          <p>La demi-vie <M>{String.raw`h=${tn(weighting.halfLifeDays, 0)}`}</M> jours est un compromis. Sur les sondages de 2017 et 2022, plus la demi-vie est courte, mieux la moyenne annonce les sondages suivants ; 3 jours faisait un peu mieux que 7. Mais chaque bulletin de 2027 a peu de sondages, et une demi-vie trop courte n’en garderait qu’un ou deux. Les sondages retenus ont en moyenne {num(weighting.firstRound.meanAgeDays, 0)} jours ; ce retard est compté dans l’incertitude (§ 6). Les duels suivent la même règle, sur 106 jours.</p>
          <p>Ce choix change le résultat. Fréquence de victoire selon la demi-vie, et sans événement :</p>
          <div className="method-table"><table>
            <thead><tr><th>Variante</th><th>Tirages</th>{leaders.map((id) => <th key={id}>{nameOf(id)}</th>)}</tr></thead>
            <tbody>
              {([[`Publiée (${num(weighting.halfLifeDays, 0)} jours)`, published], ...sensitivity.halfLives.filter((item) => item.days !== weighting.halfLifeDays).map((item) => [`Demi-vie de ${num(item.days, 0)} jours`, item] as const), ["Sans aucun événement", sensitivity.withoutEvents]] as const).map(([label, item]) => (
                <tr key={label}><th>{label}</th><td>{num(item.paths, 0)}</td>{leaders.map((id) => <td key={id}>{pct(frequency(item, id))}</td>)}</tr>
              ))}
            </tbody>
          </table></div>
          <p><strong>Bulletins.</strong> Les instituts ne s’accordent pas sur la présence d’Attal, Philippe, Retailleau et Lisnard. Chaque combinaison testée au moins 4 fois par 2 instituts forme un bulletin avec ses propres moyennes ({e2027.lineups.length} bulletins, à poids égaux : c’est un choix). L’abstention et « autres » sont des hypothèses fixes.</p>
          {weighting.unmodelled.length > 0 && <p><strong>Absents du modèle.</strong> Des sondages testent aussi {weighting.unmodelled.map((item) => `${nameOf(item.id)} (${num(100 * item.mean, 1)} %, ${item.configurations} test${item.configurations > 1 ? "s" : ""})`).join(", ")}. Le modèle ne les simule pas ; les parts des autres sont ramenées à 100 %.</p>}
          {Object.keys(run.withdrawn).length > 0 && <p><strong>Retraits déjà déclarés.</strong> {Object.entries(run.withdrawn).map(([id, day]) => `${nameOf(id)} (${frDay(day)})`).join(", ")} : retrait saisi à la main. Les voix sont réparties selon la règle du § 5.</p>}
          <p><strong>Panel.</strong> 200 profils synthétiques, tirés dans un index de 115 011 profils et pondérés par âge × sexe × région (INSEE 2022), sont regroupés en 5 tranches d’âge. Le tableau tranche × choix est ajusté par calage itératif (<em>raking</em>) pour respecter à la fois le poids <M>{String.raw`w_b`}</M> de chaque tranche et les parts du bulletin :</p>
          <Eq>{String.raw`\sum_b w_b\,s_{b,c}=s_c,\qquad \sum_c s_{b,c}=1`}</Eq>
        </section>

        <section id="s3">
          <h2>3. Calendrier des événements</h2>
          <p>La campagne compte {run.weeks} semaines à partir du {new Date(run.start).toLocaleDateString("fr-FR")}. Deux flux d’événements (actions de campagne ; contexte et justice) suivent le même modèle. Pour chaque tirage, un rythme et une répartition des types sont d’abord tirés de leur loi a posteriori, ajustée sur 20 semaines de 2017 :</p>
          <Eq>{String.raw`\lambda\sim\mathrm{Gamma}\!\left(n+\tfrac12,\;20\right),\qquad \theta\sim\mathrm{Dirichlet}(n_1+\alpha,\dots,n_m+\alpha)`}</Eq>
          <p>puis, chaque semaine, un nombre d’événements et leurs types :</p>
          <Eq>{String.raw`N_t\sim\mathrm{Poisson}(\lambda),\qquad \mathrm{type}_{t,e}\sim\mathrm{Cat}(\theta)`}</Eq>
          <div className="method-table"><table>
            <thead><tr><th>Flux</th><th>n observés en 2017</th><th>Moyenne par semaine</th><th>α</th></tr></thead>
            <tbody>
              <tr><th>Actions de campagne (13 types)</th><td>20</td><td>≈ 1,0</td><td>5</td></tr>
              <tr><th>Contexte et justice (6 types)</th><td>27</td><td>≈ 1,4</td><td>2</td></tr>
            </tbody>
          </table></div>
          <p>Les types qui touchent aux candidatures (retrait, primaire) ne sont pas tirés ici, leur place reste vide : les retraits suivent leur propre règle (§ 5).</p>
          <p>Le candidat qui agit est tiré avec un poids croissant avec sa part de départ <M>{String.raw`s_c`}</M>, <M>{String.raw`K`}</M> étant le nombre d’options :</p>
          <Eq>{String.raw`\pi_c\;\propto\;\tfrac12+\tfrac12\,K\,s_c`}</Eq>
          <p>Quatre débats sont fixés au calendrier, à des dates supposées. Six candidats au plus y participent, tirés au hasard. Chaque événement reçoit une intensité : nulle 5 %, ordinaire 75 %, forte 17 %, extrême 3 %. Les événements de contexte sans candidat sont plafonnés à 55 % du total. Une affaire ouverte avance ensuite d’étape en étape (enquête, mise en examen, jugement, appel) avec des probabilités hebdomadaires tirées d’une seule affaire, celle de François Fillon en 2017. Un cas unique ne dit rien d’un rythme habituel. La probabilité d’appel (30 %) est une hypothèse. Un candidat n’a qu’une affaire par campagne. Des délais minimaux sont supposés : 2 semaines avant l’enquête, 3 avant la mise en examen, 12 entre l’ouverture et un jugement, 1 avant un appel. Faire appel ne fait ni gagner ni perdre de voix. Ces affaires sont inventées : le modèle tire au sort un candidat, mais le site n’en nomme aucun.</p>
        </section>

        <section id="s4">
          <h2>4. Effet d’un événement</h2>
          <h3>Ce que les profils ont répondu</h3>
          <p>Avant toute simulation, chacun des 200 profils, joué par le modèle de langage <code>gpt-6-luna</code>, a réagi à chaque événement, avec le nom du candidat et un texte différent par intensité (603 cellules). La réponse est un seul transfert : une fraction <M>{String.raw`f_p`}</M> de la part d’un choix <M>{String.raw`i`}</M> passe vers un choix <M>{String.raw`j`}</M>. Trois événements neutres (météo, timbre, horaires de mairie) mesurent la dérive propre du modèle.</p>
          <h3>Des profils aux tranches d’âge</h3>
          <p>Pour l’événement <M>{String.raw`e`}</M> et la tranche <M>{String.raw`b`}</M>, la matrice de transfert est la fraction nette des électeurs de <M>{String.raw`i`}</M> qui passent à <M>{String.raw`j`}</M>, moins la moyenne des contrôles neutres :</p>
          <Eq>{String.raw`M_{b,e}(i\to j)=\frac{\sum_{p\in b,\;i\to j} w_p\, s_{p,i}\, f_p\,\rho_p}{\sum_{p\in b} w_p\, s_{p,i}}\;-\;\bar M^{\text{neutre}}_{b}(i\to j)`}</Eq>
          <p>La portée <M>{String.raw`\rho_p`}</M> vaut 1 si le profil appartient à un public que l’événement concerne (proposé par un modèle à partir de l’âge, du sexe, du diplôme, du métier, du ménage et de la densité), et {num(e2027.publics.outsideReach, 1)} sinon. Ce {num(e2027.publics.outsideReach, 1)} est une hypothèse.</p>
          <p><strong>Monotonie.</strong> Une version plus forte d’un même événement ne doit pas déplacer moins de voix. Avec <M>{String.raw`v_\ell`}</M> la variation totale de l’intensité <M>{String.raw`\ell`}</M>, on prend la régression isotone, puis on met les matrices à l’échelle ({num(run.monotonicAdjustments, 0)} cellules tranche × événement ajustées) :</p>
          <Eq>{String.raw`\hat u=\arg\min_{u}\sum_{\ell}(u_\ell-v_\ell)^2\quad\text{sous}\quad u_{\text{ord}}\le u_{\text{fort}}\le u_{\text{ext}}`}</Eq>
          <h3>Application à l’état courant</h3>
          <p>Seuls les candidats présents reçoivent ou perdent des voix. Avec <M>{String.raw`\mathbf e_i`}</M> le vecteur unité du choix <M>{String.raw`i`}</M> :</p>
          <Eq>{String.raw`s'_b=\Pi\Big[s_b+\sum_{i,j}M_{b,e}(i\to j)\,s_{b,i}\,(\mathbf e_j-\mathbf e_i)\Big]`}</Eq>
          <Eq>{String.raw`s_b\leftarrow(1-g)\,s_b+g\,s'_b,\qquad g=${tn(run.impactGain)}`}</Eq>
          <p><M>{String.raw`\Pi`}</M> met les valeurs négatives à zéro et renormalise sans toucher à « autres ». Le <strong>gain</strong> <M>{String.raw`g`}</M> est le seul paramètre de taille ajusté sur les campagnes passées (§ 8). Les effets ne s’estompent pas avec le temps : les données de 2022 ne permettent pas de le tester.</p>
          <p><strong>Actualités répétées.</strong> Les événements de contexte (insécurité, crise institutionnelle, mouvement social, économie, justice) reviennent plusieurs fois par campagne. Chacun compte encore, mais moins que le précédent : le <M>{String.raw`k`}</M>-ième d’un même type est multiplié par <M>{String.raw`g/\sqrt{k}`}</M> au lieu de <M>{String.raw`g`}</M>, soit environ 71 % pour le deuxième et 50 % pour le quatrième. C’est une hypothèse : aucune donnée ne fixe cette force.</p>
          <p><strong>Deux tirages au sort assumés.</strong> Une proposition ou une déclaration est mal reçue une fois sur deux, et le gagnant et le perdant d’un débat sont choisis au hasard. Rien dans le modèle ne prédit ces deux choses.</p>
        </section>

        <section id="s5">
          <h2>5. Retraits et remplacements</h2>
          <p>Sur une campagne entière, la probabilité de retrait dépend de la part parmi les candidats : 0,2 % au-dessus de 10 %, 2 % entre 5 et 10 %, 8 % en dessous. Ces valeurs sont un jugement. Elles sont ramenées aux {run.weeks} semaines restantes par <M>{String.raw`1-(1-q)^{T/17}`}</M>. Au plus deux retraits ; Bardella peut remplacer Le Pen (3 %).</p>
          <p>Les voix du candidat <M>{String.raw`c`}</M> qui part vont aux candidats restants selon leur taille et leur proximité sur un axe gauche-droite <M>{String.raw`x`}</M> ; une fraction <M>{String.raw`a`}</M> part à l’abstention :</p>
          <Eq>{String.raw`R_{c\to j}=(1-a)\,\frac{s_j\,e^{-|x_j-x_c|/\mu}}{\sum_k s_k\,e^{-|x_k-x_c|/\mu}}`}</Eq>
          <p><M>{String.raw`\mu=${tn(e2027.transfer.scale)}`}</M> et <M>{String.raw`a=${tn(100 * e2027.transfer.nonExpressed, 1)}\,\%`}</M>, ajustés sur les seconds choix Ipsos/Cevipof de mars 2022 : écart moyen de {num(100 * e2027.transfer.meanGap, 1)} points par case, contre {num(100 * e2027.transfer.meanGapProportional, 1)} si l’on ignore la position politique (ajustement et mesure sur le même tableau).</p>
        </section>

        <section id="s6">
          <h2>6. Incertitude du premier tour</h2>
          <p>Aux événements s’ajoute une marche aléatoire sur le logarithme des parts entre candidats, plus une erreur finale. La volatilité dépend de la taille :</p>
          <Eq>{String.raw`\begin{aligned} y_{c,t}&=y_{c,t-1}+\sigma(s_{c,t})\,V_c\,z_{c,t}\\ \sigma(s)&=A\,\max(s,\,0{,}005)^{-\beta}\end{aligned}`}</Eq>
          <Eq>{String.raw`\begin{aligned} s_{c,t}&\propto s^{\text{évén.}}_{c,t}\,e^{y_{c,t}}\\ z_{c,t}&\sim\mathcal N(0,1),\qquad V_c^2=\frac{\nu-2}{\chi^2_\nu}\end{aligned}`}</Eq>
          <p><M>{String.raw`V_c`}</M> est tiré une fois par candidat et par campagne : il donne des queues de Student, donc des percées ou des effondrements durables. Paramètres estimés par maximum de vraisemblance sur les sondages de 2017 et 2022 :</p>
          <div className="method-table"><table>
            <thead><tr><th>Terme</th><th>A</th><th>β</th><th>ν</th><th>Observations</th></tr></thead>
            <tbody>
              {([["Dérive (par semaine)", noise.pooled.drift], ["Erreur finale (une fois)", noise.pooled.finalError]] as const).map(([label, block]) => (
                <tr key={label}><th>{label}</th><td>{num(block.scale, 3)}</td><td>{num(block.exponent)}</td><td>{block.df}</td><td>{block.observations}</td></tr>
              ))}
            </tbody>
          </table></div>
          <p><strong>Des sondages déjà anciens.</strong> La dérive part de la date moyenne des sondages, pas du premier jour simulé. Avant la première semaine, on ajoute donc une dérive de <M>{String.raw`D`}</M> semaines, où <M>{String.raw`\bar a`}</M> est l’âge moyen des sondages et <M>{String.raw`d`}</M> le nombre de jours entre le dernier sondage et le début du calendrier. Chaque bulletin a son propre <M>{String.raw`\bar a`}</M> ; en moyenne :</p>
          <Eq>{String.raw`D=\frac{\bar a+d}{7}=${tn(lateWeeks, 1)}`}</Eq>
          <p><strong>Ne pas compter deux fois.</strong> La dérive historique contient déjà l’effet des événements. Sur 400 tirages à part, simulés avec et sans événements, on mesure la variance <M>{String.raw`R`}</M> qu’ils ajoutent, rapportée à celle de la dérive, et on réduit celle-ci (sauf la dérive initiale <M>{String.raw`D`}</M>, qui précède les événements simulés) :</p>
          <Eq>{String.raw`A\leftarrow A\sqrt{1-R},\qquad R=${tn(run.eventVarianceShareOfDrift, 3)}`}</Eq>
          <p>Les événements n’expliquent donc qu’environ {pct(run.eventVarianceShareOfDrift)} de la variance hebdomadaire : l’essentiel de la dispersion vient de la dérive. De même, la mobilisation moyenne produite par les événements est retirée de l’abstention, hypothèse qui vaut déjà pour le jour du vote.</p>
        </section>

        <section id="s7">
          <h2>7. Second tour</h2>
          <p>Les deux premiers se qualifient. Un candidat éliminé <M>{String.raw`c`}</M> vote pour <M>{String.raw`a`}</M> plutôt que <M>{String.raw`b`}</M> avec une probabilité logistique de la différence des distances, plus un choc <M>{String.raw`\eta`}</M> (consignes, débat, dernière semaine ; écarts-types 0,20 ; 0,25 ; 0,15) :</p>
          <Eq>{String.raw`q_c=\Lambda\!\left(\frac{|x_c-x_b|-|x_c-x_a|}{\delta}+\eta\right),\qquad \Lambda(u)=\frac{1}{1+e^{-u}}`}</Eq>
          <Eq>{String.raw`W_a=0{,}90\,s_a+0{,}05\,s_b+\tau\sum_{c\neq a,b}s_c\,q_c`}</Eq>
          <p>Positions <M>x</M> supposées, de la gauche à la droite : {Object.entries(e2027.runoffAssumptions.candidatePositions).filter(([id]) => (e2027.baselineShares as Record<string, number>)[id] > 0).sort((a, b) => a[1] - b[1]).map(([id, value]) => `${pollCandidates.find((item) => item.id === id)?.name ?? id} ${num(value)}`).join(" · ")}.</p>
          <p><M>{String.raw`\delta=${tn(fit.distanceScale)}`}</M> et la participation des éliminés <M>{String.raw`\tau=${tn(fit.eliminatedTurnout)}`}</M> sont ajustés sur les {fit.pairs} duels sondés. Pour un duel sondé, le sondage donne le niveau et le modèle seulement le mouvement (sa part <M>{String.raw`m_{\text{fin}}`}</M>, choc <M>{String.raw`\eta`}</M> compris, contre celle du départ), en logit :</p>
          <Eq>{String.raw`\begin{aligned}\operatorname{logit}\pi_a={}&\operatorname{logit}\pi_{\text{sondage}}\\&+\big(\operatorname{logit}m_{\text{fin}}-\operatorname{logit}m_{\text{départ}}\big)+\varepsilon\end{aligned}`}</Eq>
          <Eq>{String.raw`\varepsilon\sim\mathcal N\!\left(0,\;\sigma_{\text{duel}}^2+(T+a_{\text{duel}})\,\sigma_{\text{hebdo}}^2\right)`}</Eq>
          <p><M>{String.raw`T`}</M> est le nombre de semaines simulées et <M>{String.raw`a_{\text{duel}}`}</M> l’âge moyen, en semaines, des sondages de ce duel (zéro s’il n’est pas sondé). <M>{String.raw`\sigma_{\text{duel}}=${tn(error.duelLogitSd, 3)}`}</M> (erreur la veille du vote en 2017 et 2022, donc deux points seulement), <M>{String.raw`\sigma_{\text{hebdo}}=${tn(error.duelWeeklyLogitSd, 3)}`}</M> (mouvement des duels 2027 jusqu’ici). Pour un duel jamais sondé, dont tous ceux de Bardella, on garde la part du modèle avec <M>{String.raw`\sigma=${tn(error.unpolledLogitSd, 3)}`}</M> à la place de <M>{String.raw`\sigma_{\text{duel}}`}</M>.</p>
          <p><strong>Un biais possible.</strong> Les deux fois, les sondages ont sous-estimé Emmanuel Macron face à Marine Le Pen : {error.duelBasis.map((row) => `${num(100 * row.estimate, 1)} % annoncés et ${num(100 * row.result, 1)} % obtenus en ${row.year}`).join(", ")}. Le modèle suppose pourtant une erreur sans direction. Deux cas ne permettent pas de corriger ce biais, mais ils invitent à lire avec prudence les victoires de Marine Le Pen.</p>
        </section>

        <section id="s8">
          <h2>8. Ce que les campagnes passées ont appris</h2>
          <h3>Ce qui en est tiré</h3>
          <div className="method-table"><table>
            <thead><tr><th>Paramètre</th><th>Statut</th><th>Source</th><th>Solidité</th></tr></thead>
            <tbody>
              {[
                ["Rythme et types d’événements", "Mesuré", "47 événements annotés, 2017", "Recensement incomplet"],
                ["Étapes d’une affaire judiciaire", "Mesuré", "Affaire Fillon, 2017", "Un seul cas"],
                ["Erreur sur un duel", "Mesuré", "2017 et 2022", "Deux points"],
                ["Poids des sondages récents (demi-vie)", "Ajusté", "Sondages de 2017 et 2022", "Deux élections"],
                ["Dérive et erreur de sondage", "Ajusté", "2017 et 2022", "Deux élections"],
                ["Taille des effets (gain)", "Ajusté", `${events.events} événements, 2017 et 2022`, "Intervalle large"],
                ["Reports après un retrait", "Ajusté", "Ipsos/Cevipof, 2022", "Un seul tableau"],
                ["Reports au second tour (δ, τ)", "Ajusté", `${fit.pairs} duels sondés, 2027`, "Dépend des positions supposées"],
                ["Positions gauche-droite", "Supposé", "Jugement", "Non testé"],
                ["Annonces mal reçues (50 %)", "Supposé", "Jugement", "« Jamais » est exclu, le reste non"],
                [`Réaction hors des publics visés (${num(e2027.publics.outsideReach, 1)})`, "Supposé", "Jugement", "Non testable ici"],
                ["Probabilités de retrait", "Supposé", "Jadot 2017, Taubira 2022", "Jugement"],
                ["Bardella remplace Le Pen (3 %)", "Supposé", "Jugement", "Non testé"],
                ["Intensités, débats, délais judiciaires", "Supposé", "Jugement", "Non testé"],
              ].map(([label, ...cells]) => <tr key={label}><th>{label}</th>{cells.map((cell, index) => <td key={index}>{cell}</td>)}</tr>)}
            </tbody>
          </table></div>

          <h3>Test 1 : simuler 2017 et 2022 sans événements</h3>
          <p>Départ {tests["2017"].weeks} semaines avant le premier tour pour 2017, {tests["2022"].weeks} pour 2022, avec seulement retraits, dérive et erreur. Les sondages de départ sont pondérés comme en 2027. Au premier tour, chaque élection utilise le bruit estimé sur l’autre. L’erreur du second tour vient, elle, des deux élections : la probabilité du vainqueur n’est donc pas un test indépendant. Le bulletin, les positions politiques et la demi-vie sont fixés en connaissant la suite.</p>
          <div className="method-table"><table>
            <thead><tr><th></th><th>2017</th><th>2022</th></tr></thead>
            <tbody>
              <tr><th>Résultats dans l’intervalle à 50 %</th><td>{tests["2017"].inside50} / {tests["2017"].candidates}</td><td>{tests["2022"].inside50} / {tests["2022"].candidates}</td></tr>
              <tr><th>Résultats dans l’intervalle à 90 %</th><td>{tests["2017"].inside90} / {tests["2017"].candidates}</td><td>{tests["2022"].inside90} / {tests["2022"].candidates}</td></tr>
              <tr><th>Probabilité du vrai duel</th><td>{pct(tests["2017"].probabilityActualFinalists)}</td><td>{pct(tests["2022"].probabilityActualFinalists)}</td></tr>
              <tr><th>Probabilité du vrai vainqueur</th><td>{pct(tests["2017"].probabilityActualWinner)}</td><td>{pct(tests["2022"].probabilityActualWinner)}</td></tr>
              <tr><th>CRPS moyen, points (bas = mieux)</th><td>{num(tests["2017"].meanCrpsPoints)}</td><td>{num(tests["2022"].meanCrpsPoints)}</td></tr>
              <tr><th>Erreur si l’on répète les sondages de départ, points</th><td>{num(startError("2017"))}</td><td>{num(startError("2022"))}</td></tr>
            </tbody>
          </table></div>
          <p>Le CRPS compare toute la distribution simulée <M>{String.raw`F`}</M> au résultat <M>{String.raw`y`}</M> :</p>
          <Eq>{String.raw`\mathrm{CRPS}(F,y)=\mathbb E\,|X-y|-\tfrac12\,\mathbb E\,|X-X'|`}</Eq>
          <p>Pour une prévision sans incertitude, le CRPS est la simple erreur absolue : les deux dernières lignes se comparent donc. Mais répéter les sondages est un adversaire faible. Faire mieux que lui ne prouve pas que le modèle prévoit bien.</p>

          <h3>Test 2 : les événements bougent-ils comme les sondages ?</h3>
          <p>Les noms sont retirés des cellules : pour chaque type d’événement, on garde ce qui passe entre le candidat concerné et l’abstention ou des rivaux proches, moyens ou lointains. La prédiction <M>{String.raw`h_k`}</M> est comparée à la variation <M>{String.raw`o_k`}</M> des sondages d’un même institut autour de {events.events} événements. Le gain minimise l’erreur quadratique :</p>
          <Eq>{String.raw`\hat g=\frac{\sum_k h_k\,o_k}{\sum_k h_k^2}=${tn(events.fittedGain)}`}</Eq>
          <p>Intervalle à 90 % par rééchantillonnage des événements : {num(events.gainBootstrap90[0])} à {num(events.gainBootstrap90[1])}. Ajusté séparément : {num(eventTest.elections["2017"].fittedGain)} (2017) et {num(eventTest.elections["2022"].fittedGain)} (2022). Corrélation entre prévu et observé : {num(events.pearson)}. Erreur quadratique moyenne : {num(events.mse.noEventEffect, 3)} sans aucun effet, {num(events.mse.gainFittedLeaveOneEventOut, 3)} avec effets (en laissant chaque événement de côté), soit environ {pct(1 - events.mse.gainFittedLeaveOneEventOut / events.mse.noEventEffect)} de mieux. L’effet moyen prévu, avant gain, est de {num(events.meanAbsPredicted)} point, le mouvement moyen observé de {num(events.meanAbsObserved)} point.</p>
          <div className="method-table"><table>
            <thead><tr><th>Type</th><th>Bon signe</th><th>Prévu (avant gain), points</th><th>Observé, points</th></tr></thead>
            <tbody>
              {byType().map(([type, found]) => (
                <tr key={type}><th>{TYPES[type] ?? type}</th><td>{found.right} / {found.total}</td><td>{num(found.predicted / found.total)}</td><td>{num(found.observed / found.total)}</td></tr>
              ))}
            </tbody>
          </table></div>

          <p><strong>Est-ce du hasard ?</strong> Probablement pas entièrement. En redistribuant au hasard les événements entre les dates, 1 000 fois, on n’obtient un gain aussi grand que dans 0,3 % des cas. Ce calcul a été fait après l’ajout des annonces mal reçues, lui-même décidé en voyant ces données.</p>
          <p><strong>Les profils synthétiques sont-ils utiles ?</strong> Ce n’est pas démontré. Une règle simple, où le candidat concerné gagne ou perd toujours la même quantité, donne une erreur de 0,631, contre {num(events.mse.gainFittedLeaveOneEventOut, 3)} avec les profils et {num(events.mse.noEventEffect, 3)} sans effet. Les profils font mieux dans 89 % des rééchantillonnages : c’est encourageant, pas concluant.</p>

          <h3>Ce que cela a changé dans le modèle</h3>
          <ul>
            <li><strong>Les annonces peuvent déplaire.</strong> La première version traitait toute proposition et déclaration comme une bonne nouvelle : 1 signe juste sur 13. Les versions mal reçues ont été ajoutées <em>après</em> ce constat ; l’amélioration est donc en partie ajustée sur ces mêmes événements. La part de mauvaise réception (50 %) reste une hypothèse : les données excluent surtout « jamais ».</li>
            <li><strong>Les effets bruts sont trop grands.</strong> Un premier générateur, testé sur 39 événements de 2022, donnait un gain de 0,51, une corrélation de 0,24 et le bon signe 32 fois sur 51 ; 23 fois sur 27 quand l’effet prévu dépassait un demi-point. Ses contrôles neutres ne bougeaient pas plus de 0,01 point.</li>
            <li><strong>Cibler des publics n’a pas amélioré l’ajustement</strong> (corrélation 0,16 avant et après). Le gain est passé de 0,42 à 0,65 parce que les profils hors cible ne réagissent plus qu’à moitié.</li>
            <li><strong>L’effacement des effets n’est pas identifiable.</strong> En 2022 les événements se suivent tous les deux ou trois jours ; aucun décalage propre ne peut être estimé.</li>
            <li><strong>Le test 1 ne départage pas les versions du modèle.</strong> Un ancien générateur obtenait 1,76 et 2,93 de CRPS, l’actuel {num(tests["2017"].meanCrpsPoints)} et {num(tests["2022"].meanCrpsPoints)}. Deux élections ne suffisent pas pour interpréter de petits écarts.</li>
          </ul>

          <h3>Rejouer 2017 et 2022 avec événements</h3>
          <p>La même expérience, avec la règle sans noms, est visible dans les <Link href="/scenarios/trajectoires">trajectoires</Link>. Elle n’est <em>pas</em> un test indépendant, le gain ayant été ajusté sur ces années. La <Link href="/scenarios/?annee=2017">page des résultats</Link> montre aussi un second départ, {late["2017"].weeks} semaines avant le premier tour ; le tableau ci-dessous garde le premier.</p>
          <div className="method-table"><table>
            <thead><tr><th>Élection</th><th>Vainqueur réel</th><th>Sa fréquence</th><th>Vainqueur le plus fréquent</th></tr></thead>
            <tbody>
              {([["2017", e2017], ["2022", e2022]] as const).map(([year, run]) => (
                <tr key={year}>
                  <th>{year}</th><td>{(run.names as Record<string, string>)[run.observed.winner]}</td>
                  <td>{pct((run.winners.find((item) => item.candidate === run.observed.winner)?.count ?? 0) / run.provenance.paths)}</td>
                  <td>{(run.names as Record<string, string>)[run.winners[0].candidate]} ({pct(run.winners[0].count / run.provenance.paths)})</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </section>

        <section id="s9">
          <h2>9. Limites</h2>
          <ul>
            <li><strong>Les événements simulés ne sont pas neutres.</strong> Mesuré le 24 décembre 2026 sur 280 campagnes : au premier tour, ils coûtent en moyenne 1,3 point à David Lisnard et 0,9 à Édouard Philippe, et en apportent 0,4 à Marine Le Pen. Ce penchant vient des réactions des profils synthétiques. Aucune donnée passée ne permet de le confirmer. Le tableau du § 2 montre le résultat sans événement.</li>
            <li>Aucune précision prédictive n’est démontrée. Deux élections ne repèrent que les échecs grossiers.</li>
            <li>Les réactions viennent d’un modèle de langage, pas d’électeurs. Entraîné après 2022, il connaît l’issue de cette campagne.</li>
            <li>Les sondages passés mêlent toutes les causes : le test 2 ne mesure pas un effet causal. Les événements de 2022 ont été classés à la main à partir de leurs titres.</li>
            <li>Une tendance récente dans les sondages n’est pas prolongée : le modèle part de leur moyenne pondérée.</li>
            <li>Pas d’élan propre ni de corrélation entre candidats d’un même bloc.</li>
            <li>Le contenu des annonces n’est pas généré ; leur réception et l’issue des débats sont tirées au sort.</li>
            <li>Un petit candidat gagne presque autant de points qu’un grand après un événement favorable, alors que les pertes croissent avec la taille.</li>
          </ul>
          <p className="rounds-navigation"><Link href="/scenarios">Voir les résultats →</Link><Link href="/scenarios/trajectoires">Explorer les trajectoires →</Link></p>
        </section>
      </main>
    </>
  );
}
