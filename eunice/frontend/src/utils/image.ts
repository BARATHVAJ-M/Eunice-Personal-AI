import type { PendingImage } from '../types/eunice';

export function downscaleImageFile(file: File, maxDim = 768): Promise<PendingImage> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || '');
      const img = new Image();
      img.onload = () => {
        const w = img.width || 1;
        const h = img.height || 1;
        const scale = Math.min(1, maxDim / Math.max(w, h));
        const targetW = Math.max(1, Math.round(w * scale));
        const targetH = Math.max(1, Math.round(h * scale));

        const canvas = document.createElement('canvas');
        canvas.width = targetW;
        canvas.height = targetH;
        const ctx = canvas.getContext('2d');
        if (!ctx) {
          reject(new Error('Canvas context unavailable.'));
          return;
        }
        ctx.drawImage(img, 0, 0, targetW, targetH);
        const resizedUrl = canvas.toDataURL('image/jpeg', 0.82);
        const base64 = resizedUrl.replace(/^data:image\/[a-zA-Z0-9+.-]+;base64,/, '');
        resolve({
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          previewUrl: resizedUrl,
          base64,
          name: file.name || 'image.jpg',
        });
      };
      img.onerror = () => reject(new Error('Could not decode image.'));
      img.src = dataUrl;
    };
    reader.onerror = () => reject(new Error('Could not read image file.'));
    reader.readAsDataURL(file);
  });
}

export function resolveImageSrc(raw: string): string {
  const s = String(raw || '').trim();
  if (!s) return '';
  if (s.startsWith('data:image/') || s.startsWith('/api/media/') || s.startsWith('http://') || s.startsWith('https://')) {
    return s;
  }
  return `data:image/jpeg;base64,${s}`;
}
