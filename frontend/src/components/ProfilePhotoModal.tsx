import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Camera,
  Check,
  Loader2,
  RotateCcw,
  ShieldAlert,
  Trash2,
  Upload,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AuthUser, useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import { UserAvatar } from "./UserAvatar";

const MAX_BYTES = 5 * 1024 * 1024; // 5 MB
const ALLOWED_MIME_TYPES = new Set(["image/jpeg", "image/jpg", "image/png", "image/webp"]);
const ALLOWED_EXT_RE = /\.(jpe?g|png|webp)$/i;
const STAGE_SIZE = 240;
const OUTPUT_SIZE = 400;

interface ProfilePhotoModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess?: (message: string) => void;
}

export const ProfilePhotoModal: React.FC<ProfilePhotoModalProps> = ({
  open,
  onClose,
  onSuccess,
}) => {
  const { user, updateUserLocal } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const imgElementRef = useRef<HTMLImageElement | null>(null);

  const [previewSrc, setPreviewSrc] = useState<string | null>(null);
  const [naturalSize, setNaturalSize] = useState<{ w: number; h: number } | null>(null);
  const [selectedName, setSelectedName] = useState<string>("");
  const [zoom, setZoom] = useState<number>(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragStartRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);

  const [saving, setSaving] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const clearPreviewUrl = useCallback((url: string | null) => {
    if (url && url.startsWith("blob:")) {
      URL.revokeObjectURL(url);
    }
  }, []);

  useEffect(() => {
    if (!open) {
      setError(null);
      setZoom(1);
      setPan({ x: 0, y: 0 });
      setNaturalSize(null);
      setSelectedName("");
      setPreviewSrc((prev) => {
        clearPreviewUrl(prev);
        return null;
      });
    }
  }, [open, clearPreviewUrl]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !saving && !removing) {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, saving, removing, onClose]);

  const getGeometry = useCallback(
    (z: number, size: { w: number; h: number } | null) => {
      if (!size || size.w <= 0 || size.h <= 0) {
        return { dispW: STAGE_SIZE, dispH: STAGE_SIZE, maxPanX: 0, maxPanY: 0 };
      }
      const baseScale = STAGE_SIZE / Math.min(size.w, size.h);
      const dispW = size.w * baseScale * z;
      const dispH = size.h * baseScale * z;
      const maxPanX = Math.max(0, (dispW - STAGE_SIZE) / 2);
      const maxPanY = Math.max(0, (dispH - STAGE_SIZE) / 2);
      return { dispW, dispH, maxPanX, maxPanY };
    },
    []
  );

  const clampPan = useCallback(
    (nextX: number, nextY: number, z: number, size: { w: number; h: number } | null) => {
      const { maxPanX, maxPanY } = getGeometry(z, size);
      return {
        x: Math.max(-maxPanX, Math.min(maxPanX, nextX)),
        y: Math.max(-maxPanY, Math.min(maxPanY, nextY)),
      };
    },
    [getGeometry]
  );

  const handleZoomChange = (nextZoom: number) => {
    const clampedZ = Math.max(1, Math.min(3, Number(nextZoom.toFixed(2))));
    setZoom(clampedZ);
    setPan((prev) => clampPan(prev.x, prev.y, clampedZ, naturalSize));
  };

  const handleResetCrop = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handleFilePicked = (e: React.ChangeEvent<HTMLInputElement>) => {
    setError(null);
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    if (!ALLOWED_EXT_RE.test(file.name) && !ALLOWED_MIME_TYPES.has(file.type.toLowerCase())) {
      setError("Unsupported file format. Please choose a JPG, PNG, or WebP image.");
      return;
    }
    if (file.type && !ALLOWED_MIME_TYPES.has(file.type.toLowerCase())) {
      setError("Unsupported image MIME type. Only JPG, PNG, and WebP are accepted.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("Image file exceeds the 5 MB limit. Please select a smaller image.");
      return;
    }
    if (file.size === 0) {
      setError("Selected file is empty.");
      return;
    }

    const objectUrl = URL.createObjectURL(file);
    const probe = new Image();
    probe.onload = () => {
      if (probe.naturalWidth < 32 || probe.naturalHeight < 32) {
        URL.revokeObjectURL(objectUrl);
        setError("Image is too small. Minimum resolution is 32x32 pixels.");
        return;
      }
      setPreviewSrc((prev) => {
        clearPreviewUrl(prev);
        return objectUrl;
      });
      setNaturalSize({ w: probe.naturalWidth, h: probe.naturalHeight });
      setSelectedName(file.name);
      setZoom(1);
      setPan({ x: 0, y: 0 });
    };
    probe.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      setError("Corrupted or invalid image file. Please select a valid JPG, PNG, or WebP photo.");
    };
    probe.src = objectUrl;
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!previewSrc || saving) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    setDragging(true);
    dragStartRef.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y };
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragging || !dragStartRef.current) return;
    const dx = e.clientX - dragStartRef.current.x;
    const dy = e.clientY - dragStartRef.current.y;
    setPan(clampPan(dragStartRef.current.panX + dx, dragStartRef.current.panY + dy, zoom, naturalSize));
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (dragging) {
      try {
        e.currentTarget.releasePointerCapture(e.pointerId);
      } catch {
        // ignore release errors
      }
    }
    setDragging(false);
    dragStartRef.current = null;
  };

  const exportCroppedBlob = async (): Promise<Blob> => {
    const imgEl = imgElementRef.current;
    if (!imgEl || !naturalSize) {
      throw new Error("Please select an image first.");
    }
    const canvas = document.createElement("canvas");
    canvas.width = OUTPUT_SIZE;
    canvas.height = OUTPUT_SIZE;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      throw new Error("Canvas image processing unavailable in this browser.");
    }

    const { dispW, dispH } = getGeometry(zoom, naturalSize);
    const ratio = OUTPUT_SIZE / STAGE_SIZE;
    const drawX = (STAGE_SIZE / 2 + pan.x - dispW / 2) * ratio;
    const drawY = (STAGE_SIZE / 2 + pan.y - dispH / 2) * ratio;

    ctx.clearRect(0, 0, OUTPUT_SIZE, OUTPUT_SIZE);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(imgEl, drawX, drawY, dispW * ratio, dispH * ratio);

    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob((result) => resolve(result), "image/webp", 0.9)
    );
    if (blob) return blob;

    const pngFallback = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob((result) => resolve(result), "image/png")
    );
    if (!pngFallback) {
      throw new Error("Failed to encode cropped profile image.");
    }
    return pngFallback;
  };

  const handleSave = async () => {
    if (!previewSrc) return;
    setError(null);
    setSaving(true);
    try {
      const croppedBlob = await exportCroppedBlob();
      const formData = new FormData();
      const ext = croppedBlob.type === "image/png" ? "png" : "webp";
      formData.append("file", croppedBlob, `avatar.${ext}`);

      const res = await api.request<{
        message: string;
        avatar_url: string;
        user: AuthUser;
      }>("/api/v1/auth/profile-picture", {
        method: "POST",
        body: formData,
      });

      if (res?.user) {
        updateUserLocal(res.user);
      }
      onSuccess?.(res?.message || "Profile picture updated.");
      onClose();
    } catch (err: any) {
      setError(err.message || "Failed to save profile picture.");
    } finally {
      setSaving(false);
    }
  };

  const handleRemove = async () => {
    setError(null);
    setRemoving(true);
    try {
      const res = await api.request<{
        message: string;
        avatar_url: null;
        user: AuthUser;
      }>("/api/v1/auth/profile-picture", {
        method: "DELETE",
      });
      if (res?.user) {
        updateUserLocal(res.user);
      }
      onSuccess?.(res?.message || "Profile picture removed.");
      onClose();
    } catch (err: any) {
      setError(err.message || "Failed to remove profile picture.");
    } finally {
      setRemoving(false);
    }
  };

  if (!open) return null;

  const { dispW, dispH } = getGeometry(zoom, naturalSize);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-black/75 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="profile-photo-modal-title"
      data-testid="profile-photo-modal"
    >
      <div className="w-full max-w-md bg-[#0b1020] border border-[#243254] rounded-2xl shadow-2xl overflow-hidden text-xs">
        {/* Header */}
        <div className="px-5 py-4 border-b border-[#1c2744] flex items-center justify-between bg-[#080c18]">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[#2e2259] border border-purple-500/40 flex items-center justify-center">
              <Camera className="w-4 h-4 text-[#a78bfa]" />
            </div>
            <div>
              <h2 id="profile-photo-modal-title" className="text-sm font-bold text-white">
                Profile Picture Editor
              </h2>
              <p className="text-[11px] text-slate-400">JPG, PNG, WebP · Max 5 MB</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={saving || removing}
            aria-label="Close profile picture editor"
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-[#16203a] transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="p-5 space-y-4">
          {error && (
            <div
              role="alert"
              className="p-3 rounded-xl bg-red-500/12 border border-red-500/35 text-red-300 flex items-start gap-2"
            >
              <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-red-400" />
              <span>{error}</span>
            </div>
          )}

          <input
            ref={fileInputRef}
            type="file"
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            onChange={handleFilePicked}
            className="hidden"
            data-testid="profile-photo-file-input"
          />

          {/* Interactive Circular Crop Stage or Current Avatar */}
          <div className="flex flex-col items-center gap-3">
            {previewSrc ? (
              <>
                <div
                  onPointerDown={handlePointerDown}
                  onPointerMove={handlePointerMove}
                  onPointerUp={handlePointerUp}
                  onPointerCancel={handlePointerUp}
                  style={{ width: STAGE_SIZE, height: STAGE_SIZE }}
                  className={`relative rounded-2xl overflow-hidden bg-[#060913] border border-[#2a3960] touch-none select-none ${
                    dragging ? "cursor-grabbing" : "cursor-grab"
                  }`}
                >
                  <img
                    ref={imgElementRef}
                    src={previewSrc}
                    alt="Crop preview"
                    draggable={false}
                    style={{
                      width: `${dispW}px`,
                      height: `${dispH}px`,
                      left: `${STAGE_SIZE / 2 + pan.x - dispW / 2}px`,
                      top: `${STAGE_SIZE / 2 + pan.y - dispH / 2}px`,
                    }}
                    className="absolute max-w-none pointer-events-none select-none"
                  />
                  {/* Circular mask vignette overlay */}
                  <div
                    aria-hidden="true"
                    className="absolute inset-0 pointer-events-none"
                    style={{
                      background:
                        "radial-gradient(circle at center, transparent 114px, rgba(6, 9, 19, 0.72) 115px)",
                    }}
                  />
                  <div
                    aria-hidden="true"
                    className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-[230px] h-[230px] rounded-full border-2 border-purple-400/80 shadow-[0_0_20px_rgba(167,139,250,0.35)] pointer-events-none"
                  />
                </div>

                <div className="text-[11px] text-slate-400 text-center">
                  Drag image to reposition · {selectedName}
                </div>

                {/* Zoom Controls + Reset Crop */}
                <div className="w-full flex items-center gap-2 bg-[#080c18] p-2.5 rounded-xl border border-[#1d2842]">
                  <button
                    type="button"
                    onClick={() => handleZoomChange(zoom - 0.15)}
                    disabled={zoom <= 1}
                    aria-label="Zoom out"
                    title="Zoom Out"
                    className="p-1.5 rounded-lg bg-[#12192e] hover:bg-[#1c2645] disabled:opacity-40 text-slate-200"
                  >
                    <ZoomOut className="w-4 h-4" />
                  </button>
                  <input
                    type="range"
                    min="1"
                    max="3"
                    step="0.05"
                    value={zoom}
                    onChange={(e) => handleZoomChange(parseFloat(e.target.value))}
                    aria-label="Zoom level"
                    className="flex-1 accent-purple-500 cursor-pointer"
                  />
                  <button
                    type="button"
                    onClick={() => handleZoomChange(zoom + 0.15)}
                    disabled={zoom >= 3}
                    aria-label="Zoom in"
                    title="Zoom In"
                    className="p-1.5 rounded-lg bg-[#12192e] hover:bg-[#1c2645] disabled:opacity-40 text-slate-200"
                  >
                    <ZoomIn className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    onClick={handleResetCrop}
                    className="px-2.5 py-1.5 rounded-lg bg-[#12192e] hover:bg-[#1c2645] border border-[#243252] text-[11px] text-slate-200 inline-flex items-center gap-1 shrink-0"
                  >
                    <RotateCcw className="w-3.5 h-3.5 text-purple-300" />
                    <span>Reset Crop</span>
                  </button>
                </div>
              </>
            ) : (
              <div className="w-full py-6 px-4 rounded-2xl bg-[#080c18] border border-dashed border-[#2b3a63] flex flex-col items-center gap-3 text-center">
                <UserAvatar
                  fullName={user?.full_name}
                  email={user?.email}
                  avatarUrl={user?.avatar_url}
                  size="xl"
                />
                <div>
                  <p className="text-slate-200 font-semibold">
                    {user?.avatar_url ? "Current profile picture" : "No custom profile picture"}
                  </p>
                  <p className="text-[11px] text-slate-400 mt-0.5">
                    Select a JPG, PNG, or WebP photo (up to 5 MB) to crop and save.
                  </p>
                </div>
              </div>
            )}
          </div>

          {/* Primary Actions */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#1c2744]">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={saving || removing}
                className="px-3.5 py-2 rounded-xl bg-[#161f38] hover:bg-[#1e2a4d] border border-[#2c3c66] text-slate-100 font-semibold inline-flex items-center gap-1.5"
              >
                <Upload className="w-3.5 h-3.5 text-purple-300" />
                <span>Upload Photo</span>
              </button>

              {user?.avatar_url && (
                <button
                  type="button"
                  onClick={handleRemove}
                  disabled={saving || removing}
                  data-testid="remove-profile-photo-btn"
                  className="px-3 py-2 rounded-xl bg-red-500/12 hover:bg-red-500/22 border border-red-500/35 text-red-300 font-semibold inline-flex items-center gap-1.5"
                >
                  {removing ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Trash2 className="w-3.5 h-3.5" />
                  )}
                  <span>Remove Photo</span>
                </button>
              )}
            </div>

            <div className="flex items-center gap-2 ms-auto">
              <button
                type="button"
                onClick={onClose}
                disabled={saving || removing}
                className="px-3.5 py-2 rounded-xl bg-[#12192e] hover:bg-[#19223e] border border-[#233154] text-slate-300 font-medium"
              >
                Cancel
              </button>

              {previewSrc && (
                <button
                  type="button"
                  onClick={handleSave}
                  disabled={saving || removing}
                  data-testid="save-profile-photo-btn"
                  className="px-4 py-2 rounded-xl bg-gradient-to-r from-[#5b3ec4] to-[#e11d48] hover:brightness-110 text-white font-semibold inline-flex items-center gap-1.5 shadow-[0_0_18px_rgba(225,29,72,0.28)] disabled:opacity-50"
                >
                  {saving ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Check className="w-3.5 h-3.5" />
                  )}
                  <span>Save Changes</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
