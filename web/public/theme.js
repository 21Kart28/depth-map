const theme =
  localStorage.getItem("depthmap-theme") ??
  (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
document.documentElement.dataset.theme = theme;
if (theme === "dark") document.querySelector('meta[name="theme-color"]').content = "#161718";
