import "dotenv/config";
import { defineConfig, env } from "prisma/config";

export default defineConfig({
  schema: "prisma/schema.prisma",
  migrations: { path: "prisma/migrations" },
  // CLI only (migrate/generate); the app connects via the adapter in src/lib/db.ts.
  // Migrations need a direct connection, so prefer the non-pooled URL that the
  // Vercel Neon integration sets alongside DATABASE_URL.
  datasource: { url: process.env.DATABASE_URL_UNPOOLED || env("DATABASE_URL") },
});
