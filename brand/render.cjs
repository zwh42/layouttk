// Run with Node.js and @resvg/resvg-js 2.6.2. All identity lettering is drawn as paths.
const { writeFileSync } = require("node:fs");
const { join } = require("node:path");
const { Resvg } = require("@resvg/resvg-js");

function exportArt(name, width, height, body, pixels, vector = true) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="layouttk">
  <title>layouttk</title>
${body}
</svg>\n`;
  if (vector) writeFileSync(join(__dirname, name + ".svg"), svg);
  const renderer = new Resvg(svg, { font: { loadSystemFonts: name === "social" }, fitTo: { mode: "width", value: pixels } });
  const bytes = renderer.render().asPng();
  if (name) writeFileSync(join(__dirname, name + ".png"), bytes);
  return bytes;
}

const themes = {
  light: ["#101D36", "#244EE5", "#1C81FB", "#244EE5", "#191364"],
  dark: ["#F4F8FF", "#59DDFD", "#2875F4", "#243BBF", "#141153"],
  neutral: ["#4564C9", "#2875CE", "#1C81FB", "#244EE5", "#191364"]
};

// Opposing S-bends and the central resonator share the 100-unit desktop icon grid.
function mark(t, small = false) {
  return `  <defs>
    <linearGradient id="face" x1=".3" y1="0" x2=".7" y2="1">
      <stop stop-color="${t[2]}"/><stop offset=".55" stop-color="${t[3]}"/><stop offset="1" stop-color="${t[4]}"/>
    </linearGradient>
  </defs>
  <rect x=".5" y=".5" width="99" height="99" rx="23" fill="url(#face)" stroke="${t[2]}" stroke-opacity=".75"/>
  <g fill="none" stroke-linecap="round" stroke-width="${small ? 9 : 8}">
    <circle cx="50" cy="50" r="17" stroke="white" stroke-width="${small ? 10 : 9}"/>
    <path d="M20 18H57C73 18 70 42 85 42" stroke="#ABFBFF"/>
    <path d="M80 82H43C27 82 30 58 15 58" stroke="#4DE8FF"/>
  </g>`;
}

function lockup(t) {
  return `  <g transform="translate(9 15) scale(1.14)">
${mark(t)}
  </g>
  <g fill="none" stroke="${t[0]}" stroke-width="13.5" stroke-linecap="round" stroke-linejoin="round">
    <path d="M156 33V99"/>
    <circle cx="205" cy="76" r="23"/>
    <path d="M228 53V99M251 53L273 99M296 53L270 111Q265 123 253 123"/>
    <circle cx="333" cy="76" r="23"/>
    <path d="M377 53V80C377 106 417 106 417 80V53M417 80V99M445 37V84Q445 99 460 99M433 55H459"/>
    <path d="M486 37V84Q486 99 501 99M474 55H500M522 33V99M556 53L523 80M537 69L558 99" stroke="${t[1]}"/>
  </g>`;
}

for (const style of ["light", "dark"]) {
  exportArt("mark-" + style, 100, 100, mark(themes[style]), 512);
  exportArt("lockup-" + style, 576, 144, lockup(themes[style]), 1152);
}
exportArt("lockup", 576, 144, lockup(themes.neutral), 1152);
exportArt("favicon", 100, 100, mark(themes.light, true), 64, false);
exportArt("../desktop/linux/layouttk", 100, 100, mark(themes.light), 256, false);

// Equal-pitch waveguides around a side-coupled ring, for link previews.
const traces = Array.from({length: 6}, (_, i) => {
  const step = 12 * i, bend = 90 - step, radius = 110 + step;
  return `    <path d="M${690 + step} -24V115a${bend} ${bend} 0 0 0 ${bend} ${bend}H928a${radius} ${radius} 0 0 1 0 ${2 * radius}H470a${bend} ${bend} 0 0 0 -${bend} ${bend}V650"/>`;
}).join("\n");
exportArt("social", 1200, 630, `  <defs>
    <pattern id="mesh" width="42" height="42" patternUnits="userSpaceOnUse">
      <path d="M42 0H0V42" fill="none" stroke="#87CCF7" stroke-opacity=".11"/>
    </pattern>
    <radialGradient id="ink" cx=".82" cy=".4" r=".8">
      <stop stop-color="#102D69"/><stop offset="1" stop-color="#091527"/>
    </radialGradient>
  </defs>
  <rect width="1200" height="630" fill="url(#ink)"/>
  <rect width="1200" height="630" fill="url(#mesh)"/>
  <g fill="none" stroke-width="5" stroke="#4084FD">
${traces}
  </g>
  <g fill="none" stroke-linecap="round">
    <circle cx="928" cy="315" r="71" stroke="#70E7FC" stroke-width="18"/>
    <path d="M650 263H737C780 263 767 225 812 225H928A90 90 0 0 1 928 405H812C767 405 780 367 737 367H650" stroke="#52D5F6" stroke-width="7"/>
    <path d="M75 90H105M90 75V105M1095 540H1125M1110 525V555" stroke="#A9C9FF" stroke-width="3"/>
  </g>
  <g transform="translate(68 206) scale(.94)">${lockup(themes.dark)}</g>
  <text x="81" y="394" fill="#D0E4FF" font-family="Arial, sans-serif" font-size="35" font-weight="400">GDSII &amp; OASIS layout toolkit</text>`, 1200);

// Windows reads a PNG payload per size from this little-endian ICO directory.
const sizes = [16, 24, 32, 48, 64, 128, 256];
const header = Buffer.alloc(6 + 16 * sizes.length);
header.writeUInt16LE(1, 2);
header.writeUInt16LE(sizes.length, 4);
let offset = header.length;
const icons = sizes.map((size, index) => {
  const bytes = exportArt("", 100, 100, mark(themes.light, size <= 32), size, false);
  const start = 6 + 16 * index;
  header[start] = header[start + 1] = size % 256;
  header.writeUInt16LE(1, start + 4);
  header.writeUInt16LE(32, start + 6);
  header.writeUInt32LE(bytes.length, start + 8);
  header.writeUInt32LE(offset, start + 12);
  offset += bytes.length;
  return bytes;
});
writeFileSync(join(__dirname, "../desktop/windows/layouttk.ico"), Buffer.concat([header, ...icons]));
