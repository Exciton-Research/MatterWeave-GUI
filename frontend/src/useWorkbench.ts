"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, initializeApi } from "./api";
import type { RecordedFrame, RunState } from "./types";
import { acceptsSnapshot } from "./run-state";

export function useWorkbench() {
  const [current, setCurrent] = useState<RunState | null>(null);
  const [frame, setFrame] = useState<RecordedFrame | null>(null);
  const [error, setError] = useState("");
  const [workspace, setWorkspace] = useState("Workspace");
  const [arrays, setArrays] = useState(true);
  const [ready, setReady] = useState(false);
  const [connection, setConnection] = useState("Connecting");
  const [follow, setFollow] = useState(true);
  const [playing, setPlaying] = useState(false);
  const [fps, setFps] = useState(12);
  const currentRef = useRef<RunState | null>(null);
  const frameRef = useRef<RecordedFrame | null>(null);
  const request = useRef(0);
  const fetching = useRef(false);
  const pending = useRef<{ index: number; generation: number } | null>(null);
  const alive = useRef(false);

  const accept = useCallback((data: RunState) => {
    const previous = currentRef.current;
    if (!acceptsSnapshot(previous, data)) return;
    if (!previous || previous.generation !== data.generation) {
      request.current++;
      pending.current = null;
      frameRef.current = null;
      setFrame(null);
      setPlaying(false);
    }
    currentRef.current = data;
    setCurrent(data);
    if (data.error) setError(data.error);
  }, []);

  const showFrame = useCallback(async function load(
    index: number,
  ): Promise<boolean> {
    const selected = currentRef.current;
    if (!selected?.frame_steps.length || !alive.current) return false;
    if (fetching.current) {
      pending.current = { index, generation: selected.generation };
      return false;
    }
    index = Math.max(0, Math.min(index, selected.frame_steps.length - 1));
    const generation = selected.generation,
      sequence = ++request.current;
    fetching.current = true;
    try {
      const data = await api<RecordedFrame>(
        `frame?index=${index}&generation=${generation}`,
      );
      if (
        !alive.current ||
        sequence !== request.current ||
        currentRef.current?.generation !== data.generation
      )
        return false;
      frameRef.current = data;
      setFrame(data);
      return true;
    } catch (e) {
      if (
        generation === currentRef.current?.generation &&
        sequence === request.current &&
        alive.current &&
        !(e instanceof Error && e.message.startsWith("Result changed"))
      )
        setError(String(e instanceof Error ? e.message : e));
      return false;
    } finally {
      fetching.current = false;
      const next = pending.current;
      pending.current = null;
      if (
        next &&
        next.generation === currentRef.current?.generation &&
        next.index !== frameRef.current?.index
      )
        void load(next.index);
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    let cancelled = false,
      timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const data = await api<RunState>("status");
        if (!cancelled) {
          accept(data);
          setConnection("Connected to engine");
        }
      } catch {
        if (!cancelled) setConnection("Connection lost; retrying");
      } finally {
        if (!cancelled) timer = setTimeout(poll, 750);
      }
    }
    async function connect() {
      try {
        const config = await initializeApi();
        if (cancelled) return;
        setWorkspace(config.workspace);
        setArrays(config.arrays);
        setReady(true);
        void poll();
      } catch (e) {
        if (!cancelled) {
          setConnection(e instanceof Error ? e.message : "Cannot connect");
          timer = setTimeout(connect, 1500);
        }
      }
    }
    void connect();
    return () => {
      cancelled = true;
      alive.current = false;
      request.current++;
      pending.current = null;
      clearTimeout(timer);
    };
  }, [accept]);

  useEffect(() => {
    const count = current?.frame_steps.length ?? 0;
    if (
      count &&
      (!frameRef.current ||
        (follow && !playing && frameRef.current.index !== count - 1))
    )
      void showFrame(follow ? count - 1 : 0);
  }, [
    current?.generation,
    current?.frame_steps.length,
    follow,
    playing,
    showFrame,
  ]);

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => {
      if (fetching.current) return;
      const count = currentRef.current?.frame_steps.length ?? 0,
        index = frameRef.current?.index ?? -1;
      if (index + 1 < count) void showFrame(index + 1);
      else setPlaying(false);
    }, 1000 / fps);
    return () => clearInterval(timer);
  }, [playing, fps, showFrame]);

  const seek = (index: number) => {
    setFollow(false);
    setPlaying(false);
    void showFrame(index);
  };
  const togglePlay = () => {
    setFollow(false);
    if (
      !playing &&
      frameRef.current?.index ===
        (currentRef.current?.frame_steps.length ?? 0) - 1
    )
      void showFrame(0);
    setPlaying((value) => !value);
  };
  return {
    current,
    frame,
    error,
    setError,
    workspace,
    arrays,
    ready,
    connection,
    follow,
    setFollow,
    playing,
    fps,
    setFps,
    seek,
    togglePlay,
    accept,
  };
}
