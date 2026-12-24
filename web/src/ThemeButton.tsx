import { useState } from "react";

// index.html sets data-theme before the page is drawn, so the first paint has the right colors
export function ThemeButton() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme);
  const other = theme === "dark" ? "light" : "dark";

  function change() {
    document.documentElement.dataset.theme = other;
    localStorage.setItem("depthmap-theme", other);
    setTheme(other);
  }

  return (
    <button type="button" className="outline" onClick={change}>
      {other === "dark" ? "Dark mode" : "Light mode"}
    </button>
  );
}
