// T3 Code Workflows. Record the two independent decisions without access to the checkout.
const { workflow, title, wait, stop } = T3;

export default workflow(
  "mote-review",
  {
    version: 1,
    payload: Schema.Struct({ phase: Schema.Number, base: Schema.String, tree: Schema.String }),
  },
  Effect.fn(function* ({ phase, base, tree }) {
    const name = phase === 0 ? "Preview 63 baseline" : "Phase " + phase;
    const label = "Mote · " + name + " · " + tree.slice(0, 10);
    yield* title(label + " · Claude review");
    const audit = yield* wait("audit", { returns: Schema.String });
    if (Option.isNone(audit) || !/^[0-9a-f]{64}$/.test(audit.value)) {
      return yield* stop("Missing audit");
    }
    yield* title(label + " · Verification");
    const check = yield* wait("verification", {
      returns: Schema.Struct({
        report: Schema.String,
        evidence: Schema.String,
        decision: Schema.Literals(["pass", "revise"]),
      }),
    });
    if (Option.isNone(check) || check.value.report !== audit.value ||
        !/^[0-9a-f]{64}$/.test(check.value.evidence)) {
      return yield* stop("Evidence does not match the audit");
    }
    if (check.value.decision === "revise") {
      yield* title(label + " · Changes required");
      return yield* stop("Review the corrected tree in a new run");
    }
    yield* title(label + " · Verified");
    return { phase, base, tree, ...check.value };
  }),
);
