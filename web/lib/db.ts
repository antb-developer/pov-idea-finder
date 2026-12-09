import "server-only";
import postgres from "postgres";
import { env } from "./env";
import { pgTypes } from "./pg";

// One small pool per server instance. The transaction pooler does not support prepared statements.
const globalForDb = globalThis as unknown as { sql?: postgres.Sql };

export function db(): postgres.Sql {
  globalForDb.sql ??= postgres(env.databaseUrl(), { max: 1, prepare: false, idle_timeout: 20, types: pgTypes });
  return globalForDb.sql;
}
