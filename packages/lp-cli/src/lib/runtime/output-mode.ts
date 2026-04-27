// Process-wide output flags. Set in main() after argv parse; read by
// helpers that run before a command handler is reached. JSON wins over
// quiet on conflict (warning.flag_conflict surfaces the override).

let jsonOutput = false;
let quietOutput = false;
let colorEnabled = false;

export function setJsonOutput(flag: boolean): void {
  jsonOutput = flag;
}

export function getJsonOutput(): boolean {
  return jsonOutput;
}

export function setQuietOutput(flag: boolean): void {
  quietOutput = flag;
}

export function getQuietOutput(): boolean {
  return quietOutput;
}

export function setColorEnabled(flag: boolean): void {
  colorEnabled = flag;
}

export function getColorEnabled(): boolean {
  return colorEnabled;
}
