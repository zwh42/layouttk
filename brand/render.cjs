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

// Ink and a single optical-layer accent. The neutral fallback also works on
// package indexes that strip <picture> and force their own page background.
const themes = {
  light: { ink: "#211D2B", violet: "#6D3DE1" },
  dark: { ink: "#F6F4FC", violet: "#B498FF" },
  neutral: { ink: "#7955CB", violet: "#7955CB" }
};

// Two concentric 90° bends and one round contact. Square ends align to the
// mask boundary. The outer bend has a 30-unit inner radius.
function mark(t, small = false) {
  return `  <g fill="${t.violet}">
    <path d="M6 6H22V48A30 30 0 0 0 52 78H94V94H52A46 46 0 0 1 6 48Z"/>
    <path d="M33 6H49V48A3 3 0 0 0 52 51H94V67H52A19 19 0 0 1 33 48Z"/>
    <circle cx="78" cy="22" r="${small ? 16 : 15}"/>
  </g>`;
}

// Give the glyph its own light tile on desktop launchers of either appearance.
function icon(small = false) {
  return `  <rect x="1" y="1" width="98" height="98" rx="22" fill="white" stroke="#E8E4F3" stroke-width="1.5"/>
  <g transform="translate(14 14) scale(.72)">${mark(themes.light, small)}</g>`;
}

// Lettering is paths, so site, wheel and offline copies need no font files.
function lockup(t) {
  const tee = "M0 4H14V20H29V32H14V59Q14 67 22 67H29V79H19Q0 79 0 60V32H-8V20H0Z";
  return `  <g transform="translate(9 22)">${mark(t)}</g>
  <g transform="translate(135 30)" fill="${t.ink}" fill-rule="evenodd">
    <path d="M0 0H14V79H0Z"/>
    <path d="M70 20H84V79H70V71C66 77 59 81 51 81C34 81 23 68 23 50C23 32 34 19 51 19C59 19 66 22 70 28ZM54 31C44 31 37 39 37 50S44 69 54 69S71 61 71 50S64 31 54 31Z"/>
    <path d="M90 20H105L122 63L137 20H152L127 85Q121 101 105 101H97V89H104Q113 89 115 79Z"/>
    <path d="M181 19C199 19 212 32 212 50S199 81 181 81S150 68 150 50S163 19 181 19ZM181 31C171 31 164 39 164 50S171 69 181 69S198 61 198 50S191 31 181 31Z"/>
    <path d="M220 20H234V54C234 64 239 69 247 69S262 63 262 52V20H276V79H262V72C258 78 252 81 243 81C229 81 220 72 220 56Z"/>
    <path transform="translate(292)" d="${tee}"/>
    <g fill="${t.violet}">
      <path transform="translate(339)" d="${tee}"/>
      <path d="M377 0H391V47L416 20H434L408 47L436 79H418L398 56L391 63V79H377Z"/>
    </g>
  </g>`;
}

for (const style of ["light", "dark"]) {
  exportArt("mark-" + style, 100, 100, mark(themes[style]), 512);
  exportArt("lockup-" + style, 576, 144, lockup(themes[style]), 1152);
}
exportArt("lockup", 576, 144, lockup(themes.neutral), 1152);
exportArt("favicon", 100, 100, icon(true), 64, false);
exportArt("../desktop/linux/layouttk", 100, 100, icon(), 256, false);

// A side-coupled ring and bus on a fine placement grid.
const bends = Array.from({length: 7}, (_, i) => {
  const r = 204 + 23*i;
  return `    <path d="M${961-r} -10V296A${r} ${r} 0 0 0 961 ${296+r}H1210"/>`;
}).join("\n");
exportArt("social", 1200, 630, `  <defs>
    <pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse">
      <circle cx="1" cy="1" r="1.1" fill="#E5DEF5"/>
    </pattern>
  </defs>
  <rect width="1200" height="630" fill="#FFFFFF"/>
  <rect x="576" width="624" height="630" fill="url(#grid)"/>
  <g fill="none" stroke-width="3" stroke="#D7C9FA">
${bends}
  </g>
  <g fill="none" stroke="#6D3DE1" stroke-width="13">
    <path d="M798 -10V296A163 163 0 0 0 961 459H1210"/>
    <circle cx="959" cy="297" r="122"/>
  </g>
  <path d="M959 276V318M938 297H980M1094 78V100M1083 89H1105" fill="none" stroke="#A187E6" stroke-width="2"/>
  <g transform="translate(68 204) scale(.88)">${lockup(themes.light)}</g>
  <text x="82" y="382" fill="#655F73" font-family="Arial, sans-serif" font-size="33">GDSII &amp; OASIS layout toolkit</text>`, 1200);

// Windows reads a PNG payload per size from this little-endian ICO directory.
const sizes = [16, 24, 32, 48, 64, 128, 256];
const header = Buffer.alloc(6 + 16 * sizes.length);
header.writeUInt16LE(1, 2);
header.writeUInt16LE(sizes.length, 4);
let offset = header.length;
const icons = sizes.map((size, index) => {
  const bytes = exportArt("", 100, 100, icon(size <= 32), size, false);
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
