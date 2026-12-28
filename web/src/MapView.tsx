import { useState } from "react";
import type { MapAction, MapResponse } from "./api";
import { Board } from "./Board";
import { ExampleMap } from "./ExampleMap";

type Props = {
  map: MapResponse | null;
  error: string | null;
  onAction: (action: MapAction) => void;
  onSummary: (map: MapResponse, madeUp: boolean) => void;
};

export function MapView({ map, error, onAction, onSummary }: Props) {
  // null until the person picks one of the two
  const [wantsExample, setWantsExample] = useState<boolean | null>(null);
  const own = map && map.moments.length > 0 ? map : null;
  const noTheme = !own?.themes.length && !own?.emerging.length;
  const noneBack = !own?.themes.length;
  const example = !own || (wantsExample ?? noneBack);
  // the example takes in the person's own answers until one of their themes has come back
  const joined = noneBack && !noTheme ? own : null;

  function act(action: MapAction) {
    // removing the last theme does not swap the Map away from the button that brings it back
    setWantsExample(false);
    onAction(action);
  }
  return (
    <section aria-label="Map" className="map">
      <div className="map-intro">
        <div>
          <h2 id="map" tabIndex={-1}>What keeps coming back</h2>
          <p>This map collects the themes in your answers and shows which ones keep coming back.</p>
        </div>
        {own && (
          <button type="button" className="text" onClick={() => setWantsExample(!example)}>
            {example ? "See my own Map" : "See an example Map"}
          </button>
        )}
      </div>
      {example && (
        <div className="example-label">
          <h3>{joined ? "Made-up answers, plus yours" : "Example with made-up answers"}</h3>
          <p>
            {joined && "A dot with a ring is your answer. Every other dot is made up. "}
            {!map && "Your own Map shows here once the server answers. "}
            {map && noTheme && "Your own Map has no theme in it yet. "}
            Changes you make to this map are not saved.
          </p>
        </div>
      )}
      {error && <p role="alert">{error}</p>}
      {example ? (
        <ExampleMap own={joined} onSummary={(sample) => onSummary(sample, true)} />
      ) : (
        <Board map={own} onAction={act} onSummary={() => onSummary(own, false)} />
      )}
    </section>
  );
}
