import "server-only";

function need(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set`);
  return value;
}

export const env = {
  supabaseUrl: () => need("SUPABASE_URL"),
  supabaseKey: () => need("SUPABASE_PUBLISHABLE_KEY"),
  databaseUrl: () => need("DATABASE_URL"),
  adminEmail: () => need("ADMIN_EMAIL").trim().toLowerCase(),
};

export const github = {
  token: () => need("GITHUB_TOKEN"),
  repo: () => process.env.GITHUB_REPO ?? "antb-developer/pov-idea-finder",
};
