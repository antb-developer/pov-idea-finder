
// Ids are bigserial. postgres.js returns int8 as a string by default; our ids stay far below 2^53, so read them
// as numbers. Shared by the app and the tests so both see the same types.
export const pgTypes = {
  bigint: {
    to: 20,
    from: [20],
    parse: (x: string) => {
      const n = Number(x);
      if (!Number.isSafeInteger(n)) throw new Error(`int8 ${x} is too large for a JavaScript number`);
      return n;
    },
    serialize: (x: number) => String(x),
  },
};
