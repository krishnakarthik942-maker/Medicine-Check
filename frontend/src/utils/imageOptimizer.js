/**
 * Client-side image inspection, resizing, and JPEG compression for fast, reliable OCR uploads.
 * Preserves readable medicine names, strengths, and batch/expiry details while avoiding multi-megabyte uploads.
 */

export async function optimizeImageForUpload(
  file,
  { maxDim = 1600, quality = 0.85, skipBelowBytes = 450 * 1024 } = {}
) {
  const t0 = typeof performance !== 'undefined' ? performance.now() : Date.now();
  if (!file || typeof document === 'undefined' || typeof Image === 'undefined') {
    return { file, originalBytes: file?.size || 0, optimizedBytes: file?.size || 0, resized: false, durationMs: 0 };
  }

  // Only process raster image types supported by canvas; leave PDFs or non-images untouched
  if (!file.type || !file.type.startsWith('image/')) {
    return { file, originalBytes: file.size || 0, optimizedBytes: file.size || 0, resized: false, durationMs: 0 };
  }

  try {
    const objectUrl = URL.createObjectURL(file);
    const img = await new Promise((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = reject;
      el.src = objectUrl;
    });
    URL.revokeObjectURL(objectUrl);

    const w = img.naturalWidth || img.width || 0;
    const h = img.naturalHeight || img.height || 0;
    if (!w || !h) {
      return { file, originalBytes: file.size, optimizedBytes: file.size, resized: false, durationMs: 0 };
    }

    // Preserve already-compact images untouched to avoid unnecessary re-encoding
    if (Math.max(w, h) <= maxDim && file.size <= skipBelowBytes) {
      const dt = (typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0;
      return {
        file,
        originalBytes: file.size,
        optimizedBytes: file.size,
        width: w,
        height: h,
        resized: false,
        durationMs: Math.round(dt),
      };
    }

    const scale = Math.max(w, h) > maxDim ? maxDim / Math.max(w, h) : 1;
    const targetW = Math.max(1, Math.round(w * scale));
    const targetH = Math.max(1, Math.round(h * scale));

    const canvas = document.createElement('canvas');
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      return { file, originalBytes: file.size, optimizedBytes: file.size, resized: false, durationMs: 0 };
    }
    ctx.drawImage(img, 0, 0, targetW, targetH);

    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality));
    if (!blob || blob.size >= file.size) {
      const dt = (typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0;
      return {
        file,
        originalBytes: file.size,
        optimizedBytes: file.size,
        width: w,
        height: h,
        resized: false,
        durationMs: Math.round(dt),
      };
    }

    const cleanName = (file.name || 'upload.jpg').replace(/\.[^.]+$/, '') + '.jpg';
    const optimizedFile = new File([blob], cleanName, { type: 'image/jpeg', lastModified: Date.now() });
    const dt = (typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0;
    return {
      file: optimizedFile,
      originalBytes: file.size,
      optimizedBytes: optimizedFile.size,
      width: targetW,
      height: targetH,
      resized: true,
      durationMs: Math.round(dt),
    };
  } catch {
    return { file, originalBytes: file.size || 0, optimizedBytes: file.size || 0, resized: false, durationMs: 0 };
  }
}
