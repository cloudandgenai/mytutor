const MAX_SIDE = 1600;

/** A JPEG no larger than the reader needs, drawn the right way up. */
export async function shrink(source: Blob | HTMLVideoElement): Promise<Blob> {
  let picture: ImageBitmap | HTMLVideoElement;
  let width: number;
  let height: number;
  if (source instanceof HTMLVideoElement) {
    [picture, width, height] = [source, source.videoWidth, source.videoHeight];
  } else {
    picture = await createImageBitmap(source).catch(() => {
      throw new Error("I can't open that picture. Please use a JPG or PNG photo.");
    });
    ({ width, height } = picture);
  }
  const scale = Math.min(1, MAX_SIDE / Math.max(width, height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  canvas.getContext('2d')!.drawImage(picture, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('The camera gave no picture. Try again.'))), 'image/jpeg', 0.9));
}
