"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, getGate, getRecorded, getRun, startRun } from "@/lib/api";
import type { Analysis, EvaluationMode, Gate } from "@/lib/types";

export const terminal = (run: Analysis) => run.status === "completed" || run.status === "error";

type Target = { id: string } | { mode: EvaluationMode; scenario: string };
type Snapshot = { run?: Analysis; gate?: Gate; error?: string; gateError?: string; missing?: boolean; loading: boolean };

export function useAnalysis(initialRun: string, recordedMode: EvaluationMode | undefined, initialScenario: string) {
  const [target, setTarget] = useState<Target | null>(() => recordedMode ? { mode: recordedMode, scenario: initialScenario } : initialRun ? { id: initialRun } : null);
  const [snapshot, setSnapshot] = useState<Snapshot>({ loading: Boolean(initialRun || recordedMode) });
  const [revision, setRevision] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const submission = useRef<AbortController>(null);
  const liveTarget = target && "id" in target;
  const busy = submitting || Boolean(liveTarget && !snapshot.missing && (!snapshot.run || !terminal(snapshot.run)));

  useEffect(() => () => submission.current?.abort(), []);

  useEffect(() => {
    if (!target) return;
    const controller = new AbortController();
    let timer: number | undefined;
    const signal = controller.signal;
    const update = (value: Snapshot | ((prev: Snapshot) => Snapshot)) => { if (!signal.aborted) setSnapshot(value); };

    async function refresh() {
      if (!target) return;
      let readingGate = false;
      try {
        if ("mode" in target) {
          const { run, gate } = await getRecorded(target.mode, target.scenario, signal);
          update({ run, gate, loading: false });
          return;
        }

        const run = await getRun(target.id, signal);
        if (signal.aborted) return;
        update({ run, loading: false });
        if (terminal(run)) {
          readingGate = true;
          const gate = await getGate(run.run_id, signal);
          update({ run, gate, loading: false });
          return;
        }
        timer = window.setTimeout(refresh, 1600);
      } catch (error) {
        if (signal.aborted) return;
        const missing = error instanceof ApiError && error.status === 404;
        const message = error instanceof Error ? error.message : "Request failed.";
        if (readingGate) {
          update((previous) => ({ ...previous, gateError: message, loading: false }));
          return;
        }
        update((previous) => ({ ...previous, error: message, missing, loading: false }));
        if ("id" in target && !missing) timer = window.setTimeout(refresh, 4200);
      }
    }

    void refresh();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [target, revision]);

  async function start(scenario: string, accessCode?: string) {
    if (submission.current || busy || !scenario) return;
    const controller = new AbortController();
    submission.current = controller;
    setSubmitting(true);
    setSubmitError("");
    try {
      const accepted = await startRun(scenario, controller.signal, accessCode);
      if (controller.signal.aborted) return;
      const params = new URLSearchParams({ scenario, run: accepted.run_id });
      window.history.replaceState(null, "", "/analysis?" + params);
      setSnapshot({ loading: true });
      setTarget({ id: accepted.run_id });
    } catch (error) {
      if (!controller.signal.aborted) setSubmitError(error instanceof Error ? error.message : "Analysis could not start.");
    } finally {
      if (submission.current === controller) submission.current = null;
      if (!controller.signal.aborted) setSubmitting(false);
    }
  }

  return {
    ...snapshot, runId: snapshot.run?.run_id ?? (liveTarget ? target.id : undefined),
    busy, submitting, submitError, start, retry: () => setRevision((value) => value + 1),
  };
}
