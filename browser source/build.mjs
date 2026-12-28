// Packs everything into one HTML file. node build.mjs <folder with node_modules and data> <output.html>
import fs from 'fs'; import zlib from 'zlib'; import path from 'path'; import { createRequire } from 'module'; import { fileURLToPath } from 'url';
const [work, out] = process.argv.slice(2), here = path.dirname(fileURLToPath(import.meta.url));
const esbuild = createRequire(path.resolve(work) + '/x.js')('esbuild');
const js = esbuild.buildSync({ entryPoints: [here + '/main.js'], bundle: true, minify: true, format: 'esm', target: 'es2022', write: false, legalComments: 'inline', nodePaths: [path.resolve(work, 'node_modules')], logLevel: 'warning' }).outputFiles[0].text;
let json = fs.readFileSync(work + '/data/game.json'); while (json.length % 4) json = Buffer.concat([json, Buffer.from(' ')]);
const n = Buffer.alloc(4); n.writeUInt32LE(json.length);
const data = zlib.gzipSync(Buffer.concat([n, json, fs.readFileSync(work + '/data/game.bin')]), { level: 9 }).toString('base64');
const html = fs.readFileSync(here + '/index.html', 'utf8').replace('/*DATA*/', () => data).replace('/*CODE*/', () => js.replaceAll('</script', '<\\/script'));
fs.writeFileSync(out, html);
console.log(out, (html.length / 1e6).toFixed(1), 'MB, code', (js.length / 1e3).toFixed(0), 'kB');
