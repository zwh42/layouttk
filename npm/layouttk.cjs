#!/usr/bin/env node
const { spawnSync } = require('node:child_process');
const { join } = require('node:path');

const platform = process.platform + '-' + process.arch;
const executable = {
  'darwin-arm64': 'darwin-arm64',
  'darwin-x64': 'darwin-x64',
  'linux-arm64': 'linux-arm64',
  'linux-x64': 'linux-x64',
  'win32-x64': 'win32-x64.exe',
}[platform];

if (!executable) {
  console.error('layouttk has no bundled CLI for ' + platform + '. See https://github.com/zwh42/layouttk/releases');
  process.exit(1);
}

const result = spawnSync(join(__dirname, 'bin', executable), process.argv.slice(2), {
  stdio: 'inherit',
});
if (result.error) console.error(result.error.message);
if (result.signal) process.kill(process.pid, result.signal);
process.exitCode = result.status ?? 1;
