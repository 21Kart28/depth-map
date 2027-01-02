import { type ReactNode, useRef, useState } from "react";
import { applyAction } from "./actions";
import type { MapAction, MapResponse } from "./api";
import { PersonMap } from "./map/PersonMap";
import sampleJson from "./sample.json";

const sample = sampleJson as unknown as MapResponse;

type Props = {
  map: MapResponse | null;
  error: string | null;
  onAction: (action: MapAction) => void;
  onSummary: (map: MapResponse, madeUp: boolean) => void;
};

const themesOf = (map: MapResponse) => [...map.themes, ...map.emerging];

// someone's own map, or the map of a made-up person until theirs has a theme on it
export function MapView({ map, error, onAction, onSummary }: Props) {
  // null until the person picks one of the two
  const [wantsExample, setWantsExample] = useState<boolean | null>(null);
  const own = map && map.moments.length > 0 ? map : null;
  const isBlank = !own || themesOf(own).length === 0;
  const isExample = !own || (wantsExample ?? isBlank);

  function act(action: MapAction) {
    // removing the last theme does not swap the map away from the button that brings it back
    setWantsExample(false);
    onAction(action);
  }

  const swap = own && (
    <button type="button" className="text" onClick={() => setWantsExample(!isExample)}>
      {isExample ? "See my own map" : "See an example"}
    </button>
  );
  return (
    <section aria-label="Map" className="own-map">
      {isExample && (
        <p className="note">
          <strong>Example with made-up answers.</strong> {!map && "Your own map shows here once the server answers. "}
          {map && isBlank && "Your own map has no theme on it yet. "}
          Changes you make here are not saved. {swap}
        </p>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {isExample ? (
        <Example onSummary={(changed) => onSummary(changed, true)} />
      ) : (
        <Editable map={own} onAction={act} onSummary={() => onSummary(own, false)}>
          {swap}
        </Editable>
      )}
    </section>
  );
}

// what is done to the made-up map stays in the page and is gone on reload
function Example({ onSummary }: { onSummary: (map: MapResponse) => void }) {
  const [done, setDone] = useState<MapAction[]>([]);
  const map = done.reduce(applyAction, sample);

  function act(action: MapAction) {
    if (action.action !== "add") return setDone([...done, action]);
    // putting a theme back is undoing the step that took it off
    setDone(done.filter((past) => past.action !== "retire" || past.theme_id !== action.theme_id));
  }

  return <Editable map={map} onAction={act} onSummary={() => onSummary(map)} />;
}

type EditableProps = {
  map: MapResponse;
  onAction: (action: MapAction) => void;
  onSummary: () => void;
  children?: ReactNode;
};

function Editable({ map, onAction, onSummary, children }: EditableProps) {
  const [removed, setRemoved] = useState<{ id: string; label: string } | null>(null);
  const box = useRef<HTMLDivElement>(null);

  function act(action: MapAction) {
    if (action.action === "retire") {
      const { id, label } = themesOf(map).find((theme) => theme.id === action.theme_id)!;
      setRemoved({ id, label });
    }
    onAction(action);
  }

  const isOff = removed && !themesOf(map).some((theme) => theme.id === removed.id);
  return (
    <div ref={box} tabIndex={-1}>
      {isOff && (
        <p role="status" className="removed">
          {removed.label} is off the map.{" "}
          <button
            type="button"
            className="text"
            onClick={() => {
              onAction({ action: "add", theme_id: removed.id });
              setRemoved(null);
              box.current?.focus({ preventScroll: true });
            }}
          >
            Put it back
          </button>
        </p>
      )}
      <PersonMap map={map} onAction={act} />
      <p className="actions own-map-foot">
        {map.themes.some((theme) => theme.recurring_since) && (
          <button type="button" className="outlined" id="summary-link" onClick={onSummary}>
            One-page summary
          </button>
        )}
        {children}
      </p>
    </div>
  );
}
