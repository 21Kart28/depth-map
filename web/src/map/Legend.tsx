import type { ReactNode } from "react";
import { day } from "../kinds";
import { MarkShape } from "./Mark";
import type { Arrangement } from "./Sheet";

type Props = {
  // the last session, where answers after it are on the map
  since: string | null;
  // the client's, for a reader
  name: string | null;
  arrangement: Arrangement;
  // one branch under the other, as on a phone
  isList: boolean;
  // the fewest answers two themes share for a line on the map at rest, and null where there is none
  least: number | null;
};

const MEANING = "Bigger: more answers. Neither means more serious.";
const LINE =
  "A line with 3: three answers mention both. It does not say that one leads to the other. Often the question had already asked about one of them.";

export function Legend({ since, name, arrangement, isList, least }: Props) {
  const isSheet = arrangement !== "time";
  return (
    <div className="map-legend">
      {arrangement === "themes" && (
        <p className="note">
          {isList
            ? "Further left: came up again. Further right: once or twice."
            : "In the shaded area: came up again. Outside it: once or twice."}{" "}
          {MEANING}
        </p>
      )}
      {arrangement === "themes" && least && <p className="note">{LINE}</p>}
      {arrangement === "marks" && (
        <p className="note">
          Placed by {name ? `${name}'s` : "your"} own marks. Most answers have none. A theme goes to a
          side when more than half of its answers are marked that way.
          {name && " Clients cannot set these marks themselves yet. The ones in the demo were made up."}
        </p>
      )}
      <ul>
        {isSheet && (
          <>
            <Sign size={20} text="Came up again">
              <circle className="round again" r="8.5" />
            </Sign>
            <Sign size={16} text="Came up once or twice">
              <circle className="round" r="6.5" />
            </Sign>
          </>
        )}
        <Sign size={12} text="One answer">
          <MarkShape kind="unmarked" size={4.6} />
        </Sign>
        {since && (
          <Sign size={18} text={`New since ${day(since)}`}>
            <circle className="map-new" r="7.2" strokeWidth="1.9" />
            <MarkShape kind="unmarked" size={3.9} />
          </Sign>
        )}
        <Sign size={12} text="Helped">
          <MarkShape kind="helped" size={4} />
        </Sign>
        <Sign size={14} text="Got in the way">
          <MarkShape kind="hindered" size={4} />
        </Sign>
        {arrangement === "themes" && least && (
          <Sign size={26} text={`In the same answer, ${least} times or more`}>
            <path className="tie" d="M-12 0H12" />
          </Sign>
        )}
      </ul>
      <details>
        <summary>How to read this map</summary>
        <ul className="note">
          <li>Each dot is one answer. Pick it to read the words.</li>
          <li>
            A theme came up again when it is in 3 or more answers over at least 14 days. We chose that
            cutoff. It is not a clinical standard.
          </li>
          <li>The eight parts of life are always in the same {isList ? "order" : "direction"}.</li>
          <li>
            The number on a line says how many answers mention both themes. Pick the line to read them, or
            a theme to see all of its lines.
          </li>
          <li>Answers add up over the weeks. Bigger does not mean things got worse.</li>
          {name && (
            <li>
              A part of life without a theme means that no shared answer was sorted there. The sorting
              misses some, so it does not mean there is nothing.
            </li>
          )}
        </ul>
      </details>
    </div>
  );
}

function Sign({ size, text, children }: { size: number; text: string; children: ReactNode }) {
  return (
    <li>
      <svg width={size} height={20} viewBox={`${-size / 2} -10 ${size} 20`} aria-hidden="true">
        {children}
      </svg>
      {text}
    </li>
  );
}
