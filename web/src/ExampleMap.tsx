import { useState } from "react";
import type { MapAction, MapResponse, MapTheme } from "./api";
import { applyAction } from "./actions";
import { Board } from "./Board";
import sample from "./sample.json";

// a made-up person. What is done to it stays in the page and is gone on reload
export function ExampleMap() {
  const [map, setMap] = useState(sample as unknown as MapResponse);
  const [off, setOff] = useState<string[]>([]);
  const isOn = (theme: MapTheme) => !off.includes(theme.id);

  function act(action: MapAction) {
    if (action.action === "retire") setOff([...off, action.theme_id]);
    else if (action.action === "add") setOff(off.filter((id) => id !== action.theme_id));
    else setMap((now) => applyAction(now, action));
  }

  return (
    <Board
      map={{ ...map, themes: map.themes.filter(isOn), emerging: map.emerging.filter(isOn) }}
      onAction={act}
    />
  );
}
