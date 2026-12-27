import {measure} from "./photo-measures.mjs";

self.onmessage = ({data}) => {
  const result = measure(data.pixels, data.width, data.height);
  self.postMessage(result, Object.values(result.maps).map(map => map.buffer));
};
