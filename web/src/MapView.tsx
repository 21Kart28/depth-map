import { useState } from "react";
import type { MapAction, MapResponse } from "./api";
import { Board } from "./Board";
import { ExampleMap } from "./ExampleMap";

type Props = { map: MapResponse | null; error: string | null; onAction: (action: MapAction) => void };

export function MapView({ map, error, onAction }: Props) {
  const [wantsExample, setWantsExample] = useState(false);
  const own = map && map.moments.length > 0 ? map : null;
  const example = wantsExample || !own;
  return (
    <section aria-label="Map" className="map">
      <div className="map-intro">
        <div>
          <h2>What keeps coming back</h2>
          <p>
            Answer a short question about one real moment. This map collects the themes in your
            answers and shows which ones keep coming back.
          </p>
          <p className="emergency-line">
            In the US, call 911 if you are in danger right now, or call or text 988 at any hour.
          </p>
        </div>
        <div className="map-links">
          <a href="#question" className="jump">
            Answer a question
          </a>
          {own && (
            <button type="button" className="text" onClick={() => setWantsExample(!wantsExample)}>
              {wantsExample ? "Back to my Map" : "See an example Map"}
            </button>
          )}
        </div>
      </div>
      {example && (
        <div className="example-label">
          <h3>Example with made-up answers</h3>
          <p>
            {!map && "Your own Map shows here once the server answers. "}
            {map && !own && "Your own Map has nothing in it yet. "}
            Changes you make to this map are not saved.
          </p>
        </div>
      )}
      {error && <p role="alert">{error}</p>}
      {example ? <ExampleMap /> : <Board map={own} onAction={onAction} />}
    </section>
  );
}
