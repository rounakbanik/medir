import { combine, experiment, verdict } from "./evidence.mjs";

export function reviewAgreement(data, k, first, second) {
  const { queue } = experiment(data, k);

  // Validate each review independently using existing rules.
  const a = combine(data, {}, first);
  const b = combine(data, {}, second);

  const counts = {
    totalCases: queue.length,
    firstReviewed: 0,
    secondReviewed: 0,
    overlap: 0,
    comparable: 0,
    pendingOverlap: 0,
    agreements: 0,
    disagreements: 0,
    exactReasonAgreements: 0,
  };

  const matrix = {
    yesYes: 0,
    yesNo: 0,
    noYes: 0,
    noNo: 0,
  };

  for (const { id } of queue) {
    const left = a[id];
    const right = b[id];

    if (left) counts.firstReviewed++;
    if (right) counts.secondReviewed++;

    if (!left || !right) continue;

    counts.overlap++;

    const x = verdict(left.reason);
    const y = verdict(right.reason);

    if (x === "pending" || y === "pending") {
      counts.pendingOverlap++;
      continue;
    }

    counts.comparable++;

    if (x === y) counts.agreements++;
    else counts.disagreements++;

    if (left.reason === right.reason) {
      counts.exactReasonAgreements++;
    }

    if (x === "yes" && y === "yes") matrix.yesYes++;
    else if (x === "yes" && y === "no") matrix.yesNo++;
    else if (x === "no" && y === "yes") matrix.noYes++;
    else matrix.noNo++;
  }

  return {
    k,
    ...counts,
    matrix,
    observedAgreement: counts.comparable
      ? counts.agreements / counts.comparable
      : null,
    exactReasonAgreement: counts.comparable
      ? counts.exactReasonAgreements / counts.comparable
      : null,
  };
}
