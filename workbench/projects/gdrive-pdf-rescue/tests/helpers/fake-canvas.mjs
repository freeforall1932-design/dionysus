/**
 * A canvas stand-in with exactly the API surface the PDF writer uses, for unit
 * tests that must not need a browser. `toDataURL` returns a real JPEG data URL
 * produced by jpeg-js, so the assembler exercises its real code path.
 */
import jpeg from "jpeg-js";

export class FakeCanvas {
  constructor(width = 0, height = 0) {
    this.width = width;
    this.height = height;
  }

  getContext() {
    const canvas = this;
    return {
      canvas,
      fillStyle: "#fff",
      imageSmoothingEnabled: true,
      imageSmoothingQuality: "high",
      fillRect() {},
      drawImage() {},
      getImageData(_x, _y, width, height) {
        const data = new Uint8ClampedArray(width * height * 4);
        for (let index = 0; index < data.length; index += 4) {
          data[index] = 240;
          data[index + 1] = 244;
          data[index + 2] = 250;
          data[index + 3] = 255;
        }
        return { data, width, height };
      },
    };
  }

  toDataURL(type = "image/png", quality = 0.92) {
    if (!/jpeg|jpg/.test(type)) {
      // 1x1 transparent PNG, valid enough for jsPDF's PNG path in tests.
      return "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";
    }
    const width = Math.max(1, this.width);
    const height = Math.max(1, this.height);
    const data = Buffer.alloc(width * height * 4);
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        const offset = (y * width + x) * 4;
        const border = x < 2 || y < 2 || x >= width - 2 || y >= height - 2;
        data[offset] = border ? 200 : 245;
        data[offset + 1] = border ? 40 : 248;
        data[offset + 2] = border ? 40 : 252;
        data[offset + 3] = 255;
      }
    }
    const encoded = jpeg.encode({ data, width, height }, Math.round(Math.min(1, Math.max(0.1, quality)) * 100));
    return `data:image/jpeg;base64,${encoded.data.toString("base64")}`;
  }
}
