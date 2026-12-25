import type { MapAction, MapResponse, MapTheme } from "./api";

// What GET /map will say after the action, so the page can show it without waiting for the
// server. "add" is not here: only the server still has a theme that was taken off
export function applyAction(map: MapResponse, action: MapAction): MapResponse {
  const change = (edit: (theme: MapTheme) => MapTheme[]) => {
    const each = (theme: MapTheme) => (theme.id === action.theme_id ? edit(theme) : [theme]);
    return { ...map, themes: map.themes.flatMap(each), emerging: map.emerging.flatMap(each) };
  };
  const otherLinks = (into: string) =>
    map.links.filter((link) => link.source !== action.theme_id || link.target !== into);

  switch (action.action) {
    case "mark": {
      const marks = Object.fromEntries(action.entry_ids.map((id) => [id, action.effect]));
      return change((theme) => [{ ...theme, marks: { ...theme.marks, ...marks } }]);
    }
    case "rename":
      return change((theme) => [{ ...theme, label: action.label }]);
    case "retire":
      return change(() => []);
    case "link": {
      const { theme_id: source, into: target, label } = action;
      return {
        ...map,
        links: [...otherLinks(target), { source, target, label, drawn_at: new Date().toISOString() }],
      };
    }
    case "unlink":
      return { ...map, links: otherLinks(action.into) };
    case "add":
      return map;
  }
}
