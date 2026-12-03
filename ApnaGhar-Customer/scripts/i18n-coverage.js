// Translation coverage check:  node scripts/i18n-coverage.js
// - key parity between en / mr / hi for every locale file
// - empty translations, placeholder ({n}, {1}) mismatches, duplicate keys across files
// - user-facing English strings found in the source (via the AST, so commented-out code is ignored) that have no
//   dictionary entry (reported as "untranslated"). Exit code 1 only for parity / empty / placeholder errors.
const fs = require("fs"), path = require("path");
const ROOT = path.resolve(__dirname, "..");
const LOC = path.join(ROOT, "src/i18n/locales");
const SECTIONS = ["ui", "amenities", "nearby", "values", "validation"];
const norm = (s) => s.replace(/\s+/g, " ").trim();
let errors = 0;
const load = (l, s) => JSON.parse(fs.readFileSync(path.join(LOC, l, s + ".json"), "utf8"));
const all = { en: {}, mr: {}, hi: {} };
const seen = {};
for (const s of SECTIONS) {
  const en = load("en", s);
  for (const l of ["mr", "hi"]) {
    const t = load(l, s);
    const miss = Object.keys(en).filter((k) => !(k in t)), extra = Object.keys(t).filter((k) => !(k in en));
    if (miss.length || extra.length) { errors++; console.log(`[parity] ${l}/${s}: missing ${miss.length}, extra ${extra.length}`, miss.slice(0, 5)); }
    Object.entries(t).forEach(([k, v]) => {
      if (!String(v).trim()) { errors++; console.log(`[empty] ${l}/${s}: ${k}`); }
      const ph = (x) => (x.match(/\{[a-z0-9]+\}/gi) || []).sort().join();
      if (ph(k) !== ph(v)) { errors++; console.log(`[placeholder] ${l}/${s}: ${k}`); }
    });
    Object.assign(all[l], t);
  }
  Object.keys(en).forEach((k) => { if (seen[k]) console.log(`[duplicate] "${k}" in ${s} and ${seen[k]}`); seen[k] = s; });
  Object.assign(all.en, en);
}
const keys = Object.keys(all.en);
console.log(`dictionary entries: ${keys.length} (en ${keys.length}, mr ${Object.keys(all.mr).length}, hi ${Object.keys(all.hi).length})`);

// source audit
const parser = require(ROOT + "/node_modules/@babel/parser");
const traverse = require(ROOT + "/node_modules/@babel/traverse").default;
const files = [];
(function walk(d) { for (const f of fs.readdirSync(d)) { const p = path.join(d, f); if (fs.statSync(p).isDirectory()) { if (!["navfeatures", "i18n"].includes(f)) walk(p); } else if (/\.(js|jsx)$/.test(f)) files.push(p); } })(path.join(ROOT, "src"));
const known = new Set(keys.map((k) => norm(k).toLowerCase()));
const strip = (s) => s.replace(/\s*[:*.…]+$/, "").replace(/\d[\d,]*(\.\d+)?/g, "{n}").toLowerCase();
const missing = {};
const add = (s, f) => {
  s = norm(s);
  if (!/[A-Za-z]{2}/.test(s) || s.length > 100) return;
  if (/(^|\s)(bg|text|border|hover|opacity|cursor|flex|grid|w|h|px|py|p|m|rounded|shadow|ring|focus|absolute|relative|sm|md|lg|max|min|gap|items|justify|font|transition|translate|from|to|via|space|overflow|z|invisible|pointer)-|=>|[{};]|rgba?\(|^https?:|^\//.test(s)) return;
  if (/^[a-z]/.test(s) && !s.includes(" ")) return;
  if (known.has(s.toLowerCase()) || known.has(strip(s))) return;
  (missing[s] = missing[s] || new Set()).add(path.basename(f));
};
const ATTRS = new Set(["placeholder", "title", "aria-label", "alt", "label"]);
for (const f of files) {
  const ast = parser.parse(fs.readFileSync(f, "utf8"), { sourceType: "module", plugins: ["jsx"], errorRecovery: true });
  traverse(ast, {
    JSXText(p) { add(p.node.value, f); },
    JSXAttribute(p) { const n = p.node; if (n.name && ATTRS.has(n.name.name) && n.value && n.value.type === "StringLiteral") add(n.value.value, f); },
    StringLiteral(p) {
      const par = p.parent;
      if (par.type === "JSXExpressionContainer") add(p.node.value, f);
      else if (par.type === "CallExpression" && par.arguments[0] === p.node) {
        const c = par.callee, nm = c.type === "MemberExpression" ? (c.object.name || "") + "." + (c.property.name || "") : c.name || "";
        if (/^toast\.|^Swal\.|^alert$/.test(nm)) add(p.node.value, f);
      }
    },
  });
}
const miss = Object.keys(missing);
console.log(`untranslated source strings: ${miss.length}`);
if (process.argv.includes("--list")) miss.forEach((s) => console.log("  -", s, `(${[...missing[s]].slice(0, 2).join(",")})`));
process.exit(errors ? 1 : 0);
