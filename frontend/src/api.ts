let token = "";

export async function initializeApi(): Promise<{
  workspace: string;
  arrays: boolean;
}> {
  const response = await fetch("/api/session", { cache: "no-store" });
  const data = await response.json();
  if (!response.ok)
    throw new Error(data.error || "Cannot connect to MatterWeave");
  token = data.token;
  const meta = document.querySelector<HTMLMetaElement>(
    'meta[name="workbench-token"]',
  );
  if (meta) meta.content = token;
  return data;
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch("/api/" + path, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      "X-Workbench-Token": token,
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data as T;
}

export async function downloadMeasurements(path: string) {
  for (const name of ["energies.csv", "energies.csv.gz"]) {
    const response = await fetch(
      "/api/download?path=" + encodeURIComponent(path + "/" + name),
      {
        headers: { "X-Workbench-Token": token },
      },
    );
    if (!response.ok) {
      if (name.endsWith(".gz")) throw new Error((await response.json()).error);
      continue;
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    URL.revokeObjectURL(url);
    return;
  }
}

export async function downloadFile(path: string) {
  const response = await fetch(
    "/api/download?path=" + encodeURIComponent(path),
    {
      headers: { "X-Workbench-Token": token },
    },
  );
  if (!response.ok) throw new Error((await response.json()).error);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = path.split("/").pop() || "export";
  link.click();
  URL.revokeObjectURL(url);
}
