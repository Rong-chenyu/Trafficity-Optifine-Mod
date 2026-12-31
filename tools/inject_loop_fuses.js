#!/usr/bin/env node
// Inject wall-clock fuses into every loop via acorn AST so infinite loops
// throw LOOP_FUSE and synchronously report their JS stack to /__opf_log.
// Usage: node inject_loop_fuses.js <in.js> <out.js> <tag> <acornDir>
const fs = require("fs");
const path = require("path");
const acorn = require(path.resolve(process.argv[5]));

const inPath = process.argv[2];
const outPath = process.argv[3];
const tag = process.argv[4];
const src = fs.readFileSync(inPath, "utf8");
const ast = acorn.parse(src, { ecmaVersion: "latest", sourceType: "script", allowHashBang: true });

const loops = [];
function walk(n) {
  if (!n || typeof n !== "object") return;
  if (
    n.type === "ForStatement" ||
    n.type === "ForInStatement" ||
    n.type === "ForOfStatement" ||
    n.type === "WhileStatement" ||
    n.type === "DoWhileStatement"
  ) {
    loops.push(n);
  }
  for (const k of Object.keys(n)) {
    if (k === "start" || k === "end" || k === "loc") continue;
    const v = n[k];
    if (Array.isArray(v)) for (const c of v) walk(c);
    else if (v && typeof v === "object" && typeof v.type === "string") walk(v);
  }
}
walk(ast);

const insertions = []; // {pos, text, kind, id}
const map = {};
loops.forEach((n, idx) => {
  const lid = `${tag}-${idx}`;
  insertions.push({ pos: n.start, text: `{let _lt0=performance.now();`, kind: "pre", id: idx });
  insertions.push({ pos: n.end, text: `}`, kind: "post", id: idx });
  const fuse =
    `if(performance.now()-_lt0>1500){` +
    `let _id="${lid}";if(!globalThis.__fuseSeen)globalThis.__fuseSeen={};` +
    `let _cnt=globalThis.__fuseSeen[_id]||0;` +
    `if(_cnt<3){globalThis.__fuseSeen[_id]=_cnt+1;` +
    `try{let _x=new XMLHttpRequest();_x.open("POST",location.origin+"/__opf_log",false);` +
    `_x.send("FUSE "+_id+" "+location.pathname+"\\n"+new Error().stack)}catch(_fe){}}` +
    `throw new Error("LOOP_FUSE "+_id);}`;
  if (n.body.type === "BlockStatement") {
    insertions.push({ pos: n.body.start + 1, text: fuse, kind: "body", id: idx });
  } else {
    insertions.push({ pos: n.body.start, text: `{${fuse}`, kind: "pre", id: idx + 1000000 });
    insertions.push({ pos: n.body.end, text: `}`, kind: "post", id: idx + 1000000 });
  }
  map[lid] = src.slice(n.start, Math.min(n.end, n.start + 260)).replace(/[\r\n]/g, " ");

});

// Sort descending by pos; for same pos, apply larger id FIRST so smaller id is leftmost.
// For 'post' braces: inner loop has larger idx? Not guaranteed by traversal order for closing positions:
// apply 'post' with LARGER id first (inner loop visited later in preorder -> larger idx -> its closing must be inner = leftmost).
insertions.sort((a, b) => (a.pos !== b.pos ? b.pos - a.pos : b.id - a.id));

let out = src;
for (const ins of insertions) {
  out = out.slice(0, ins.pos) + ins.text + out.slice(ins.pos);
}
fs.writeFileSync(outPath, out, "utf8");
fs.writeFileSync(outPath + ".map.json", JSON.stringify(map, null, 2), "utf8");
console.log(`injected ${loops.length} loop fuses into ${outPath}`);
