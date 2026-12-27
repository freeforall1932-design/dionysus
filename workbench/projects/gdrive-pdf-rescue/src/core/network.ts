/**
 * Bounded response reading for network inputs.
 *
 * A Range header is only a request: a server may ignore it and return the whole
 * resource. These helpers therefore read the Response body incrementally and
 * cancel it as soon as the requested prefix (or byte limit) is reached.
 */

export class ResponseTooLargeError extends Error {
  constructor(limit: number) {
    super(`response exceeds the ${limit}-byte limit`);
    this.name = "ResponseTooLargeError";
  }
}

function declaredLength(response: Response): number | null {
  const value = response.headers?.get?.("content-length");
  if (value === null || value === undefined || value === "") return null;
  const length = Number(value);
  return Number.isFinite(length) && length >= 0 ? length : null;
}

function readerFor(response: Response): ReadableStreamDefaultReader<Uint8Array> {
  const body = response.body;
  if (!body || typeof body.getReader !== "function") {
    throw new Error("response does not provide a readable body");
  }
  return body.getReader() as ReadableStreamDefaultReader<Uint8Array>;
}

async function cancel(reader: ReadableStreamDefaultReader<Uint8Array>): Promise<void> {
  try {
    await reader.cancel();
  } catch {
    // The response may already be closed; the size decision still stands.
  }
}

/** Read at most `limit` bytes, returning a prefix and cancelling the body. */
export async function readResponsePrefix(response: Response, limit = 1024): Promise<Uint8Array> {
  if (!Number.isInteger(limit) || limit < 1) throw new RangeError("limit must be a positive integer");
  // A short declared response is still read through the same bounded path.
  const reader = readerFor(response);
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (total < limit) {
      const { done, value } = await reader.read();
      if (done) break;
      if (!value || value.byteLength === 0) continue;
      const remaining = limit - total;
      const chunk = value.byteLength > remaining ? value.subarray(0, remaining) : value;
      chunks.push(chunk);
      total += chunk.byteLength;
      if (chunk.byteLength < value.byteLength || total >= limit) {
        await cancel(reader);
        break;
      }
    }
  } catch (error) {
    await cancel(reader);
    throw error;
  } finally {
    // Do not leave a response stream open when the caller stops at a prefix.
    if (total >= limit) await cancel(reader);
  }
  const output = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    output.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return output;
}

/** Read a complete response, refusing to allocate beyond `limit` bytes. */
export async function readResponseBytes(response: Response, limit: number): Promise<Uint8Array> {
  if (!Number.isInteger(limit) || limit < 1) throw new RangeError("limit must be a positive integer");
  const declared = declaredLength(response);
  if (declared !== null && declared > limit) {
    await cancel(readerFor(response));
    throw new ResponseTooLargeError(limit);
  }

  const reader = readerFor(response);
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (!value || value.byteLength === 0) continue;
      if (total + value.byteLength > limit) {
        await cancel(reader);
        throw new ResponseTooLargeError(limit);
      }
      chunks.push(value);
      total += value.byteLength;
    }
  } catch (error) {
    if (error instanceof ResponseTooLargeError) throw error;
    await cancel(reader);
    throw error;
  }
  const output = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    output.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return output;
}
