// A failed assertion means the code is wrong, not the input, so it throws rather than recovering.
export class AssertionError extends Error {
  name = "AssertionError";
}

// assert() cannot check its own arguments with itself, so it reports misuse through console.assert
// and still throws whenever the condition is false.
export function assert(condition, message) {
  console.assert(typeof condition === "boolean", `assert needs a boolean condition, got ${typeof condition}`);
  console.assert(typeof message === "string" && message.length > 0, `assert needs a message naming the broken invariant, got ${JSON.stringify(message)}`);
  if (condition !== true) throw new AssertionError(message);
}
