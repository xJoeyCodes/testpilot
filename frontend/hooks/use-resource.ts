"use client";

import { useEffect, useState } from "react";

export function useResource<T>(request: (signal: AbortSignal) => Promise<T>) {
  const [generation, setGeneration] = useState(0);
  const [result, setResult] = useState<{ generation: number; data?: T; error?: string }>();
  useEffect(() => {
    const controller = new AbortController();
    request(controller.signal).then(
      (data) => { if (!controller.signal.aborted) setResult({ generation, data }); },
      (error: unknown) => {
        if (!controller.signal.aborted) setResult({ generation, error: error instanceof Error ? error.message : "The request failed." });
      },
    );
    return () => controller.abort();
  }, [generation, request]);
  const current = result?.generation === generation ? result : undefined;
  return { data: current?.data, error: current?.error, loading: !current, retry: () => setGeneration((value) => value + 1) };
}
