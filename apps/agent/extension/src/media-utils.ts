export function looksLikeVideoBytes(buffer: ArrayBuffer): boolean {
  if (buffer.byteLength < 4) return false;
  const headerLength = Math.min(buffer.byteLength, 64);
  const header = new Uint8Array(buffer, 0, headerLength);
  for (let index = 0; index + 3 < header.length; index += 1) {
    if (
      header[index] === 0x66 &&
      header[index + 1] === 0x74 &&
      header[index + 2] === 0x79 &&
      header[index + 3] === 0x70
    ) {
      return true;
    }
  }
  return (
    header[0] === 0x1a &&
    header[1] === 0x45 &&
    header[2] === 0xdf &&
    header[3] === 0xa3
  );
}
