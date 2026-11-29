/**
 * Renders a screen the way the app does: inside a fresh memory of loaded data
 * (TanStack Query) and the Undo bar. Each test gets its own, so nothing loaded
 * in one test leaks into the next.
 */
import { QueryClientProvider } from "@tanstack/react-query";
import { render, renderHook } from "@testing-library/react";
import { renderToString } from "react-dom/server";

import { UndoProvider } from "@/components/undo/undo-provider";
import { makeQueryClient } from "@/lib/query-client";

function wrapperFor(client = makeQueryClient({ retry: false })) {
  function Wrapper({ children }: { children: React.ReactNode }) {
    return (
      <QueryClientProvider client={client}>
        <UndoProvider>{children}</UndoProvider>
      </QueryClientProvider>
    );
  }
  return { client, Wrapper };
}

/** Like Testing Library's `render`, inside the app's providers. Also gives back the memory. */
export function renderInApp(ui: React.ReactElement) {
  const { client, Wrapper } = wrapperFor();
  return { client, ...render(ui, { wrapper: Wrapper }) };
}

/** Like Testing Library's `renderHook`, inside the app's providers */
export function renderHookInApp<Result>(hook: () => Result) {
  const { client, Wrapper } = wrapperFor();
  return { client, ...renderHook(hook, { wrapper: Wrapper }) };
}

/** What the server would send before the browser takes over, inside the app's providers */
export function renderOnServer(ui: React.ReactElement): string {
  const { Wrapper } = wrapperFor();
  return renderToString(<Wrapper>{ui}</Wrapper>);
}
