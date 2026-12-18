/* Render at phone width. Long captures feed one PNG stream, so neither the
   layout width nor the pixel density depends on the length of the chat. */
window.SakiChatPng = (() => {
  const width = 430, scale = 2, strip = 4096;
  const crcTable = Uint32Array.from({ length: 256 }, (_, n) => {
    for (let i = 0; i < 8; i++) n = (n >>> 1) ^ ((n & 1) ? 0xedb88320 : 0);
    return n;
  });

  function chunk(type, data = new Uint8Array()) {
    const bytes = new Uint8Array(12 + data.length);
    const view = new DataView(bytes.buffer);
    view.setUint32(0, data.length);
    bytes.set(new TextEncoder().encode(type), 4);
    bytes.set(data, 8);
    let crc = -1;
    for (let i = 4; i < bytes.length - 4; i++) crc = (crc >>> 8) ^ crcTable[(crc ^ bytes[i]) & 255];
    view.setUint32(bytes.length - 4, ~crc);
    return bytes;
  }

  async function longPng(first, height, paint) {
    const header = new Uint8Array(13);
    const view = new DataView(header.buffer);
    view.setUint32(0, width * scale);
    view.setUint32(4, height * scale);
    header.set([8, 6], 8); // 8-bit RGBA
    const parts = [new Uint8Array([137,80,78,71,13,10,26,10]), chunk('IHDR', header)];
    const stream = new CompressionStream('deflate');
    const writer = stream.writable.getWriter();
    const read = stream.readable.pipeTo(new WritableStream({
      write(bytes) { parts.push(chunk('IDAT', bytes)); }
    }));
    async function encode() {
      try {
        for (let y = 0; y < height; y += strip) {
          const canvas = y ? await paint(y) : first;
          const ctx = canvas.getContext('2d');
          const stride = canvas.width * 4;
          for (let row = 0; row < canvas.height; row += 128) {
            const count = Math.min(128, canvas.height - row);
            const pixels = ctx.getImageData(0, row, canvas.width, count).data;
            const rows = new Uint8Array((stride + 1) * count);
            for (let i = 0; i < count; i++) {
              // Each scanline starts with PNG filter 0.
              rows.set(pixels.subarray(i * stride, (i + 1) * stride), i * (stride + 1) + 1);
            }
            await writer.write(rows);
          }
          canvas.width = 0;
        }
        await writer.close();
      } catch (error) {
        await writer.abort(error);
        throw error;
      }
    }
    await Promise.all([read, encode()]);
    return new Blob([...parts, chunk('IEND')], { type: 'image/png' });
  }

  return async function capture(target, signal) {
    const streamable = typeof CompressionStream === 'function' && typeof WritableStream === 'function';
    let height;
    async function paint(y) {
      signal.throwIfAborted();
      const options = {
        width, scale, y, windowWidth: width, scrollX: 0, scrollY: 0,
        useCORS: true, logging: false, backgroundColor: '#fff',
        // html2canvas 1.4.1 reads height after onclone. Measure in the actual
        // mobile viewport, including its media queries and loaded fonts.
        async onclone(doc, root) {
          await doc.fonts?.ready;
          const measured = Math.ceil(root.getBoundingClientRect().height);
          if (!height) height = measured;
          if (!height || measured !== height) throw new Error('Unstable chat layout');
          options.height = streamable ? Math.min(strip, height - y) : height;
        }
      };
      const canvas = await html2canvas(target, options);
      signal.throwIfAborted();
      if (canvas.width !== width * scale || canvas.height !== options.height * scale) {
        throw new Error('Unexpected capture size');
      }
      return canvas;
    }
    const first = await paint(0);
    if (streamable && height > strip) return longPng(first, height, paint);
    try {
      return await new Promise((resolve, reject) => first.toBlob(
        blob => blob ? resolve(blob) : reject(new Error('PNG unavailable')), 'image/png'));
    } finally {
      first.width = 0;
    }
  };
})();
