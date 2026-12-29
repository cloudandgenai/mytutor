import { useEffect, useRef, useState } from 'react';
import { shrink } from '../photo';

interface Props { onPhoto(photo: Blob): void; onClose(): void }

/** Live camera with a Capture button. Where the browser blocks it, the phone's own camera or a file is used. */
export function Camera({ onPhoto, onClose }: Props) {
  const video = useRef<HTMLVideoElement>(null);
  const [live, setLive] = useState(false);
  const [problem, setProblem] = useState('');

  useEffect(() => {
    let stream: MediaStream | undefined;
    let closed = false;
    const stop = () => stream?.getTracks().forEach((t) => t.stop());
    navigator.mediaDevices?.getUserMedia({ video: { facingMode: 'environment', width: { ideal: 1920 } } }).then((s) => {
      stream = s;
      if (closed) return stop();
      video.current!.srcObject = s;
      setLive(true);
    }).catch(() => setLive(false));
    return () => { closed = true; stop(); };
  }, []);

  const take = async (source: Blob | HTMLVideoElement) => {
    try {
      onPhoto(await shrink(source));
    } catch (error) {
      setProblem((error as Error).message);
    }
  };

  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-label="Show your notebook">
      <div className="camera">
        <h2>Show your notebook</h2>
        <p>Fill the picture with your work for this question. Leave out other questions.</p>
        <video ref={video} autoPlay playsInline muted hidden={!live} />
        {problem && <p role="alert" className="problem">{problem}</p>}
        <div className="row">
          {live && <button className="main" onClick={() => take(video.current!)}>Capture</button>}
          <label className="button">
            {live ? 'Use a saved photo' : 'Take or choose a photo'}
            <input type="file" accept="image/*" capture={live ? undefined : 'environment'}
              onChange={(e) => e.target.files?.[0] && take(e.target.files[0])} />
          </label>
          <button onClick={onClose}>Cancel</button>
        </div>
      </div>
    </div>
  );
}
