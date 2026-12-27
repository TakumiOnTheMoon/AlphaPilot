"use client";

import { useEffect, useState } from "react";
import { getSettingsPreferences, type UserPreferences } from "@/lib/api";
import useGuestLock from "@/hooks/useGuestLock";

/** Fetch backend account preferences; returns null when unauthenticated/unavailable. */
export default function useUserPreferences(): UserPreferences | null {
  const [prefs, setPrefs] = useState<UserPreferences | null>(null);
  const { locked } = useGuestLock();
  useEffect(() => {
    if (locked !== false) return;
    let active = true;
    void getSettingsPreferences()
      .then((res) => {
        if (active) setPrefs(res.preferences);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [locked]);
  return prefs;
}
