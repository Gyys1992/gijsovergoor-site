/* Browser implementation of the three feature measures in Overgoor et al. (2022).
 * Based on Gyys1992/IJRM_visual_complexity at 12f65c7. See ijrm-license.txt.
 * The Canny implementation below is a browser approximation of MATLAB edge().
 */
const linear = Float64Array.from({length: 256}, (_, value) => {
  const x = value / 255;
  const y = ((x + 0.099) / 1.099) ** (1 / 0.45);
  return y < 0.018 ? x / 4.5138 : y;
});
const gamma = Uint8Array.from({length: 256}, (_, value) => Math.round(255 * Math.sqrt(value / 255)));

function labCurve(t) {
  return t < 0.008856 ? t * (841 / 108) + 4 / 29 : Math.cbrt(t);
}

// A separable Gaussian, sigma sqrt(2), with replicated edge pixels.
const gaussian = Float64Array.from({length: 11}, (_, i) => Math.exp(-((i - 5) ** 2) / 4));
const total = gaussian.reduce((a, b) => a + b, 0);
for (let i = 0; i < gaussian.length; i++) gaussian[i] /= total;

function smooth(source, width, height, horizontal) {
  const output = new Float32Array(source.length);
  const last = horizontal ? width - 1 : height - 1;
  const stride = horizontal ? 1 : width;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = y * width + x;
      const center = horizontal ? x : y;
      let sum = 0;
      for (let k = -5; k <= 5; k++) {
        const offset = Math.max(0, Math.min(last, center + k)) - center;
        sum += source[i + stride * offset] * gaussian[k + 5];
      }
      output[i] = sum;
    }
  }
  return output;
}

function canny(gray, width, height) {
  const n = width * height;
  const edges = new Uint8Array(n);
  const input = smooth(smooth(gray, width, height, true), width, height, false);
  const magnitude = new Float32Array(n);
  const direction = new Int32Array(n);
  let maximum = 0;
  for (let y = 1; y < height - 1; y++) {
    for (let x = 1; x < width - 1; x++) {
      const i = y * width + x;
      const dx = input[i + 1] - input[i - 1];
      const dy = input[i + width] - input[i - width];
      magnitude[i] = Math.hypot(dx, dy);
      maximum = Math.max(maximum, magnitude[i]);
      // Quantize the gradient to one of four axes for non-maximum suppression.
      const a = Math.abs(dx);
      const b = Math.abs(dy);
      direction[i] = b <= 0.414214 * a ? 1 : a <= 0.414214 * b ? width :
        dx * dy > 0 ? width + 1 : width - 1;
    }
  }
  if (maximum === 0) return {edges, density: 0};

  // Choose the upper threshold from the 70th percentile of gradient magnitude.
  const histogram = new Uint32Array(64);
  for (const value of magnitude) histogram[Math.min(63, Math.floor(64 * value / maximum))]++;
  let count = 0;
  let bin = 0;
  while (count < n * 0.7 && bin < histogram.length) count += histogram[bin++];
  const high = maximum * bin / histogram.length;
  const low = 0.4 * high;
  const queue = new Int32Array(n);
  let length = 0;
  for (let i = 0; i < n; i++) {
    const m = magnitude[i];
    if (m < low || m <= magnitude[i - direction[i]] || m < magnitude[i + direction[i]]) continue;
    if (m >= high) {
      queue[length++] = i;
      edges[i] = 255;
    } else edges[i] = 1;
  }
  // Retain weak edges connected to strong ones. The unmarked border bounds the walk.
  const neighbors = [-width-1, -width, -width+1, -1, 1, width-1, width, width+1];
  for (let front = 0; front < length; front++) {
    for (const offset of neighbors) {
      const neighbor = queue[front] + offset;
      if (edges[neighbor] === 1) {
        edges[neighbor] = 255;
        queue[length++] = neighbor;
      }
    }
  }
  for (let i = 0; i < n; i++) if (edges[i] === 1) edges[i] = 0;
  return {edges, density: length / n};
}

export function measure(pixels, width, height) {
  const n = width * height;
  if (!Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1 ||
      pixels.length !== 4 * n) throw new Error("Invalid RGBA dimensions");
  const brightness = new Uint8Array(n);
  const color = new Uint8ClampedArray(n);
  const gray = new Uint8Array(n);
  const frequency = new Uint32Array(256);
  let meanA = 0, meanB = 0, spread = 0, chroma = 0;
  for (let i = 0; i < n; i++) {
    const r = pixels[4 * i], g = pixels[4 * i + 1], b = pixels[4 * i + 2];
    // Match the 8-bit arithmetic and gamma step of luminance_complexity.m.
    const y = Math.round(0.299 * gamma[r]) + Math.round(0.587 * gamma[g]) + Math.round(0.114 * gamma[b]);
    brightness[i] = Math.min(255, y);
    frequency[brightness[i]]++;
    gray[i] = Math.round(0.2989360213 * r + 0.5870430745 * g + 0.1140209042 * b);

    // D65 Lab with the inverse RGB transform used by the research code.
    const R = linear[r], G = linear[g], B = linear[b];
    const X = labCurve((0.412453220144 * R + 0.357579581294 * G + 0.180422589971 * B) / 0.950456);
    const Y = labCurve(0.212671121341 * R + 0.715159205311 * G + 0.072168776776 * B);
    const Z = labCurve((0.019333816462 * R + 0.119193540207 * G + 0.950226922290 * B) / 1.088754);
    const labA = 500 * (X - Y);
    const labB = 200 * (Y - Z);
    const c = Math.hypot(labA, labB);
    color[i] = 2 * c; // display only, never used in the score
    chroma += c;
    const da = labA - meanA, db = labB - meanB;
    meanA += da / (i + 1);
    meanB += db / (i + 1);
    spread += da * (labA - meanA) + db * (labB - meanB);
  }
  let entropy = 0;
  for (const count of frequency) {
    if (count) entropy -= count / n * Math.log(count / n);
  }
  const {edges, density} = canny(gray, width, height);
  return {
    scores: {
      color: 0.94 * chroma / n + Math.sqrt(Math.max(0, spread) / Math.max(1, n - 1)),
      brightness: entropy,
      edges: 100 * density
    },
    maps: {color, brightness, edges}
  };
}
