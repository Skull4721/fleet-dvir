import { describe, expect, it } from "vitest";
import { errorMessage } from "./api.js";
import { buildInspectionPayload, emptyAnswers, navFor, validateInspection } from "./lib.js";

const CHECKLIST = [
  { code: "service_brakes", label: "Service brakes", severity: "critical" },
  { code: "horn", label: "Horn", severity: "minor" },
];

describe("navFor", () => {
  it("shows each role only its own screens", () => {
    expect(navFor("driver").map(([k]) => k)).toContain("inspect");
    expect(navFor("driver").map(([k]) => k)).not.toContain("audit");
    expect(navFor("manager").map(([k]) => k)).toContain("audit");
    expect(navFor("hacker")).toEqual([]);
  });
});

describe("validateInspection", () => {
  it("requires every item to be answered", () => {
    const problems = validateInspection(CHECKLIST, emptyAnswers(CHECKLIST), 1000, 1);
    expect(problems).toEqual(["Answer: Service brakes", "Answer: Horn"]);
  });

  it("requires a note on failed items", () => {
    const answers = { service_brakes: { passed: false, note: " " }, horn: { passed: true, note: "" } };
    expect(validateInspection(CHECKLIST, answers, 1000, 1)).toEqual([
      "Describe the problem: Service brakes",
    ]);
  });

  it("requires truck and odometer", () => {
    const answers = { service_brakes: { passed: true, note: "" }, horn: { passed: true, note: "" } };
    expect(validateInspection(CHECKLIST, answers, NaN, "")).toHaveLength(2);
  });
});

describe("buildInspectionPayload", () => {
  it("drops notes on passed items and trims failed ones", () => {
    const answers = {
      service_brakes: { passed: false, note: "  air leak  " },
      horn: { passed: true, note: "leftover" },
    };
    const payload = buildInspectionPayload(
      { vehicleId: "3", type: "pre_trip", odometer: 1200, notes: "" },
      CHECKLIST,
      answers,
    );
    expect(payload).toEqual({
      vehicle_id: 3,
      type: "pre_trip",
      odometer: 1200,
      notes: null,
      items: [
        { item_code: "service_brakes", passed: false, note: "air leak" },
        { item_code: "horn", passed: true, note: null },
      ],
    });
  });
});

describe("errorMessage", () => {
  it("handles FastAPI string and validation-list errors", () => {
    expect(errorMessage({ detail: "Nope" }, 409)).toBe("Nope");
    expect(errorMessage({ detail: [{ msg: "Value error, bad VIN" }] }, 422)).toBe("bad VIN");
    expect(errorMessage(null, 500)).toBe("Request failed (500)");
  });
});
