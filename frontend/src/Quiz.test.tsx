// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";
import Quiz, { firstTrack, trackNames } from "./Quiz";
import { quizzes } from "./knowledge-data";

afterEach(cleanup);

const answerAll = async (
  user: ReturnType<typeof userEvent.setup>,
  track: string,
  pick: (index: number, correct: number, count: number) => number,
) => {
  for (const [index, question] of quizzes[track].entries()) {
    const heading = screen.getByRole("heading", { name: question.prompt });
    const article = heading.closest("article");
    if (!article) throw new Error("Question container is missing");
    const option = pick(index, question.correct, question.options.length);
    await user.click(within(article).getByRole("button", {
      name: `${String.fromCharCode(65 + option)} ${question.options[option]}`,
    }));
  }
};

test("there are at least four tracks, each with seven well-formed questions", () => {
  expect(trackNames.length).toBeGreaterThanOrEqual(4);
  for (const track of trackNames) {
    expect(quizzes[track]).toHaveLength(7);
    for (const question of quizzes[track]) {
      expect(question.options.length).toBeGreaterThanOrEqual(3);
      expect(question.correct).toBeGreaterThanOrEqual(0);
      expect(question.correct).toBeLessThan(question.options.length);
      expect(question.explanation.length).toBeGreaterThan(20);
    }
  }
});

test("grading is disabled until every answer is chosen, then scores the track", async () => {
  const user = userEvent.setup();
  render(<Quiz />);
  const grade = screen.getByRole("button", { name: "Check all 7 answers" });
  expect(grade.hasAttribute("disabled")).toBe(true);
  await answerAll(user, firstTrack, (_index, correct) => correct);
  expect(grade.hasAttribute("disabled")).toBe(false);
  await user.click(grade);
  expect(screen.getByRole("status").textContent).toContain("7 / 7 correct");
});

test("changing track clears the answers and the score", async () => {
  const user = userEvent.setup();
  render(<Quiz />);
  await answerAll(user, firstTrack, (_index, correct) => correct);
  await user.click(screen.getByRole("button", { name: "Check all 7 answers" }));
  expect(screen.getByRole("status")).toBeTruthy();
  await user.click(screen.getByRole("button", { name: trackNames[1] }));
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.getByRole("button", { name: "Check all 7 answers" }).hasAttribute("disabled")).toBe(true);
});

test("an incorrect answer earns no credit", async () => {
  const user = userEvent.setup();
  render(<Quiz />);
  await answerAll(user, firstTrack, (_index, correct, count) => (correct + 1) % count);
  await user.click(screen.getByRole("button", { name: "Check all 7 answers" }));
  expect(screen.getByRole("status").textContent).toContain("0 / 7 correct");
});

test("try again resets the answers for the same track", async () => {
  const user = userEvent.setup();
  render(<Quiz />);
  await answerAll(user, firstTrack, (_index, correct) => correct);
  await user.click(screen.getByRole("button", { name: "Check all 7 answers" }));
  await user.click(screen.getByRole("button", { name: /Try again/ }));
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.getByRole("button", { name: "Check all 7 answers" }).hasAttribute("disabled")).toBe(true);
});
