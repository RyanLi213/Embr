"use client";

import { useAuth } from "@clerk/nextjs";
import { QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { makeQueryClient } from "@/lib/query-client";

/** Gives every screen inside it the same memory of data loaded from the API. */
export function QueryProvider({ children }: { children: React.ReactNode }) {
  // One memory per browser tab, made once
  const [client] = useState(() => makeQueryClient());
  return (
    <QueryClientProvider client={client}>
      <ForgetOnSignOut />
      {children}
    </QueryClientProvider>
  );
}

/**
 * Empties the memory when someone signs out (or a different person signs in),
 * so on a shared computer the next person can never see their check-ins.
 */
export function ForgetOnSignOut() {
  const { userId } = useAuth();
  const client = useQueryClient();
  const last = useRef(userId);

  useEffect(() => {
    if (last.current && last.current !== userId) client.clear();
    last.current = userId;
  }, [userId, client]);

  return null;
}
