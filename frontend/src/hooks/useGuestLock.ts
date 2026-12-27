"use client";

import { useEffect, useState } from "react";
import { fetchAuthMe } from "@/lib/api";

/** Returns true only when AUTH_REQUIRED=true and the visitor is not logged in. */
export default function useGuestLock(): { locked: boolean | null; authRequired: boolean } {
  const [state, setState] = useState<{ locked: boolean | null; authRequired: boolean }>({
    locked: null,
    authRequired: false,
  });
  useEffect(() => {
    let active = true;
    void fetchAuthMe()
      .then((me) => {
        if (active) {
          setState({
            locked: Boolean(me.auth_required && !me.authenticated),
            authRequired: Boolean(me.auth_required),
          });
        }
      })
      .catch(() => {
        if (active) setState({ locked: false, authRequired: false });
      });
    return () => {
      active = false;
    };
  }, []);
  return state;
}
