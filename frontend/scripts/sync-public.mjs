import { cpSync, existsSync, mkdirSync, rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const distDir = resolve(here, "../dist");
const publicDir = resolve(here, "../../public");

if (!existsSync(distDir)) {
  throw new Error(`Expected built frontend at ${distDir}`);
}

rmSync(publicDir, { recursive: true, force: true });
mkdirSync(publicDir, { recursive: true });
cpSync(distDir, publicDir, { recursive: true });
console.log(`Synced static bundle to ${publicDir}`);
