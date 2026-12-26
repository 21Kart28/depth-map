import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import replies from "../../eval/results/replies-claude-haiku-5-5-2026-12-25-2143.csv?raw";
import scores from "../../eval/results/themes-claude-haiku-5-5-2026-12-25-2143.md?raw";
import labeled from "../../eval/themes.json";
import { FIRST } from "./App";
import { RECORDED, Recorded } from "./Recorded";

test("the recorded reply is word for word what the run saved", () => {
  const { answer, analysis } = RECORDED;
  expect(replies).toContain(
    `\nt-05,"${answer}","${analysis.reflection}",${analysis.follow_up_question},`,
  );
  const sent = labeled.cases.find((item) => item.id === "t-05")!;
  expect(FIRST.to).toEqual({ question_id: sent.question_id });
  // the run lists each answer where the model picked other themes than the labels
  expect(scores).not.toContain("t-05");
  expect(analysis.themes).toEqual(sent.themes);
});

test("the recorded reply shows on a click, with its date and that the answer is made up", () => {
  render(<Recorded question={FIRST.text} />);
  expect(screen.queryByText(RECORDED.analysis.reflection)).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /recorded reply/ }));
  expect(screen.getByText(/Recorded on December 25, 2026. The answer is made up/)).toBeTruthy();
  expect(screen.getByText(RECORDED.analysis.reflection)).toBeTruthy();
  expect(screen.getByText("caretaking at cost")).toBeTruthy();
  expect(screen.getByText(RECORDED.analysis.follow_up_question)).toBeTruthy();
});
