// Copies the font, character map and decoder files pdf.js loads at run time, so nothing comes from the internet.
import { cpSync, mkdirSync, rmSync } from "node:fs";
const from = "node_modules/pdfjs-dist";
const to = "public/pdfjs";
rmSync(to, { recursive: true, force: true });
mkdirSync(to, { recursive: true });
for (const dir of ["standard_fonts", "cmaps", "wasm", "iccs"]) cpSync(`${from}/${dir}`, `${to}/${dir}`, { recursive: true });
