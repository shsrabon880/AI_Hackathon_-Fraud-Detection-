import React, { useEffect, useRef, useState } from "react";
import {
  Camera,
  ChevronDown,
  Lock,
  LogOut,
  Settings,
  User,
  UserCog,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useDeviceMode } from "../context/DeviceModeContext";
import { ProfilePhotoModal } from "./ProfilePhotoModal";
import { UserAvatar } from "./UserAvatar";

interface NavbarProfileMenuProps {
  compact?: boolean;
}

export const NavbarProfileMenu: React.FC<NavbarProfileMenuProps> = ({ compact = false }) => {
  const { user, logout } = useAuth();
  const { isPhoneMode } = useDeviceMode();
  const navigate = useNavigate();

  const [open, setOpen] = useState(false);
  const [photoModalOpen, setPhotoModalOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  if (!user) return null;

  const go = (path: string) => {
    setOpen(false);
    navigate(path);
  };

  return (
    <>
      <div ref={menuRef} className="relative">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-haspopup="menu"
          aria-expanded={open}
          aria-label="Open profile menu"
          data-testid="navbar-profile-trigger"
          className={`flex items-center gap-2 rounded-full border border-[#233154] bg-[#0d1322] hover:bg-[#141c33] hover:border-purple-400/60 transition-all ${
            compact ? "p-0.5" : "ps-1 pe-2 py-0.5"
          }`}
        >
          <UserAvatar
            fullName={user.full_name}
            email={user.email}
            avatarUrl={user.avatar_url}
            size="sm"
          />
          {!compact && (
            <>
              <span className="hidden xl:inline text-xs font-medium text-slate-200 max-w-[110px] truncate">
                {user.full_name}
              </span>
              <ChevronDown
                className={`w-3.5 h-3.5 text-slate-400 transition-transform ${
                  open ? "rotate-180" : ""
                }`}
              />
            </>
          )}
        </button>

        {open && (
          <div
            role="menu"
            data-testid="navbar-profile-dropdown"
            className={`z-50 bg-[#0b1020] border border-[#263457] rounded-xl shadow-2xl overflow-hidden text-xs ${
              isPhoneMode
                ? "fixed top-[88px] left-1/2 -translate-x-1/2 w-[min(320px,calc(100vw-1.5rem))]"
                : "absolute right-0 top-11 w-64"
            }`}
          >
            {/* User Header */}
            <div className="px-4 py-3 border-b border-[#1c2642] bg-[#080c18] flex items-center gap-3">
              <UserAvatar
                fullName={user.full_name}
                email={user.email}
                avatarUrl={user.avatar_url}
                size="md"
              />
              <div className="min-w-0">
                <div className="font-bold text-white truncate">{user.full_name}</div>
                <div className="text-[11px] text-slate-400 truncate">{user.email}</div>
              </div>
            </div>

            {/* Menu Actions */}
            <div className="p-1.5 space-y-0.5">
              <button
                type="button"
                role="menuitem"
                onClick={() => go("/profile")}
                className="w-full px-3 py-2 rounded-lg text-start text-slate-200 hover:bg-[#151e36] hover:text-white flex items-center gap-2.5 transition-colors"
              >
                <User className="w-4 h-4 text-purple-300 shrink-0" />
                <span>My Profile</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={() => go("/profile?action=edit")}
                className="w-full px-3 py-2 rounded-lg text-start text-slate-200 hover:bg-[#151e36] hover:text-white flex items-center gap-2.5 transition-colors"
              >
                <UserCog className="w-4 h-4 text-sky-400 shrink-0" />
                <span>Edit Profile</span>
              </button>

              <button
                type="button"
                role="menuitem"
                data-testid="menu-change-profile-picture"
                onClick={() => {
                  setOpen(false);
                  setPhotoModalOpen(true);
                }}
                className="w-full px-3 py-2 rounded-lg text-start text-slate-200 hover:bg-[#151e36] hover:text-white flex items-center gap-2.5 transition-colors"
              >
                <Camera className="w-4 h-4 text-rose-400 shrink-0" />
                <span>Change Profile Picture</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={() => go("/profile?action=settings")}
                className="w-full px-3 py-2 rounded-lg text-start text-slate-200 hover:bg-[#151e36] hover:text-white flex items-center gap-2.5 transition-colors"
              >
                <Settings className="w-4 h-4 text-slate-300 shrink-0" />
                <span>Account Settings</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={() => go("/profile?action=privacy")}
                className="w-full px-3 py-2 rounded-lg text-start text-slate-200 hover:bg-[#151e36] hover:text-white flex items-center gap-2.5 transition-colors"
              >
                <Lock className="w-4 h-4 text-emerald-400 shrink-0" />
                <span>Privacy &amp; Security</span>
              </button>
            </div>

            <div className="p-1.5 border-t border-[#1c2642]">
              <button
                type="button"
                role="menuitem"
                onClick={async () => {
                  setOpen(false);
                  await logout();
                }}
                className="w-full px-3 py-2 rounded-lg text-start text-red-300 hover:bg-red-500/12 flex items-center gap-2.5 font-medium transition-colors"
              >
                <LogOut className="w-4 h-4 text-red-400 shrink-0" />
                <span>Log Out</span>
              </button>
            </div>
          </div>
        )}
      </div>

      <ProfilePhotoModal
        open={photoModalOpen}
        onClose={() => setPhotoModalOpen(false)}
      />
    </>
  );
};
