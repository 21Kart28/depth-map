import { type ReactNode, useId, useState } from "react";
import areas from "../areas.json";

type Props = {
  // why the answer has none
  why: string;
  therapist: string;
  shared: string[];
  disabled: boolean;
  nameOf: (theme: string) => string;
  // what else is shared with an answer that has this theme
  alsoShared: (theme: string) => ReactNode;
  // the answer gets the theme and is shared
  onShare: (theme: string) => void;
  onKeep?: () => void;
};

const ALL = areas.flatMap(({ themes }) => themes);

// for an answer without a theme. The therapist gets answers by theme, so the client gives it one
export function PickTheme({ why, therapist, shared, disabled, nameOf, alsoShared, onShare, onKeep }: Props) {
  const [theme, setTheme] = useState("");
  const id = useId();
  const groups = [
    { label: "Themes you share", themes: ALL.filter((each) => shared.includes(each)) },
    { label: shared.length ? "Other themes" : "Themes", themes: ALL.filter((each) => !shared.includes(each)) },
  ];
  return (
    <div className="pick">
      <p>{why}</p>
      <label htmlFor={id}>Theme</label>
      <select id={id} value={theme} disabled={disabled} onChange={(event) => setTheme(event.target.value)}>
        <option value="">Pick a theme</option>
        {groups
          .filter(({ themes }) => themes.length)
          .map(({ label, themes }) => (
            <optgroup key={label} label={label}>
              {themes.map((each) => (
                <option key={each} value={each}>
                  {nameOf(each)}
                </option>
              ))}
            </optgroup>
          ))}
      </select>
      {theme && alsoShared(theme)}
      {(theme || onKeep) && (
        <div className={onKeep ? "actions choice" : "actions"}>
          {theme && (
            <button type="button" className="outlined" disabled={disabled} onClick={() => onShare(theme)}>
              Let {therapist} see it
            </button>
          )}
          {onKeep && (
            <button type="button" className="outlined" disabled={disabled} onClick={onKeep}>
              Keep it to myself
            </button>
          )}
        </div>
      )}
    </div>
  );
}
