"use client";

import { useEffect, useState } from "react";
import { api, type DevUser } from "@/lib/api";
import { getDevUserId, isLocalMode, setDevUser } from "@/lib/auth";

/**
 * Switches the signed-in fixture user in local mode.
 *
 * This is not a convenience — it is the demonstration. Ask the same question as two
 * people in different Entra groups and the answers differ, because retrieval is
 * filtered by the caller's own membership rather than by a prompt instruction.
 *
 * Renders nothing when the app is pointed at a real tenant.
 */
export function DevUserSwitcher() {
  const [users, setUsers] = useState<DevUser[]>([]);
  const [current, setCurrent] = useState<string>("");

  useEffect(() => {
    if (!isLocalMode) return;
    let cancelled = false;
    api
      .devUsers()
      .then((rows) => {
        if (cancelled) return;
        setUsers(rows);
        // Read here rather than in the effect body: it touches localStorage, which
        // does not exist during server rendering.
        setCurrent(getDevUserId());
      })
      .catch(() => {
        if (!cancelled) setUsers([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!isLocalMode || users.length === 0) return null;

  const selected = users.find((u) => u.id === current);

  return (
    <div className="flex items-center gap-2">
      <select
        value={current}
        onChange={async (event) => {
          setCurrent(event.target.value);
          await setDevUser(event.target.value);
          window.location.reload();
        }}
        className="rounded-md border border-border bg-surface px-2 py-1 text-xs text-secondary"
        title={selected ? `Groups: ${selected.groups.join(", ")}` : undefined}
      >
        {users.map((user) => (
          <option key={user.id} value={user.id}>
            {user.display_name} · {user.department}
          </option>
        ))}
      </select>
    </div>
  );
}
