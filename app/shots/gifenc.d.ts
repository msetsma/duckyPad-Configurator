// The parts of gifenc (no bundled types) that shots/gif.ts uses.
declare module 'gifenc' {
  type Palette = number[][];
  interface Encoder {
    writeFrame(index: Uint8Array, width: number, height: number, opts: {
      palette: Palette; delay: number; transparent?: boolean; transparentIndex?: number; dispose?: number;
    }): void;
    finish(): void;
    bytes(): Uint8Array;
  }
  const gifenc: {
    GIFEncoder(): Encoder;
    quantize(rgba: Uint8Array | Buffer, maxColors: number): Palette;
    applyPalette(rgba: Uint8Array | Buffer, palette: Palette): Uint8Array;
  };
  export default gifenc;
}
