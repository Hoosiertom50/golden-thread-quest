// The failure-triage quest: run once before the triage tests (triage.config.ts's globalSetup). It makes sure
// the server at TIXLY_BASE_URL is the throw-away copy that tools/make-triage-failures.ts started for this
// run, and never the real demo app or anything else: each copy answers GET /__triage-copy with the random
// TRIAGE_COPY_ID the maker gave it, which the real demo app doesn't have.
//
// Nothing listening at the address is allowed (failure-F's copy is never started on purpose, and no request
// can change anything there), but only when the connection itself is refused: any other failure (a reset, a
// timeout, a server that drops just this request) stops the run, as does any server that answers with
// another ID or without one, before a single test can save an order.

export default async function checkTriageCopy(): Promise<void> {
  const baseURL = process.env.TIXLY_BASE_URL ?? "";
  const expected = process.env.TRIAGE_COPY_ID ?? "";
  let answer: Response;
  try {
    answer = await fetch(new URL("/__triage-copy", baseURL), { redirect: "manual" });
  } catch (error) {
    const code = (error as { cause?: { code?: string } })?.cause?.code;
    if (code === "ECONNREFUSED") return; // nothing is listening there: the tests can only fail to connect
    throw new Error("couldn't confirm the server at TIXLY_BASE_URL is this run's throw-away copy of the demo app; refusing to run the triage tests");
  }
  const id = answer.ok ? (await answer.text()).trim() : "";
  if (expected === "" || id !== expected) {
    throw new Error("the server at TIXLY_BASE_URL isn't this run's throw-away copy of the demo app; refusing to run the triage tests");
  }
}
