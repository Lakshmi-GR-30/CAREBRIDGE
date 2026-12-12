import { useEffect, useId, useRef, useState } from 'react';
import {
  Camera,
  X,
  RefreshCw,
  UploadCloud,
  AlertCircle,
  Loader2,
  Lock,
} from 'lucide-react';

export default function CameraScannerModal({
  isOpen,
  onClose,
  onCaptureFile,
  onFallbackFilePicker,
}) {
  const dialogRef = useRef(null);
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const titleId = useId();

  const [facingMode, setFacingMode] = useState('environment');
  const [cameraStatus, setCameraStatus] = useState('idle'); // idle | starting | ready | error
  const [errorText, setErrorText] = useState('');

  const stopCameraStream = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  };

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (isOpen) {
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) {
      stopCameraStream();
      setCameraStatus('idle');
      setErrorText('');
      return undefined;
    }

    let cancelled = false;

    const startCamera = async () => {
      stopCameraStream();
      setCameraStatus('starting');
      setErrorText('');

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setCameraStatus('error');
        setErrorText(
          'Live camera access is not supported in this browser or context. You can still upload a prescription photo or PDF below.'
        );
        return;
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: facingMode },
            width: { ideal: 1920 },
            height: { ideal: 1080 },
          },
          audio: false,
        });

        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }

        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play().catch(() => {});
        }
        setCameraStatus('ready');
      } catch (err) {
        if (cancelled) return;
        setCameraStatus('error');
        if (err?.name === 'NotAllowedError' || err?.name === 'PermissionDeniedError') {
          setErrorText(
            'Camera permission was denied. Allow camera access in your browser address bar, or upload a prescription image/PDF instead.'
          );
        } else if (err?.name === 'NotFoundError' || err?.name === 'DevicesNotFoundError') {
          setErrorText(
            'No camera device was detected on this computer. Please upload a prescription image or PDF file instead.'
          );
        } else {
          setErrorText(
            `Unable to start camera (${err?.message || 'unknown error'}). You can upload a prescription file instead.`
          );
        }
      }
    };

    startCamera();

    return () => {
      cancelled = true;
      stopCameraStream();
    };
  }, [isOpen, facingMode]);

  const handleClose = () => {
    stopCameraStream();
    onClose();
  };

  const handleCapture = () => {
    const video = videoRef.current;
    if (!video || cameraStatus !== 'ready') return;

    const width = video.videoWidth || 1280;
    const height = video.videoHeight || 720;
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, width, height);

    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const file = new File([blob], `prescription_scan_${Date.now()}.jpg`, {
          type: 'image/jpeg',
        });
        stopCameraStream();
        onClose();
        onCaptureFile(file);
      },
      'image/jpeg',
      0.92
    );
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        handleClose();
      }}
      className="m-auto w-[95vw] max-w-2xl rounded-2xl border border-white/15 bg-zinc-950 p-0 text-white shadow-2xl backdrop:bg-black/80 backdrop:backdrop-blur-sm"
    >
      <div className="flex items-center justify-between border-b border-white/10 bg-gradient-to-r from-[#1a0505] to-zinc-950 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#ef233c]/15 text-[#ef233c]">
            <Camera className="h-5 w-5" aria-hidden="true" />
          </div>
          <h1 id={titleId} className="font-manrope text-lg font-extrabold text-white">
            Scan Prescription with Camera
          </h1>
        </div>
        <button
          type="button"
          onClick={handleClose}
          aria-label="Close camera scanner"
          className="inline-flex min-h-[40px] min-w-[40px] items-center justify-center rounded-lg border border-white/10 bg-white/5 text-zinc-300 transition hover:bg-white/15 hover:text-white"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <div className="space-y-4 p-5">
        <div className="relative overflow-hidden rounded-xl border border-white/10 bg-black">
          {cameraStatus === 'starting' && (
            <div className="flex h-72 flex-col items-center justify-center gap-3 text-white">
              <Loader2 className="cb-spin h-8 w-8 text-[#ef233c]" aria-hidden="true" />
              <p className="text-base font-semibold text-zinc-300">Starting camera...</p>
            </div>
          )}

          {cameraStatus === 'error' ? (
            <div className="flex min-h-[16rem] flex-col items-center justify-center gap-3 bg-[#ef233c]/10 p-6 text-center text-red-100">
              <AlertCircle className="h-9 w-9 text-[#ef233c]" aria-hidden="true" />
              <p className="max-w-md text-base font-semibold">{errorText}</p>
              <button
                type="button"
                onClick={() => {
                  handleClose();
                  onFallbackFilePicker();
                }}
                className="mt-1 inline-flex min-h-[44px] items-center gap-2 rounded-full bg-[#ef233c] px-5 py-2.5 text-sm font-bold text-white hover:bg-red-600"
              >
                <UploadCloud className="h-4 w-4" aria-hidden="true" />
                <span>Upload Image or PDF Instead</span>
              </button>
            </div>
          ) : (
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className={`max-h-[420px] w-full object-contain ${
                cameraStatus === 'starting' ? 'hidden' : 'block'
              }`}
            />
          )}

          {cameraStatus === 'ready' && (
            <div className="pointer-events-none absolute inset-4 rounded-xl border-2 border-dashed border-[#ef233c]/80">
              <span className="absolute bottom-2 left-1/2 -translate-x-1/2 rounded-full border border-white/15 bg-black/80 px-3 py-1 text-xs font-semibold text-white">
                Align prescription clearly inside the frame
              </span>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() =>
                setFacingMode((prev) => (prev === 'environment' ? 'user' : 'environment'))
              }
              className="inline-flex min-h-[44px] items-center gap-2 rounded-full border border-white/15 bg-white/5 px-4 py-2 text-sm font-bold text-zinc-200 hover:bg-white/10"
            >
              <RefreshCw className="h-4 w-4 text-[#ef233c]" aria-hidden="true" />
              <span>Flip Camera</span>
            </button>

            <button
              type="button"
              onClick={() => {
                handleClose();
                onFallbackFilePicker();
              }}
              className="inline-flex min-h-[44px] items-center gap-2 rounded-full border border-white/15 bg-white/5 px-4 py-2 text-sm font-bold text-zinc-200 hover:bg-white/10"
            >
              <UploadCloud className="h-4 w-4 text-[#ef233c]" aria-hidden="true" />
              <span>Upload File Instead</span>
            </button>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleClose}
              className="inline-flex min-h-[44px] items-center rounded-full border border-white/15 bg-zinc-900 px-4 py-2 text-sm font-semibold text-zinc-300 hover:bg-zinc-800 hover:text-white"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleCapture}
              disabled={cameraStatus !== 'ready'}
              className="inline-flex min-h-[44px] items-center gap-2 rounded-full bg-[#ef233c] px-5 py-2.5 text-sm font-bold text-white shadow-[0_0_20px_rgba(239,35,60,0.35)] transition hover:bg-red-600 disabled:opacity-50"
            >
              <Camera className="h-4 w-4" aria-hidden="true" />
              <span>Capture &amp; Analyze</span>
            </button>
          </div>
        </div>

        <p className="flex items-center gap-2 text-sm font-medium text-zinc-400">
          <Lock className="h-4 w-4 shrink-0 text-[#ef233c]" aria-hidden="true" />
          <span>Camera captures stay in memory and are deleted immediately after OCR extraction.</span>
        </p>
      </div>
    </dialog>
  );
}
