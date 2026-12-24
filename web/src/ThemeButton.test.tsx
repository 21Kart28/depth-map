import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { ThemeButton } from "./ThemeButton";

test("switches the theme and remembers it", () => {
  document.documentElement.dataset.theme = "light";
  render(<ThemeButton />);

  fireEvent.click(screen.getByRole("button", { name: "Dark mode" }));
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(localStorage.getItem("depthmap-theme")).toBe("dark");

  fireEvent.click(screen.getByRole("button", { name: "Light mode" }));
  expect(document.documentElement.dataset.theme).toBe("light");
  expect(localStorage.getItem("depthmap-theme")).toBe("light");
});
