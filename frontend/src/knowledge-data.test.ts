import { expect, test } from "vitest";
import { glossary, quizzes, tools, trackNames } from "./knowledge-data";

test("the glossary and tool list are populated and unique", () => {
  expect(glossary.length).toBeGreaterThanOrEqual(15);
  expect(new Set(glossary.map(([term]) => term)).size).toBe(glossary.length);
  expect(tools.length).toBeGreaterThanOrEqual(8);
});

test("quiz track names are unique and every track has an entry", () => {
  expect(new Set(trackNames).size).toBe(trackNames.length);
  expect(trackNames.length).toBeGreaterThanOrEqual(4);
  for (const name of trackNames) expect(quizzes[name]).toBeDefined();
});

test("every question has a valid answer index and an explanation", () => {
  for (const name of trackNames) {
    for (const question of quizzes[name]) {
      expect(question.correct).toBeGreaterThanOrEqual(0);
      expect(question.correct).toBeLessThan(question.options.length);
      expect(question.explanation.length).toBeGreaterThan(20);
    }
  }
});
