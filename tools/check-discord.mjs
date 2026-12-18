// Downloads the scripts and stylesheets of the current Discord web app and checks that this plugin still fits:
//   - every webpack patch of the plugin file(s) finds its module, applies, and the patched module still parses;
//   - every entry of tools/needs.json (a regex that must match some script or stylesheet) is still true.
// usage: node tools/check-discord.mjs <plugin file>... [--needs tools/needs.json]
// exit:  0 everything fits, 1 something no longer fits, 3 Discord could not be downloaded (inconclusive)
// env:   DISCORD_DIR=<dir> reuse a folder of already downloaded files instead of downloading
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const args = process.argv.slice(2);
const needsAt = args.includes("--needs") ? args.splice(args.indexOf("--needs"), 2)[1] : null;
const pluginFiles = args;
if (!pluginFiles.length && !needsAt) { console.error("usage: check-discord.mjs <plugin file>... [--needs needs.json]"); process.exit(2); }

const ORIGIN = "https://discord.com";
const UA = "discord-plugin-update-check/1.0 (+https://github.com/ccccri)"; // a browser-like user agent gets blocked

async function get(url, tries = 3) {
    for (let i = 1; ; i++) {
        try {
            const res = await fetch(url, { headers: { "user-agent": UA } });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            return await res.text();
        } catch (e) {
            if (i >= tries) throw new DownloadError(`${url}: ${e.message}`);
            await new Promise(r => setTimeout(r, 1000 * i));
        }
    }
}

class DownloadError extends Error {}

async function download(kinds) {
    const html = await get(`${ORIGIN}/app`);
    const build = html.match(/"BUILD_NUMBER":"(\d+)"/)?.[1] ?? "?";
    const urls = [...new Set([...html.matchAll(/(?:src|href)="(\/assets\/[^"]+\.(?:js|css))"/g)].map(m => m[1]))].filter(u => kinds.has(u.split(".").pop()));
    if (urls.length < 5) throw new DownloadError(`Discord's page lists only ${urls.length} files: it may have changed its layout or blocked this request`);
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "discord-"));
    let next = 0;
    await Promise.all(Array.from({ length: 12 }, async () => {
        while (next < urls.length) {
            const url = urls[next++];
            fs.writeFileSync(path.join(dir, path.basename(url)), await get(ORIGIN + url));
            await new Promise(r => setTimeout(r, 25)); // be gentle
        }
    }));
    return { dir, build, count: urls.length };
}

const regex = text => new RegExp(text.slice(1, text.lastIndexOf("/")).replaceAll("\\i", "(?:[A-Za-z_$][\\w$]*)"));
const patches = pluginFiles.flatMap(file => {
    const src = fs.readFileSync(file, "utf8");
    return [...src.matchAll(/find: (.+),\n(?:\s+all: true,\n)?\s+replacement: \{\n\s+match: (.+),\n\s+replace: "(.*)"\n/g)]
        .map(([, find, match, replace]) => ({
            file: path.basename(path.dirname(file)),
            find: find.startsWith("/") ? regex(find) : find.slice(1, -1),
            match: regex(match),
            replace
        }));
});
const needs = needsAt ? JSON.parse(fs.readFileSync(needsAt, "utf8")) : [];

const { dir, build, count } = process.env.DISCORD_DIR
    ? { dir: process.env.DISCORD_DIR, build: "local", count: fs.readdirSync(process.env.DISCORD_DIR).length }
    : await download(new Set([...(patches.length ? ["js"] : []), ...(needs.some(n => n.kind === "css") ? ["css"] : []), ...(needs.some(n => n.kind === "js") ? ["js"] : [])]))
        .catch(e => {
            if (!(e instanceof DownloadError)) throw e;
            // not the plugin's fault: do not report it as broken
            console.log(`Could not download Discord's web app: ${e.message}`);
            process.exit(3);
        });
console.log(`Discord build ${build}: ${count} files`);

const read = f => fs.readFileSync(path.join(dir, f), "utf8");
const listFiles = () => fs.readdirSync(dir).filter(f => /\.(js|css)$/.test(f));

// webpack modules start like `123456(e,t,n){` inside the chunk's module table
const start = /(?<=[{,])\d{3,7}(?=\([\w$,]*\)\{)/g;

function check(files) {
    const failures = [];
    for (const [i, { file, find, match, replace }] of patches.entries()) {
        const label = `patch ${i + 1} (${file}) ${typeof find === "string" ? find : find.source}`.slice(0, 110);
        let found = 0, applied = 0, bad = 0;
        for (const f of files.filter(f => f.endsWith(".js"))) {
            const code = read(f);
            const starts = [...code.matchAll(start)].map(m => m.index);
            starts.forEach((from, k) => {
                const mod = code.slice(from, starts[k + 1] ?? code.length);
                if (!(typeof find === "string" ? mod.includes(find) : find.test(mod))) return;
                found++;
                const patched = mod.replace(match, replace.replaceAll("$self", "self"));
                if (patched === mod) return;
                applied++;
                const factory = patched.slice(patched.indexOf("("), patched.lastIndexOf("}") + 1);
                try { new Function(`(function${factory})`); } catch { if (starts[k + 1] !== undefined) bad++; }
            });
        }
        const ok = found > 0 && applied > 0 && bad === 0;
        console.log(`${ok ? "ok  " : "FAIL"} ${label}: found in ${found} module(s), applied to ${applied}${bad ? `, ${bad} no longer parse` : ""}`);
        if (!ok) failures.push(found === 0 ? `${label}: no module contains the text to patch any more` : applied === 0 ? `${label}: the module is still there but the replacement no longer matches` : `${label}: the patched module is not valid JavaScript`);
    }
    for (const need of needs) {
        const re = new RegExp(need.pattern);
        const hit = files.filter(f => f.endsWith(need.kind === "css" ? ".css" : ".js")).find(f => re.test(read(f)));
        console.log(`${hit ? "ok  " : "FAIL"} ${need.name}${hit ? ` (${hit})` : ""}`);
        if (!hit) failures.push(`${need.name}: ${need.pattern} matches no ${need.kind} file`);
    }
    return failures;
}

// The page only lists the scripts needed at start; the rest is loaded on demand and named by the webpack runtime:
// a few `if(ID===e)return"ID.hash.js"` lines, then a map {ID:"hash"} giving "hash.js".
async function downloadLazyChunks() {
    const runtime = listFiles().filter(f => f.endsWith(".js")).map(read).find(code => /\.u=\w=>\{/.test(code));
    const from = runtime?.search(/\.u=\w=>\{(?:if\()/);
    const end = runtime?.indexOf(",p.g=", from);
    if (!runtime || from < 0 || end < 0) throw new DownloadError("could not read the chunk list from Discord's webpack runtime");
    const fn = runtime.slice(from, end);
    const names = new Set([...fn.matchAll(/return"(\d+\.[0-9a-f]+\.js)"/g)].map(m => m[1]));
    for (const m of fn.matchAll(/\b\d+:"([0-9a-f]{16})"/g)) names.add(`${m[1]}.js`);
    const todo = [...names].filter(n => !fs.existsSync(path.join(dir, n)));
    console.log(`Looking in ${todo.length} more scripts that Discord loads on demand`);
    let next = 0, failed = 0;
    await Promise.all(Array.from({ length: 12 }, async () => {
        while (next < todo.length) {
            const name = todo[next++];
            try { fs.writeFileSync(path.join(dir, name), await get(`${ORIGIN}/assets/${name}`, 2)); } catch { failed++; }
            await new Promise(r => setTimeout(r, 25));
        }
    }));
    if (failed > todo.length / 10) throw new DownloadError(`${failed} of ${todo.length} scripts could not be downloaded`);
}

let failures = check(listFiles());
if (failures.length && !process.env.DISCORD_DIR) {
    console.log("\nSomething is missing from the scripts Discord loads at start; looking in the others too...\n");
    try {
        await downloadLazyChunks();
        failures = check(listFiles());
    } catch (e) {
        if (!(e instanceof DownloadError)) throw e;
        console.log(`Could not look further: ${e.message}`);
        failures.push(`(the scripts Discord loads on demand could not be checked: ${e.message})`);
    }
}

if (!process.env.DISCORD_DIR) fs.rmSync(dir, { recursive: true, force: true });
if (failures.length) {
    console.log(`\n${failures.length} problem(s) with Discord build ${build}:\n- ${failures.join("\n- ")}`);
    fs.writeFileSync("discord-check-report.txt", `Discord build ${build}\n\n${failures.map(f => `- ${f}`).join("\n")}\n`);
    process.exit(1);
}
console.log("\nEverything still fits.");
