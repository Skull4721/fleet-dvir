// Pure helpers (unit tested in lib.test.js).

export const NAV = {
  driver: [
    ["inspect", "New inspection"],
    ["my-inspections", "My inspections"],
    ["acknowledge", "Repairs to review"],
  ],
  mechanic: [
    ["work-orders", "Work orders"],
    ["fleet", "Fleet"],
  ],
  manager: [
    ["fleet", "Fleet"],
    ["work-orders", "Work orders"],
    ["audit", "Audit log"],
    ["users", "Users"],
  ],
};

export function navFor(role) {
  return NAV[role] || [];
}

/** Every item starts unanswered so the driver must look at each one. */
export function emptyAnswers(checklist) {
  return Object.fromEntries(checklist.map((i) => [i.code, { passed: null, note: "" }]));
}

/** Returns a list of problems; empty means the form can be submitted. */
export function validateInspection(checklist, answers, odometer, vehicleId) {
  const problems = [];
  if (!vehicleId) problems.push("Pick a truck.");
  if (!Number.isInteger(odometer) || odometer < 0) problems.push("Enter the odometer reading.");
  for (const item of checklist) {
    const a = answers[item.code];
    if (!a || a.passed === null) problems.push(`Answer: ${item.label}`);
    else if (a.passed === false && !a.note.trim()) problems.push(`Describe the problem: ${item.label}`);
  }
  return problems;
}

export function buildInspectionPayload({ vehicleId, type, odometer, notes }, checklist, answers) {
  return {
    vehicle_id: Number(vehicleId),
    type,
    odometer,
    notes: notes?.trim() || null,
    items: checklist.map((i) => ({
      item_code: i.code,
      passed: answers[i.code].passed,
      note: answers[i.code].passed ? null : answers[i.code].note.trim(),
    })),
  };
}

export const STATUS_LABEL = {
  in_service: "In service",
  needs_attention: "Needs attention",
  out_of_service: "OUT OF SERVICE",
  retired: "Retired",
  open: "Open",
  in_progress: "In progress",
  completed: "Completed",
  cancelled: "Cancelled",
};

export function formatDate(iso) {
  return iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—";
}
