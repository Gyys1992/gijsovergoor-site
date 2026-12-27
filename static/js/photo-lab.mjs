import {measure} from "./photo-measures.mjs";

const byId = id => document.getElementById(id);
const field = byId("files");
const originals = byId("espresso");
const list = byId("comparisons");
const message = byId("message");
const table = byId("all-measures");
const panel = byId("photo-lab");
const maps = byId("maps");
const maxSide = 512;
const samples = [
  {name: "Studio", alt: "A cream espresso cup on a plain, warm white surface."},
  {name: "Color backdrop", alt: "An espresso cup on an orange table against a blue wall."},
  {name: "Café table", alt: "An espresso cup among coffee beans, pastries and a striped napkin."}
];
const dimensions = {
  color: {
    name: "color complexity",
    explanation: "A vivid palette and a wider spread of colors raise this score.",
    map: "Brighter pixels show greater chroma. The score also reflects how widely colors vary across the photo."
  },
  brightness: {
    name: "luminance variation",
    explanation: "A more even spread across many brightness levels raises this score.",
    map: "The map shows the brightness levels used for the calculation. An even mix of shades gives higher entropy."
  },
  edges: {
    name: "edge density",
    explanation: "Outlines, textures and sharp contrasts add edges. The percentage is the share of pixels marked as edges.",
    map: "White lines are detected edges. The score is the percentage of white pixels."
  }
};
let photos = [];
let source = "";
let warning = "";
let runner;
let useWorker = Boolean(window.Worker);

function setBusy(value) {
  panel.setAttribute("aria-busy", String(value));
  for (const control of panel.querySelectorAll("button, input")) control.disabled = value;
}

async function analyze(frame) {
  if (useWorker) {
    try {
      runner ??= new Worker(new URL("./photo-worker.mjs", import.meta.url), {type: "module"});
      return await new Promise((resolve, reject) => {
        runner.onmessage = event => resolve(event.data);
        runner.onmessageerror = runner.onerror = reject;
        runner.postMessage({width: frame.width, height: frame.height, pixels: frame.data});
      });
    } catch {
      runner?.terminate();
      useWorker = false;
    }
  }
  // Older browsers without module workers can still run the same local calculation.
  return measure(frame.data, frame.width, frame.height);
}

async function readImage(image, name, offset = 0, width = image.naturalWidth) {
  const height = image.naturalHeight;
  const factor = Math.min(1, maxSide / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(width * factor));
  canvas.height = Math.max(1, Math.round(height * factor));
  const ctx = canvas.getContext("2d", {alpha: false});
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.imageSmoothingQuality = "high";
  // Keep the resampling kernel away from adjacent panels in the contact sheet.
  const inset = image === originals ? 3 : 0;
  ctx.drawImage(image, offset + inset, inset, width - 2 * inset, height - 2 * inset,
    0, 0, canvas.width, canvas.height);
  const frame = ctx.getImageData(0, 0, canvas.width, canvas.height);
  return {name, frame, ...await analyze(frame)};
}

async function fromFile(file) {
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
    throw new Error("Unsupported image");
  }
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    return await readImage(image, file.name);
  } finally {
    URL.revokeObjectURL(url);
  }
}

function draw(canvas, photo, key) {
  const {frame} = photo;
  canvas.width = frame.width;
  canvas.height = frame.height;
  const ctx = canvas.getContext("2d");
  if (!maps.checked) {
    canvas.setAttribute("aria-label", photo.alt ?? photo.name);
    ctx.putImageData(frame, 0, 0);
    return;
  }
  canvas.setAttribute("aria-label", photo.name + ", " + dimensions[key].name + " map");
  const pixels = photo.maps[key];
  const output = ctx.createImageData(frame.width, frame.height);
  for (let i = 0; i < pixels.length; i++) {
    output.data.fill(pixels[i], 4 * i, 4 * i + 3);
    output.data[4 * i + 3] = 255;
  }
  ctx.putImageData(output, 0, 0);
}

function format(value, key) {
  return value.toFixed(2) + (key === "edges" ? "%" : "");
}

function render() {
  const key = panel.querySelector('input[name="dimension"]:checked').value;
  const metric = dimensions[key];
  const sorted = photos.slice().sort((a, b) => b.scores[key] - a.scores[key]);
  const body = table.querySelector("tbody");
  body.replaceChildren();
  list.replaceChildren();
  for (const photo of sorted) {
    const item = byId("photo-item").content.cloneNode(true);
    draw(item.querySelector("canvas"), photo, key);
    item.querySelector(".photo-name").textContent = photo.name;
    item.querySelector(".score").textContent = format(photo.scores[key], key);
    list.append(item);
    const row = body.insertRow();
    const name = document.createElement("th");
    name.scope = "row";
    name.textContent = photo.name;
    row.append(name);
    for (const field of Object.keys(dimensions)) {
      row.insertCell().textContent = format(photo.scores[field], field);
    }
  }
  list.dataset.size = String(photos.length);
  const note = byId("map-note");
  note.hidden = table.hidden = !photos.length;
  note.textContent = maps.checked ? metric.map : metric.explanation;
  message.textContent = [warning, source, photos.length > 1 ?
    "Highest to lowest " + metric.name + "." : ""].filter(Boolean).join(" ");
}

// Process one full-size file at a time. Keep only the smaller pixels and maps for reordering.
async function load(files) {
  const selected = files ? Array.from(files) : null;
  if (selected && !selected.length) return;
  setBusy(true);
  const next = [];
  warning = "";
  try {
    if (!selected) {
      message.textContent = "Measuring the coffee photos…";
      await originals.decode();
      // WebKit may resolve decode() before the first paint has usable canvas pixels.
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const width = originals.naturalWidth / 3;
      for (const [index, {name, alt}] of samples.entries()) {
        const photo = await readImage(originals, name, index * width, width);
        // All three known examples contain detail. Never present a blank crop as a measurement.
        if (photo.scores.brightness === 0) throw new Error("Blank sample");
        next.push({...photo, alt});
      }
      source = "Three AI-generated examples.";
    } else {
      const batch = selected.slice(0, 8);
      for (const [index, file] of batch.entries()) {
        message.textContent = "Measuring photo " + (index + 1) + " of " + batch.length + "…";
        try {
          next.push(await fromFile(file));
        } catch {
          // Continue processing readable files in the same selection.
        }
      }
      const failed = batch.length - next.length;
      if (selected.length > batch.length) warning = "Only the first eight files were selected. ";
      if (failed) warning += failed + (failed === 1 ? " file" : " files") + " could not be read. Choose JPG, PNG or WebP.";
      if (next.length) source = next.length === 1 ? "One local photo." : next.length + " local photos.";
    }
    if (next.length) {
      photos = next;
      byId("sample-view").hidden = true;
    } else if (photos.length) warning += " The previous results are still shown.";
    render();
  } catch {
    message.textContent = "The examples could not be measured. Try choosing a JPG, PNG or WebP photo.";
  } finally {
    field.value = "";
    byId("chooser").hidden = false;
    byId("sorting").hidden = !photos.length;
    setBusy(false);
  }
}

field.addEventListener("change", () => load(field.files));
byId("samples").addEventListener("click", () => load());
byId("sorting").addEventListener("change", render);
load();
